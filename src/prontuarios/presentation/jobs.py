from contextlib import nullcontext
from pathlib import Path
from threading import Event

from PySide6.QtCore import QThread, Signal

from prontuarios.application.batch import BatchProcessor, Review
from prontuarios.application.documents import PdfReading
from prontuarios.domain.ocr import Extraction, Template
from prontuarios.infrastructure.firebird import (
    ConnectionIssue,
    FirebirdSource,
    FirebirdUnavailable,
)
from prontuarios.infrastructure.ocr import OcrError, extract
from prontuarios.infrastructure.pdf import PdfError, discover_pdfs, read_pdf
from prontuarios.infrastructure.storage import open_store

FIELD_NAMES = {
    "layout": "modelo",
    "medical_record": "prontuário",
    "registration": "registro",
    "operator": "digitalizador",
}


CONNECTION_ERRORS = {
    ConnectionIssue.AUTHENTICATION: (
        "Falha de autenticação. Confira o usuário e a senha."
    ),
    ConnectionIssue.SERVER: (
        "Endereço inválido ou desconhecido. Confira o servidor e a porta."
    ),
    ConnectionIssue.NETWORK: (
        "Falha de comunicação. Confira a rede, a porta e o serviço Firebird."
    ),
    ConnectionIssue.TIMEOUT: "Tempo de conexão esgotado. Confira a rede e o servidor.",
    ConnectionIssue.DATABASE: (
        "Não foi possível abrir o banco. Confira o nome do banco e sua disponibilidade."
    ),
    ConnectionIssue.PERMISSION: (
        "Acesso negado. Peça à TI para conferir as permissões de leitura."
    ),
    ConnectionIssue.CHARSET: (
        "Codificação inválida ou indisponível. Confira o campo Codificação."
    ),
    ConnectionIssue.CLIENT: (
        "Falha ao carregar o cliente Firebird. Confira a instalação do programa."
    ),
    ConnectionIssue.PROTOCOL: (
        "Conexão rejeitada. Confira a versão do servidor e do cliente Firebird."
    ),
    ConnectionIssue.UNKNOWN: (
        "Falha de conexão sem causa identificada. Confira os dados ou contate a TI."
    ),
}


class ConnectionTest(QThread):
    result = Signal(str)

    def __init__(self, source: FirebirdSource):
        super().__init__()
        self.source = source

    def run(self) -> None:
        try:
            self.source.check_connection()
        except FirebirdUnavailable as error:
            self.result.emit(CONNECTION_ERRORS[error.issue])
        except Exception:
            # Native driver diagnostics may contain connection details.
            self.result.emit(CONNECTION_ERRORS[ConnectionIssue.UNKNOWN])
        else:
            self.result.emit("")


class PausableJob(QThread):
    paused = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._ready = Event()
        self.cancelled = False
        self._ready.set()

    def pause(self) -> None:
        self._ready.clear()

    def resume(self) -> None:
        self._ready.set()

    def cancel(self) -> None:
        self.cancelled = True
        self.resume()

    def checkpoint(self) -> bool:
        if not self._ready.is_set():
            self.paused.emit()
            self._ready.wait()
        return self.cancelled


class Preview(PausableJob):
    total = Signal(int)
    item = Signal(object)
    failed = Signal()

    def __init__(
        self,
        paths: list[Path],
        template: Template | None = None,
        database: Path | None = None,
    ):
        super().__init__()
        self.database = database
        self.paths = paths
        self.template = template
        self.entries: list[Path | PdfError] = []
        self.hashes: dict[Path, str] = {}
        self.readings: dict[Path, Extraction] = {}

    def run(self) -> None:
        try:
            entries = []
            for entry in discover_pdfs(self.paths):
                if self.checkpoint():
                    return
                entries.append(entry)
            self.total.emit(len(entries))
            with open_store(self.database) if self.database else nullcontext() as store:
                read = store.read_document if store else read_pdf
                for entry in entries:
                    if self.checkpoint():
                        break
                    path = entry if isinstance(entry, Path) else entry.path
                    try:
                        row = self.inspect_pdf(
                            read(entry) if isinstance(entry, Path) else entry
                        )
                    except OcrError:
                        row = [
                            path.name,
                            "Falha no OCR. Confira o Tesseract e o idioma.",
                        ]
                    except Exception:
                        row = [path.name, "Erro ao analisar o arquivo"]
                    self.entries.append(
                        entry if path in self.hashes else PdfError(path, row[1])
                    )
                    self.item.emit(row)
        except Exception:
            self.failed.emit()

    def inspect_pdf(self, pdf: PdfReading | PdfError) -> list[str]:
        if isinstance(pdf, PdfError):
            return [pdf.path.name, pdf.reason]
        self.hashes[pdf.path] = pdf.sha256
        data = extract(pdf, manual_template=self.template)
        self.readings[pdf.path] = data
        fields = ", ".join(FIELD_NAMES[key] for key in data.review_fields)
        return [
            pdf.path.name,
            f"Revisar {fields}" if fields else "Leitura concluída",
            data.template.title if data.template else "—",
            data.medical_record.text if data.medical_record else "—",
            data.registration.text if data.registration else "—",
            data.operator.text if data.operator else "—",
            data.scan_date.strftime("%d/%m/%Y") if data.scan_date else "Indisponível",
            str(pdf.page_count),
        ]


class Original(QThread):
    """Read the exact snapshot represented by a pending history entry."""

    def __init__(self, path: Path, digest: str) -> None:
        super().__init__()
        self.path = path
        self.digest = digest
        self.content: bytes | None = None

    def run(self) -> None:
        from hashlib import sha256

        try:
            data = self.path.read_bytes()
        except OSError:
            return
        if sha256(data).hexdigest() == self.digest:
            self.content = data


class BatchJob(PausableJob):
    replacement_requested = Signal(int)
    updated = Signal(object)
    failed = Signal()

    def __init__(
        self,
        database: Path,
        source: FirebirdSource | None = None,
        root: Path | None = None,
        entries: list[Path | PdfError] | None = None,
        hashes: dict[Path, str] | None = None,
        template: Template | None = None,
        review: Review | None = None,
        readings: dict[Path, Extraction] | None = None,
    ) -> None:
        super().__init__()
        self.database = database
        self.source = source
        self.root = root
        self.entries = entries or []
        self.hashes = hashes
        self.template = template
        self.review = review
        self.readings = readings or {}
        self.error = False
        self.replacement_allowed = False

    def _confirm_replace(self, index: int) -> bool:
        self.replacement_allowed = False
        self.replacement_requested.emit(index)
        return self.replacement_allowed and not self.cancelled

    def _recognize(self, pdf: PdfReading, template: Template | None) -> Extraction:
        if not self.review and self.hashes and self.hashes.get(pdf.path) == pdf.sha256:
            cached = self.readings.get(pdf.path)
            if cached is not None:
                return cached
        return extract(pdf, manual_template=template)

    def run(self) -> None:
        try:
            with open_store(self.database) as store:
                store.reconcile()
                if self.source and self.root:
                    processor = BatchProcessor(
                        store,
                        self.source,
                        store.read_document,
                        self._recognize,
                    )
                    processor.run(
                        self.entries,
                        self.root,
                        template=self.template,
                        review=self.review,
                        expected=self.hashes,
                        stop=self.checkpoint,
                        notify=self.updated.emit,
                        confirm_replace=self._confirm_replace,
                    )
        except Exception:
            self.error = True
            self.failed.emit()
