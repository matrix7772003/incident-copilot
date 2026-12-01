"""Alert triage service: gathers context for an alert and posts a summary for on-call.

The service is read-only and advisory (docs/adr/0003). If the model is unavailable it
falls back to a rule-based summary, so the alert always goes out (docs/adr/0004).
"""
