# Last30Days integration (Milestone 4)

**Pinned:** `v4.9.0` (`9549d211bc68559e42d29463c6febee29d57a193`)  
**License:** MIT  
**Checkout:** `integrations/last30days/repo/`

## Windows verification (this machine)

Upstream README says *skill entry points* Windows support is deferred. The **Python engine** runs natively:

```powershell
python integrations\last30days\repo\skills\last30days\scripts\last30days.py --preflight --emit=json
python integrations\last30days\repo\skills\last30days\scripts\last30days.py --discover "anime theories" --emit=json --mock --quick
```

Both succeeded on Windows with Python 3.13. WSL is **not** required for the engine path we use.

## Growth Agent policy

| Control | Value |
|---|---|
| When it runs | Morning batch only (`run_in_batch: morning`) |
| Afternoon / evening | Reuse today's `TrendBrief` |
| Reasoning | `LAST30DAYS_REASONING_PROVIDER=local` (forced) |
| Cloud keys in child env | Stripped (`OPENROUTER_API_KEY`, `OPENAI_API_KEY`, …) |
| Reddit | `EXCLUDE_SOURCES` includes `reddit` until gate cleared |
| Paid reranking | Disabled (`use_paid_reranking: false`) |
| Publish library | Disabled |

## Dry-run

Uses `tests/fixtures/last30days_discovery.json` (captured from `--mock` discover). No live network.
