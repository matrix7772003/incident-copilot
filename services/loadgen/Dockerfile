FROM python:3.12.16-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY loadgen.py .

USER nobody
CMD ["python", "loadgen.py"]
