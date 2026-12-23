"""Independent header checks and manual PDF splitting."""

import sqlite3
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QPointF, Qt, QThread, Signal
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from prontuarios.application.documents import CheckResult, PdfError, SplitRequest
from prontuarios.infrastructure.ocr import check_patients
from prontuarios.infrastructure.pdf import ORIGINALS, discover_pdfs, split_pdf
from prontuarios.infrastructure.storage import LocalStore, open_store
from prontuarios.presentation.jobs import Original
from prontuarios.presentation.widgets import Table, button, label, panel


class HeaderCheck(QThread):
    item = Signal(object)
    total = Signal(int)

    def __init__(self, database: Path, paths: list[Path]):
        super().__init__()
        self.database = database
        self.paths = paths
        self.failed = True
        self.stopped = False

    def run(self) -> None:
        try:
            entries = []
            for entry in discover_pdfs(self.paths):
                if self.stopped:
                    return
                entries.append(entry)
            self.total.emit(len(entries))
            with open_store(self.database) as store:
                for entry in entries:
                    if self.stopped:
                        return
                    if isinstance(entry, PdfError):
                        self.item.emit(entry)
                        continue
                    try:
                        pdf = store.read_document(entry)
                        if isinstance(pdf, PdfError):
                            self.item.emit(pdf)
                            continue
                        starts = check_patients(pdf)
                        result = CheckResult(
                            entry, pdf.sha256, pdf.creation_date, pdf.page_count, starts
                        )
                        store.save_check(result)
                        self.item.emit(result)
                    except Exception:
                        self.item.emit(PdfError(entry, "Falha ao verificar o PDF."))
            self.failed = False
        except Exception:
            return


class Divide(QThread):
    def __init__(self, database: Path, result: CheckResult, request: SplitRequest):
        super().__init__()
        self.database = database
        self.result = result
        self.request = request
        self.completed = False
        self.conflict = False

    def run(self) -> None:
        try:
            with open_store(self.database) as store:
                split_pdf(
                    self.result.path,
                    self.request,
                    lambda parts: store.register_split(parts, self.result),
                )
            self.completed = True
        except FileExistsError:
            self.conflict = True
        except Exception:
            return


class MixedRecords(QWidget):
    busy = Signal(bool)
    shutdown_requested = Signal(str)

    def __init__(self, store: LocalStore):
        super().__init__()
        self.store = store
        self.database = store.database_path
        self.job: HeaderCheck | Divide | Original | None = None
        self.results: list[CheckResult | PdfError] = []
        self.resolved: dict[int, str] = {}
        self.total = 0
        self.alerts = 0
        self.errors = 0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label("Prontuários misturados", "subheading"))
        layout.addWidget(
            label(
                "Verifique mudanças de paciente entre páginas. "
                "O original só é movido ao confirmar a divisão."
            )
        )
        controls = QHBoxLayout()
        self.files = button("Selecionar PDFs", True)
        self.folder = button("Selecionar pasta")
        self.saved = button("Alertas salvos")
        self.saved.clicked.connect(self.show_alerts)
        self.stop = button("Interromper")
        self.stop.setEnabled(False)
        self.files.clicked.connect(self.choose_files)
        self.folder.clicked.connect(self.choose_folder)
        self.stop.clicked.connect(self.interrupt)
        controls.addWidget(self.files)
        controls.addWidget(self.folder)
        controls.addWidget(self.saved)
        controls.addStretch()
        controls.addWidget(self.stop)
        layout.addLayout(controls)
        self.shutdown = QCheckBox("Desligar o computador ao terminar a verificação")
        self.shutdown.setEnabled(sys.platform == "win32")
        self.shutdown.setToolTip(
            "Somente Windows. Inclui verificações com alertas. "
            "Você terá 30 segundos para cancelar o desligamento."
        )
        layout.addWidget(self.shutdown)
        self.summary = label("Nenhum PDF selecionado.")
        layout.addWidget(self.summary)
        panes = QSplitter(Qt.Orientation.Vertical)
        layout.addWidget(panes, 1)
        self.table = Table(["Arquivo", "Páginas", "Resultado"])
        self.table.currentCellChanged.connect(self.row_changed)
        self.table.cellDoubleClicked.connect(self.show_selected)
        panes.addWidget(self.table)
        review = QWidget()
        area = QHBoxLayout(review)
        area.setContentsMargins(0, 6, 0, 0)
        panes.addWidget(review)
        panes.setChildrenCollapsible(False)
        panes.setSizes([160, 330])
        self.document = QPdfDocument(self)
        self.buffer = QBuffer(self)
        self.viewer = QPdfView()
        self.viewer.setDocument(self.document)
        self.viewer.setPageMode(QPdfView.PageMode.MultiPage)
        self.viewer.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        area.addWidget(self.viewer, 2)
        card, actions = panel()
        actions.setContentsMargins(12, 10, 12, 10)
        actions.setSpacing(6)
        self.notice = label("Duplo clique abre o PDF.")
        self.notice.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        actions.addWidget(self.notice)
        self.pages = QComboBox()
        self.pages.activated.connect(self.jump)
        actions.addWidget(self.pages)
        actions.addWidget(label("Inícios dos novos prontuários"))
        self.cuts = QLineEdit()
        self.cuts.setPlaceholderText("Ex.: 3, 8")
        actions.addWidget(self.cuts)
        self.divide = button("Confirmar cortes e dividir", True)
        self.dismiss = button("Descartar alerta")
        self.divide.clicked.connect(self.split)
        self.dismiss.clicked.connect(self.dismiss_alert)
        actions.addWidget(self.divide)
        actions.addWidget(self.dismiss)
        actions.addStretch()
        area.addWidget(card, 1)
        self.reset_view()

    def set_available(self, enabled: bool) -> None:
        for widget in (
            self.files,
            self.folder,
            self.saved,
            self.table,
            self.divide,
            self.dismiss,
            self.cuts,
            self.pages,
        ):
            widget.setEnabled(enabled)
        ready = enabled and self.document.status() == QPdfDocument.Status.Ready
        self.divide.setEnabled(ready and self.document.pageCount() >= 3)
        self.cuts.setEnabled(self.divide.isEnabled())
        self.dismiss.setEnabled(ready and self.pages.count() > 0)
        self.pages.setEnabled(self.dismiss.isEnabled())

    def reset_view(self) -> None:
        self.document.close()
        self.buffer.close()
        self.buffer.setData(b"")
        self.pages.clear()
        self.cuts.clear()
        self.set_available(True)

    def choose_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Verificar PDFs", "", "PDF (*.pdf *.PDF)"
        )
        if paths:
            self.start([Path(path) for path in paths])

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Verificar pasta e subpastas")
        if folder:
            self.start([Path(folder)])

    def clear_results(self) -> None:
        self.table.setRowCount(0)
        self.results.clear()
        self.resolved.clear()
        self.reset_view()
        self.total = self.alerts = self.errors = 0

    def show_alerts(self) -> None:
        try:
            alerts = self.store.mixed_alerts()
        except (sqlite3.Error, ValueError):
            self.summary.setText("Falha ao consultar os alertas.")
            return
        self.clear_results()
        self.total = len(alerts)
        for result in alerts:
            self.append(result)
        self.summary.setText(f"Alertas salvos · {self.total}")
        self.notice.setText("Duplo clique abre o PDF.")

    def start(self, paths: list[Path]) -> None:
        if not self.files.isEnabled():
            return
        self.clear_results()
        self.summary.setText("Localizando PDFs…")
        self.notice.setText("Duplo clique abre o PDF.")
        job = HeaderCheck(self.database, paths)
        job.item.connect(self.append)
        job.total.connect(self.set_total)
        self.stop.setEnabled(True)
        self.launch(job)

    def launch(self, job: HeaderCheck | Original | Divide) -> None:
        self.job = job
        self.busy.emit(True)
        job.finished.connect(self.finished)
        job.start()

    def interrupt(self) -> None:
        if isinstance(self.job, HeaderCheck):
            self.job.stopped = True
            self.stop.setEnabled(False)
            self.summary.setText("Interrompendo após o PDF atual…")

    def set_total(self, total: int) -> None:
        self.total = total
        self.update_summary()

    def update_summary(self, prefix: str = "") -> None:
        self.summary.setText(
            f"{prefix}Verificados {len(self.results)} de {self.total} · "
            f"Com alerta {self.alerts} · Falhas {self.errors}"
        )

    def append(self, result: CheckResult | PdfError) -> None:
        self.results.append(result)
        if isinstance(result, PdfError):
            text = result.reason
            pages = "—"
            self.errors += 1
        else:
            pages = str(result.pages)
            text = "Nenhuma mudança detectada"
            if result.starts:
                self.alerts += 1
                text = "Conferir páginas " + ", ".join(map(str, result.starts))
        self.table.append_row([result.path.name, pages, text])
        cell = self.table.item(len(self.results) - 1, 0)
        assert cell
        cell.setToolTip(str(result.path))
        self.update_summary()

    def row_changed(
        self, row: int, column: int, previous: int, old_column: int
    ) -> None:
        if row != previous and not self.job:
            self.reset_view()
            self.notice.setText("Duplo clique abre o PDF.")

    def show_selected(self) -> None:
        if self.job:
            return
        self.reset_view()
        index = self.table.currentRow()
        if index < 0:
            return
        if index in self.resolved:
            self.notice.setText(self.resolved[index])
            return
        result = self.results[index]
        if isinstance(result, PdfError):
            self.notice.setText(result.reason)
            return
        self.notice.setText("Conferindo o PDF original…")
        self.launch(Original(result.path, result.digest))

    def finished(self) -> None:
        job = self.job
        assert job
        self.job = None
        job.deleteLater()
        self.busy.emit(False)
        if isinstance(job, HeaderCheck):
            requested = self.shutdown.isChecked()
            self.shutdown.setChecked(False)
            self.stop.setEnabled(False)
            if job.stopped:
                self.update_summary("Interrompido · ")
            elif job.failed:
                self.update_summary("Verificação incompleta · ")
            elif not self.results:
                self.summary.setText("Nenhum PDF encontrado.")
            elif requested:
                if self.errors or len(self.results) != self.total:
                    self.update_summary("Desligamento cancelado · ")
                else:
                    self.shutdown_requested.emit("Verificação concluída.")
            return
        if isinstance(job, Divide):
            if job.completed:
                self.resolve(
                    "Dividido",
                    f"Partes na pasta de origem. Original em {ORIGINALS}.",
                )
            elif job.conflict:
                self.notice.setText(
                    "Nome já existente. Confira a origem e a subpasta de originais."
                )
            else:
                self.notice.setText(
                    "Falha na divisão. Confira o original e as partes antes de repetir."
                )
            return
        if job.content is None:
            self.notice.setText("PDF ausente ou alterado. Verifique novamente.")
            self.dismiss.setEnabled(True)
            return
        self.buffer.setData(job.content)
        self.buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        self.document.load(self.buffer)
        if self.document.status() != QPdfDocument.Status.Ready:
            self.notice.setText("PDF indisponível.")
            return
        result = self.results[self.table.currentRow()]
        assert isinstance(result, CheckResult)
        for page in result.starts:
            self.pages.addItem(f"Ir para a página {page}", page)
        self.cuts.setText(", ".join(map(str, result.starts)))
        self.notice.setText(
            "Confira os cortes e a última folha."
            if result.starts
            else "Nenhuma mudança detectada."
        )
        self.set_available(True)
        self.jump(0)

    def jump(self, index: int) -> None:
        page = self.pages.itemData(index)
        if page:
            self.viewer.pageNavigator().jump(page - 1, QPointF(), 0)

    def resolve(self, status: str, message: str) -> None:
        index = self.table.currentRow()
        cell = self.table.item(index, 2)
        assert cell
        cell.setText(status)
        cell.setToolTip(message)
        self.resolved[index] = message
        result = self.results[index]
        if isinstance(result, CheckResult) and result.starts:
            self.alerts -= 1
        self.update_summary()
        self.reset_view()
        self.notice.setText(message)

    def dismiss_alert(self) -> None:
        result = self.results[self.table.currentRow()]
        assert isinstance(result, CheckResult)
        try:
            self.store.dismiss_check(result)
        except sqlite3.Error:
            self.notice.setText("Não foi possível descartar o alerta.")
            return
        self.resolve("Descartado", "Alerta descartado. O PDF permanece na origem.")

    def split(self) -> None:
        result = self.results[self.table.currentRow()]
        assert isinstance(result, CheckResult)
        try:
            starts = tuple(int(n.strip()) for n in self.cuts.text().split(","))
            request = SplitRequest(result.digest, starts)
            request.ranges(result.pages)
        except ValueError:
            self.notice.setText("Use páginas crescentes entre a segunda e a penúltima.")
            return
        answer = QMessageBox.question(
            self,
            "Confirmar divisão",
            f"Iniciar novos prontuários nas páginas {', '.join(map(str, starts))}?\n"
            "Confira se a última página identifica apenas o digitalizador. "
            "Ela será incluída em cada parte.\n"
            "As partes ficarão na pasta de origem. "
            f"O original será movido para a subpasta {ORIGINALS}.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.notice.setText("Dividindo PDF…")
            self.launch(Divide(self.database, result, request))
