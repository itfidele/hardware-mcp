"""Append-only JSON Lines audit log of hardware actions.

Every write is logged, and so is every denied, declined or failed action. Allowed
reads are not (too noisy); see docs/04-permissions.md.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class AuditLog:
    def __init__(self, path: Path | None) -> None:
        self.path = path
        self._lock = threading.Lock()
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, **event: Any) -> None:
        if self.path is None:
            return
        event = {"ts": datetime.now(timezone.utc).isoformat(), **event}
        line = json.dumps(event, default=str)
        with self._lock, self.path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
