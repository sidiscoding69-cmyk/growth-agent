"""Windows clipboard helper for Open & Copy."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ClipboardResult:
    ok: bool
    error: str | None = None


def copy_text(text: str) -> ClipboardResult:
    """Copy exact draft text. Never report success on failure."""
    try:
        import pyperclip
    except ImportError as exc:
        return ClipboardResult(False, f"pyperclip not available: {exc}")
    try:
        pyperclip.copy(text)
        # Verify round-trip when possible
        read_back = pyperclip.paste()
        if read_back != text:
            return ClipboardResult(
                False,
                "Clipboard write could not be verified (content mismatch)",
            )
        return ClipboardResult(True)
    except Exception as exc:  # noqa: BLE001
        return ClipboardResult(False, str(exc))
