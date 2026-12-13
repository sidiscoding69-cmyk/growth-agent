# AGPL-3.0 notice — OctoSift

Upstream: https://github.com/Octosift/OctoSift  
Pinned commit: `dab83e3556344b6774454b06bb33584ceb3a3d88`  
Declared license in package.json: `AGPL-3.0-only`

## Growth Agent policy (v1)

- OctoSift remains a **separate installed process / repository**.
- We do **not** copy, vendor, or modify OctoSift application source into the Growth Agent package.
- We invoke its documented CLI (`pnpm scan --once --json`) and parse stdout JSON.
- We do **not** read or copy its encrypted credential/session database into Growth Agent SQLite.
- Before modifying, redistributing, or embedding OctoSift, re-read AGPL-3.0 obligations with counsel.

This notice is metadata for operators and auditors; it is not legal advice.
