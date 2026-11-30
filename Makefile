PYTHON ?= python3
DEV_DEPS := ruff==0.8.4 pytest==8.3.4

.PHONY: install lint test up down break-it

install:
	$(PYTHON) -m pip install $(DEV_DEPS)

lint:
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .

# pytest exits 5 when no tests are collected; treat that as a pass until tests exist.
test:
	@$(PYTHON) -m pytest; rc=$$?; \
	if [ $$rc -eq 5 ]; then echo "No tests yet."; exit 0; fi; exit $$rc

up down break-it:
	@echo "'make $@' arrives in M2 (the stack)."; exit 1
