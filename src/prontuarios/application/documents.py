from dataclasses import dataclass
from datetime import date
from enum import StrEnum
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
