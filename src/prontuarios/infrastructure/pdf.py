import os
import subprocess
import sys
from collections.abc import Callable, Iterable, Iterator
from contextlib import closing
from datetime import date
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import pypdfium2 as pdfium  # type: ignore[import-untyped]

from prontuarios.application.documents import PageImage as PageImage
from prontuarios.application.documents import Part, SplitRequest, TransferStatus
from prontuarios.application.documents import PdfError as PdfError
from prontuarios.application.documents import PdfReading as PdfReading
from prontuarios.infrastructure.transfer import _publish, move_verified

ORIGINALS = "Originais SAME"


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
        path, sha256(content).hexdigest(), count, first, last, creation_date, content
    )


def discover_pdfs(paths: Iterable[Path]) -> Iterator[Path | PdfError]:
    """Read selected files and folders one PDF at a time."""
    for path in paths:
        if path.is_dir():
            if path.name == "incompleto" and path.parent.name.startswith("partes-"):
                continue
            try:
                children = sorted(path.iterdir())
            except OSError:
                yield PdfError(path, "Falha ao listar a pasta.")
                continue
            yield from discover_pdfs(
                child
                for child in children
                if child.name.casefold() != ORIGINALS.casefold()
                and not child.is_symlink()
                and not child.is_junction()
            )
        elif path.suffix.lower() == ".pdf":
            yield path


def read_selection(paths: Iterable[Path]) -> Iterator[PdfReading | PdfError]:
    for item in discover_pdfs(paths):
        yield read_pdf(item) if isinstance(item, Path) else item


def following_headers(pdf: PdfReading) -> Iterator[PageImage]:
    """Render only the top third, one intermediate page at a time."""
    if pdf.page_count > 2:
        with pdfium.PdfDocument(pdf.content) as document:
            for index in range(1, pdf.page_count - 1):
                with closing(document[index]) as page:
                    crop = (0, 2 * page.get_height() / 3, 0, 0)
                    with closing(
                        page.render(scale=2, crop=crop, rev_byteorder=True)
                    ) as bitmap:
                        yield PageImage(
                            bitmap.width, bitmap.height, bytes(bitmap.buffer)
                        )
    if pdf.page_count > 1:
        last = pdf.last_page
        height = last.height // 3
        yield PageImage(last.width, height, last.rgb[: height * last.width * 3])


def split_pdf(
    path: Path, request: SplitRequest, register: Callable[[list[Part]], None]
) -> list[Part]:
    """Verify every part and the archived original before removing the source."""
    content = path.read_bytes()
    if sha256(content).hexdigest() != request.digest:
        raise ValueError("PDF alterado desde a revisão")
    archive = path.parent / ORIGINALS
    if archive.is_symlink() or archive.is_junction():
        raise OSError("Pasta de originais inválida")
    destination = archive / path.name
    parts: list[Part] = []
    with (
        TemporaryDirectory(dir=path.parent) as temporary,
        pdfium.PdfDocument(content) as document,
    ):
        count = len(document)
        ranges = request.ranges(count)
        staging = Path(temporary)
        targets = [
            path.with_name(f"{path.stem}-parte-{number:03}.pdf")
            for number in range(1, len(ranges) + 1)
        ]
        if any(os.path.lexists(target) for target in [destination, *targets]):
            raise FileExistsError("Nome já existente")
        for number, pages in enumerate(ranges, 1):
            with pdfium.PdfDocument.new() as part:
                part.import_pages(document, pages=[*pages, count - 1])
                output = BytesIO()
                part.save(output)
            target = staging / f"{number}.tmp"
            digest = sha256(output.getbuffer()).hexdigest()
            with target.open("xb") as stream:
                stream.write(output.getbuffer())
                stream.flush()
                os.fsync(stream.fileno())
            saved = target.read_bytes()
            if sha256(saved).hexdigest() != digest:
                raise OSError("Falha ao verificar a parte")
            with pdfium.PdfDocument(saved) as check:
                if len(check) != len(pages) + 1:
                    raise ValueError("Falha ao copiar as páginas")
                parts.append(Part(targets[number - 1], digest, len(check)))

        def publish_parts() -> None:
            for number, item in enumerate(parts, 1):
                _publish(staging / f"{number}.tmp", item.path)
            register(parts)

        status = move_verified(
            path, destination, request.digest, on_verified=publish_parts
        )
        if status != TransferStatus.MOVED:
            raise OSError(status.value)
    return parts
