# Oldo Growth Agent

Local-first research, campaign and **assisted-engagement** workbench for [Oldo](https://oldo.social).

Three scheduled batches per day → unified review queue → select one authorized team identity → **Open & Copy** → operator manually posts → record outcome.

This is **not** an auto-comment bot. Public comments are always submitted manually. The app never stores platform cookies/passwords and never clicks Post.

## Hybrid Docker (recommended for API / tests)

API, CLI, SQLite and pytest run in Docker. **Chrome, Ollama, SocAI/Jev (and optional Kev) stay on the host.**  
Details: [DOCKER.md](DOCKER.md) · Jev setup: [integrations/socai-jev/README.md](integrations/socai-jev/README.md).

```powershell
docker compose build
docker compose up -d api
curl http://127.0.0.1:8787/api/health

docker compose run --rm doctor
docker compose run --rm test
docker compose run --rm batch
```

Host publish is **loopback only** (`127.0.0.1:8787`).

## Native Windows (optional)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy .env.example .env
$env:PYTHONPATH = "backend"
python -m app.cli doctor
python -m app.cli init-db
pytest
```

## Requirements

| Layer | Where |
|---|---|
| Python API / SQLite / tests | Docker (or local venv) |
| Ollama + Qwen | **Host** |
| Chrome + 4 team profiles | **Host** |
| Node 22+ / SocAI CLI / Jev / optional Kev | **Host** (Instagram research) |
| pnpm (OctoSift) | Host when Milestone 6 lands |
| Optional OpenRouter / YouTube keys | `.env` (never committed) |

## Spec

See `oldo_growth_agent_cursor_implementation_plan_final.md` and `IMPLEMENTATION_CHECKLIST.md`.

## Safety defaults

- Dry-run / fixtures until integrations are explicitly enabled
- Reddit live collection **off** until commercial permission is recorded
- Cloud spend caps: **$0.20 / run**, **$0.60 / day**, **$15 / month**
- Publishing mode: Open & Copy only (`auto_publish_enabled: false`)
