"""Read/write OctoSift product knobs from Growth Agent (SQLite sidecar).

OctoSift owns scan logic; we only sync product profile, watched subreddits,
thresholds, and reply preferences into its database so the dashboard can
steer discovery without editing OctoSift source prompts.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.paths import data_dir, integrations_dir, project_root

PRODUCT_ID = "oldo"
SUBREDDIT_RE = re.compile(r"^[a-z0-9_]{2,21}$")

DEFAULT_PROFILE: dict[str, Any] = {
    "name": "Oldo",
    "url": "https://oldo.social",
    "product_type": "mobile_app",
    "audience": "consumers",
    "one_liner": "Oldo helps people have deeper conversations about stories they love.",
    "what_it_does": [
        "Hosts thoughtful discussion threads around anime, history, philosophy, and games",
        "Surfaces conversation starters and character/theme takes",
        "Lets people continue debates beyond a single comment thread",
    ],
    "who_it_is_for": [
        "Fans who write longform takes about media",
        "People looking for discussion partners beyond hot takes",
        "Viewers who want ending-explained and theory conversations",
    ],
    "problems_solved": [
        "Shallow comment sections that die after a few replies",
        "Hard to find people who want longer character or theme debates",
        "Interest in a show/game with nowhere structured to talk",
    ],
    "not_for": [
        "Spammy self-promotion without joining the conversation",
        "People looking for piracy links or spoilers dumps only",
        "B2B SaaS buyers",
    ],
    "pricing": "Free consumer social product at oldo.social",
    "alternatives": ["Reddit threads", "Discord servers", "Twitter/X threads"],
    "buyer_phrases": [
        "looking for discussion",
        "anyone else think",
        "ending explained",
        "character analysis",
        "unpopular opinion",
        "where do people talk about",
        "need someone to debate",
        "theory about",
    ],
    "open_questions": [],
    "best_customer": "Someone mid-series who wants a thoughtful back-and-forth, not a link dump.",
    "misconceptions": "Oldo is not a spam bot farm; replies should add value first.",
    "never_reply_to": "Rule-breaking posts, homework dumps, or communities that ban promotion.",
    "include_links": True,
    "reddit_username": None,
    "founder_notes": [
        "Prefer helpful comments that invite continued discussion on Oldo only when natural.",
        "Respect subreddit promotion norms; when unclear, draft carefully without hard selling.",
    ],
    "short": (
        "Oldo is a consumer app for deeper media conversations (anime, history, philosophy, games). "
        "Best fit: people seeking discussion partners or longform takes. "
        "Not for spam or promo-only replies."
    ),
}


@dataclass
class OctoSiftConfigError(Exception):
    message: str

    def __str__(self) -> str:
        return self.message


def octosift_db_path() -> Path:
    return integrations_dir() / "octosift" / "repo" / "data" / "app.sqlite"


def runtime_allowlist_path() -> Path:
    return data_dir() / "reddit_allowlist.json"


def load_runtime_allowlist() -> list[str] | None:
    path = runtime_allowlist_path()
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if isinstance(raw, dict):
        raw = raw.get("approved_subreddits")
    if not isinstance(raw, list):
        return None
    out = [normalize_subreddit(str(s)) for s in raw if str(s).strip()]
    return [s for s in out if s]


def save_runtime_allowlist(subreddits: list[str]) -> None:
    path = runtime_allowlist_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "approved_subreddits": [normalize_subreddit(s) for s in subreddits if normalize_subreddit(s)],
        "updated_at": int(time.time()),
        "source": "growth_agent_dashboard",
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def normalize_subreddit(name: str) -> str:
    cleaned = name.strip().lstrip("/").removeprefix("r/").removeprefix("R/").lower()
    return cleaned


def validate_subreddit(name: str) -> str:
    cleaned = normalize_subreddit(name)
    if not SUBREDDIT_RE.match(cleaned):
        raise OctoSiftConfigError(
            f"Invalid subreddit name {name!r}. Use 2–21 letters, digits, or underscores."
        )
    return cleaned


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or octosift_db_path()
    if not path.exists():
        raise OctoSiftConfigError(
            f"OctoSift database not found at {path}. Run OctoSift migrate/seed first."
        )
    conn = sqlite3.connect(str(path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _read_setting(conn: sqlite3.Connection, key: str, default: Any) -> Any:
    row = conn.execute("SELECT value_json FROM settings WHERE key = ?", (key,)).fetchone()
    if not row:
        return default
    value = row["value_json"]
    if isinstance(value, (bytes, bytearray)):
        value = value.decode("utf-8")
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return default
    return value if value is not None else default


def _write_setting(conn: sqlite3.Connection, key: str, value: Any) -> None:
    payload = json.dumps(value)
    conn.execute(
        """
        INSERT INTO settings (key, value_json) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json
        """,
        (key, payload),
    )


def _parse_profile(raw: Any) -> dict[str, Any]:
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return dict(DEFAULT_PROFILE)
    if not isinstance(raw, dict):
        return dict(DEFAULT_PROFILE)
    merged = dict(DEFAULT_PROFILE)
    merged.update(raw)
    return merged


def get_config(*, db_path: Path | None = None) -> dict[str, Any]:
    path = db_path or octosift_db_path()
    ready = path.exists()
    if not ready:
        return {
            "ready": False,
            "db_path": str(path),
            "product_id": PRODUCT_ID,
            "profile": dict(DEFAULT_PROFILE),
            "subreddits": [],
            "thresholds": {"show": 50, "draft": 70, "notify": 80},
            "reply_preferences": {"includeLinks": True, "dmDrafts": None, "length": "medium"},
            "runtime_allowlist": load_runtime_allowlist() or [],
            "message": "OctoSift DB missing — install/migrate OctoSift before syncing.",
        }

    conn = _connect(path)
    try:
        row = conn.execute(
            "SELECT id, name, url, profile_json, mode, updated_at FROM products WHERE id = ?",
            (PRODUCT_ID,),
        ).fetchone()
        if row is None:
            profile = dict(DEFAULT_PROFILE)
            mode = "direct"
            updated_at = None
            product_exists = False
        else:
            profile = _parse_profile(row["profile_json"])
            mode = row["mode"] or "direct"
            updated_at = row["updated_at"]
            product_exists = True

        subs = conn.execute(
            """
            SELECT subreddit, enabled FROM product_subreddits
            WHERE product_id = ?
            ORDER BY subreddit
            """,
            (PRODUCT_ID,),
        ).fetchall()
        subreddits = [
            {"name": r["subreddit"], "enabled": bool(r["enabled"])} for r in subs
        ]
        thresholds = _read_setting(conn, "thresholds", {"show": 50, "draft": 70, "notify": 80})
        reply_preferences = _read_setting(
            conn,
            "replyPreferences",
            {"includeLinks": True, "dmDrafts": None, "length": "medium"},
        )
        return {
            "ready": True,
            "db_path": str(path),
            "product_id": PRODUCT_ID,
            "product_exists": product_exists,
            "mode": mode,
            "updated_at": updated_at,
            "profile": profile,
            "subreddits": subreddits,
            "thresholds": thresholds,
            "reply_preferences": reply_preferences,
            "runtime_allowlist": load_runtime_allowlist()
            or [s["name"] for s in subreddits if s["enabled"]],
            "message": None,
        }
    finally:
        conn.close()


def _normalize_profile(payload: dict[str, Any]) -> dict[str, Any]:
    profile = dict(DEFAULT_PROFILE)
    incoming = payload.get("profile") if isinstance(payload.get("profile"), dict) else payload
    if not isinstance(incoming, dict):
        raise OctoSiftConfigError("profile must be an object")

    profile.update(incoming)
    profile["name"] = str(profile.get("name") or "Oldo").strip()[:80] or "Oldo"
    profile["url"] = str(profile.get("url") or "https://oldo.social").strip()
    profile["one_liner"] = str(profile.get("one_liner") or "").strip()[:160]
    profile["short"] = str(profile.get("short") or "").strip()
    if not profile["short"]:
        raise OctoSiftConfigError("profile.short is required (under ~200 words for triage)")
    profile["pricing"] = str(profile.get("pricing") or "").strip()[:160]
    profile["best_customer"] = str(profile.get("best_customer") or "")
    profile["misconceptions"] = str(profile.get("misconceptions") or "")
    profile["never_reply_to"] = str(profile.get("never_reply_to") or "")
    profile["include_links"] = bool(profile.get("include_links", True))
    profile["reddit_username"] = profile.get("reddit_username") or None

    def _str_list(key: str, *, max_items: int = 20) -> list[str]:
        raw = profile.get(key) or []
        if isinstance(raw, str):
            raw = [line.strip() for line in raw.splitlines() if line.strip()]
        if not isinstance(raw, list):
            raise OctoSiftConfigError(f"profile.{key} must be a list of strings")
        out = [str(x).strip() for x in raw if str(x).strip()]
        return out[:max_items]

    for key in (
        "what_it_does",
        "who_it_is_for",
        "problems_solved",
        "not_for",
        "alternatives",
        "buyer_phrases",
        "open_questions",
        "founder_notes",
    ):
        profile[key] = _str_list(key)

    product_type = str(profile.get("product_type") or "mobile_app")
    audience = str(profile.get("audience") or "consumers")
    allowed_types = {
        "saas",
        "mobile_app",
        "developer_tool",
        "service",
        "physical_product",
        "content",
        "other",
    }
    allowed_audiences = {"consumers", "businesses", "developers", "mixed"}
    if product_type not in allowed_types:
        raise OctoSiftConfigError(f"Invalid product_type: {product_type}")
    if audience not in allowed_audiences:
        raise OctoSiftConfigError(f"Invalid audience: {audience}")
    profile["product_type"] = product_type
    profile["audience"] = audience
    return profile


def _normalize_subreddits(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if isinstance(raw, str):
        items = [line.strip() for line in raw.replace(",", "\n").splitlines() if line.strip()]
        return [{"name": validate_subreddit(x), "enabled": True} for x in items]
    if not isinstance(raw, list):
        raise OctoSiftConfigError("subreddits must be a list")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw:
        if isinstance(item, str):
            name = validate_subreddit(item)
            enabled = True
        elif isinstance(item, dict):
            name = validate_subreddit(str(item.get("name") or item.get("subreddit") or ""))
            enabled = bool(item.get("enabled", True))
        else:
            raise OctoSiftConfigError("Each subreddit must be a string or {name, enabled}")
        if name in seen:
            continue
        seen.add(name)
        out.append({"name": name, "enabled": enabled})
    return out


def _normalize_thresholds(raw: Any) -> dict[str, int]:
    base = {"show": 50, "draft": 70, "notify": 80}
    if raw is None:
        return base
    if not isinstance(raw, dict):
        raise OctoSiftConfigError("thresholds must be an object")
    for key in ("show", "draft", "notify"):
        if key in raw and raw[key] is not None:
            base[key] = int(raw[key])
    if not (0 <= base["show"] <= 100 and 0 <= base["draft"] <= 100 and 0 <= base["notify"] <= 100):
        raise OctoSiftConfigError("thresholds must be integers 0–100")
    if base["draft"] < base["show"]:
        raise OctoSiftConfigError("thresholds.draft must be >= thresholds.show")
    if base["notify"] < base["show"]:
        raise OctoSiftConfigError("thresholds.notify must be >= thresholds.show")
    return base


def _normalize_reply_prefs(raw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"includeLinks": True, "dmDrafts": None, "length": "medium"}
    if raw is None:
        return base
    if not isinstance(raw, dict):
        raise OctoSiftConfigError("reply_preferences must be an object")
    if "includeLinks" in raw:
        base["includeLinks"] = bool(raw["includeLinks"])
    if "include_links" in raw:
        base["includeLinks"] = bool(raw["include_links"])
    if "dmDrafts" in raw:
        base["dmDrafts"] = raw["dmDrafts"] if raw["dmDrafts"] is None else bool(raw["dmDrafts"])
    length = raw.get("length") or base["length"]
    if length not in {"short", "medium", "detailed"}:
        raise OctoSiftConfigError("reply_preferences.length must be short|medium|detailed")
    base["length"] = length
    return base


def update_config(payload: dict[str, Any], *, db_path: Path | None = None) -> dict[str, Any]:
    profile = _normalize_profile(payload)
    subreddits = _normalize_subreddits(payload.get("subreddits"))
    thresholds = _normalize_thresholds(payload.get("thresholds"))
    reply_preferences = _normalize_reply_prefs(
        payload.get("reply_preferences") or payload.get("replyPreferences")
    )
    mode = str(payload.get("mode") or "direct")
    if mode not in {"helpful_only", "soft_mention", "direct"}:
        raise OctoSiftConfigError("mode must be helpful_only|soft_mention|direct")

    now = int(time.time())
    conn = _connect(db_path)
    try:
        existing = conn.execute(
            "SELECT id FROM products WHERE id = ?", (PRODUCT_ID,)
        ).fetchone()
        profile_json = json.dumps(profile)
        if existing:
            conn.execute(
                """
                UPDATE products
                SET name = ?, url = ?, profile_json = ?, mode = ?, updated_at = ?
                WHERE id = ?
                """,
                (profile["name"], profile["url"], profile_json, mode, now, PRODUCT_ID),
            )
        else:
            conn.execute(
                """
                INSERT INTO products (id, name, url, profile_json, mode, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (PRODUCT_ID, profile["name"], profile["url"], profile_json, mode, now, now),
            )

        conn.execute("DELETE FROM product_subreddits WHERE product_id = ?", (PRODUCT_ID,))
        for item in subreddits:
            name = item["name"]
            conn.execute(
                "INSERT INTO subreddits (name, created_at) VALUES (?, ?) ON CONFLICT(name) DO NOTHING",
                (name, now),
            )
            conn.execute(
                """
                INSERT INTO product_subreddits (product_id, subreddit, enabled, added_at)
                VALUES (?, ?, ?, ?)
                """,
                (PRODUCT_ID, name, 1 if item["enabled"] else 0, now),
            )

        _write_setting(conn, "thresholds", thresholds)
        _write_setting(conn, "replyPreferences", reply_preferences)
        _write_setting(conn, "onboarding.completed", True)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    enabled = [s["name"] for s in subreddits if s["enabled"]]
    save_runtime_allowlist(enabled)
    return get_config(db_path=db_path)


def resolve_approved_subreddits(config_list: list[str] | None = None) -> list[str]:
    """Prefer dashboard runtime allowlist; fall back to campaigns.yaml list."""
    runtime = load_runtime_allowlist()
    if runtime is not None:
        return runtime
    return [normalize_subreddit(s) for s in (config_list or []) if normalize_subreddit(s)]
