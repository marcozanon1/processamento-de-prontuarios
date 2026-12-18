import os
import subprocess
import sys
from collections.abc import Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from pathlib import Path

import pypdfium2 as pdfium  # type: ignore[import-untyped]


@dataclass(frozen=True)
class PageImage:
    width: int
    height: int
    rgb: bytes


@dataclass(frozen=True)
class PdfReading:
    path: Path
    sha256: str
    page_count: int
    first_page: PageImage
    last_page: PageImage
    creation_date: date | None = None


@dataclass(frozen=True)
class PdfError:
    path: Path
    reason: str


def _render(document: pdfium.PdfDocument, index: int) -> PageImage:
    with closing(document[index]) as page:
        with closing(page.render(scale=2, rev_byteorder=True)) as bitmap:
            return PageImage(bitmap.width, bitmap.height, bytes(bitmap.buffer))


def _creation_date(fd: int) -> date | None:
    """Read creation time from the open source file in the workstation's timezone."""
    try:
        timestamp = getattr(os.fstat(fd), "st_birthtime", None)
        if timestamp is None and sys.platform == "linux":
            # Linux fstat lacks birth time. GNU stat can query it on the same fd.
            timestamp = int(
                subprocess.check_output(
                    ["stat", "-c", "%W", "-"],
                    stdin=fd,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
            )
        return date.fromtimestamp(timestamp) if timestamp else None
    except (OSError, ValueError, OverflowError, subprocess.SubprocessError):
        return None


def read_pdf(path: Path) -> PdfReading | PdfError:
    """Hash and render the same in-memory snapshot without modifying the source."""
    try:
        with path.open("rb") as source:
            creation_date = _creation_date(source.fileno())
            content = source.read()
    except OSError:
        return PdfError(path, "Falha ao acessar o arquivo.")

    try:
        with pdfium.PdfDocument(content) as document:
            count = len(document)
            if not count:
                return PdfError(path, "PDF sem páginas.")
            first = _render(document, 0)
            last = first if count == 1 else _render(document, count - 1)
    except (pdfium.PdfiumError, ValueError, OverflowError):
        return PdfError(path, "Não foi possível abrir ou renderizar o PDF.")

    return PdfReading(
        path, sha256(content).hexdigest(), count, first, last, creation_date
    )


def read_selection(paths: Iterable[Path]) -> Iterator[PdfReading | PdfError]:
    """Read selected files and folders one PDF at a time."""
    for path in paths:
        if path.is_dir():
            try:
                children = sorted(path.iterdir())
            except OSError:
                yield PdfError(path, "Falha ao listar a pasta.")
                continue
            yield from read_selection(
                child
                for child in children
                if not child.is_symlink() and not child.is_junction()
            )
        elif path.suffix.lower() == ".pdf":
            yield read_pdf(path)
