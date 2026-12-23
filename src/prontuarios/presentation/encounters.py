from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QPersistentModelIndex,
    Qt,
    QThread,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QTableView,
    QVBoxLayout,
)

from prontuarios.application.lookup import InvalidEncounter, LookupIssue
from prontuarios.application.reports import (
    DigitizationStatus,
    EligibleEncounter,
    EncounterReport,
    ReportFilter,
    compare_encounters,
)
from prontuarios.domain.dates import RecordType
from prontuarios.infrastructure.firebird import FirebirdSource, FirebirdUnavailable
from prontuarios.infrastructure.storage import open_store
from prontuarios.presentation.jobs import CONNECTION_ERRORS
from prontuarios.presentation.reports import ReportPage, selected_date
from prontuarios.presentation.widgets import button, label, panel


class EncounterJob(QThread):
    def __init__(self, database: Path, source: FirebirdSource, filters: ReportFilter):
        super().__init__()
        self.database = database
        self.source = source
        self.filters = filters
        self.result: EncounterReport | None = None
        self.error: str = LookupIssue.UNAVAILABLE

    def run(self) -> None:
        try:
            encounters = self.source.eligible(
                self.filters, stop=self.isInterruptionRequested
            )
            if self.isInterruptionRequested():
                return
            self.error = "Não foi possível consultar o histórico local."
            with open_store(self.database, read_only=True) as store:
                archived, review = store.encounter_status(
                    [item.encounter_id for item in encounters]
                )
            if self.isInterruptionRequested():
                return
            self.result = compare_encounters(self.filters, encounters, archived, review)
        except FirebirdUnavailable as error:
            self.error = CONNECTION_ERRORS[error.issue]
        except InvalidEncounter:
            self.error = LookupIssue.INCONSISTENT
        except Exception:
            # Driver errors may include connection details or patient data.
            return


class EncounterTable(QAbstractTableModel):
    """Format only the visible cells, including for large hospital snapshots."""

    headers = ("Paciente", "Registro", "Prontuário", "Data", "Tipo", "Status")

    def __init__(self) -> None:
        super().__init__()
        self.rows: tuple[tuple[EligibleEncounter, DigitizationStatus], ...] = ()

    def rowCount(
        self, parent: QModelIndex | QPersistentModelIndex | None = None
    ) -> int:
        return len(self.rows)

    def columnCount(
        self, parent: QModelIndex | QPersistentModelIndex | None = None
    ) -> int:
        return len(self.headers)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> str | None:
        if (
            role == Qt.ItemDataRole.DisplayRole
            and orientation == Qt.Orientation.Horizontal
        ):
            return self.headers[section]
        return None

    def data(
        self,
        index: QModelIndex | QPersistentModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> str | None:
        if not index.isValid() or role not in (
            Qt.ItemDataRole.DisplayRole,
            Qt.ItemDataRole.ToolTipRole,
        ):
            return None
        item, status = self.rows[index.row()]
        return (
            item.patient_name,
            item.registration,
            item.medical_record,
            item.clinical.filing_date.strftime("%d/%m/%Y"),
            item.clinical.record_type.value.capitalize(),
            status.value,
        )[index.column()]

    def apply_filters(
        self, report: EncounterReport | None, search: str, status: str | None
    ) -> None:
        rows = report.rows if report else ()
        term = search.strip().casefold()
        if term or status:
            rows = tuple(
                (item, state)
                for item, state in rows
                if (not status or state == status)
                and (
                    not term
                    or term in item.patient_name.casefold()
                    or term in item.registration
                    or term in item.medical_record
                )
            )
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()


class Encounters(ReportPage):
    def __init__(self, database: Path, source: Callable[[], FirebirdSource | None]):
        super().__init__(
            database, "Exportar pendentes em PDF", "atendimentos-pendentes.pdf"
        )
        self.source = source
        self.query: EncounterJob | None = None
        self.running: set[EncounterJob] = set()
        self.report: EncounterReport | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        box, controls = panel()
        controls.addWidget(label("Data de internação ou atendimento", "subheading"))
        filters = QHBoxLayout()
        self.add_filters(filters)
        self.kind.setPlaceholderText("Selecione")
        self.kind.setCurrentIndex(-1)
        # Firebird uses midnight after the final day as an exclusive bound.
        self.end.setMaximumDate(self.end.maximumDate().addDays(-1))
        self.consult = button("Consultar", primary=True)
        filters.addWidget(self.consult)
        controls.addLayout(filters)
        layout.addWidget(box)
        counts = QHBoxLayout()
        self.counts = []
        for title in (
            "Total",
            "Digitalizados",
            "Pendentes",
            "Em revisão",
            "Digitalização",
        ):
            card, content = panel()
            content.setContentsMargins(14, 14, 14, 14)
            content.setSpacing(6)
            content.addWidget(label(title))
            count = label("—", "heading")
            count.setWordWrap(False)
            content.addWidget(count)
            self.counts.append(count)
            counts.addWidget(card, 1)
        layout.addLayout(counts)
        local = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar paciente, registro ou prontuário")
        self.search.setClearButtonEnabled(True)
        local.addWidget(self.search, 1)
        self.state = QComboBox()
        self.state.addItem("Todos os status")
        for state in DigitizationStatus:
            self.state.addItem(state.value, state.value)
        local.addWidget(self.state)
        layout.addLayout(local)
        self.model = EncounterTable()
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(39)
        self.table.setWordWrap(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setMinimumSectionSize(80)
        for column, width in enumerate((105, 115, 112, 90, 120), 1):
            self.table.setColumnWidth(column, width)
        layout.addWidget(self.table, 1)
        self.note = label("")
        layout.addWidget(self.note)
        layout.addLayout(self.bottom)
        self.consult.clicked.connect(self.load)
        self.start.dateChanged.connect(self.invalidate)
        self.end.dateChanged.connect(self.invalidate)
        self.kind.currentIndexChanged.connect(self.invalidate)
        self.search.textChanged.connect(self.filter_table)
        self.state.currentIndexChanged.connect(self.filter_table)
        self.invalidate()

    def invalidate(self) -> None:
        if self.query:
            if self.query in self.running:
                self.query.requestInterruption()
            else:
                self.query.deleteLater()
            self.query = None
        self.consult.setText("Consultar")
        self.report = None
        self.enable_export(None)
        if not self.job:
            self.status.clear()
        self.model.apply_filters(None, "", None)
        for count in self.counts:
            count.setText("—")
        self.note.setText(
            "Selecione o tipo de atendimento."
            if self.kind.currentIndex() < 0
            else "Clique em Consultar para atualizar os atendimentos."
        )

    def load(self) -> None:
        if self.query:
            self.invalidate()
            self.note.setText("Consulta cancelada.")
            return
        self.invalidate()
        if self.kind.currentIndex() < 0:
            self.kind.setFocus()
            return
        kind = self.kind.currentData()
        try:
            filters = ReportFilter(
                (selected_date(self.start), selected_date(self.end)),
                RecordType(kind) if kind else None,
            )
        except ValueError as error:
            self.note.setText(str(error))
            return
        source = self.source()
        if not source:
            self.note.setText("Teste a conexão com o Firebird em Configurações.")
            return
        self.consult.setText("Cancelar")
        self.query = EncounterJob(self.database, source, filters)
        self.start_query()

    def start_query(self) -> None:
        job = self.query
        if not job or job in self.running:
            return
        # A cancelled driver's blocking call may still be returning. Bound connections.
        if len(self.running) >= 2:
            self.note.setText("Aguardando a liberação de uma conexão…")
            return
        self.note.setText("Consultando atendimentos e histórico local…")
        self.running.add(job)
        job.finished.connect(self.loaded)
        job.start()

    def loaded(self) -> None:
        job = self.sender()
        assert isinstance(job, EncounterJob)
        self.running.remove(job)
        job.deleteLater()
        if job is not self.query:
            self.start_query()
            return
        self.query = None
        self.consult.setText("Consultar")
        if job.source is not self.source():
            self.invalidate()
            return
        if not job.result:
            self.note.setText(job.error)
            return
        report = self.report = job.result
        percentage = f"{report.percentage:.1f}%".replace(".", ",")
        values = (
            len(report.rows),
            report.archived,
            report.pending,
            report.review,
            percentage,
        )
        for count, value in zip(self.counts, values, strict=True):
            count.setText(str(value))
        self.filter_table()
        self.enable_export(report if report.pending else None)

    def filter_table(self) -> None:
        if self.report is None:
            return
        self.model.apply_filters(
            self.report, self.search.text(), self.state.currentData()
        )
        if not self.report.rows:
            self.note.setText("Nenhum atendimento no período para o tipo selecionado.")
        else:
            self.note.setText(
                f"Exibindo {self.model.rowCount()} de {len(self.report.rows)} "
                "atendimentos. "
                "O PDF inclui todos os pendentes do período e tipo consultados."
            )
