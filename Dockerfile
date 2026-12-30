# evalforgeservice image: one process runs the API and the worker,
# so a single free tier web service runs the whole service.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY evalforgeservice ./evalforgeservice
COPY data ./data
COPY scripts ./scripts

# The database lives on the mounted disk when one is attached; with
# no disk, SQLite is ephemeral and Postgres (DATABASE_URL) is the
# durable store. Render free Postgres expires after 90 days, so a
# Supabase or Neon free tier URL is the durable free choice.
ENV DATABASE_URL=sqlite:///./evalforgeservice.db

EXPOSE 8000

CMD ["uvicorn", "--factory", "evalforgeservice.main:create_app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
