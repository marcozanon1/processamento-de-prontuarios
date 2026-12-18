"""Local PDF export of a single report snapshot."""

from html import escape
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QPageSize, QPdfWriter, QTextDocument

from prontuarios.application.reports import ProductivityReport


def render_pdf(report: ProductivityReport) -> bytes:
    filters = report.filters
    period = "Todo o período"
    if filters.period:
        start, end = filters.period
        period = f"{start:%d/%m/%Y} a {end:%d/%m/%Y}"
    kind = filters.record_type.value.capitalize() if filters.record_type else "Todos"
    rows = "".join(
        f'<tr bgcolor="{"#eff5f7" if index % 2 else "#ffffff"}">'
        f"<td>{escape(row.name)}</td><td>{row.internal}</td>"
        f"<td>{row.external}</td><td>{row.documents}</td><td>{row.pages}</td></tr>"
        for index, row in enumerate(report.rows)
    )
    total = report.total
    document = QTextDocument()
    document.setHtml(f"""
        <style>
        body {{color:#203549; font-size:10pt}}
        h1 {{color:#08776e; font-size:19pt}}
        td {{text-align:right}}
        </style>
        <body>
        <h1>Produtividade por digitalizador</h1>
        <p>Digitalização &nbsp; <b>{period}</b> &nbsp; ·
           Tipo &nbsp; <b>{kind}</b></p>
        <p>Prontuários com data de processamento substituta: {total.substitutions}</p>
        <table width="100%" cellspacing="0" cellpadding="6">
        <thead><tr bgcolor="#dbe9ee"><th>Digitalizador</th><th>Internos</th>
        <th>Externos</th><th>Prontuários</th><th>Páginas</th></tr></thead>
        {rows}
        <tr bgcolor="#d2eee9"><td><b>Total</b></td><td>{total.internal}</td>
        <td>{total.external}</td><td>{total.documents}</td><td>{total.pages}</td></tr>
        </table></body>""")
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QPdfWriter(buffer)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setTitle("Produtividade por digitalizador")
    document.print_(writer)
    del writer
    return bytes(buffer.data().data())


def export_pdf(report: ProductivityReport, path: Path) -> None:
    data = render_pdf(report)
    if not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF"):
        raise OSError("Falha ao gerar PDF")
    with path.open("xb") as output:
        output.write(data)
