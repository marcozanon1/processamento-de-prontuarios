import sqlite3
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path
from weakref import proxy

from PySide6.QtCore import QBuffer, QIODevice, Qt, QTimer, Slot
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from prontuarios.application.batch import Review, Update
from prontuarios.application.documents import PdfError
from prontuarios.domain.ocr import Extraction
from prontuarios.domain.templates import TEMPLATES
from prontuarios.infrastructure.connection_file import ConnectionFile
from prontuarios.infrastructure.firebird import FirebirdSource
from prontuarios.infrastructure.power import shutdown_windows
from prontuarios.infrastructure.storage import LocalStore
from prontuarios.infrastructure.transfer import TransferStatus
from prontuarios.presentation.backups import BackupPanel
from prontuarios.presentation.encounters import Encounters
from prontuarios.presentation.jobs import (
    FIELD_NAMES,
    BatchJob,
    ConnectionTest,
    Original,
    Preview,
)
from prontuarios.presentation.mixed import MixedRecords
from prontuarios.presentation.reports import Reports
from prontuarios.presentation.widgets import (
    APP_NAME,
    LOGO,
    STYLE,
    Table,
    button,
    icon,
    label,
    panel,
    sidebar_logo,
)


class MainWindow(QMainWindow):
    def __init__(self, store: LocalStore, credentials: ConnectionFile | None = None):
        super().__init__()
        self.store = store
        self.credentials = credentials
        self.saved: FirebirdSource | None = None
        self.restore_request: tuple[Path, str] | None = None
        self.batch: BatchJob | None = None
        self.source: FirebirdSource | None = None
        self.entries: list[Path | PdfError] = []
        self.hashes: dict[Path, str] = {}
        self.readings: dict[Path, Extraction] = {}
        self.completed_rows: set[int] = set()
        self.moved = 0
        self.replaced = 0
        self.preview: Preview | None = None
        self.test_job: ConnectionTest | None = None
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(LOGO)))
        self.resize(1160, 740)
        self.setMinimumSize(960, 640)
        self.setStyleSheet(STYLE)
        body = QWidget()
        body.setObjectName("body")
        self.setCentralWidget(body)
        layout = QHBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        rail = QWidget()
        rail.setObjectName("rail")
        rail.setFixedWidth(224)
        menu = QVBoxLayout(rail)
        menu.setContentsMargins(14, 28, 14, 22)
        menu.setSpacing(6)
        brand = label(APP_NAME, "brand")
        brand.setWordWrap(False)
        heading = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(sidebar_logo())
        heading.setSpacing(9)
        heading.addWidget(mark)
        heading.addWidget(brand, 1)
        menu.addLayout(heading)
        menu.addSpacing(32)
        layout.addWidget(rail)
        self.pages = QStackedWidget()
        layout.addWidget(self.pages, 1)
        self.group = QButtonGroup(self)
        for index, (title, symbol, build) in enumerate(
            [
                ("Processamento", "files", self._processing),
                ("Pendências", "pending", self._pending),
                ("Histórico", "history", self._history),
                ("Relatórios", "reports", self._reports),
                ("Atendimentos", "encounters", self._encounters),
                ("Digitalizadores", "people", self._operators),
                ("Verificação", "verify", self._verification),
                ("Configurações", "settings", self._settings),
            ]
        ):
            nav = button("  " + title)
            nav.setIcon(icon(symbol))
            nav.setCheckable(True)
            self.group.addButton(nav, index)
            menu.addWidget(nav)
            page = QWidget()
            column = QVBoxLayout(page)
            column.setContentsMargins(26, 28, 32, 26)
            column.setSpacing(18)
            column.addWidget(label(title, "heading"))
            build(column)
            self.pages.addWidget(page)
        menu.addStretch()
        menu.addWidget(label("  Ambiente de desenvolvimento"))
        menu.addWidget(label("  Use apenas dados fictícios."))
        self.group.button(0).setChecked(True)
        self.group.idClicked.connect(self.pages.setCurrentIndex)
        self.refresh()
        if self.store.transfers_to_check():
            self.reconcile()

    def _verification(self, column: QVBoxLayout) -> None:
        self.mixed = MixedRecords(self.store)
        self.mixed.busy.connect(self._busy)
        self.mixed.shutdown_requested.connect(self._start_shutdown)
        column.addWidget(self.mixed)

    def _processing(self, column: QVBoxLayout) -> None:
        column.addWidget(
            label(
                "Selecione PDFs para a prévia. Processe o lote para mover os validados."
            )
        )
        card, area = panel()
        actions = QHBoxLayout()
        self.files = button("Selecionar PDFs")
        self.files.setIcon(icon("files", "#08776e"))
        self.folder = button("Selecionar pasta")
        self.folder.setIcon(icon("folder", "#08776e"))
        self.stop = button("Interromper")
        self.stop.setEnabled(False)
        self.files.clicked.connect(self.choose_files)
        self.folder.clicked.connect(self.choose_folder)
        self.stop.clicked.connect(self.interrupt)
        actions.addWidget(self.files)
        actions.addWidget(self.folder)
        actions.addStretch()
        self.process = button("Processar lote", True)
        self.process.setEnabled(False)
        self.process.clicked.connect(self.process_selection)
        actions.addWidget(self.stop)
        actions.addWidget(self.process)
        self.resume = button("Continuar", True)
        self.resume.hide()
        self.resume.clicked.connect(self._resume)
        actions.addWidget(self.resume)
        for selector in (self.files, self.folder):
            selector.setStyleSheet("padding-left: 6px; padding-right: 6px;")
        area.addLayout(actions)
        self.template = QComboBox()
        self.template.addItem("Identificação automática")
        self.template.addItems([t.title for t in TEMPLATES])
        self.template.currentIndexChanged.connect(self._template_changed)
        form = QFormLayout()
        form.addRow("Modelo da primeira página", self.template)
        area.addLayout(form)
        self.shutdown = QCheckBox("Desligar o computador ao terminar o lote")
        self.shutdown.setEnabled(sys.platform == "win32")
        self.shutdown.setToolTip(
            "Somente Windows. Aguarda 30 segundos e permite cancelar, "
            "mesmo se houver pendências para revisão."
        )
        area.addWidget(self.shutdown)
        self.countdown = QMessageBox(self)
        self.countdown.setWindowTitle("Desligar computador")
        self.countdown.setStandardButtons(QMessageBox.StandardButton.Cancel)
        self.countdown.button(QMessageBox.StandardButton.Cancel).setText(
            "Cancelar desligamento"
        )
        self.shutdown_timer = QTimer(self)
        self.shutdown_timer.setInterval(1000)
        self.shutdown_timer.timeout.connect(self._shutdown_tick)
        self.countdown.finished.connect(self.shutdown_timer.stop)
        column.addWidget(card)
        self.summary = label("Nenhum arquivo selecionado", "subheading")
        column.addWidget(self.summary)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setValue(0)
        column.addWidget(self.progress)
        self.results = Table(
            [
                "Arquivo",
                "Situação",
                "Modelo",
                "Prontuário",
                "Registro",
                "Digitalizador",
                "Criação",
                "Páginas",
                "Tipo",
                "Paciente",
                "Convênio",
                "Data clínica",
            ],
            alternate_columns=True,
        )
        self.empty, empty = panel()
        empty.addStretch()
        mark = QLabel()
        mark.setPixmap(icon("folder", "#08776e", 56).pixmap(56, 56))
        for w in [
            mark,
            label("Prévia dos documentos", "subheading"),
            label("Selecione PDFs ou uma pasta para iniciar a leitura."),
            label("A busca inclui as subpastas."),
        ]:
            w.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.addWidget(w)
        empty.addStretch()
        column.addWidget(self.empty, 1)
        column.addWidget(self.results, 1)
        self.results.hide()

    def _template_changed(self) -> None:
        self.readings.clear()
        if self.entries:
            self._set_summary("Modelo alterado. O lote será lido novamente.")

    def choose_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Selecionar PDFs", "", "PDF (*.pdf *.PDF)"
        )
        if files:
            self.start_preview([Path(f) for f in files])

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Selecionar pasta")
        if folder:
            self.start_preview([Path(folder)])

    def start_preview(self, paths: list[Path]) -> None:
        if self.preview is not None or self.batch is not None:
            return
        self.entries = []
        self.readings.clear()
        index = self.template.currentIndex()
        self.preview = Preview(
            paths, TEMPLATES[index - 1] if index else None, self.store.database_path
        )
        self.preview.total.connect(self._total)
        self.preview.item.connect(self._item)
        self.preview.failed.connect(self._failed)
        self.preview.finished.connect(self._done)
        self.results.setRowCount(0)
        self.empty.hide()
        self.results.show()
        self.progress.setRange(0, 0)
        self._set_summary("Localizando PDFs…")
        self._busy(True)
        self.preview.start()

    def _set_summary(self, text: str) -> None:
        self.summary.setText(text)
        self.pending_summary.setText(text.replace(" · ", "\n"))
        self.pending_progress.setRange(self.progress.minimum(), self.progress.maximum())
        self.pending_progress.setValue(self.progress.value())
        self.progress_panel.show()

    def _busy(self, running: bool) -> None:
        self.mixed.set_available(not running)
        for widget in (self.files, self.folder, self.template):
            widget.setEnabled(not running)
        job = self.preview or self.batch
        if running and job:
            job.paused.connect(self._paused)
        self.resume.hide()
        self.process.show()
        self.stop.setText("Interromper")
        self.stop.setEnabled(
            running and bool(self.preview or (self.batch and self.batch.entries))
        )
        self.process.setEnabled(not running and bool(self.entries))
        self.pending_editor.setEnabled(not running)
        self.recheck.setEnabled(not running)
        self.backups.recover.setEnabled(not running)
        self._update_operator_actions()

    @Slot(int)
    def _total(self, count: int) -> None:
        self.progress.setRange(0, max(1, count))
        self.progress.setValue(0)
        self._set_summary(
            f"Prévia · 0 de {count}" if count else "Nenhum PDF encontrado"
        )

    @Slot(object)
    def _item(self, row: list[str]) -> None:
        self.results.append_row(row)
        self.progress.setValue(self.results.rowCount())
        self._set_summary(
            f"Prévia · {self.results.rowCount()} de {self.progress.maximum()}"
        )

    @Slot()
    def _failed(self) -> None:
        self._set_summary("Falha ao localizar os arquivos. Verifique o acesso à pasta.")

    def interrupt(self) -> None:
        job = self.preview or self.batch
        if job:
            if not self.resume.isHidden():
                self._cancel()
                return
            self.stop.setEnabled(False)
            self._set_summary("Interrompendo após o documento atual…")
            job.pause()

    @Slot()
    def _paused(self) -> None:
        job = self.preview or self.batch
        if not job or job.cancelled or self.sender() is not job:
            return
        self.stop.setText("Encerrar")
        self.stop.setEnabled(True)
        self.process.hide()
        self.resume.show()
        if self.preview:
            text = (
                f"{self.results.rowCount()} de {self.progress.maximum()} PDFs"
                if self.progress.maximum()
                else "Localizando PDFs"
            )
            self._set_summary(f"Leitura pausada · {text}")
        else:
            self._set_summary(
                f"Lote pausado · Movidos {self.moved} de {len(job.entries)}"
            )

    def _resume(self) -> None:
        job = self.preview or self.batch
        if job:
            self.resume.hide()
            self.process.show()
            self.stop.setText("Interromper")
            self._set_summary("Continuando a leitura…")
            job.resume()

    def _cancel(self) -> None:
        job = self.preview or self.batch
        if job:
            self.resume.hide()
            self.stop.setEnabled(False)
            job.cancel()

    @Slot()
    def _done(self) -> None:
        if self.preview:
            if self.preview.cancelled:
                self._set_summary(
                    f"Leitura interrompida · Analisados {self.results.rowCount()}"
                )
            if self.progress.maximum() == 0:
                self.progress.setRange(0, 1)
            if not self.preview.cancelled and self.progress.maximum() == len(
                self.preview.entries
            ):
                self.entries = self.preview.entries
                self.hashes = self.preview.hashes
                self.readings.update(self.preview.readings)
            self._set_summary(self.summary.text())
            self.preview.deleteLater()
            self.preview = None
        self._busy(False)

    def _pending(self, column: QVBoxLayout) -> None:
        panes = QSplitter(Qt.Orientation.Vertical)
        panes.setChildrenCollapsible(False)
        panes.setHandleWidth(10)
        column.addWidget(panes, 1)
        top = QWidget()
        listing = QHBoxLayout(top)
        listing.setContentsMargins(0, 0, 0, 0)
        listing.setSpacing(14)
        self.pending = Table(["Arquivo", "Motivo"], alternate_columns=True)
        self.pending.setMinimumHeight(150)
        self.pending.itemSelectionChanged.connect(self._show_pending)
        listing.addWidget(self.pending, 2)
        self.progress_panel, info = panel()
        info.setSpacing(8)
        info.setContentsMargins(16, 10, 16, 10)
        info.addStretch()
        info.addWidget(label("Processamento", "subheading"))
        self.pending_summary = label("")
        self.pending_summary.setWordWrap(True)
        info.addWidget(self.pending_summary)
        self.pending_progress = QProgressBar()
        self.pending_progress.setTextVisible(False)
        info.addWidget(self.pending_progress)
        info.addStretch()
        listing.addWidget(self.progress_panel, 1)
        self.progress_panel.hide()
        panes.addWidget(top)
        review = QWidget()
        review.setMinimumHeight(220)
        area = QVBoxLayout(review)
        area.setContentsMargins(0, 0, 0, 0)
        area.setSpacing(8)
        panes.addWidget(review)
        panes.setSizes([225, 365])
        self.notice = label("Nenhuma pendência aberta.")
        toolbar = QHBoxLayout()
        toolbar.addWidget(self.notice, 1)
        self.recheck = button("Conferir transferências")
        self.recheck.clicked.connect(self.reconcile)
        toolbar.addWidget(self.recheck)
        area.addLayout(toolbar)
        split = QHBoxLayout()
        self.original: Original | None = None
        self.buffer = QBuffer(self)
        self.document = QPdfDocument(self)
        self.viewer = QPdfView()
        self.viewer.setDocument(self.document)
        self.viewer.setPageMode(QPdfView.PageMode.MultiPage)
        self.viewer.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        split.addWidget(self.viewer, 2)
        card, actions = panel()
        actions.setContentsMargins(14, 10, 14, 10)
        actions.setSpacing(6)
        self.pending_editor = card
        self.details = label("Selecione uma pendência.")
        actions.addWidget(self.details)
        self.layout_choice = QComboBox()
        self.layout_choice.addItem("Selecione o modelo")
        self.layout_choice.addItems([t.title for t in TEMPLATES])
        self.layout_choice.setMinimumWidth(165)
        self.layout_choice.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.record = QLineEdit()
        self.registration = QLineEdit()
        for edit in (self.record, self.registration):
            edit.setPlaceholderText("Em branco para reler")
            self.layout_choice.currentIndexChanged.connect(edit.clear)
        manual = QFormLayout()
        manual.addRow("Modelo", self.layout_choice)
        manual.addRow("Prontuário", self.record)
        manual.addRow("Registro", self.registration)
        actions.addLayout(manual)
        actions.addWidget(label("Digitalizador"))
        self.operator_choice = QComboBox()
        actions.addWidget(self.operator_choice)
        self.assign = button("Salvar digitalizador", True)
        self.assign.clicked.connect(self.save_operator)
        actions.addWidget(self.assign)
        self.retry = button("Revalidar e mover", True)
        self.retry.clicked.connect(self.retry_selected)
        actions.addWidget(self.retry)
        actions.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(card)
        scroll.setMinimumWidth(365)
        scroll.setStyleSheet("QScrollArea {border:none;}")
        split.addWidget(scroll, 1)
        area.addLayout(split, 1)

    def _history(self, column: QVBoxLayout) -> None:
        self.history_count = label("", "subheading")
        column.addWidget(self.history_count)
        self.history = Table(
            [
                "Arquivo",
                "Paciente",
                "Prontuário",
                "Registro",
                "Digitalizador",
                "Páginas",
                "Processamento",
                "Resultado",
            ],
            alternate_columns=True,
        )
        column.addWidget(self.history)

    def _reports(self, column: QVBoxLayout) -> None:
        self.reports = Reports(self.store.database_path)
        column.addWidget(self.reports)

    def _encounters(self, column: QVBoxLayout) -> None:
        # Avoid retaining the whole window until GC runs in a worker thread.
        window = proxy(self)
        self.encounters = Encounters(self.store.database_path, lambda: window.source)
        column.addWidget(self.encounters)

    def _operators(self, column: QVBoxLayout) -> None:
        card, area = panel()
        area.addWidget(label("Novo digitalizador", "subheading"))
        row = QHBoxLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText("Nome do digitalizador")
        self.name.returnPressed.connect(self.add_operator)
        save = button("Cadastrar", True)
        save.clicked.connect(self.add_operator)
        row.addWidget(self.name)
        row.addWidget(save)
        area.addLayout(row)
        column.addWidget(card)
        self.operators = Table(["Nome cadastrado"])
        column.addWidget(self.operators)
        self.remove_operator = button("Excluir digitalizador")
        self.remove_operator.setEnabled(False)
        self.operators.itemSelectionChanged.connect(self._update_operator_actions)
        self.remove_operator.clicked.connect(self.delete_operator)
        column.addWidget(self.remove_operator, 0, Qt.AlignmentFlag.AlignRight)

    def _update_operator_actions(self) -> None:
        self.remove_operator.setEnabled(
            self.batch is None and bool(self.operators.selectedItems())
        )

    def delete_operator(self) -> None:
        selection = self.operators.selectedItems()
        if not selection:
            return
        if self.batch:
            self.statusBar().showMessage("Aguarde o fim do processamento.", 5000)
            return
        item = selection[0]
        operator_id = item.data(Qt.ItemDataRole.UserRole)
        answer = QMessageBox.question(
            self,
            "Excluir digitalizador",
            f"Excluir “{item.text()}” do cadastro?\n"
            "O nome será mantido nos registros e relatórios anteriores.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.store.delete_operator(operator_id)
            self.refresh()
            self.statusBar().showMessage("Digitalizador excluído do cadastro.", 5000)
        except sqlite3.Error:
            self.statusBar().showMessage("Não foi possível excluir o cadastro.", 5000)

    def add_operator(self) -> None:
        if self.name.text().strip():
            try:
                self.store.add_operator(self.name.text())
                self.name.clear()
                self._refresh_operators()
            except sqlite3.Error:
                self.statusBar().showMessage(
                    "Não foi possível salvar o cadastro.", 5000
                )

    def _refresh_operators(self) -> None:
        selected = self.operator_choice.currentData()
        self.operators.setRowCount(0)
        self.operator_choice.clear()
        self.operator_choice.addItem("Manter o nome lido")
        for operator in self.store.operators():
            self.operators.append_row([operator["name"]])
            item = self.operators.item(self.operators.rowCount() - 1, 0)
            assert item is not None
            item.setData(Qt.ItemDataRole.UserRole, operator["id"])
            self.operator_choice.addItem(operator["name"], operator["id"])
        self._select_operator(selected)

    def _select_operator(self, operator_id: int | None) -> None:
        choice = self.operator_choice.findData(operator_id)
        if choice < 0 and operator_id is not None:
            self.operator_choice.setItemText(0, "Manter vínculo anterior")
            self.operator_choice.setItemData(0, operator_id)
        self.operator_choice.setCurrentIndex(max(0, choice))

    def refresh(self) -> None:
        self.reports.refresh()
        self.encounters.invalidate()
        self._refresh_operators()
        self.history.setRowCount(0)
        rows = self.store.history()
        self.records = {row["id"]: row for row in rows}
        self.history_count.setText(
            f"Tentativas registradas no banco local · {len(rows)}"
        )
        reasons: dict[int, list[str]] = {}
        for issue in self.store.issues():
            reason = FIELD_NAMES.get(issue["reason"], issue["reason"])
            reasons.setdefault(issue["attempt_id"], []).append(reason)
        for row in reversed(rows):
            status = (
                TransferStatus[row["outcome"]].value
                if row["outcome"]
                else ("Pendente" if row["id"] in reasons else "Sem movimentação")
            )
            self.history.append_row(
                [
                    Path(row["source"]).name,
                    row["patient_name"] or "—",
                    row["medical_record"] or "—",
                    row["registration"] or "—",
                    row["operator_name"] or "—",
                    str(row["pages"] or "—"),
                    date.fromisoformat(row["processed_on"]).strftime("%d/%m/%Y"),
                    status,
                ]
            )
        self.pending.setRowCount(0)
        self.pending_ids = list(reasons)
        for attempt, messages in reasons.items():
            record = self.records[attempt]
            self.pending.append_row(
                [
                    Path(record["source"]).name,
                    " · ".join(dict.fromkeys(messages)),
                ]
            )
            item = self.pending.item(self.pending.rowCount() - 1, 0)
            if item:
                item.setToolTip(f"Tentativa {attempt}")
        self._show_pending()

    def _show_pending(self) -> None:
        self.document.close()
        self.buffer.close()
        self.buffer.setData(b"")
        self.operator_choice.setItemText(0, "Manter o nome lido")
        self.operator_choice.setItemData(0, None)
        self.operator_choice.setCurrentIndex(0)
        index = self.pending.currentRow()
        self.assign.setEnabled(False)
        self.retry.setEnabled(False)
        self.layout_choice.setCurrentIndex(0)
        self.record.clear()
        self.registration.clear()
        if index < 0:
            self.notice.setText(
                "Selecione uma pendência."
                if self.pending_ids
                else "Nenhuma pendência aberta."
            )
            self.details.setText("Nenhum documento selecionado.")
            return
        row = self.records[self.pending_ids[index]]
        self.layout_choice.setCurrentIndex(
            max(0, self.layout_choice.findText(row["layout"] or ""))
        )
        self.layout_choice.setToolTip(row["layout"] or "")
        self.record.setText(row["ocr_record"] or "")
        self.registration.setText(row["ocr_registration"] or "")
        self.details.setText(f"Nome lido: {row['ocr_operator'] or '—'}")
        if row["outcome"] == "CHECK_DESTINATION":
            self.details.setText(
                f"Origem: {row['source']}\nDestino: {row['destination']}"
            )
        self._select_operator(row["operator_id"])
        if self.original is not None:
            return
        if not row["sha256"]:
            self.notice.setText(
                "Sem leitura válida. Corrija a origem e selecione o arquivo novamente."
            )
            return
        self.notice.setText("Conferindo o PDF original…")
        self.original = Original(Path(row["source"]), row["sha256"])
        self.original.finished.connect(self._loaded)
        self.original.start()

    @Slot()
    def _loaded(self) -> None:
        job = self.original
        if job is None:
            return
        self.original = None
        job.deleteLater()
        index = self.pending.currentRow()
        if index < 0:
            return
        row = self.records[self.pending_ids[index]]
        if row["sha256"] != job.digest or Path(row["source"]) != job.path:
            self._show_pending()
            return
        if job.content is None:
            self.notice.setText("PDF ausente, alterado ou sem hash registrado.")
            return
        self.buffer.setData(job.content)
        self.buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        self.document.load(self.buffer)
        ready = self.document.status() == QPdfDocument.Status.Ready
        self.assign.setVisible(row["medical_record"] is None)
        self.assign.setEnabled(ready and not self.batch)
        self.retry.setEnabled(
            ready and not self.batch and row["outcome"] != "CHECK_DESTINATION"
        )
        self.notice.setText(
            "Documento original conferido" if ready else "PDF indisponível."
        )

    def save_operator(self) -> None:
        index = self.pending.currentRow()
        operator_id = self.operator_choice.currentData()
        if index < 0 or operator_id is None:
            self.notice.setText(
                "Selecione uma pendência e um digitalizador cadastrado."
            )
            return
        try:
            self.store.correct_operator([self.pending_ids[index]], operator_id)
            self.refresh()
            self.notice.setText("Digitalizador atualizado. Nome original preservado.")
        except sqlite3.Error:
            self.notice.setText("Falha ao salvar a correção.")

    def _settings(self, layout: QVBoxLayout) -> None:
        tabs = QTabWidget()
        layout.addWidget(tabs)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        general = QWidget()
        column = QVBoxLayout(general)
        scroll.setWidget(general)
        tabs.addTab(scroll, "Geral")
        self.settings_scroll = scroll
        self.backups = BackupPanel(self.store.database_path)
        self.backups.restore.connect(self._restore)
        self.backups.notice.connect(self.statusBar().showMessage)
        tabs.addTab(self.backups, "Backups")
        card, area = panel()
        area.addWidget(label("Armazenamento local", "subheading"))
        form = QFormLayout()
        row = QHBoxLayout()
        settings = self.store.settings()
        self.destination = QLineEdit(settings["destination_root"] or "")
        browse = button("Procurar")
        browse.clicked.connect(self.choose_destination)
        row.addWidget(self.destination)
        row.addWidget(browse)
        form.addRow("Pasta de destino", row)
        self.days = QSpinBox()
        self.days.setRange(0, 2147483647)
        self.days.setSpecialValueText("Sem prazo")
        self.days.setSuffix(" dias")
        self.days.setValue(settings["retention_days"] or 0)
        form.addRow("Retenção do histórico", self.days)
        area.addLayout(form)
        area.addWidget(
            label("A limpeza está desativada. O prazo serve apenas para consulta.")
        )
        save = button("Salvar configurações", True)
        save.clicked.connect(self.save_settings)
        area.addWidget(save, 0, Qt.AlignmentFlag.AlignLeft)
        column.addWidget(card)
        card, area = panel()
        area.addWidget(label("Conexão com o Firebird", "subheading"))
        form = QFormLayout()
        self.server_version = QComboBox()
        self.server_version.addItem("Firebird 2.x (a partir do 2.0.5)", True)
        self.server_version.addItem("Firebird 3 ou superior", False)
        self.server_version.currentIndexChanged.connect(self._forget_connection)
        self.charset = QLineEdit()
        self.charset.setPlaceholderText("Opcional · WIN1252 ou UTF8, por exemplo")
        self.database = QLineEdit()
        self.database.setPlaceholderText("Servidor e banco de homologação")
        self.login = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Versão", self.server_version)
        form.addRow("Banco", self.database)
        form.addRow("Codificação", self.charset)
        form.addRow("Usuário", self.login)
        form.addRow("Senha", self.password)
        area.addLayout(form)
        self.test_button = button("Testar conexão")
        self.test_button.clicked.connect(self.test_connection)
        actions = QHBoxLayout()
        actions.addWidget(self.test_button)
        self.delete_button = button("Apagar conexão salva")
        self.delete_button.clicked.connect(self._delete_connection)
        self.delete_button.hide()
        actions.addWidget(self.delete_button)
        actions.addStretch()
        area.addLayout(actions)
        self.connection_status = label("Teste a conexão para usá-la nesta sessão.")
        for edit in (self.database, self.charset, self.login, self.password):
            edit.textChanged.connect(self._forget_connection)
        area.addWidget(self.connection_status)
        if self.credentials:
            self._load_connection()
        column.addWidget(card)
        column.addStretch()

    def choose_destination(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Pasta de destino")
        if folder:
            self.destination.setText(folder)

    def save_settings(self) -> None:
        destination = self.destination.text().strip()
        try:
            self.store.configure(
                Path(destination) if destination else None, self.days.value() or None
            )
            self.statusBar().showMessage("Configurações salvas.", 4000)
        except sqlite3.Error:
            self.statusBar().showMessage("Erro ao salvar configurações.", 4000)

    def _load_connection(self) -> None:
        if not self.credentials:
            return
        try:
            self.saved = self.credentials.load()
        except OSError:
            self.delete_button.show()
            self.connection_status.setText(
                "Não foi possível ler a conexão salva. Informe os dados novamente."
            )
            return
        if not self.saved:
            self._forget_connection()
            return
        self.server_version.setCurrentIndex(0 if self.saved.legacy else 1)
        self.database.setText(self.saved.database)
        self.login.setText(self.saved.user)
        self.charset.setText(self.saved.charset or "")
        self.source = self.saved
        self.delete_button.show()
        self.password.setPlaceholderText("Senha salva")
        self.connection_status.setText("Conexão salva carregada.")

    def _delete_connection(self) -> None:
        if not self.credentials:
            return
        try:
            self.credentials.delete()
        except OSError:
            self.connection_status.setText("Não foi possível apagar a conexão salva.")
            return
        self.saved = None
        self.delete_button.hide()
        for edit in (self.database, self.login, self.charset, self.password):
            edit.clear()
        self._forget_connection()
        self.connection_status.setText("Conexão salva apagada.")

    def test_connection(self) -> None:
        self.settings_scroll.ensureWidgetVisible(self.connection_status)
        source = FirebirdSource(
            self.database.text().strip(),
            self.login.text().strip(),
            self.password.text(),
            charset=self.charset.text().strip().upper() or None,
            legacy=self.server_version.currentData(),
        )
        if not source.password and self.saved:
            if replace(source, password=self.saved.password) == self.saved:
                source = self.saved
        if not (source.database and source.user and source.password):
            self.connection_status.setText("Informe banco, usuário e senha.")
            return
        self.password.clear()
        self.connection_status.setText("Testando conexão…")
        self.source = None
        self.encounters.invalidate()
        self._set_connection_enabled(False)
        self.test_job = ConnectionTest(source)
        self.test_job.result.connect(self._tested)
        self.test_job.finished.connect(self._test_finished)
        self.test_job.start()

    def _forget_connection(self) -> None:
        self.source = None
        self.encounters.invalidate()
        self.password.setPlaceholderText("")
        self.connection_status.setText(
            "Teste a conexão para salvá-la nesta conta do Windows."
            if self.credentials
            else "Teste a conexão para usá-la nesta sessão."
        )

    @Slot(str)
    def _tested(self, error: str) -> None:
        if self.test_job and not error:
            self.source = self.test_job.source
        message = error or "Conexão de leitura confirmada."
        if self.source and self.credentials:
            try:
                self.credentials.save(self.source)
            except OSError:
                message += " Não foi possível salvar os dados da conexão."
            else:
                self.saved = self.source
                self.delete_button.show()
                self.password.setPlaceholderText("Senha salva")
                message += " Dados salvos nesta conta do Windows."
        self.connection_status.setText(message)
        self.settings_scroll.ensureWidgetVisible(self.connection_status)

    @Slot()
    def _test_finished(self) -> None:
        if self.test_job:
            self.test_job.deleteLater()
            self.test_job = None
        self._set_connection_enabled(True)

    def _set_connection_enabled(self, enabled: bool) -> None:
        self.test_button.setEnabled(enabled)
        self.delete_button.setEnabled(enabled)
        for edit in (
            self.server_version,
            self.database,
            self.charset,
            self.login,
            self.password,
        ):
            edit.setEnabled(enabled)

    def _restore(self, archive: Path, password: str) -> None:
        if self._running():
            self.backups.status.setText("Aguarde as operações em andamento.")
            return
        self.restore_request = (archive, password)
        self.close()

    def _running(self) -> bool:
        return bool(
            self.backups.job
            or self.mixed.job
            or self.preview
            or self.test_job
            or self.original
            or self.batch
            or self.reports.query
            or self.reports.job
            or self.encounters.running
            or self.encounters.job
        )

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._running():
            self._cancel()
            self.statusBar().showMessage("Aguarde a conclusão da operação para fechar.")
            event.ignore()
            return
        self.backups.timer.stop()
        self.shutdown_timer.stop()
        self.mixed.document.close()
        self.document.close()
        super().closeEvent(event)

    def process_selection(self) -> None:
        if self.entries:
            self._launch(self.entries)

    def retry_selected(self) -> None:
        index = self.pending.currentRow()
        layout = self.layout_choice.currentIndex()
        if index < 0 or not self.retry.isEnabled():
            return
        if not layout:
            self.notice.setText("Escolha o modelo para refazer a leitura.")
            return
        record = self.record.text().strip()
        registration = self.registration.text().strip()
        if any(
            v and not (v.isascii() and v.isdecimal()) for v in (record, registration)
        ):
            self.notice.setText(
                "Use somente dígitos ou deixe o campo vazio para reler."
            )
            return
        row = self.records[self.pending_ids[index]]
        review = Review(
            row["id"],
            row["sha256"],
            TEMPLATES[layout - 1],
            record,
            registration,
            self.operator_choice.currentData(),
        )
        self._launch([Path(row["source"])], review)

    def _launch(
        self,
        entries: list[Path | PdfError],
        review: Review | None = None,
    ) -> None:
        if self.preview or self.batch or self.test_job:
            return
        root = self.store.settings()["destination_root"]
        if not root or not Path(root).is_absolute() or not self.source:
            self.group.button(7).click()
            self.connection_status.setText(
                "Salve uma pasta de destino absoluta."
                if not root or not Path(root).is_absolute()
                else "Teste a conexão com o Firebird."
            )
            return
        message = f"Processar {len(entries)} documento(s) para {root}?"
        if not review and self.shutdown.isChecked():
            message += (
                "\nO computador será desligado após o lote, mesmo com pendências. "
                "Salve seu trabalho nos outros programas."
            )
        answer = QMessageBox.question(
            self,
            "Confirmar movimentação",
            message + "\n\nOs PDFs validados serão removidos da origem "
            "após a verificação da cópia.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        index = self.template.currentIndex()
        self.batch = BatchJob(
            self.store.database_path,
            self.source,
            Path(root),
            entries,
            self.hashes,
            TEMPLATES[index - 1] if index else None,
            review,
            self.readings.copy(),
        )
        self.readings.clear()
        self.entries = []
        self.hashes = {}
        self.completed_rows.clear()
        self.moved = 0
        self.replaced = 0
        self.results.setRowCount(0)
        self.results.show()
        self.empty.hide()
        self.progress.setRange(0, 2 * len(entries))
        self.progress.setValue(0)
        self._set_summary("Revalidando PDF…" if review else "Validando documentos…")
        self._busy(True)
        self.batch.updated.connect(self._update_result)
        self.batch.replacement_requested.connect(
            self._confirm_replace, Qt.ConnectionType.BlockingQueuedConnection
        )
        self.batch.finished.connect(self._batch_done)
        self.batch.start()

    @Slot(int)
    def _confirm_replace(self, index: int) -> None:
        job = self.batch
        if not job or job.cancelled:
            return
        self.results.selectRow(index)
        answer = QMessageBox.question(
            self,
            "PDF já arquivado",
            f"O PDF da linha {index + 1} já foi arquivado. Deseja substituir "
            "o registro anterior pelo novo no banco de dados?\n\n"
            "Os dois arquivos serão preservados. Apenas o novo registro "
            "contará na produtividade.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        job.replacement_allowed = answer == QMessageBox.StandardButton.Yes

    @Slot(object)
    def _update_result(self, row: Update) -> None:
        data = row.extraction
        encounter = row.encounter
        values = [
            row.path.name,
            row.status,
            data.template.title if data and data.template else "—",
            data.medical_record.text if data and data.medical_record else "—",
            data.registration.text if data and data.registration else "—",
            data.operator.text if data and data.operator else "—",
            data.scan_date.strftime("%d/%m/%Y") if data and data.scan_date else "—",
            str(row.pages or "—"),
            encounter.clinical.record_type.value if encounter else "—",
            encounter.patient_name if encounter else "—",
            encounter.insurance_name if encounter else "—",
            encounter.clinical.filing_date.strftime("%d/%m/%Y") if encounter else "—",
        ]
        if row.index >= self.results.rowCount():
            self.results.append_row(values)
        else:
            status = self.results.item(row.index, 1)
            if status is not None:
                status.setText(row.status)
        if row.final:
            self.completed_rows.add(row.index)
            self.moved += int(row.status == TransferStatus.MOVED.value)
            self.replaced += int(row.status == TransferStatus.REPLACED.value)
        self.progress.setValue(self.results.rowCount() + len(self.completed_rows))
        pending = len(self.completed_rows) - self.moved - self.replaced
        updated = f"Atualizados {self.replaced} · " if self.replaced else ""
        if self.batch and self.batch.review:
            self._set_summary(row.status)
            return
        self._set_summary(
            f"Analisados {self.results.rowCount()} · Movidos {self.moved} · "
            f"{updated}Pendentes {pending}"
        )

    def reconcile(self) -> None:
        if self.batch or self.preview:
            return
        self.batch = BatchJob(self.store.database_path)
        self.batch.finished.connect(self._batch_done)
        self._busy(True)
        self.pending.setEnabled(False)
        self.retry.setEnabled(False)
        self.assign.setEnabled(False)
        self.batch.start()

    @Slot()
    def _batch_done(self) -> None:
        job = self.batch
        if job is None:
            return
        self.batch = None
        job.deleteLater()
        self.pending.setEnabled(True)
        self.refresh()
        if job.error:
            self._set_summary("Falha no lote. Confira histórico e pendências.")
            self.notice.setText(
                "Não foi possível concluir a operação. Confira o banco local."
            )
        elif not job.entries:
            self.notice.setText(
                "Conferência concluída. Verifique as pendências abertas."
            )
        elif job.cancelled:
            self._set_summary("Lote interrompido · " + self.summary.text())
        self._busy(False)
        if job.entries and not job.review and self.shutdown.isChecked():
            self.shutdown.setChecked(False)
            if (
                not job.error
                and not job.cancelled
                and len(self.completed_rows) == len(job.entries)
            ):
                self._start_shutdown("Lote concluído.")

    def _start_shutdown(self, message: str) -> None:
        self.shutdown_message = message
        self.shutdown_seconds = 30
        self.countdown.setText(f"{message} Desligamento em 30 segundos.")
        self.countdown.open()
        self.shutdown_timer.start()

    def _shutdown_tick(self) -> None:
        if not self.shutdown_timer.isActive():
            return
        if self._running():
            self.countdown.setText("Aguardando as demais operações para desligar…")
            return
        self.shutdown_seconds -= 1
        if self.shutdown_seconds:
            self.countdown.setText(
                f"{self.shutdown_message} Desligamento em "
                f"{self.shutdown_seconds} segundos."
            )
            return
        self.shutdown_timer.stop()
        self.countdown.close()
        if not shutdown_windows():
            QMessageBox.warning(
                self, "Desligamento", "O Windows não pôde desligar o computador."
            )
