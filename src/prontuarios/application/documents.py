from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from itertools import pairwise
from pathlib import Path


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
    content: bytes = field(default=b"", repr=False, compare=False)


@dataclass(frozen=True)
class PdfError:
    path: Path
    reason: str


class TransferStatus(StrEnum):
    MOVED = "Movido"
    SUPERSEDED = "Registro anterior substituído"
    REPLACED = "Registro atualizado"
    SAME_FILE = "Origem e destino coincidem"
    CONFLICT = "Nome já existente no destino"
    INVALID_NAME = "Nome de arquivo inválido ou longo demais"
    SOURCE_CHANGED = "Origem alterada ou incompatível"
    INTEGRITY_ERROR = "Falha ao verificar a cópia temporária"
    IO_ERROR = "Falha de acesso ou cópia"
    CHECK_DESTINATION = "Conferir destino e origem antes de repetir a operação"


@dataclass(frozen=True, repr=False)
class SplitRequest:
    digest: str
    starts: tuple[int, ...]

    def ranges(self, count: int) -> list[range]:
        """Zero-based clinical ranges, excluding the shared operator page."""
        if not self.starts or any(not 1 < n < count for n in self.starts):
            raise ValueError("Corte fora das páginas clínicas")
        bounds = (0, *(n - 1 for n in self.starts), count - 1)
        parts = [range(a, b) for a, b in pairwise(bounds)]
        if not all(parts):
            raise ValueError("Cortes repetidos ou fora de ordem")
        return parts


@dataclass(frozen=True, repr=False)
class Part:
    path: Path
    sha256: str
    pages: int


@dataclass(frozen=True, repr=False)
class CheckResult:
    path: Path
    digest: str
    scanned: date | None
    pages: int
    starts: tuple[int, ...]
