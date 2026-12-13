# Implementation Checklist

Track progress against `oldo_growth_agent_cursor_implementation_plan_final.md`.

## Milestone 1 — Project skeleton and configuration

| Item | Status | Notes |
|---|---|---|
| Inspect empty repo + implementation note | Done | `IMPLEMENTATION_NOTE.md` |
| Backend / frontend / config / tests structure | Done | See repo layout |
| SQLite schema + Alembic migration `0001_initial` | Done | Stamped on local DB |
| Config validation (Pydantic) + YAML | Done | `config/campaigns.yaml` |
| `.env.example` | Done | Secrets env-only |
| `doctor` CLI (offline, non-crashing) | Done | `python -m app.cli doctor` |
| Seed four team identities (disabled) | Done | Consent required before enable |

**Closed.** Acceptance met.

---

## Milestone 2 — Batch runner and local model

| Item | Status | Notes |
|---|---|---|
| State machine, lock, 30-min deadline | Done | `orchestrator/` |
| LocalLLMClient (Ollama / Qwen3.5 2B) | Done | Serialized; never silent cloud failover |
| CloudQualityClient (Gemini 3.1 Flash-Lite / OpenRouter) | Done | Dry-run skips spend |
| ModelBudgetManager ($0.20 / $0.60 / $15) | Done | Reserve → commit/release |
| Fixture dry batch E2E | Done | Heuristics when model missing |

**Closed.** Dry-run batch completes; cloud spend = 0 in dry-run.

---

## Milestone 3 — OpenMagpie

| Item | Status | Notes |
|---|---|---|
| Pin release + lock file | Done | `v0.13.0` @ `54b991bc…`, Apache-2.0 |
| Approved connectors only; one-pass tick | Done | Parser filters reddit/x/youtube/PH; Docker tick equiv; never `up-jobs` |
| Normalize → Opportunity | Done | Webhook fixture → opportunities |
| Operator README | Done | `integrations/openmagpie/README.md` |
| Live Docker stack quickstart | Operator | Clone present; not claimed live |

**Closed for code/fixture acceptance.** Live Magpie stack remains operator follow-up (documented, not silently mocked).

---

## Milestone 4 — Last30Days

| Item | Status | Notes |
|---|---|---|
| Pin + license | Done | `v4.9.0` @ `9549d211…`, MIT |
| Windows / WSL verify | Done | Native Python engine: `--preflight` + `--mock --discover` OK; WSL not required |
| `--preflight` / `--discover` / versioned JSON | Done | `Last30DaysAdapter` |
| Morning-only TrendBrief | Done | Afternoon/evening reuse |
| Isolate API keys; no paid rerank; no Reddit | Done | Child env strips cloud keys; `REASONING_PROVIDER=local`; `EXCLUDE_SOURCES` includes reddit |

### Milestone 4 verification (9 Dec 2026)

**Commands:**
```powershell
$env:PYTHONPATH = "backend"
python integrations\last30days\repo\skills\last30days\scripts\last30days.py --preflight --emit=json
python -m pytest -q
python -m app.cli run --dry-run --batch morning
python -m app.cli run --dry-run --batch afternoon
```

**Actual results:**
- `41 passed` (includes real `--preflight` on Windows + morning/afternoon TrendBrief test)
- Morning dry-run: `trend_brief.action=created`, `topic_count=6`
- Afternoon dry-run: `trend_brief.action=reused` (Last30Days not invoked)
- Cloud keys stripped; reasoning forced local; Reddit excluded

**Not claimed:** Live (non-mock) Last30Days network discover against production sources.

---

## Milestone 5 — SocAI + Jev

| Item | Status | Notes |
|---|---|---|
| Pin Jev Social + SocAI CLI | Done | Jev `v0.1.13` @ `2058ea22…` (MIT); SocAI `v0.6.18` (Apache-2.0, host binary) |
| Read-only Instagram allowlist | Done | search/profile/read_post/page_state/finish only; comment/post/like forbidden |
| Local Kev first + budgeted OpenRouter fallback | Done | Probe loopback `/v1/systemone`; shared `ModelBudgetManager`; `OPENROUTER_REPORT_MODEL=off` |
| Normalize evidence + operation history | Done | `JevSocialAdapter` + fixture; dry-run wired into batch |
| Host-only / Docker boundary | Done | Live Jev `needs_setup` inside `OLDO_IN_DOCKER`; fixtures work in compose tests |

### Milestone 5 verification (9 Dec 2026)

**Commands:**
```powershell
$env:PYTHONPATH = "backend"
python -m pytest -q
docker compose build
docker compose run --rm test
python -m app.cli run --dry-run --batch manual
```

**Actual results:**
- Host pytest: **57 passed**
- Docker pytest (after rebuild): **57 passed**
- Manual dry-run: completed; Jev fixture warnings present; cloud spend `$0`
- Pin checkout: Jev `v0.1.13` @ `2058ea22…`; SocAI `v0.6.18` documented as host binary

**Not claimed:** Live Chrome / `socai` / Kev Instagram research on this machine (operator host setup — see `integrations/socai-jev/README.md`).

## Milestone 6 — OctoSift + manual Reddit intake

| Item | Status | Notes |
|---|---|---|
| Pin + AGPL metadata | Done | `dab83e35…` AGPL-3.0-only; `AGPL_NOTICE.md`; separate process |
| `scan --once --json` wrapper + fixture | Done | `OctoSiftAdapter`; live gate open (permission recorded 2026-12-09); Windows uses portable Node `tools/node-22.24.0` |
| Manual Reddit URL intake | Done | CLI `intake`, `POST /api/intake`, queue file for batches |

### Milestone 6 verification (9 Dec 2026)

- Live OctoSift one-shot runs when gate flags are set (session/429 still operator-dependent)  
- Dashboard **Reddit discovery** page syncs OctoSift product/subreddits/thresholds  
- Prompt Studio `drafting_*` + brand facts wired into live local drafting  

- Manual intake CLI creates opportunity + draft  
- Dry-run batch includes OctoSift fixture leads  

## Milestone 7 — YouTube Data API

| Item | Status | Notes |
|---|---|---|
| Discovery-only adapter | Done | search/videos/commentThreads.list; insert forbidden; fixture + mocked live |
| API key via `.env` | Done | `YOUTUBE_DATA_API_KEY`; quota recorded in artifacts |

### Milestone 6+7 combined tests (9 Dec 2026)

```powershell
python -m pytest -q
docker compose build
docker compose run --rm test
```

**Results:** host **74 passed**; Docker **74 passed**; intake smoke ok; dry-run spend `$0`.

## Milestone 8 — Chrome profiles + Open & Copy

| Item | Status | Notes |
|---|---|---|
| URL allowlist / launcher / clipboard | Done | Foundation |
| `AUTO_POST_SUPPORTED = False` | Done | Enforced in workflow + API |
| Open & Copy API + identity/consent | Done | `publishing_workflow.py` + `/api/opportunities/*` + `/api/identities/*` |
| Approve / Mark Posted / Not Posted / Test Profile | Done | Audited; dry-run skips clipboard |
| Thread claim / usable identity gates | Done | Consent + Chrome paths required |

### Milestone 8 verification (9 Dec 2026)

```powershell
$env:PYTHONPATH = "backend"
python -m pytest tests/unit/test_publishing_workflow.py tests/unit/test_api_m8_m9.py -q
```

**Results:** publishing + API smoke green; full suite **80 passed**. Live Chrome Open & Copy still operator host follow-up (not auto-claimed).

## Milestone 9 — Dashboard + Prompt Studio

| Item | Status | Notes |
|---|---|---|
| Next.js App Router dashboard | Done | `frontend/` — Chronicle-inspired lean shell |
| Dual theme | Done | Light: white + Reddit `#FF4500`; Dark: black + Monster `#39FF14` |
| Today / Review / Accounts / Campaigns | Done | Wired to FastAPI |
| Prompt Studio | Done | Run brief, versions, playground (no publish) |
| Trends / Communities / Intake / History / Settings | Done | |
| `npm run build` | Done | All 10 routes compile |

### Milestone 9 verification (9 Dec 2026)

```powershell
cd frontend
npm install
npm run build
```

**Results:** production build OK (Today, Review, Accounts, Campaigns, Prompt Studio, Trends, Communities, Intake, History, Settings). Bind dashboard `127.0.0.1:3000` → API `127.0.0.1:8787`.

## Milestone 10 — Windows scheduler + E2E

| Item | Status |
|---|---|
| Task Scheduler scripts + failure drills | Pending |

---

## Hybrid Docker (pre-M5)

| Item | Status | Notes |
|---|---|---|
| Dockerfile + compose (API / test / doctor / batch) | Done | Host publish `127.0.0.1:8787` only |
| Chrome / Ollama / Jev on host | Documented | `DOCKER.md` |
| `OLDO_IN_DOCKER` + `OLDO_OLLAMA_BASE_URL` | Done | Container → `host.docker.internal` |
| Docker pytest | Done | **42 passed** |
| API health in compose | Done | `healthy` + `/api/health` ok |

### Docker verification (9 Dec 2026)

```powershell
docker compose build
docker compose up -d api
curl http://127.0.0.1:8787/api/health
docker compose run --rm test
docker compose run --rm doctor
docker compose run --rm batch
```

**Results:** image built; API healthy on loopback; **42 passed** in container; doctor reports `docker_hybrid=ok` and reaches host Ollama API (model not pulled — warning only); morning dry-run completed (`trend_brief` created, cloud spend 0).
