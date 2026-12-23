import os
import shutil
import stat
from collections.abc import Callable
from hashlib import file_digest
from pathlib import Path
from tempfile import NamedTemporaryFile

from prontuarios.application.documents import PdfReading
from prontuarios.application.documents import TransferStatus as TransferStatus
from prontuarios.application.filing import destination_path
from prontuarios.application.lookup import Encounter


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _unchanged(path: Path, before: os.stat_result) -> bool:
    current = path.lstat()
    return (
        os.path.samestat(before, current)
        and before.st_size == current.st_size
        and before.st_mtime_ns == current.st_mtime_ns
    )


def matches_archive(path: Path, digest: str) -> bool:
    original = path.lstat()
    return (
        stat.S_ISREG(original.st_mode)
        and _digest(path) == digest
        and _unchanged(path, original)
    )


def _publish(temporary: Path, destination: Path) -> None:
    # Both operations fail if another writer has already claimed this name.
    if os.name == "nt":
        temporary.rename(destination)
    else:
        os.link(temporary, destination)


def move_pdf(
    pdf: PdfReading,
    encounter: Encounter,
    root: Path,
    *,
    number: int = 1,
    on_verified: Callable[[], None] | None = None,
) -> TransferStatus:
    """Transfer one validated PDF. Never retry or replace a published file."""
    try:
        destination = destination_path(encounter, root, number=number)
    except ValueError:
        return TransferStatus.INVALID_NAME

    return move_verified(pdf.path, destination, pdf.sha256, on_verified=on_verified)


def move_verified(
    source: Path,
    destination: Path,
    digest: str,
    *,
    on_verified: Callable[[], None] | None,
) -> TransferStatus:
    """Publish a verified copy and commit local confirmation before removal."""
    temporary: Path | None = None
    failure = TransferStatus.IO_ERROR
    try:
        original = source.lstat()
        if not stat.S_ISREG(original.st_mode):
            return TransferStatus.SOURCE_CHANGED
        if destination.exists():
            if source.samefile(destination):
                return TransferStatus.SAME_FILE
            return TransferStatus.CONFLICT

        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            with (
                source.open("rb") as incoming,
                NamedTemporaryFile(
                    dir=destination.parent, suffix=".tmp", delete=False
                ) as outgoing,
            ):
                temporary = Path(outgoing.name)
                shutil.copyfileobj(incoming, outgoing)
                outgoing.flush()
                os.fsync(outgoing.fileno())

            if _digest(temporary) != digest:
                if _digest(source) != digest:
                    return TransferStatus.SOURCE_CHANGED
                return TransferStatus.INTEGRITY_ERROR

            if not _unchanged(source, original):
                return TransferStatus.SOURCE_CHANGED

            failure = TransferStatus.CHECK_DESTINATION
            try:
                _publish(temporary, destination)
            except FileExistsError:
                return TransferStatus.CONFLICT
            if os.name == "nt":
                temporary = None  # rename consumed the temporary name
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

        # After publication a failure can leave both copies. Never delete the
        # destination as compensation, since another writer may have replaced it.
        published = destination.lstat()
        if not stat.S_ISREG(published.st_mode) or _digest(destination) != digest:
            return TransferStatus.CHECK_DESTINATION
        if on_verified is not None:
            on_verified()
        if (
            _digest(source) != digest
            or not _unchanged(destination, published)
            or not _unchanged(source, original)
        ):
            return TransferStatus.CHECK_DESTINATION
        source.unlink()
        return TransferStatus.MOVED
    except OSError:
        return failure


def inspect_transfer(
    source: Path, destination: Path, digest: str, verified: bool
) -> TransferStatus:
    """A missing source is conclusive only when its parent is accessible."""

    def matches(path: Path) -> bool | None:
        try:
            info = path.lstat()
        except FileNotFoundError:
            if path == source:
                path.parent.stat()
            return None
        return (
            stat.S_ISREG(info.st_mode)
            and _digest(path) == digest
            and _unchanged(path, info)
        )

    try:
        original = matches(source)
        published = matches(destination)
    except OSError:
        return TransferStatus.CHECK_DESTINATION
    if verified and published and original is None:
        return TransferStatus.MOVED
    if original and published is None:
        return TransferStatus.IO_ERROR
    return TransferStatus.CHECK_DESTINATION
