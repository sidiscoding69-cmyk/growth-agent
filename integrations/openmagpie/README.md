# OpenMagpie integration (Milestone 3)

**Pinned:** `v0.13.0` (`54b991bc188b2b0813fad88e6885b431618a29c2`)  
**License:** Apache-2.0 (rechecked in checkout `LICENSE`)  
**Checkout:** `integrations/openmagpie/repo/` (gitignored clone)

## What Growth Agent uses

- **Dry-run:** parses `tests/fixtures/openmagpie_webhook.json` via `OpenMagpieAdapter`.
- **Live one-pass:** Docker Compose `exec` of the same manage.py commands as `make local-tick`.
- **Never:** `make up-jobs` / background tickers.
- **Connectors allowed:** RSS/Atom, Hacker News only.
- **Connectors blocked in parser:** Reddit, X/Twitter, YouTube, Product Hunt.

## Operator live setup (not automated in CI)

1. Ensure Docker Desktop is running.
2. From `integrations/openmagpie/repo`, complete upstream quickstart (needs uv + Docker).
3. Point Magpie LLM at local Ollama (`ENGINE_BASE_URL=http://host.docker.internal:11434/v1`).
4. Create a feed with **only** HN + RSS sources; create a watch with semantic_filter + webhook/log.
5. Prefer webhook delivery to a loopback receiver (`POST /api/webhooks/openmagpie`) with shared secret.
6. Run one pass via Growth Agent live batch, or manually:

```powershell
cd integrations\openmagpie\repo
docker compose up -d
# Then Growth Agent OpenMagpieAdapter.run_local_tick() — never up-jobs
```

## Windows note

GNU `make` is not required. The adapter mirrors `make/local.mk` `local-tick` using `docker compose exec`.
