"""Local PDF export of a single report snapshot."""

from html import escape
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QPageSize, QPdfWriter, QTextDocument

from prontuarios.application.reports import (
    DigitizationStatus,
    EncounterReport,
    ProductivityReport,
)

Report = ProductivityReport | EncounterReport


def _productivity(report: ProductivityReport) -> str:
    rows = "".join(
        f'<tr bgcolor="{"#eff5f7" if index % 2 else "#ffffff"}">'
        f"<td>{escape(row.name)}</td><td>{row.internal}</td>"
        f"<td>{row.external}</td><td>{row.documents}</td><td>{row.pages}</td></tr>"
        for index, row in enumerate(report.rows)
    )
    total = report.total
    return f"""
        <p>Prontuários com data de processamento substituta: {total.substitutions}</p>
        <table width="100%" cellspacing="0" cellpadding="6">
        <thead><tr bgcolor="#dbe9ee"><th>Digitalizador</th><th>Internos</th>
        <th>Externos</th><th>Prontuários</th><th>Páginas</th></tr></thead>
        {rows}
        <tr bgcolor="#d2eee9"><td><b>Total</b></td><td>{total.internal}</td>
        <td>{total.external}</td><td>{total.documents}</td><td>{total.pages}</td></tr>
        </table>"""


def _pending(report: EncounterReport) -> str:
    pending = (
        item for item, status in report.rows if status is DigitizationStatus.PENDING
    )
    rows = "".join(
        f'<tr bgcolor="{"#eff5f7" if index % 2 else "#ffffff"}">'
        f'<td align="left">{escape(item.patient_name)}</td>'
        f"<td>{escape(item.registration)}</td><td>{escape(item.medical_record)}</td>"
        f"<td>{item.clinical.filing_date:%d/%m/%Y}</td>"
        f"<td>{item.clinical.record_type.value.capitalize()}</td></tr>"
        for index, item in enumerate(pending)
    )
    return f"""
        <p>Total de pendentes: {report.pending}</p>
        <table width="100%" cellspacing="0" cellpadding="5">
        <thead><tr bgcolor="#dbe9ee"><th>Paciente</th><th>Registro</th>
        <th>Prontuário</th><th>Data</th><th>Tipo</th></tr></thead>
        {rows}</table>"""


def render_pdf(report: Report) -> bytes:
    filters = report.filters
    period = "Todo o período"
    if filters.period:
        start, end = filters.period
        period = f"{start:%d/%m/%Y} a {end:%d/%m/%Y}"
    kind = filters.record_type.value.capitalize() if filters.record_type else "Todos"
    if isinstance(report, EncounterReport):
        title = "Atendimentos pendentes de digitalização"
        date_label = "Atendimento ou internação"
        content = _pending(report)
    else:
        title = "Produtividade por digitalizador"
        date_label = "Digitalização"
        content = _productivity(report)
    document = QTextDocument()
    document.setHtml(f"""
        <style>
        body {{color:#203549; font-size:10pt}}
        h1 {{color:#08776e; font-size:19pt}}
        td {{text-align:right}}
        </style>
        <body>
        <h1>{title}</h1>
        <p>{date_label} &nbsp; <b>{period}</b> &nbsp; ·
           Tipo &nbsp; <b>{kind}</b></p>
        {content}</body>""")
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QPdfWriter(buffer)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setTitle(title)
    document.print_(writer)
    del writer
    return bytes(buffer.data().data())


def export_pdf(report: Report, path: Path) -> None:
    data = render_pdf(report)
    if not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF"):
        raise OSError("Falha ao gerar PDF")
    with path.open("xb") as output:
        output.write(data)
