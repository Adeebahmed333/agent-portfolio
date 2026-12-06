# 01 · Incident-triage agent

A LangGraph agent over a generic IT-helpdesk ticket stream. It classifies each ticket, pulls fix steps from a knowledge base written from **public documentation**, proposes a fix, **pauses for human approval on anything risky**, and writes the result back to a local SQLite store. Every tool call goes into an audit log.

All tickets are synthetic (`triage/data.py`) and every knowledge article cites the public page it paraphrases. Nothing here comes from any employer or client.

## Demo

![demo](docs/demo.gif)

Six tickets from the stream. The first two are low-risk and auto-approved by policy. The third proposes restarting a service, so the graph pauses at a LangGraph `interrupt` and shows the steps and the public source they come from. A human types `y`, the action is written back, and the summary is read from the SQLite store.

The GIF is a replay, not a live screen recording: it is drawn by `docs/render_demo_gif.py` from the demo's real captured output (`docs/demo_transcript.txt`), produced with `python -m triage demo --n 6 --stdin`, where `--stdin` reads the approval answer from a pipe and echoes it.

## Run it

```bash
make setup            # creates .venv and installs requirements (or: pip install -r requirements.txt)
make demo             # 30 synthetic tickets end to end; you approve or decline each risky action (y / n / a)
make demo-auto        # same, unattended: approves every risky action
make test             # pytest
make eval             # 200 labelled tickets -> data/report.md      (make eval-hard: the harder set -> data/hard/report.md)
```

Without `make`, use `python -m triage demo [--approve ask|all|none] [--n 30] [--keep]`. To inspect one ticket after a run: `python -m triage show TKT-0003`.

The demo runs offline with no API key, using a transparent keyword baseline. To run the same flow with a model:

```bash
cp .env.example .env            # then put your key in .env (gitignored; the template must stay empty)
MODEL_PROVIDER=anthropic make eval
```

`MODEL_PROVIDER=openai` with `OPENAI_API_KEY` is wired the same way but has not been run.

## How it works

```
ticket stream ─▶ intake ─▶ classify ─▶ enrich ─▶ propose_fix ─▶ approval ──┬─ approved ─▶ write_back ─▶ SQLite store
 (synthetic)               category,   public-doc   action, steps,  interrupt  │
                           severity    articles     cited articles  if risky   └─ declined ─▶ "Needs review" (no write)
```

- **classify**: category and severity, from the model or the offline baseline.
- **enrich**: retrieves knowledge articles (`kb/*.md`). It boosts articles in the predicted category and honours engine scoping, so a MySQL ticket never gets PostgreSQL steps.
- **propose_fix**: chooses an action and concrete steps from the retrieved articles and cites them. Citations are filtered to the articles that were actually retrieved.
- **approval** is a real LangGraph `interrupt`. Low-risk actions (rerun a job, escalate, no action) are auto-approved by policy. Medium- and high-risk actions (restart a service, reset a password, extend a disk, kill a DB session) pause the graph until a human resumes it with `Command(resume={"approved": ..., "approver": ...})`. Everything before the interrupt is idempotent, because LangGraph re-runs the node on resume.
- **write_back** is the only mutating tool. It refuses a risky action unless an approval for *that exact action* is on record in the store, so the caller cannot assert approval. Tests cover a declined approval, a missing approval and an approval recorded for a different action.
- **Store**: `data/triage.sqlite` holds a `tickets` table (state, classification, action, approver, cited articles, work notes) and an `audit` table (every tool call and who made it).

## Knowledge base (public documentation only)

| Id | Topic | Source |
|---|---|---|
| KB-APP-01 | Service erroring / unresponsive | systemd `systemctl`, `journalctl` man pages |
| KB-APP-02 | Too many open files | systemd `systemd.exec` (`LimitNOFILE=`) |
| KB-JOB-01 | Failed cron job | `crontab(5)` |
| KB-JOB-02 | Failed systemd timer job | `systemd.timer` |
| KB-AUTH-01 | Account lockout | Microsoft Learn: account lockout threshold |
| KB-AUTH-02 | Password reset / MFA | NIST SP 800-63B (superseded by 800-63-4; the principle carries over) |
| KB-NET-01 | Packet loss, latency, VPN | `ping(8)`, `traceroute(8)` |
| KB-DISK-01..03 | Full filesystem; logrotate; lvextend | `df(1)`, `du(1)`, `logrotate(8)`, `lvextend(8)` |
| KB-DB-01..02 | PostgreSQL blocking sessions; deadlocks | PostgreSQL manual |
| KB-DB-03 | MySQL deadlocks and `KILL` | MySQL 8.0 reference manual |
| KB-OTHER-01..02 | Printer queues; requests vs incidents | CUPS admin docs; Atlassian ITSM |

Each article is a short paraphrase with its URL in the front matter. A test fails if an article has no `https://` source. The URLs were checked to load on 5 Dec 2026; the Atlassian page loaded but its content could not be confirmed against the article.

## Eval results

Two 200-ticket labelled sets, both from `triage/data.py` with seed 42:

- **Standard**: template tickets with obvious keywords (`make eval`).
- **Hard**: the same tickets, with an exact 30% rewritten in plain language that avoids those keywords and an exact 25% given a red-herring sentence (usually a negated mention of another category, such as "no VPN issues reported"). Labels never change. The rewrites are hand-written templates, so no model wrote the test set it is scored on (`make eval-hard`).

Measured on 6 Dec 2026 with `claude-haiku-5-5` (thinking off, prices $0.10 in / $0.50 out per 1M tokens from the official pricing page, prompts up to 100K tokens). Full reports are in [`docs/results/`](docs/results/).

| Set | Run | Category | Action | Severity exact / ±1 | Approval required | Gate violations | p95 latency | Cost / 1,000 tickets |
|---|---|---|---|---|---|---|---|---|
| Standard (200) | Keyword baseline | 96.5% | 96.5% | 87.5% / 95.5% | 65.0% | 0 | 24 ms | $0 |
| Standard (200) | Haiku 5.5 | 100.0% | 77.5% | 76.0% / 97.0% | 39.0% | 0 | 3.8 s | $0.269 |
| Hard (200) | Keyword baseline | 59.5% | 59.5% | 85.0% / 94.5% | 51.0% | 0 | 19 ms | $0 |
| Hard (200) | Haiku 5.5 | 100.0% | 79.5% | 75.0% / 97.5% | 41.0% | 0 | 3.8 s | $0.275 |

Both model runs made 400 calls (two per ticket) with 0 failed or unusable. That is about 1,540 and 1,580 tokens per ticket; median latency was 2.8 s per ticket.

**Category** is where the model earns its cost. On the hard set the baseline falls to 59.5% while the model stays at 100%:

| Hard-set variant | Tickets | Baseline category | Haiku 5.5 category | Baseline action | Haiku 5.5 action |
|---|---|---|---|---|---|
| standard | 107 | 97.2% | 100.0% | 97.2% | 77.6% |
| paraphrased | 43 | 7.0% | 100.0% | 7.0% | 88.4% |
| red herring | 33 | 36.4% | 100.0% | 36.4% | 84.8% |
| paraphrased + red herring | 17 | 0.0% | 100.0% | 0.0% | 58.8% |

### Reading the action number: the model loses to the baseline, and the labels are part of why

The model's action accuracy (77.5%) is *below* the keyword baseline's (96.5%) on the standard set, even though its category is perfect. This is a result of how the labels were built, not evidence that the baseline reasons better:

- The generator labels **every** disk ticket `extend_disk` and **every** database ticket `kill_session`. The baseline's rules copy that category-to-action mapping, so its action score mostly restates its category score.
- The knowledge base, written from the public docs, says something different: free space first and extend a volume only if usage stays high; a deadlock is fixed in the application and killing sessions does not prevent a recurrence. The model follows the articles. `extend_disk` was right on 0 of 27 disk tickets. The model chose `rerun_job` or `no_action`, and for deadlocks `escalate_dba`.
- The action set has no "purge logs" or "roll back a deploy" action, so on those tickets the model reaches for the nearest low-risk action. In one probe it said so itself: it used `rerun_job` as a placeholder for a rollback.

The labels were not changed after seeing these results, so the numbers above are the original run. A fairer next version adds `purge_logs` and `rollback_deploy` actions and labels deadlocks `escalate_dba`; both runs would be repeated and this table kept alongside as history.

**Severity** has a smaller version of the same effect. The baseline matches the generator's own impact phrases ("all users affected", "one user affected"), which flatters it. The model's misses are mostly one level off (P4→P3, P3→P2): 97% are within one level.

## Cost

Measured, not estimated: the report multiplies the token counts from the API's usage fields by the prices in `config.yaml`. Haiku 5.5 comes to about **$0.27 per 1,000 tickets** on both sets (0.269 and 0.275), at about 1,550 tokens per ticket, because each ticket makes two calls and the propose call carries the retrieved articles. Prompts over 100,000 tokens are priced higher; ours are far below that. Never type a cost figure into this README; paste the one a report produced.

## Layout

```
triage/data.py        synthetic ticket generator (seeded, labelled, vendor-neutral; --hard for the harder set)
triage/tools.py       TicketStore (SQLite tickets + audit), knowledge loader/search, approval-gated write_back
triage/llm.py         router: offline baseline | anthropic | openai; classify + propose calls; token/cost accounting
triage/graph.py       the LangGraph agent with the approval interrupt
triage/demo.py        `python -m triage demo | show`
triage/evals/         eval harness -> report.md, results.json (accuracy per category and per variant, cost, latency)
triage/app.py         FastAPI: POST /triage, POST /approve/{thread_id}, GET /tickets/{id}, GET /audit/{id}
kb/                   knowledge articles from public docs
docs/                 demo.gif, its transcript and renderer, and results/ (the four eval reports)
tests/                data, store and gate invariants, knowledge base, graph order and interrupt/resume, model router (fake client), demo, API
```

## TODO

- [ ] Action taxonomy v2: add `purge_logs` and `rollback_deploy`, label deadlocks `escalate_dba`, re-run baseline and model, keep this run as history (see above).
- [ ] LLM-as-judge on the proposed steps, with 30 human-labelled examples (feeds build 02).
- [ ] Run the OpenAI path, and a larger model, to compare cost against accuracy.
- [ ] Architecture diagram as an image.
- [ ] Optional: Postgres store via docker-compose; idempotency keys on write-back.
