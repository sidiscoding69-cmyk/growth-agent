"""OctoSift dashboard sync service."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from app.services import octosift_config as oc


def _make_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE products (
          id TEXT PRIMARY KEY,
          name TEXT NOT NULL,
          url TEXT NOT NULL,
          profile_json TEXT NOT NULL,
          mode TEXT NOT NULL DEFAULT 'direct',
          created_at INTEGER NOT NULL,
          updated_at INTEGER NOT NULL
        );
        CREATE TABLE subreddits (
          name TEXT PRIMARY KEY,
          created_at INTEGER NOT NULL
        );
        CREATE TABLE product_subreddits (
          product_id TEXT NOT NULL,
          subreddit TEXT NOT NULL,
          enabled INTEGER NOT NULL DEFAULT 1,
          added_at INTEGER NOT NULL,
          PRIMARY KEY (product_id, subreddit)
        );
        CREATE TABLE settings (
          key TEXT PRIMARY KEY,
          value_json TEXT NOT NULL
        );
        """
    )
    conn.close()


def test_update_and_read_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = tmp_path / "app.sqlite"
    _make_db(db)
    allow = tmp_path / "reddit_allowlist.json"
    monkeypatch.setattr(oc, "runtime_allowlist_path", lambda: allow)

    updated = oc.update_config(
        {
            "profile": {
                **oc.DEFAULT_PROFILE,
                "short": "Oldo for thoughtful media chats.",
                "buyer_phrases": ["ending explained", "character analysis"],
                "never_reply_to": "homework dumps",
            },
            "subreddits": ["anime", {"name": "books", "enabled": True}, {"name": "spam", "enabled": False}],
            "thresholds": {"show": 40, "draft": 60, "notify": 75},
            "reply_preferences": {"includeLinks": False, "length": "short"},
            "mode": "soft_mention",
        },
        db_path=db,
    )
    assert updated["ready"] is True
    assert updated["profile"]["short"] == "Oldo for thoughtful media chats."
    assert updated["profile"]["buyer_phrases"] == ["ending explained", "character analysis"]
    names = {s["name"]: s["enabled"] for s in updated["subreddits"]}
    assert names == {"anime": True, "books": True, "spam": False}
    assert updated["thresholds"]["draft"] == 60
    assert updated["reply_preferences"]["includeLinks"] is False
    assert allow.exists()
    payload = json.loads(allow.read_text(encoding="utf-8"))
    assert payload["approved_subreddits"] == ["anime", "books"]
    assert oc.resolve_approved_subreddits(["ignored"]) == ["anime", "books"]


def test_invalid_subreddit_rejected(tmp_path: Path) -> None:
    db = tmp_path / "app.sqlite"
    _make_db(db)
    with pytest.raises(oc.OctoSiftConfigError, match="Invalid subreddit"):
        oc.update_config(
            {"profile": {**oc.DEFAULT_PROFILE, "short": "x" * 20}, "subreddits": ["bad name!"]},
            db_path=db,
        )
