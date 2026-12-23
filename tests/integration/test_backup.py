import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest

from prontuarios.infrastructure.backup import (
    KEY_FILE,
    LEGACY,
    _key,
    create_backup,
    needs_password,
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
        archive = create_backup(database, tmp_path)
        other = create_backup(database, tmp_path)
        assert archive.read_bytes() != other.read_bytes()
        assert b"OPERADOR FICTICIO" not in archive.read_bytes()
        assert b"SQLite format" not in archive.read_bytes()
        assert SECRET.encode() not in database.read_bytes()
        store.add_operator("SEGUNDO")
    if archive.stat().st_mode & 0o077 and os.name == "posix":
        pytest.fail("Backup sem permissões restritas")
    previous = restore_backup(database, archive)
    assert previous and previous.name.startswith("prontuarios-anterior-")
    with open_store(database) as restored:
        assert [dict(r) for r in restored.history()] == history
        assert [dict(r) for r in restored.issues()] == issues
        assert restored.settings()["retention_days"] == 45
        assert len(restored.operators()) == 1
    restore_backup(database, previous)
    with open_store(database) as original:
        assert len(original.operators()) == 2
    assert pdf.read_bytes() == b"synthetic"


def test_refuse_damaged_or_wrong_key_and_preserve_live(tmp_path: Path) -> None:
    database = tmp_path / "local.sqlite"
    with open_store(database) as store:
        archive = create_backup(database, tmp_path)
        store.add_operator("TESTE")
    active = database.read_bytes()
    content = archive.read_bytes()
    key = tmp_path / KEY_FILE
    original = key.read_bytes()
    key.write_bytes(os.urandom(32))
    with pytest.raises(ValueError):
        restore_backup(database, archive)
    key.unlink()
    with pytest.raises(FileNotFoundError):
        restore_backup(database, archive)
    assert not key.exists()
    key.write_bytes(original)
    with patch("prontuarios.infrastructure.backup.os.replace", side_effect=OSError):
        with pytest.raises(OSError):
            restore_backup(database, archive)
    for bad in (
        b"",
        content[:50],
        content[:-1],
        content[:80] + b"changed" + content[87:],
    ):
        archive.write_bytes(bad)
        with pytest.raises(ValueError):
            restore_backup(database, archive)
        assert database.read_bytes() == active
    assert database.read_bytes() == active


def test_daily_schedule_and_retention(tmp_path: Path) -> None:
    database = tmp_path / "local.sqlite"
    with open_store(database) as store:
        store.add_operator("TESTE")
    assert not run_daily(database, DAY)
    configure_backups(database, tmp_path, True)
    assert run_daily(database, DAY)
    assert not run_daily(database, DAY)
    first = next(tmp_path.glob("*.bak"))
    verify_backup(first, tmp_path)
    manual = create_backup(database, tmp_path)
    foreign = tmp_path / first.name.replace(first.name[-36:-4], "0" * 32)
    foreign.write_bytes(b"other")
    with patch(
        "prontuarios.infrastructure.backup_schedule.create_backup", side_effect=OSError
    ):
        with pytest.raises(OSError):
            run_daily(database, DAY + timedelta(days=1))
    assert backup_settings(database).last_success == DAY
    for offset in range(1, 31):
        assert run_daily(database, DAY + timedelta(days=offset))
    assert not first.exists() and manual.exists() and foreign.read_bytes() == b"other"
    assert len(list(tmp_path.glob("*.bak"))) == 32
    configure_backups(database, tmp_path, False)
    assert not run_daily(database, DAY + timedelta(days=31))


def test_incompatible_schema_is_rejected(tmp_path: Path) -> None:
    database = tmp_path / "local.sqlite"
    with open_store(database):
        pass
    db = sqlite3.connect(database)
    db.execute("DROP TABLE completed")
    db.close()
    with pytest.raises(ValueError):
        create_backup(database, tmp_path)
    assert not list(tmp_path.glob("*.bak"))


def test_legacy_backup_and_recovery_key(tmp_path: Path) -> None:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    from prontuarios.infrastructure.schema import SCHEMA_V1

    database = tmp_path / "historico.sqlite"
    old = sqlite3.connect(database)
    old.executescript(SCHEMA_V1)
    old.execute("INSERT INTO operators(name) VALUES ('TESTE')")
    old.commit()
    old.close()
    archive = tmp_path / "old.bak"
    salt, nonce = os.urandom(16), os.urandom(12)
    header = LEGACY + salt + nonce
    archive.write_bytes(
        header
        + AESGCM(_key(SECRET, salt)).encrypt(nonce, database.read_bytes(), header)
    )
    assert needs_password(archive)
    with pytest.raises(ValueError):
        verify_backup(archive, tmp_path, "wrong")
    previous = restore_backup(database, archive, SECRET)
    assert previous and not needs_password(previous)
    other = tmp_path / "new"
    other.mkdir()
    (other / KEY_FILE).write_bytes((tmp_path / KEY_FILE).read_bytes())
    restored = other / database.name
    restore_backup(restored, previous)
    with open_store(restored) as reopened:
        assert len(reopened.operators()) == 1


def test_version_two_backup_preserves_history_without_inferring_encounters(
    tmp_path: Path,
) -> None:
    from prontuarios.infrastructure.schema import SCHEMA_V2

    database = tmp_path / "local.sqlite"
    old = sqlite3.connect(database)
    old.executescript(
        SCHEMA_V2
        + """
        INSERT INTO batches DEFAULT VALUES;
        INSERT INTO attempts(batch_id, source, processed_on, medical_record,
                             registration, record_type)
        VALUES(1, 'teste.pdf', '2025-01-01', '001', '002', 'externo');
        """
    )
    old.close()
    archive = create_backup(database, tmp_path)
    restored = tmp_path / "restored.sqlite"
    restore_backup(restored, archive)
    with open_store(restored) as reader:
        (attempt,) = reader.history()
        assert attempt["registration"] == "002" and attempt["encounter_id"] is None
        assert reader.encounter_status(["002"]) == (set(), set())
