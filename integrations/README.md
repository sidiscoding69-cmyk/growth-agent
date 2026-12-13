# Integrations

Upstream research tools are installed here as **separate processes**. Do not copy large portions of their source into `backend/`.

| Tool | Path | Role | Live by default |
|---|---|---|---|
| OpenMagpie | `openmagpie/` | RSS / HN one-pass listening | After pin + setup |
| OctoSift | `octosift/` | Reddit specialist | **No** — gated until commercial permission |
| Last30Days | `last30days/` | Morning trend brief | After pin + Windows/WSL verify |
| SocAI + Jev | `socai-jev/` | Read-only Instagram research | After pin + Chrome session |

Exact pins and licenses are recorded in `integrations.lock.yaml` when Milestone 3+ installs them.

## Rules

- One-shot / one-pass only — no background workers left running.
- Fixtures and dry-run until the operator enables an integration.
- Never bypass Reddit, Instagram, or YouTube access gates.
