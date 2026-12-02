#!/usr/bin/env bash
# End-to-end check of the demo stack: start it, break it, and confirm the whole path works:
# SLO rules load, the burn-rate alert fires, the triage service posts a summary, and the
# logs the runbooks query are in Loki. Run from the repository root. Used by CI.
set -euo pipefail

PROM=http://127.0.0.1:9090
LOKI=http://127.0.0.1:3100
TRIAGE=http://127.0.0.1:8080
API=http://127.0.0.1:8000
ALERT=CheckoutApiHighErrorRate

step() { printf '\n==> %s\n' "$*"; }

# On failure, print everything needed to diagnose it from the CI log.
diagnose() {
  local status=$?
  if [ "$status" -ne 0 ]; then
    step "FAILED (exit $status). Container status and logs follow."
    docker compose ps -a || true
    for service in $(docker compose config --services); do
      printf '\n----- %s -----\n' "$service"
      docker compose logs --no-color --tail=60 "$service" || true
    done
    printf '\n----- Prometheus rule groups -----\n'
    curl -s "$PROM/api/v1/rules" | head -c 3000 || true
    echo
  fi
}
trap diagnose EXIT

# wait_for <description> <timeout seconds> <command...>: retry every 5 s until it succeeds.
wait_for() {
  local what=$1 timeout=$2
  shift 2
  local start=$SECONDS
  until "$@" >/dev/null 2>&1; do
    if [ $((SECONDS - start)) -ge "$timeout" ]; then
      echo "Timed out after ${timeout}s waiting for: $what"
      return 1
    fi
    sleep 5
  done
  echo "ok: $what ($((SECONDS - start))s)"
}

prom_query() { curl -fsS -G "$PROM/api/v1/query" --data-urlencode "query=$1"; }

target_up() {
  prom_query 'up{job="checkout-api"}' |
    python3 -c 'import json,sys; r=json.load(sys.stdin)["data"]["result"]; sys.exit(0 if r and r[0]["value"][1]=="1" else 1)'
}

rules_loaded() { curl -fsS "$PROM/api/v1/rules" | grep -q "\"$ALERT\""; }

sloth_done() { [ -n "$(docker compose ps -aq --status exited sloth)" ]; }

alert_firing() {
  curl -fsS "$PROM/api/v1/alerts" | python3 -c '
import json, sys
alerts = json.load(sys.stdin)["data"]["alerts"]
sys.exit(0 if any(a["labels"].get("alertname") == sys.argv[1] and a["state"] == "firing"
                  for a in alerts) else 1)' "$ALERT"
}

triage_posted() { curl -fsS "$TRIAGE/" | grep -q "$ALERT"; }

loki_has() {
  local start
  start=$(python3 -c 'import time; print(int((time.time() - 900) * 1e9))')
  curl -fsS -G "$LOKI/loki/api/v1/query_range" --data-urlencode "query=$1" \
    --data-urlencode "start=$start" --data-urlencode "limit=5" |
    python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin)["data"]["result"] else 1)'
}

step "Starting the stack"
docker compose up -d --build

step "Checking Sloth generated the rules"
wait_for "sloth finished" 120 sloth_done
code=$(docker inspect -f '{{.State.ExitCode}}' "$(docker compose ps -aq sloth)")
[ "$code" = 0 ] || { echo "sloth exited with code $code"; exit 1; }
echo "ok: sloth exited 0"

step "Waiting for every service"
wait_for "checkout-api healthy" 180 curl -fsS "$API/health"
wait_for "Prometheus ready" 120 curl -fsS "$PROM/-/ready"
wait_for "SLO rules loaded in Prometheus" 120 rules_loaded
wait_for "Prometheus scraping checkout-api" 120 target_up
wait_for "Loki ready" 180 curl -fsS "$LOKI/ready"
wait_for "triage healthy with 2 runbooks" 120 sh -c "curl -fsS $TRIAGE/healthz | grep -q '\"runbooks\":2'"
wait_for "Alertmanager ready" 60 curl -fsS http://127.0.0.1:9093/-/ready
wait_for "Grafana up" 120 curl -fsS http://127.0.0.1:3000/api/health

step "Letting healthy traffic build up for 60 s"
sleep 60

step "Checking both SLOs report while healthy"
both_slos() {
  prom_query 'count(slo:current_burn_rate:ratio{sloth_service="checkout-api"})' |
    python3 -c 'import json,sys; r=json.load(sys.stdin)["data"]["result"]; sys.exit(0 if r and r[0]["value"][1]=="2" else 1)'
}
wait_for "availability and latency SLOs both have data before any error" 60 both_slos

step "Breaking it: errors scenario"
make break-it SCENARIO=errors

step "Waiting for $ALERT to fire"
wait_for "$ALERT firing in Prometheus" 480 alert_firing

step "Waiting for the triage summary"
wait_for "triage page shows $ALERT" 180 triage_posted

step "Checking one incident gives one summary (ticket alert held back by the page alert)"
sleep 150 # past the ticket route's 2 m group_wait, so a ticket would have arrived by now
curl -fsS "$TRIAGE/metrics" | grep '^triage_summaries_total' || true
page=$(curl -fsS "$TRIAGE/")
if grep -q '\[TICKET\]' <<<"$page"; then
  echo "A ticket summary was posted while the page alert was firing"
  exit 1
fi
summaries=$(grep -o '<article>' <<<"$page" | wc -l)
[ "$summaries" -eq 1 ] || { echo "Expected 1 summary, found $summaries"; exit 1; }
echo "ok: exactly one summary"
grep -q 'Runbook: runbooks/checkout-api-availability.md' <<<"$page" ||
  { echo "Runbook link is not the repository path"; exit 1; }
echo "ok: runbook link is the repository path"

step "Checking the logs the runbooks query"
wait_for "checkout-api logs in Loki" 60 loki_has '{service_name="checkout-api"}'
wait_for "error logs match the runbook query" 60 \
  loki_has '{service_name="checkout-api"} | json | level="error"'

step "Checking every dashboard panel has data"
python3 scripts/check_dashboards.py

step "Triage summary as posted"
curl -fsS "$TRIAGE/" | sed -e 's/<[^>]*>/\n/g' | sed -e '/^[[:space:]]*$/d' | head -40

step "Resetting"
make reset

step "PASSED: rules loaded, alert fired, one triage summary posted, logs queryable"
