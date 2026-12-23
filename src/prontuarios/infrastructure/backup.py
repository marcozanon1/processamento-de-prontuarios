"""Consistent SQLite snapshots and offline recovery. Never open document paths."""

import hashlib
import hmac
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

from prontuarios.infrastructure.schema import SCHEMA, SCHEMA_V1, SCHEMA_V2, SCHEMA_V3

LEGACY = b"PRONTUARIOS-1\n"
MAGIC = b"PRONTUARIOS-2\n"
KEY_FILE = "same-backup.key"
OBJECTS = """SELECT type, name, sql FROM sqlite_schema
             WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"""


def _validate(path: Path) -> None:
    with (
        closing(sqlite3.connect(":memory:")) as reference,
        closing(
            sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
        ) as db,
    ):
        version = db.execute("PRAGMA user_version").fetchone()[0]
        schemas = {1: SCHEMA_V1, 2: SCHEMA_V2, 3: SCHEMA_V3, 4: SCHEMA}
        if version not in schemas:
            raise ValueError("Versão de backup incompatível")
        reference.executescript(schemas[version])
        db.execute("PRAGMA trusted_schema=OFF")
        if (
            db.execute(OBJECTS).fetchall() != reference.execute(OBJECTS).fetchall()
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


def _local_key(folder: Path, *, create: bool = False) -> bytes:
    path = folder / KEY_FILE
    if create and not path.exists():
        with open(
            path, "xb", opener=lambda name, flags: os.open(name, flags, 0o600)
        ) as output:
            output.write(os.urandom(32))
            output.flush()
            os.fsync(output.fileno())
    with path.open("rb") as source:
        key = source.read(33)
    if len(key) != 32:
        raise ValueError("Chave de backup inválida")
    return key


def needs_password(archive: Path) -> bool:
    with archive.open("rb") as source:
        return source.read(len(LEGACY)) == LEGACY


def _pack(snapshot: Path, archive: Path, master: bytes) -> None:
    salt, nonce = os.urandom(16), os.urandom(12)
    header = MAGIC + salt + nonce
    key = hmac.digest(master, salt, "sha256")
    cipher = Cipher(algorithms.AES256(key), modes.GCM(nonce))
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


def _unpack(archive: Path, target: Path, local_folder: Path, password: str) -> None:
    with archive.open("rb") as source:
        header = source.read(len(MAGIC) + 28)
        if len(header) != len(MAGIC) + 28:
            raise ValueError("Formato de backup desconhecido")
        salt = header[-28:-12]
        if header.startswith(LEGACY):
            key = _key(password, salt)
        elif header.startswith(MAGIC):
            key = hmac.digest(_local_key(local_folder), salt, "sha256")
        else:
            raise ValueError("Formato de backup desconhecido")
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
                raise ValueError("Chave inválida ou backup alterado") from None
            output.flush()
            os.fsync(output.fileno())
    # Never pass unauthenticated plaintext to SQLite.
    _validate(target)


def verify_backup(archive: Path, local_folder: Path, password: str = "") -> None:
    with TemporaryDirectory(dir=local_folder) as folder:
        _unpack(archive, Path(folder) / "check.sqlite", local_folder, password)


def create_backup(
    database: Path,
    folder: Path,
    *,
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
        _pack(snapshot, archive, _local_key(database.parent, create=True))
        check = Path(work) / "check.sqlite"
        _unpack(archive, check, database.parent, "")
        if _digest(snapshot) != _digest(check):
            raise ValueError("Cópia divergente")
    return archive


def restore_backup(database: Path, archive: Path, password: str = "") -> Path | None:
    """Requires exclusive application ownership and all connections closed."""
    with TemporaryDirectory(dir=database.parent) as work:
        candidate = Path(work) / "restore.sqlite"
        _unpack(archive, candidate, database.parent, password)
        if database.is_symlink() or any(
            Path(str(database) + suffix).exists()
            for suffix in ("-journal", "-wal", "-shm")
        ):
            raise ValueError("Verifique o banco local antes de restaurar")
        previous = None
        if database.exists():
            previous = create_backup(database, database.parent, kind="anterior")
        os.replace(candidate, database)
        return previous
