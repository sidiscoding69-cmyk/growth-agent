"""Deterministic draft quality gates (no LLM)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

UNSUPPORTED_CLAIM_PATTERNS = [
    re.compile(r"\b\d+[kKmM]?\+?\s+(users|members|downloads|signups)\b", re.I),
    re.compile(r"\b(guaranteed|everyone loves|best app ever)\b", re.I),
    re.compile(r"\bI personally (tried|used|experienced)\b", re.I),
]

OLDO_MENTION = re.compile(r"\boldo(?:\.social)?\b", re.I)
DISCLOSURE_HINT = re.compile(r"\b(oldo team|part of the oldo|work(?:ing)? (?:on|at|with) oldo)\b", re.I)


@dataclass
class QualityCheckResult:
    ok: bool
    issues: list[str] = field(default_factory=list)
    disclosure_required: bool = False
    disclosure_ok: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "issues": list(self.issues),
            "disclosure_required": self.disclosure_required,
            "disclosure_ok": self.disclosure_ok,
        }


def check_draft(
    draft: str,
    *,
    promotion_allowed: str,
    source_title: str | None = None,
) -> QualityCheckResult:
    issues: list[str] = []
    text = (draft or "").strip()
    if len(text) < 20:
        issues.append("Draft too short")
    if len(text) > 1200:
        issues.append("Draft unusually long for v1")

    mentions = bool(OLDO_MENTION.search(text))
    disclosure_required = mentions
    disclosure_ok = True
    if mentions and not DISCLOSURE_HINT.search(text):
        disclosure_ok = False
        issues.append("Oldo mentioned without affiliation disclosure")

    if mentions and promotion_allowed == "prohibited":
        issues.append("Draft promotes Oldo but community promotion is prohibited")
    if mentions and promotion_allowed == "unknown":
        issues.append("Draft promotes Oldo but promotion policy is unknown")

    for pattern in UNSUPPORTED_CLAIM_PATTERNS:
        if pattern.search(text):
            issues.append(f"Possible unsupported claim matched: {pattern.pattern}")

    # Soft relevance: if we have a title, require at least some overlap or a question mark
    if source_title:
        tokens = [t for t in re.findall(r"[a-z0-9]{4,}", source_title.lower()) if t not in {"this", "that", "with", "from"}]
        if tokens and not any(t in text.lower() for t in tokens[:6]) and "?" not in text:
            issues.append("Draft may not reference the source topic")

    ok = len(issues) == 0
    return QualityCheckResult(
        ok=ok,
        issues=issues,
        disclosure_required=disclosure_required,
        disclosure_ok=disclosure_ok,
    )
