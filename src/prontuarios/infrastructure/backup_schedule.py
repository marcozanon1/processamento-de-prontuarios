"""Workstation-local schedule, independent of restored history."""

import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import date
from pathlib import Path

from prontuarios.application.backups import AUTOMATIC_LIMIT, BackupSettings
from prontuarios.infrastructure.backup import _digest, create_backup


@contextmanager
def _catalog(database: Path) -> Iterator[sqlite3.Connection]:
    path = database.with_suffix(".backups.sqlite")
    if not path.exists():
        path.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS policy (
                id INTEGER PRIMARY KEY CHECK(id=1), folder TEXT, enabled INTEGER
            );
            CREATE TABLE IF NOT EXISTS automatic (
                folder TEXT NOT NULL, day TEXT NOT NULL,
                name TEXT NOT NULL, digest BLOB NOT NULL, PRIMARY KEY(folder, day)
            );
        """)
        yield db


def backup_settings(database: Path) -> BackupSettings:
    with _catalog(database) as db:
        row = db.execute("""SELECT folder, enabled,
            (SELECT max(day) FROM automatic WHERE folder=policy.folder)
            FROM policy""").fetchone()
        if not row:
            return BackupSettings()
        return BackupSettings(
            Path(row[0]), bool(row[1]), date.fromisoformat(row[2]) if row[2] else None
        )


def configure_backups(database: Path, folder: Path, enabled: bool) -> None:
    if not folder.is_absolute() or not folder.is_dir():
        raise ValueError("Escolha uma pasta existente")
    folder = folder.resolve(strict=True)
    with _catalog(database) as db, db:
        db.execute(
            "INSERT OR REPLACE INTO policy VALUES (1,?,?)",
            (str(folder), enabled),
        )


def run_daily(database: Path, password: str, today: date) -> bool:
    settings = backup_settings(database)
    folder = settings.folder
    if not folder or not settings.enabled:
        return False
    created = settings.due(today)
    if created:
        archive = create_backup(database, folder, password, "automatico")
        digest = _digest(archive)
        with _catalog(database) as db, db:
            db.execute(
                "INSERT INTO automatic VALUES (?,?,?,?)",
                (str(folder), today.isoformat(), archive.name, digest),
            )
    with _catalog(database) as db:
        expired = db.execute(
            """SELECT day,name,digest FROM automatic WHERE folder=?
               ORDER BY day DESC LIMIT -1 OFFSET ?""",
            (str(folder), AUTOMATIC_LIMIT),
        ).fetchall()
        for day, name, expected in expired:
            if not re.fullmatch(
                r"prontuarios-automatico-\d{8}T\d{6}Z-[0-9a-f]{32}\.bak", name
            ):
                raise ValueError("Registro de backup inválido")
            path = folder / name
            if path.is_symlink():
                raise ValueError("Arquivo de backup substituído")
            try:
                if _digest(path) != expected:
                    raise ValueError("Arquivo de backup divergente")
                path.unlink()
            except FileNotFoundError:
                pass
            with db:
                db.execute(
                    "DELETE FROM automatic WHERE folder=? AND day=?", (str(folder), day)
                )
    return created
