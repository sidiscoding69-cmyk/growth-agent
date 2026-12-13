# OctoSift integration (Milestone 6)

**Pinned:** `main` @ `dab83e3556344b6774454b06bb33584ceb3a3d88` (no GitHub releases yet; version `0.1.0` in package.json)  
**License:** AGPL-3.0-only — see `AGPL_NOTICE.md` and checkout `LICENSE`  
**Checkout:** `integrations/octosift/repo/` (gitignored; separate process only)

## Role

Reddit specialist. Growth Agent never copies OctoSift's encrypted session store or embeds its source. We invoke one-shot CLI only:

```powershell
cd integrations\octosift\repo
pnpm scan --once --json
```

Forbidden: continuous worker / `pnpm start` / `pnpm dev` left running for Growth Agent batches.

## Reddit commercial-use gate (mandatory)

Live scans stay **blocked** until **all** of:

1. `reddit.live_collection_enabled: true`
2. `integrations.octosift.live_collection_enabled: true`
3. `integrations.octosift.live_access_approval_recorded: true` (operator recorded permission)

Until then use **manual Reddit URL intake**:

```powershell
$env:PYTHONPATH = "backend"
python -m app.cli intake --platform reddit --url "https://www.reddit.com/r/.../comments/..." --title "..." --excerpt "..."
```

## Dry-run

Uses `tests/fixtures/octosift_scan.json` (ScanReport-shaped). No Reddit network.

## Operator live setup (after permission)

Gate flags in `config/campaigns.yaml` are **open** for live testing (commercial-use permission recorded).

1. **Node:** OctoSift needs Node `^22.14`. This checkout uses portable Node at `tools/node-22.24.0` (system 22.13 is too old). Install pnpm 9.x globally once.
2. **Deps (Windows without VS C++ tools):**
   ```powershell
   $env:PATH = "$(Resolve-Path tools\node-22.24.0);$env:APPDATA\npm;$env:PATH"
   cd integrations\octosift\repo
   pnpm install --config.engine-strict=false --ignore-scripts
   pnpm rebuild esbuild
   pnpm db:migrate
   pnpm exec playwright install chromium
   ```
3. **Seed Oldo product + allowlist + Ollama:**
   ```powershell
   pnpm exec tsx ..\seed-oldo.ts
   ```
4. **Dashboard (config / Reddit session only — do not leave worker running for GA batches):**
   ```powershell
   .\integrations\octosift\run-with-node.ps1 dev:web
   ```
   Open `http://127.0.0.1:3005`, connect Reddit session **inside OctoSift only** (or set `REDDIT_SESSION_COOKIE` in `repo/.env`).
5. **One-shot scan smoke:**
   ```powershell
   cd integrations\octosift\repo
   $env:PATH = "$(Resolve-Path ..\..\tools\node-22.24.0);$env:APPDATA\npm;$env:PATH"
   pnpm exec tsx scripts/clear-scan-lock.ts   # if a prior scan was killed
   pnpm scan --once --json
   ```
   First live smoke without a Reddit session often returns `blocked: true` / HTTP 429 — connect a session in the dashboard (or set `REDDIT_SESSION_COOKIE` in `repo/.env`), wait out the pause, then rescan.
6. **Growth Agent live batch** (API/.venv, Ollama up):
   ```powershell
   $env:PATH = "$(Resolve-Path tools\node-22.24.0);$env:APPDATA\npm;$env:PATH"
   $env:PYTHONPATH = "backend"
   .\.venv\Scripts\python.exe -m app.cli run --batch manual --live
   ```
   Open & Copy publishing is unchanged — review drafts in the dashboard before posting.
