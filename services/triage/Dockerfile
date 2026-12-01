FROM python:3.12.16-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 RUNBOOKS_DIR=/srv/runbooks
WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY triage ./triage

RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
USER app

# The runbooks are mounted at /srv/runbooks by docker-compose.yml.
EXPOSE 8080
CMD ["uvicorn", "triage.app:app", "--host", "0.0.0.0", "--port", "8080"]
