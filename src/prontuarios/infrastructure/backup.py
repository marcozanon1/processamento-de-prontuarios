"""Consistent SQLite snapshots and offline recovery. Never open document paths."""

import hashlib
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from uuid import uuid4

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

from prontuarios.infrastructure.schema import SCHEMA

MAGIC = b"PRONTUARIOS-1\n"
OBJECTS = """SELECT type, name, sql FROM sqlite_schema
             WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"""


def _validate(path: Path) -> None:
    with (
        closing(sqlite3.connect(":memory:")) as reference,
        closing(
            sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
        ) as db,
    ):
        reference.executescript(SCHEMA)
        db.execute("PRAGMA trusted_schema=OFF")
        if (
            db.execute("PRAGMA user_version").fetchone() != (1,)
            or db.execute(OBJECTS).fetchall() != reference.execute(OBJECTS).fetchall()
            or db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchone()
            or db.execute("SELECT id FROM settings").fetchall() != [(1,)]
        ):
            raise ValueError("Backup incompatível ou danificado")


def _digest(path: Path) -> bytes:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def _key(password: str, salt: bytes) -> bytes:
    if not password.strip():
        raise ValueError("Informe a senha do backup")
    return Argon2id(
        salt=salt, length=32, iterations=3, lanes=4, memory_cost=65536
    ).derive(password.encode("utf-8"))


def _pack(snapshot: Path, archive: Path, password: str) -> None:
    salt, nonce = os.urandom(16), os.urandom(12)
    header = MAGIC + salt + nonce
    cipher = Cipher(algorithms.AES256(_key(password, salt)), modes.GCM(nonce))
    encryptor = cipher.encryptor()
    encryptor.authenticate_additional_data(header)
    with (
        snapshot.open("rb") as source,
        open(
            archive, "xb", opener=lambda name, flags: os.open(name, flags, 0o600)
        ) as output,
    ):
        output.write(header)
        while block := source.read(1024 * 1024):
            output.write(encryptor.update(block))
        output.write(encryptor.finalize())
        output.write(encryptor.tag)
        output.flush()
        os.fsync(output.fileno())


def _unpack(archive: Path, target: Path, password: str) -> None:
    with archive.open("rb") as source:
        header = source.read(len(MAGIC) + 28)
        if len(header) != len(MAGIC) + 28 or not header.startswith(MAGIC):
            raise ValueError("Formato de backup desconhecido")
        key = _key(password, header[-28:-12])
        remaining = source.seek(0, os.SEEK_END) - len(header) - 16
        if remaining <= 0:
            raise ValueError("Backup incompleto")
        source.seek(-16, os.SEEK_END)
        tag = source.read(16)
        source.seek(len(header))
        decryptor = Cipher(
            algorithms.AES256(key), modes.GCM(header[-12:], tag)
        ).decryptor()
        decryptor.authenticate_additional_data(header)
        target.touch(mode=0o600, exist_ok=False)
        with target.open("wb") as output:
            while remaining:
                chunk = source.read(min(remaining, 1024 * 1024))
                if not chunk:
                    raise ValueError("Backup incompleto")
                output.write(decryptor.update(chunk))
                remaining -= len(chunk)
            try:
                output.write(decryptor.finalize())
            except InvalidTag:
                raise ValueError("Senha incorreta ou backup alterado") from None
            output.flush()
            os.fsync(output.fileno())
    # Never pass unauthenticated plaintext to SQLite.
    _validate(target)


def verify_backup(archive: Path, local_folder: Path, password: str) -> None:
    with TemporaryDirectory(dir=local_folder) as folder:
        _unpack(archive, Path(folder) / "check.sqlite", password)


def create_backup(
    database: Path,
    folder: Path,
    password: str,
    kind: Literal["manual", "automatico", "anterior"] = "manual",
) -> Path:
    if not folder.is_absolute() or not folder.is_dir():
        raise ValueError("Escolha uma pasta existente")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    archive = folder / f"prontuarios-{kind}-{stamp}-{uuid4().hex}.bak"
    with TemporaryDirectory(dir=database.parent) as work:
        snapshot = Path(work) / "copy.sqlite"
        snapshot.touch(mode=0o600, exist_ok=False)
        with (
            closing(
                sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
            ) as source,
            closing(sqlite3.connect(snapshot)) as dest,
        ):
            source.backup(dest)
        _validate(snapshot)
        _pack(snapshot, archive, password)
        check = Path(work) / "check.sqlite"
        _unpack(archive, check, password)
        if _digest(snapshot) != _digest(check):
            raise ValueError("Cópia divergente")
    return archive


def restore_backup(database: Path, archive: Path, password: str) -> Path | None:
    """Requires exclusive application ownership and all connections closed."""
    with TemporaryDirectory(dir=database.parent) as work:
        candidate = Path(work) / "restore.sqlite"
        _unpack(archive, candidate, password)
        if database.is_symlink() or any(
            Path(str(database) + suffix).exists()
            for suffix in ("-journal", "-wal", "-shm")
        ):
            raise ValueError("Verifique o banco local antes de restaurar")
        previous = None
        if database.exists():
            previous = create_backup(database, database.parent, password, "anterior")
        os.replace(candidate, database)
        return previous
