import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest

from prontuarios.infrastructure.backup import (
    create_backup,
    restore_backup,
    verify_backup,
)
from prontuarios.infrastructure.backup_schedule import (
    backup_settings,
    configure_backups,
    run_daily,
)
from prontuarios.infrastructure.pdf import PdfError
from prontuarios.infrastructure.storage import open_store

SECRET = "senha fictícia de teste"
DAY = date(2026, 1, 10)


def test_encrypted_round_trip_and_previous_version(tmp_path: Path) -> None:
    database = tmp_path / "historico.sqlite"
    pdf = tmp_path / "documento.pdf"
    pdf.write_bytes(b"synthetic")
    with open_store(database) as store:
        store.add_operator("OPERADOR FICTICIO")
        store.configure(tmp_path, 45)
        batch = store.start_batch()
        store.save_attempt(batch, PdfError(pdf, "erro de teste"), DAY)
        store.finish_batch(batch)
        history = [dict(row) for row in store.history()]
        issues = [dict(row) for row in store.issues()]
        archive = create_backup(database, tmp_path, SECRET)
        other = create_backup(database, tmp_path, SECRET)
        assert archive.read_bytes() != other.read_bytes()
        assert b"OPERADOR FICTICIO" not in archive.read_bytes()
        assert b"SQLite format" not in archive.read_bytes()
        assert SECRET.encode() not in database.read_bytes()
        store.add_operator("SEGUNDO")
    if archive.stat().st_mode & 0o077 and os.name == "posix":
        pytest.fail("Backup sem permissões restritas")
    previous = restore_backup(database, archive, SECRET)
    assert previous and previous.name.startswith("prontuarios-anterior-")
    with open_store(database) as restored:
        assert [dict(r) for r in restored.history()] == history
        assert [dict(r) for r in restored.issues()] == issues
        assert restored.settings()["retention_days"] == 45
        assert len(restored.operators()) == 1
    restore_backup(database, previous, SECRET)
    with open_store(database) as original:
        assert len(original.operators()) == 2
    assert pdf.read_bytes() == b"synthetic"


def test_refuse_damaged_or_wrong_password_and_preserve_live(tmp_path: Path) -> None:
    database = tmp_path / "local.sqlite"
    with open_store(database) as store:
        archive = create_backup(database, tmp_path, SECRET)
        store.add_operator("TESTE")
    active = database.read_bytes()
    content = archive.read_bytes()
    with pytest.raises(ValueError):
        restore_backup(database, archive, "outra")
    with patch("prontuarios.infrastructure.backup.os.replace", side_effect=OSError):
        with pytest.raises(OSError):
            restore_backup(database, archive, SECRET)
    for bad in (
        b"",
        content[:50],
        content[:-1],
        content[:80] + b"changed" + content[87:],
    ):
        archive.write_bytes(bad)
        with pytest.raises(ValueError):
            restore_backup(database, archive, SECRET)
        assert database.read_bytes() == active
    with pytest.raises(ValueError):
        create_backup(database, tmp_path, " ")
    assert database.read_bytes() == active


def test_daily_schedule_and_retention(tmp_path: Path) -> None:
    database = tmp_path / "local.sqlite"
    with open_store(database) as store:
        store.add_operator("TESTE")
    assert not run_daily(database, SECRET, DAY)
    configure_backups(database, tmp_path, True)
    assert run_daily(database, SECRET, DAY)
    assert not run_daily(database, SECRET, DAY)
    first = next(tmp_path.glob("*.bak"))
    verify_backup(first, tmp_path, SECRET)
    manual = create_backup(database, tmp_path, SECRET)
    foreign = tmp_path / first.name.replace(first.name[-36:-4], "0" * 32)
    foreign.write_bytes(b"other")
    with patch(
        "prontuarios.infrastructure.backup_schedule.create_backup", side_effect=OSError
    ):
        with pytest.raises(OSError):
            run_daily(database, SECRET, DAY + timedelta(days=1))
    assert backup_settings(database).last_success == DAY
    # Exercise the full 30-day boundary without repeating the costly KDF.
    with patch("prontuarios.infrastructure.backup._key", return_value=b"x" * 32):
        for offset in range(1, 31):
            assert run_daily(database, SECRET, DAY + timedelta(days=offset))
    assert not first.exists() and manual.exists() and foreign.read_bytes() == b"other"
    assert len(list(tmp_path.glob("*.bak"))) == 32
    configure_backups(database, tmp_path, False)
    assert not run_daily(database, SECRET, DAY + timedelta(days=31))


def test_incompatible_schema_is_rejected(tmp_path: Path) -> None:
    database = tmp_path / "local.sqlite"
    with open_store(database):
        pass
    db = sqlite3.connect(database)
    db.execute("DROP TABLE completed")
    db.close()
    with pytest.raises(ValueError):
        create_backup(database, tmp_path, SECRET)
    assert not list(tmp_path.glob("*.bak"))
