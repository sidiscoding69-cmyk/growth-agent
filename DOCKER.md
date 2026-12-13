# Hybrid Docker runtime

The Growth Agent API, CLI, SQLite data plane and pytest suite run in Docker.  
**Remain on the Windows host:** Ollama (Qwen), Google Chrome + four team profiles, and (Milestone 5+) SocAI/Jev browser research.

```text
┌───────────────────────────── Host (Windows) ─────────────────────────────┐
│  Ollama :11434     Chrome profiles     SocAI CLI + Jev + optional Kev    │
│         ▲                                                                │
│         │ host.docker.internal                                           │
│  ┌──────┴──────── compose network ──────┐                                │
│  │  api  → published ONLY 127.0.0.1:8787 │                                │
│  │  test / doctor / batch (one-shot)     │                                │
│  └───────────────────────────────────────┘                                │
└──────────────────────────────────────────────────────────────────────────┘
```

## Commands

```powershell
# Build
docker compose build

# Start API (loopback on host)
docker compose up -d api

# Health
curl http://127.0.0.1:8787/api/health

# Doctor + tests + dry-run batch
docker compose run --rm doctor
docker compose run --rm test
docker compose run --rm batch

# Stop
docker compose down
```

Or use `.\scripts\docker.ps1 build|up|test|doctor|batch|down`.

## Safety

| Rule | How it is enforced |
|---|---|
| No public bind on the host | Compose `ports: "127.0.0.1:8787:8787"` |
| In-container listen on `0.0.0.0` | Only when `OLDO_IN_DOCKER=1` |
| No Chrome / cookies in the image | Not installed; Open & Copy stays host-side |
| No silent cloud spend in dry-run | Unchanged app defaults |

## Volumes

| Host path | Container | Purpose |
|---|---|---|
| `./data` | `/app/data` | SQLite + raw artifacts |
| `./config` | `/app/config` | YAML config (ro) |
| `./integrations` | `/app/integrations` | Pinned upstream checkouts |

## What is *not* dockerized

- Chrome Open & Copy / profile testing  
- Ollama model weights (host daemon)  
- OpenMagpie’s own `docker compose` stack (separate; see `integrations/openmagpie/README.md`)  
- SocAI CLI, Jev Social, optional Kev — host-only Instagram research (Milestone 5). Dry-run fixtures still run in `docker compose run --rm test`.
