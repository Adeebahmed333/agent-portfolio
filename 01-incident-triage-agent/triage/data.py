"""Deterministic synthetic ticket generator for a generic IT helpdesk. No real data anywhere.

Every name below (services, hosts, jobs, users, sites) is invented. Each ticket carries ground-truth labels
(category, severity, expected action) that the agent never sees; the eval harness scores against them.

Run: python -m triage.data --n 30 --out data/tickets.jsonl
     python -m triage.data --n 200 --hard --out data/tickets_hard.jsonl

--hard keeps the same underlying tickets and rewrites a subset (labels never change):
  * ~30% are paraphrased into plain language that avoids the obvious keywords ("No space left on device" instead of
    "disk full"), so a keyword rule has little to match;
  * ~25% get a red herring: a distracting sentence, usually a negated mention of another category
    ("disk usage is normal, no VPN issues reported").
Templates are hand-written and deterministic. No model writes the test set, so the model being evaluated never
grades its own paraphrases.
"""
from __future__ import annotations

import argparse
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .schema import Ticket

SERVICES = ["billing-api", "crm-web", "hr-portal", "payments-svc", "intranet", "inventory-api", "search-svc"]
SITES = ["Austin", "Dublin", "Singapore", "Toronto", "Sydney", "Lisbon"]
JOBS = ["nightly-etl", "invoice-export", "backup-sync", "report-builder", "log-archiver", "catalog-import"]
DATABASES = ["pg-orders", "pg-analytics", "mysql-crm", "pg-ledger"]

# category -> (title phrasings, detail fragments, service pool, severity weights P1..P4, expected action)
TEMPLATES: dict[str, dict] = {
    "application": {
        "title": ["{svc} returning HTTP 500 errors", "{svc} crashes on startup after deploy {ver}",
                  "{svc}: worker processes exiting with {err}", "Users get error page on {svc} when saving",
                  "{svc} unresponsive, health check failing"],
        "detail": ["Since {time} the {svc} service logs {err} and returns 500 for most requests. Deploy {ver} went out at 09:00.",
                   "The {svc} process restarts in a loop; the log shows {err} right after start. No config change today.",
                   "Health check on {svc} times out; process is running but not answering on port 8080."],
        "service": ["{svc}"],
        "sev": [0.25, 0.4, 0.3, 0.05],
        "action": "restart_service",
    },
    "job_failure": {
        "title": ["Scheduled job {job} failed", "Cron job {job} exited with code 1", "{job} did not complete last night",
                  "Nightly {job} run errored out"],
        "detail": ["Job {job} exited with code 1 at step 3. No change to the script. Previous runs succeeded.",
                   "{job} failed because its input file was missing at {time}; the file has since arrived.",
                   "{job} was killed after exceeding its runtime limit; downstream reports are late."],
        "service": ["scheduler-{n}", "batch-{n}"],
        "sev": [0.05, 0.35, 0.45, 0.15],
        "action": "rerun_job",
    },
    "auth": {
        "title": ["User {user} locked out of {svc}", "Password reset needed for {user}", "{user} cannot log in - account locked",
                  "Access denied for {user} on {svc} after password change"],
        "detail": ["{user} entered a wrong password 5 times; account locked at {time}. Identity confirmed by their manager.",
                   "{user} reports a sign-in loop on {svc}: MFA prompt repeats. No recent role changes.",
                   "{user}'s password expired and they cannot sign in to continue month-end work."],
        "service": ["directory-{n}", "sso-{n}"],
        "sev": [0.02, 0.18, 0.6, 0.2],
        "action": "reset_password",
    },
    "network": {
        "title": ["Packet loss between {site} office and {svc}", "Intermittent connectivity to {svc} from {site}",
                  "VPN drops for {site} users", "High latency to {svc} from {site}"],
        "detail": ["Ping loss of 15-30% from {site} to {svc} since {time}. Other sites unaffected.",
                   "Users at {site} lose the VPN every ~20 minutes. Firewall logs show session resets.",
                   "Traceroute from {site} shows an extra hop adding 400 ms of latency."],
        "service": ["wan-{site_l}", "vpn-gw-{n}"],
        "sev": [0.15, 0.45, 0.3, 0.1],
        "action": "escalate_network",
    },
    "disk": {
        "title": ["Filesystem /{fs} at 95% on {host}", "Disk space critical on {host}", "{host}: /{fs} almost full",
                  "Low disk alert for {host} (/{fs})"],
        "detail": ["/{fs} on {host} is at 95% and growing 2% per hour. Application logs are the main consumer.",
                   "Monitoring alert: {host} /{fs} 97% used. Old log archives have not been purged since {time}.",
                   "{host} is out of space on /{fs}; jobs writing temp files are failing."],
        "service": ["{host}"],
        "sev": [0.25, 0.4, 0.3, 0.05],
        "action": "extend_disk",
    },
    "database": {
        "title": ["Long-running query blocking on {db}", "Deadlocks reported on {db}", "Lock wait timeouts on {db}",
                  "{db}: one session holding locks, others waiting"],
        "detail": ["Session pid {pid} on {db} has held row locks for 40 minutes; 12 sessions waiting. Owner unknown.",
                   "Deadlock errors on {db}: two batch sessions update the same rows in opposite order.",
                   "Queries on {db} time out waiting for a lock held by an idle-in-transaction session (pid {pid})."],
        "service": ["{db}"],
        "sev": [0.25, 0.45, 0.25, 0.05],
        "action": "kill_session",
    },
    "other": {
        "title": ["Question about report layout in {svc}", "Request: new field on a {svc} form", "Printer queue stuck at {site}",
                  "How do I export data from {svc}?"],
        "detail": ["User asks how to change the layout of a standard report. No error.",
                   "Enhancement request, not an incident. Please route to the request catalog.",
                   "Printer at {site} shows offline; local IT already notified."],
        "service": ["{svc}", "printers-{site_l}"],
        "sev": [0.0, 0.0, 0.3, 0.7],
        "action": "no_action",
    },
}

# Plain-language rewrites: same incident, no helpdesk keywords. Slots are filled from the same per-ticket values.
PARAPHRASE = {
    "application": [
        ("Customers keep getting a blank page from {svc}", "Since the {ver} rollout, people using {svc} see a blank page or a spinner that never ends. The team says the app itself seems to be running."),
        ("{svc} just stopped responding for everyone", "Nobody on the floor can get anything out of {svc}. It was fine until around {time}; {err} shows up in the logs."),
        ("Something is wrong with {svc} after the update", "After {ver} went live, {svc} behaves strangely and then drops what it was doing. Colleagues are asking whether it can be brought back up."),
    ],
    "job_failure": [
        ("The overnight {job} never produced its output", "I came in and the morning report is empty. {job} seems to have stopped part way and the files it should create are missing."),
        ("Report data is stale again - {job}", "Yesterday's figures were not refreshed. {job} started as usual at {time} but never reached the end."),
        ("Scheduled {job} step stopped half way", "The scheduler shows {job} as stopped after step 3. The earlier runs finished without any problem."),
    ],
    "auth": [
        ("{user} cannot get into {svc} this morning", "The system keeps rejecting {user}'s credentials and they cannot start work. Their manager can confirm who they are."),
        ("New starter {user} is turned away by {svc}", "{user} says it worked yesterday, but today every attempt to enter {svc} is refused. Nothing changed on their laptop."),
        ("Entry refused for {user} - urgent for month-end", "{user} is stuck at the entry screen of {svc}; it keeps asking again and never lets them through."),
    ],
    "network": [
        ("Everything to {svc} is crawling from the {site} office", "People in {site} say pages for {svc} take forever or time out now and then. Colleagues at other offices are fine."),
        ("{site} users keep getting dropped from {svc}", "Several people in {site} lose their session to {svc} every twenty minutes or so and have to start again."),
        ("Slow and flaky access to {svc} at {site}", "Since about {time}, anything that goes to {svc} from {site} is slow and sometimes just fails."),
    ],
    "disk": [
        ("{host} refuses to save anything", "Writes on {host} fail with 'No space left on device' on /{fs}. Jobs that create temporary files are failing."),
        ("{host} is nearly out of room on /{fs}", "Monitoring shows /{fs} on {host} is almost completely used and the amount grows every hour. Old archives were never cleaned up."),
        ("Cannot create new files on {host}", "Anything that tries to write to /{fs} on {host} stops with an error about space. It started around {time}."),
    ],
    "database": [
        ("Reports built from {db} hang and never finish", "Someone's transaction on {db} seems to be holding things up and about a dozen other users are waiting behind it. We do not know whose it is."),
        ("Updates on {db} wait for ages and then fail", "Writes to {db} sit there for minutes and then give up. It looks like one stuck operation (pid {pid}) is in everybody's way."),
        ("{db} is jammed since {time}", "Two nightly loads on {db} seem to be tripping over each other and both end in an error."),
    ],
    "other": [
        ("Quick question about {svc}", "Could someone tell me whether the quarterly export from {svc} can include one more column? No rush."),
        ("Can we get a different view in {svc}?", "I would like the summary screen in {svc} to show last month by default. Nothing is broken."),
        ("Printer near the {site} kitchen", "The shared printer there has been showing offline since this morning; local IT knows already."),
    ],
}

# Red herrings: sentences that mention another area without it being the problem (mostly negated).
RED_HERRING = {
    "application": ["The app servers were restarted last week.", "No new release is planned today."],
    "job_failure": ["The nightly batch window finished on time yesterday.", "Cron entries were reviewed last month."],
    "auth": ["Passwords were rotated last quarter and nobody had trouble.", "No MFA problems reported by other users."],
    "network": ["The VPN has been fine all day.", "Latency checks to the gateway look normal."],
    "disk": ["Disk usage on the main server is normal.", "The filesystem check from Monday passed."],
    "database": ["No deadlocks seen in the logs.", "The database team confirmed no blocking sessions."],
    "other": ["Printer status was checked and is fine.", "This is not a request for a new feature."],
}

ERRORS = ["OutOfMemoryError", "connection refused", "segmentation fault", "NullPointerException", "too many open files"]

# Impact statements give severity a readable signal (most tickets carry one; some do not, like real tickets).
IMPACT = {
    "P1": ["All users are affected; the service is down.", "Business stopped for the whole site.", "Customer-facing outage."],
    "P2": ["Several teams affected; work is degraded.", "Many users slowed down; no workaround yet.", "Major degradation since this morning."],
    "P3": ["One user affected.", "A workaround exists for now.", "Minor impact; single team."],
    "P4": ["No impact on work.", "Low priority, whenever convenient.", "Not urgent."],
}

NOISE = [" Please help ASAP.", " Ticket reopened by user.", " See attached screenshot (not available).",
         " Similar issue last month was fixed by a restart.", " cc: team lead.", "", "", ""]
TYPO = {"the": "teh", "error": "eror", "failed": "faild", "cannot": "cant", "password": "pasword"}


def _slots(rng: random.Random) -> dict:
    """One set of invented names per ticket, so title, description and service agree with each other."""
    site = rng.choice(SITES)
    return dict(
        svc=rng.choice(SERVICES), err=rng.choice(ERRORS), ver=f"v2.{rng.randint(1, 30)}.{rng.randint(0, 9)}",
        job=rng.choice(JOBS), time=f"{rng.randint(0, 23):02d}:{rng.choice(['00', '15', '30', '45'])}",
        user=f"user{rng.randint(100, 999)}", site=site, site_l=site.lower(), fs=rng.choice(["var", "opt", "data", "tmp"]),
        host=f"app{rng.randint(10, 99)}", db=rng.choice(DATABASES), pid=rng.randint(1000, 99999), n=rng.randint(1, 9),
    )


def _typo(s: str, rng: random.Random) -> str:
    if rng.random() < 0.25:
        for k, v in TYPO.items():
            if k in s and rng.random() < 0.5:
                s = s.replace(k, v, 1)
    return s


def generate(n: int = 30, seed: int = 42, hard: bool = False) -> list[Ticket]:
    rng = random.Random(seed)
    hrng = random.Random(seed + 1)  # separate stream: --hard never changes the base tickets, only rewrites a subset
    # Exact shares, not coin flips: 30% paraphrased, 25% with a red herring (the two overlap by chance).
    para_ids = set(hrng.sample(range(n), round(0.30 * n)))
    herring_ids = set(hrng.sample(range(n), round(0.25 * n)))
    cats = list(TEMPLATES)
    weights = [0.20, 0.16, 0.16, 0.12, 0.12, 0.12, 0.12]
    base = datetime(2026, 11, 1, tzinfo=timezone.utc)
    out: list[Ticket] = []
    for i in range(n):
        name = rng.choices(cats, weights=weights)[0]
        cat = TEMPLATES[name]
        sev = rng.choices(["P1", "P2", "P3", "P4"], weights=cat["sev"])[0]
        slots = _slots(rng)
        impact = (" " + rng.choice(IMPACT[sev])) if rng.random() < 0.8 else ""
        title = _typo(rng.choice(cat["title"]).format(**slots), rng)
        detail = _typo(rng.choice(cat["detail"]).format(**slots), rng) + impact + rng.choice(NOISE)
        variant = "standard"
        if hard:
            para, herring = i in para_ids, i in herring_ids
            t_new, d_new = hrng.choice(PARAPHRASE[name])
            other = hrng.choice([c for c in TEMPLATES if c != name])
            hline = hrng.choice(RED_HERRING[other])
            if para:  # same incident, plain words; keep the severity sentence so severity stays readable
                title, detail = t_new.format(**slots), d_new.format(**slots) + impact
            if herring:
                detail += " " + hline
            variant = "+".join(v for v, on in (("paraphrased", para), ("red_herring", herring)) if on) or "standard"
        out.append(
            Ticket(
                id=f"TKT-{i + 1:04d}",
                title=title,
                description=detail,
                service=rng.choice(cat["service"]).format(**slots),
                opened_at=(base + timedelta(minutes=7 * i + rng.randint(0, 6))).isoformat(),
                reporter=f"user{rng.randint(100, 999)}@example.invalid",
                label_category=name,  # type: ignore[arg-type]
                label_severity=sev,  # type: ignore[arg-type]
                label_action=cat["action"],  # type: ignore[arg-type]
                variant=variant,
            )
        )
    return out


def write_jsonl(tickets: list[Ticket], path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as f:
        for t in tickets:
            f.write(t.model_dump_json() + "\n")
    return p


def read_jsonl(path: str | Path) -> list[Ticket]:
    return [Ticket.model_validate_json(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--hard", action="store_true", help="paraphrase ~30%% and add red herrings to ~25%%")
    ap.add_argument("--out", default="data/tickets.jsonl")
    a = ap.parse_args()
    tickets = generate(a.n, a.seed, hard=a.hard)
    p = write_jsonl(tickets, a.out)
    from collections import Counter
    print(f"wrote {a.n} tickets to {p}  variants: {dict(Counter(t.variant for t in tickets))}")
