"""Single-run lock — prevent overlapping batches."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.paths import data_dir


class LockBusyError(Exception):
    """Another batch holds the run lock."""


@dataclass
class LockInfo:
    pid: int
    run_id: str
    batch_name: str
    acquired_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "pid": self.pid,
            "run_id": self.run_id,
            "batch_name": self.batch_name,
            "acquired_at": self.acquired_at,
        }


class RunLock:
    """Exclusive file lock for batch runs.

    Uses an atomic create (O_EXCL) so two processes cannot both succeed.
    Stale locks from dead PIDs are reclaimable.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (data_dir() / "run.lock")

    def _read(self) -> LockInfo | None:
        if not self.path.exists():
            return None
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return LockInfo(
                pid=int(data["pid"]),
                run_id=str(data["run_id"]),
                batch_name=str(data["batch_name"]),
                acquired_at=str(data["acquired_at"]),
            )
        except (OSError, KeyError, ValueError, json.JSONDecodeError):
            return None

    @staticmethod
    def _pid_alive(pid: int) -> bool:
        if pid <= 0:
            return False
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        except AttributeError:
            # Windows without kill signal 0 support falls through
            try:
                import ctypes

                kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
                handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED
                if handle:
                    kernel32.CloseHandle(handle)
                    return True
                return False
            except Exception:  # noqa: BLE001
                return False
        else:
            return True

    def acquire(self, *, run_id: str, batch_name: str) -> LockInfo:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        existing = self._read()
        if existing is not None:
            if self._pid_alive(existing.pid):
                raise LockBusyError(
                    f"Batch already running: run_id={existing.run_id} "
                    f"batch={existing.batch_name} pid={existing.pid}"
                )
            # Stale lock — remove and continue
            try:
                self.path.unlink(missing_ok=True)
            except OSError as exc:
                raise LockBusyError(f"Could not clear stale lock: {exc}") from exc

        info = LockInfo(
            pid=os.getpid(),
            run_id=run_id,
            batch_name=batch_name,
            acquired_at=datetime.now(timezone.utc).isoformat(),
        )
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        try:
            fd = os.open(str(self.path), flags)
        except FileExistsError as exc:
            again = self._read()
            detail = (
                f"run_id={again.run_id} batch={again.batch_name}"
                if again
                else "unknown holder"
            )
            raise LockBusyError(f"Lock race: another run acquired the lock ({detail})") from exc
        try:
            os.write(fd, json.dumps(info.to_dict()).encode("utf-8"))
        finally:
            os.close(fd)
        return info

    def release(self, *, run_id: str | None = None) -> None:
        existing = self._read()
        if existing is None:
            return
        if run_id is not None and existing.run_id != run_id:
            return
        if existing.pid != os.getpid() and self._pid_alive(existing.pid):
            return
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            pass

    def __enter__(self) -> RunLock:
        return self

    def status(self) -> LockInfo | None:
        info = self._read()
        if info is None:
            return None
        if not self._pid_alive(info.pid):
            return None
        return info
