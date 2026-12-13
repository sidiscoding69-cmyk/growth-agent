"""Doctor command must run offline without crashing."""

from __future__ import annotations

from app.services.doctor import run_doctor


def test_doctor_runs_and_reports() -> None:
    report = run_doctor()
    assert report.overall in {"ok", "warning", "needs_setup", "error"}
    names = {c.name for c in report.checks}
    assert "python" in names
    assert "config" in names
    assert "database" in names
    assert "reddit_gate" in names
    assert "publishing_safety" in names
    # Config and publishing safety should be ok with shipped defaults
    by_name = {c.name: c for c in report.checks}
    assert by_name["config"].status == "ok"
    assert by_name["publishing_safety"].status == "ok"
    assert by_name["reddit_gate"].status == "ok"
    # Pins may be present; overall can still be warning (keys/Ollama/pnpm).
    assert report.overall in {"ok", "warning", "needs_setup"}


def test_doctor_dict_serializable() -> None:
    payload = run_doctor().to_dict()
    assert "checks" in payload
    assert isinstance(payload["checks"], list)
