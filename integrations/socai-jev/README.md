# SocAI + Jev Social (Milestone 5)

**Jev Social pinned:** `v0.1.13` (`2058ea22ad5d6586e1339029bc0cc2715637e0b9`) — MIT  
**SocAI CLI pinned:** `v0.6.18` (`340b9d7b65533a535bafded02659f76fb8b75cb3`) — Apache-2.0  
**Checkout:** `integrations/socai-jev/repo/` (Jev Social source; gitignored)  
**SocAI:** host binary only — see `integrations/socai-jev/socai/PIN.md`

## Role

Bounded **read-only Instagram** research. Jev chooses typed ops; `socai` executes them in an authenticated Chrome session on the **Windows host**.

| Allowed | Forbidden |
|---|---|
| search, open profile, open post/Reel, read visible comments, page_state, finish | comment, post, like, follow, DM, publish, media download |

## Decision provider order

1. **Local Kev** (TypeSafe `/v1/systemone` on loopback `:8009`) — preferred  
2. **OpenRouter** `google/gemini-3.1-flash-lite` — only if Kev is down/disabled, key present, and shared `ModelBudgetManager` still has budget  
3. Otherwise `needs_setup` / continue other adapters

Always set `OPENROUTER_REPORT_MODEL=off` (deterministic evidence report; no second synthesis model).

Run **Kev and Qwen sequentially** (not concurrently) on this 4 GB VRAM laptop.

## Host setup (operator)

1. Node.js **22+**
2. Install SocAI CLI `v0.6.18` — [installation docs](https://socai.io/docs/installation/); `socai --version`
3. Chrome profile signed into Instagram (research identity, usually `team_member_1`)
4. Optional local Kev (from Jev README):

```powershell
# Terminal 1 — Kev
git clone https://github.com/jaredpalmer/kev.git
cd kev
git checkout 2855ba2a55a80579176a459f78b95d03548cabb5
uv sync --extra serve
uv run --extra serve python -m kev.serve --run jaredpalmer/kev-4b@139fdd94f1b6a6ad80cc15e08fcb99cac885a101 --port 8009
```

5. Or set `OPENROUTER_API_KEY` for budgeted cloud decisions (same ledger as quality pass)

## Growth Agent usage

- **Dry-run:** `tests/fixtures/jev_instagram_run.json` via `JevSocialAdapter` (no Chrome)
- **Live:** host batch only — never inside the API container (`OLDO_IN_DOCKER=1` → `needs_setup`)
- Adapter: `backend/app/adapters/jev_social.py`

```powershell
$env:PYTHONPATH = "backend"
python -c "from app.adapters.jev_social import JevSocialAdapter; print(JevSocialAdapter().discover(dry_run=True).status)"
```

## Hybrid Docker

API/tests stay in Docker. **SocAI, Chrome, and Kev stay on the host.** See `DOCKER.md`.
