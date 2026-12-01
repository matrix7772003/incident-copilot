PYTHON ?= python3
DEV_DEPS := ruff==0.8.4 pytest==8.3.4

.PHONY: install lint test up down break-it

install:
	$(PYTHON) -m pip install $(DEV_DEPS) -r services/triage/requirements.txt

lint:
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .

test:
	$(PYTHON) -m pytest

up down break-it:
	@echo "'make $@' arrives in M2 (the stack)."; exit 1
