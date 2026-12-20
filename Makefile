.PHONY: setup verify-data dev test e2e smoke-live bench build openapi lint eval

PORT ?= 8000
ENV_FILE := $(if $(wildcard .env),--env-file .env,)

setup:
	uv sync

verify-data:
	uv run python scripts/prepare_data.py --check
	uv run python scripts/validate_data.py

dev:
	COOKIE_SECURE=false uv run $(ENV_FILE) uvicorn rowproof.main:create_app --factory --reload --reload-dir apps/api --port $(PORT)

lint:
	uv run ruff check .

test: lint
	uv run pytest -q -n auto

# The real server process over HTTP. Browser tests belong to the web client.
e2e:
	uv run pytest -q tests/e2e

# Spends provider credit. Needs FIREWORKS_API_KEY in the environment or .env.
smoke-live:
	uv run $(ENV_FILE) python scripts/smoke_live.py

bench:
	uv run python scripts/benchmark.py

# The 100 frozen cases with the fixed rules. No key or network.
eval:
	python3 evaluation/build_cases.py --check
	python3 evaluation/check_labels.py
	uv run python evaluation/run.py --out $(or $(OUT),/tmp/rowproof-eval.json)

openapi:
	uv run python scripts/export_openapi.py

build:
	docker build -t rowproof .

# Regrade the archived answers and recompute exact reference values without inference.
.PHONY: audit-readers
audit-readers:
	@python3 evaluation/blind/audit.py

# Standard library only. Validate the two live ledgers, both sets of labels and the web summary.
.PHONY: compare
compare:
	@python3 evaluation/frontier/report.py
	@python3 evaluation/frontier/outcomes.py

# Regrade every saved rate question and compare the site against the raw records.
.PHONY: sheets
sheets:
	@python3 evaluation/sheets/publish_sheets.py

.PHONY: replay-sheets
replay-sheets:
	@uv run --frozen python evaluation/sheets/replay_sheets.py
	@uv run --frozen python evaluation/sheets/subgroups.py
