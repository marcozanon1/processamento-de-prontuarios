"""Provisional regions measured on aligned first pages."""

from prontuarios.domain.ocr import IdentifierVariant, Region, Template


def _box(left: int, top: int, right: int, bottom: int) -> Region:
    # Coordinates measured on 800 x 1120 previews of aligned A4 pages.
    return Region(left / 800, top / 1120, right / 800, bottom / 1120)


_HEADER = _box(185, 22, 692, 155)
_OPERATOR_LINE = _box(40, 170, 688, 270)
_OPERATOR_LABEL = "DOCUMENTO DIGITALIZADO POR"


def _template(
    title: str,
    record: Region,
    registration: Region,
    variant: IdentifierVariant | None = None,
) -> Template:
    return Template(
        title,
        record,
        registration,
        _OPERATOR_LINE,
        _OPERATOR_LABEL,
        header=_HEADER,
        operator_label=_OPERATOR_LABEL,
        compact_identifiers=True,
        variant=variant,
    )


TEMPLATES = (
    _template(
        "Ficha de autorização de internação",
        _box(521, 150, 607, 181),
        _box(669, 150, 738, 181),
    ),
    _template(
        "Centro de Diagnóstico de Imagens Radiologia",
        _box(597, 135, 670, 161),
        _box(597, 155, 670, 180),
        IdentifierVariant(
            "Centro de Diagnóstico de Imagens",
            _box(525, 120, 625, 157),
            _box(625, 122, 692, 141),
            _box(625, 140, 692, 157),
        ),
    ),
    _template(
        "Serviço de Hemodinâmica",
        _box(526, 130, 598, 150),
        _box(656, 129, 735, 149),
    ),
    _template(
        "Ficha de atendimento ambulatorial",
        _box(96, 156, 190, 180),
        _box(250, 155, 344, 179),
    ),
)
