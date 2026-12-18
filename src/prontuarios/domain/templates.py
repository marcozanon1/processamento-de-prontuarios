"""Provisional regions measured on the three anonymized first pages."""

from prontuarios.domain.ocr import Region, Template


def _box(left: int, top: int, right: int, bottom: int) -> Region:
    # Coordinates measured on 800 x 1120 previews of aligned A4 pages.
    return Region(left / 800, top / 1120, right / 800, bottom / 1120)


_HEADER = Region(0.24, 0, 0.82, 0.13)
_OPERATOR_LINE = Region(0, 0.188, 1, 0.215)
_OPERATOR_LABEL = "DOCUMENTO DIGITALIZADO POR"


def _template(title: str, record: Region, registration: Region) -> Template:
    return Template(
        title,
        record,
        registration,
        _OPERATOR_LINE,
        _OPERATOR_LABEL,
        header=_HEADER,
        operator_label=_OPERATOR_LABEL,
    )


TEMPLATES = (
    _template(
        "Ficha de autorização de internação",
        _box(532, 145, 603, 165),
        _box(679, 145, 740, 165),
    ),
    _template(
        "Centro de Diagnóstico de Imagens Radiologia",
        _box(602, 144, 668, 162),
        _box(600, 163, 660, 181),
    ),
    _template(
        "Serviço de Hemodinâmica",
        _box(540, 128, 607, 146),
        _box(674, 128, 735, 146),
    ),
)
