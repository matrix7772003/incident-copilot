PYTHON ?= python3
DEV_DEPS := ruff==0.8.4 pytest==8.3.4
COMPOSE ?= docker compose
CHAOS_URL ?= http://127.0.0.1:8000/_chaos

.PHONY: install lint test up down break-it reset logs

install:
	$(PYTHON) -m pip install $(DEV_DEPS) \
		-r services/triage/requirements.txt -r services/checkout-api/requirements.txt

lint:
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .

test:
	$(PYTHON) -m pytest

# Start the whole stack. First run builds the images, which takes a few minutes.
up:
	$(COMPOSE) up -d --build
	@echo "Grafana http://localhost:3000  Prometheus http://localhost:9090"
	@echo "Alertmanager http://localhost:9093  Triage http://localhost:8080"

# Stop the stack and delete its data, so the next `make up` starts clean.
down:
	$(COMPOSE) down -v

# Inject a failure: make break-it SCENARIO=errors (or latency). Undo with make reset.
break-it:
	@if [ -z "$(SCENARIO)" ] || [ ! -f "scenarios/$(SCENARIO).json" ]; then \
		echo "Usage: make break-it SCENARIO=<name>, where <name> is one of:"; \
		ls scenarios | sed 's/\.json$$//; s/^/  /'; exit 2; fi
	curl -fsS -X POST -H 'Content-Type: application/json' \
		--data @scenarios/$(SCENARIO).json $(CHAOS_URL)
	@echo

reset:
	curl -fsS -X DELETE $(CHAOS_URL)
	@echo

logs:
	$(COMPOSE) logs -f --tail=50
