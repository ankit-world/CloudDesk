# Developer commands. Run `make` to list them.
# Recipes must work in both cmd.exe and sh, so keep them to plain `uv run` calls.
# Add a target in the same change as the code it runs.

# `python -m` adds the repository root to the import path; this adds `app`.
export PYTHONPATH := backend
export PYTHONIOENCODING := utf-8

.DEFAULT_GOAL := help
.PHONY: help setup backend test lint format

help:
	@echo make setup    - install dependencies and create .env if it is missing
	@echo make backend  - run the API on http://localhost:8000
	@echo make test     - run the offline test suite
	@echo make lint     - check code style and formatting
	@echo make format   - fix code style and formatting

setup: .env
	uv sync

# No prerequisites, so an existing .env is never overwritten.
.env:
	uv run python -c "import shutil; shutil.copyfile('.env.example', '.env')"

backend:
	uv run python -m uvicorn app.main:app --port 8000

test:
	uv run python -m pytest -q

lint:
	uv run python -m ruff check .
	uv run python -m ruff format --check .

format:
	uv run python -m ruff check --fix .
	uv run python -m ruff format .
