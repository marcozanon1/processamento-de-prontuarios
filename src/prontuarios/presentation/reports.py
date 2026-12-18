import sqlite3
from datetime import date
from pathlib import Path

from PySide6.QtCore import QDate, QLocale, QThread
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QFileDialog,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from prontuarios.application.reports import ProductivityReport, ReportFilter
from prontuarios.domain.dates import RecordType
from prontuarios.infrastructure.report_pdf import export_pdf
from prontuarios.infrastructure.storage import open_store
from prontuarios.presentation.widgets import Table, button, label, panel


class ReportJob(QThread):
    def __init__(self, database: Path, filters: ReportFilter):
        super().__init__()
        self.database = database
        self.filters = filters
        self.result: ProductivityReport | None = None

    def run(self) -> None:
        try:
            with open_store(self.database) as store:
                self.result = store.productivity(self.filters)
        except (OSError, sqlite3.Error, ValueError):
            return


class ExportJob(QThread):
    def __init__(self, report: ProductivityReport, path: Path):
        super().__init__()
        self.report = report
        self.path = path
        self.message = "Não foi possível exportar o PDF."

    def run(self) -> None:
        try:
            export_pdf(self.report, self.path)
        except FileExistsError:
            self.message = "Arquivo existente. Escolha outro nome para o PDF."
        except (OSError, RuntimeError):
            return
        else:
            self.message = "PDF exportado com sucesso."


def selected_date(edit: QDateEdit) -> date:
    value = edit.date()
    return date(value.year(), value.month(), value.day())


class Reports(QWidget):
    def __init__(self, database: Path):
        super().__init__()
        self.database = database
        self.query: ReportJob | None = None
        self.requested: ReportFilter | None = None
        self.job: ExportJob | None = None
        self.report: ProductivityReport | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        box, controls = panel()
        controls.addWidget(
            label("Produtividade por data de digitalização", "subheading")
        )
        filters = QHBoxLayout()
        self.period = QComboBox()
        self.period.addItems(["Todo o período", "Personalizado"])
        filters.addWidget(self.period)
        today = QDate.currentDate()
        self.start = QDateEdit(today.addDays(1 - today.day()))
        self.end = QDateEdit(today)
        for title, edit in (("De", self.start), ("Até", self.end)):
            edit.setDisplayFormat("dd/MM/yyyy")
            edit.setLocale(QLocale("pt_BR"))
            edit.setCalendarPopup(True)
            edit.setKeyboardTracking(False)
            filters.addWidget(label(title))
            filters.addWidget(edit)
            edit.dateChanged.connect(self.refresh)
        self.kind = QComboBox()
        self.kind.addItem("Todos")
        for kind in RecordType:
            self.kind.addItem(kind.value.capitalize(), kind.value)
        filters.addWidget(label("Tipo"))
        filters.addWidget(self.kind)
        controls.addLayout(filters)
        layout.addWidget(box)
        counts = QHBoxLayout()
        self.counts = []
        for title in ("Prontuários", "Páginas", "Internos", "Externos"):
            card, content = panel()
            content.addWidget(label(title))
            count = label("0", "heading")
            content.addWidget(count)
            self.counts.append(count)
            counts.addWidget(card, 1)
        layout.addLayout(counts)
        self.table = Table(
            ["Digitalizador", "Internos", "Externos", "Prontuários", "Páginas"]
        )
        layout.addWidget(self.table, 1)
        self.note = label("")
        layout.addWidget(self.note)
        bottom = QHBoxLayout()
        self.status = label("")
        bottom.addWidget(self.status, 1)
        self.export = button("Exportar PDF", primary=True)
        bottom.addWidget(self.export)
        layout.addLayout(bottom)
        self.export.clicked.connect(self.save)
        self.kind.currentIndexChanged.connect(self.refresh)
        self.period.currentIndexChanged.connect(self.refresh)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        if not self.isVisible():
            return
        self.requested = None
        custom = self.period.currentIndex() == 1
        self.start.setEnabled(custom)
        self.end.setEnabled(custom)
        period = (
            (selected_date(self.start), selected_date(self.end)) if custom else None
        )
        kind = self.kind.currentData()
        self.table.setRowCount(0)
        self.report = None
        self.export.setEnabled(False)
        if not self.job:
            self.status.clear()
        for count in self.counts:
            count.setText("—")
        try:
            self.requested = ReportFilter(period, RecordType(kind) if kind else None)
        except ValueError as error:
            self.note.setText(str(error))
            return
        self.note.setText("Consultando histórico…")
        if self.query is None:
            self._start_query()

    def _start_query(self) -> None:
        assert self.requested
        self.query = ReportJob(self.database, self.requested)
        self.query.finished.connect(self._loaded)
        self.query.start()

    def _loaded(self) -> None:
        assert self.query
        filters = self.query.filters
        result = self.query.result
        self.query.deleteLater()
        self.query = None
        # Coalesce rapid edits and never publish a stale result.
        if self.requested is not filters:
            if self.requested:
                self._start_query()
            return
        self.report = result
        if self.report is None:
            self.note.setText("Não foi possível consultar o histórico local.")
            return
        total = self.report.total
        values = (total.documents, total.pages, total.internal, total.external)
        for count, value in zip(self.counts, values, strict=True):
            count.setText(str(value))
        for row in self.report.rows:
            self.table.append_row(
                [
                    row.name,
                    str(row.internal),
                    str(row.external),
                    str(row.documents),
                    str(row.pages),
                ]
            )
        self.note.setText(
            f"Prontuários com data de processamento substituta: {total.substitutions}"
            if self.report.rows
            else "Nenhum prontuário concluído para estes filtros."
        )
        self.export.setEnabled(bool(self.report.rows) and not self.job)

    def save(self) -> None:
        report = self.report
        if not report or not report.rows or self.job:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar relatório",
            "produtividade.pdf",
            "PDF (*.pdf)",
            options=QFileDialog.Option.DontConfirmOverwrite,
        )
        if not filename:
            return
        if not filename.lower().endswith(".pdf"):
            filename += ".pdf"
        self.job = ExportJob(report, Path(filename))
        self.export.setEnabled(False)
        self.status.setText("Exportando PDF…")
        self.job.finished.connect(self.finished)
        self.job.start()

    def finished(self) -> None:
        assert self.job
        self.status.setText(self.job.message)
        self.job.deleteLater()
        self.job = None
        self.export.setEnabled(bool(self.report and self.report.rows))
