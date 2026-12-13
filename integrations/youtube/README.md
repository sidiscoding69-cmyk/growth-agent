# YouTube Data API v3 (Milestone 7)

Official discovery only. No API publishing (`commentThreads.insert` / `comments.insert` never called).

## Secrets

Set in `.env` (never commit):

```
YOUTUBE_DATA_API_KEY=your-google-cloud-key
```

Enable **YouTube Data API v3** on a Google Cloud project. Restrict the key if possible.

## Behaviour

| Mode | Behaviour |
|---|---|
| Dry-run | `tests/fixtures/youtube_search.json` |
| Live | `search.list` + `videos.list` + optional `commentThreads.list` |
| Quota | Recorded per batch in adapter metadata / artifact |

Assisted publishing still uses Chrome Open & Copy (Milestone 8), not the API.

## Operator checklist

1. Create/select GCP project  
2. Enable YouTube Data API v3  
3. Create API key → paste into `.env`  
4. `python -m app.cli doctor` should show YouTube key configured  
5. Live batch: `python -m app.cli run --live --batch manual` (after other live deps are ready)
