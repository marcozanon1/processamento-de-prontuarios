"""Daily backup policy for one workstation."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

AUTOMATIC_LIMIT = 30


@dataclass(frozen=True)
class BackupSettings:
    folder: Path | None = None
    enabled: bool = False
    last_success: date | None = None

    def due(self, today: date) -> bool:
        return self.enabled and (self.last_success is None or self.last_success < today)
