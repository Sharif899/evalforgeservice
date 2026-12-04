# Hugging Face Spaces fallback: the same image as the Render
# deploy, built from the service root. Copy this file to the Space
# repo root as Dockerfile, with the README.md next to it.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY evalforgeservice ./evalforgeservice
COPY data ./data
COPY scripts ./scripts

ENV DATABASE_URL=sqlite:///./evalforgeservice.db

EXPOSE 7860

CMD ["uvicorn", "--factory", "evalforgeservice.main:create_app", "--host", "0.0.0.0", "--port", "7860"]
