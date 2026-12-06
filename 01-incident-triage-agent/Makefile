.PHONY: setup data data-hard demo demo-auto eval eval-hard test api clean
# Use the project virtualenv when it exists (Windows or POSIX layout), else whatever python is on PATH.
VENV_PY := $(firstword $(wildcard .venv/Scripts/python.exe .venv/bin/python))
PY ?= $(if $(VENV_PY),$(VENV_PY),python)

setup:       ## create .venv and install dependencies
	python -m venv .venv
	$(firstword $(wildcard .venv/Scripts/python.exe .venv/bin/python)) -m pip install -r requirements.txt

data:        ## write a 200-ticket labelled dataset for evals
	$(PY) -m triage.data --n 200 --out data/tickets.jsonl

demo:        ## 30 synthetic tickets end to end; asks you to approve risky actions (offline unless MODEL_PROVIDER is set)
	$(PY) -m triage demo

demo-auto:   ## same, unattended: approves every risky action
	$(PY) -m triage demo --approve all

data-hard:   ## 200 tickets, 30% paraphrased, 25% with red herrings
	$(PY) -m triage.data --n 200 --hard --out data/tickets_hard.jsonl

eval: data   ## run the eval harness and write data/report.md
	$(PY) -m triage.evals.run_eval --dataset data/tickets.jsonl --out data

eval-hard: data-hard   ## same, on the hard set; writes data/hard/report.md
	$(PY) -m triage.evals.run_eval --dataset data/tickets_hard.jsonl --out data/hard

test:        ## unit, offline end-to-end, demo and API tests
	$(PY) -m pytest -q

api:         ## local API on :8000
	$(PY) -m uvicorn triage.app:app --reload --port 8000

clean:
	rm -rf data/*.jsonl data/*.sqlite data/report.* data/results.json .pytest_cache
