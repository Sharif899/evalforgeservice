---
title: evalforgeservice
emoji: 🧪
colorFrom: green
colorTo: blue
sdk: docker
app_port: 8000
pinned: false
---

# evalforgeservice on Hugging Face Spaces

Fallback host when Render is not available. A Space with the Docker
SDK builds this Dockerfile and runs the service on the free CPU
tier. Set the secrets in the Space settings, never in the repo:
ADMIN_API_KEY, SERVICE_ENCRYPTION_KEY, GEMINI_API_KEY, GROQ_API_KEY.
For a durable database, set DATABASE_URL to a Supabase or Neon free
tier Postgres URL; the Space disk is ephemeral, so the default
SQLite file does not survive a restart.
