import shutil
from datetime import date
from pathlib import Path

import cv2
import numpy as np
import pytest

from prontuarios.domain.ocr import Region, Template
from prontuarios.infrastructure.ocr import extract
from prontuarios.infrastructure.pdf import PageImage, PdfReading

pytestmark = pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract local")

# Artificial positions for exercising the reader, never hospital coordinates.
TEMPLATES = [
    Template(
        title,
        Region(0.05, y, 0.55, y + 0.09),
        Region(0.05, y + 0.12, 0.55, y + 0.21),
        Region(0.05, 0.35, 0.85, 0.44),
        "DIGITALIZADOR",
    )
    for title, y in [
        ("Ficha de autorização de internação", 0.2),
        ("Radiologia", 0.3),
        ("Serviço de Hemodinâmica", 0.4),
    ]
]


def page(title: str, y: float, first: bool, turns: int, degraded: bool) -> PageImage:
    canvas = np.full((1400, 1000), 255, np.uint8)
    values = ("123456", "789012") if first else ("ANA TESTE", "12/04/2025")
    for text, baseline in [
        (title, 100),
        (values[0], int(1400 * (y + 0.055))),
        (values[1], int(1400 * (y + 0.175))),
    ]:
        cv2.putText(
            canvas,
            text,
            (90, baseline),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.2,
            0,
            3,
            cv2.LINE_AA,
        )
    if degraded:
        transform = cv2.getRotationMatrix2D((500, 700), 3, 1)
        skewed = cv2.warpAffine(canvas, transform, (1000, 1400), borderValue=255)
        noise = np.random.default_rng(42).normal(0, 10, canvas.shape)
        canvas = (skewed * 0.45 + 80 + noise).clip(0, 255).astype(np.uint8)
    pixels = np.rot90(canvas, turns)
    return PageImage(
        pixels.shape[1],
        pixels.shape[0],
        np.repeat(pixels[:, :, None], 3, axis=2).tobytes(),
    )


@pytest.mark.parametrize("index", [0, 1, 2])
def test_local_ocr(index: int) -> None:
    title = [
        "FICHA DE AUTORIZACAO DE INTERNACAO",
        "RADIOLOGIA",
        "SERVICO DE HEMODINAMICA",
    ][index]
    template = TEMPLATES[index]
    first = page(title, template.medical_record.top, True, index, index == 2)
    last = page("DIGITALIZADOR", 0.35, False, -index, index == 2)
    pdf = PdfReading(Path("synthetic.pdf"), "", 2, first, last, date(2025, 5, 7))
    result = extract(pdf, TEMPLATES)
    assert result.scan_date == date(2025, 5, 7)
    assert result.template == template
    assert result.review_fields == ()
    for reading, expected in zip(
        [result.medical_record, result.registration, result.operator],
        ["123456", "789012", "ANA TESTE"],
        strict=True,
    ):
        assert reading is not None
        assert reading.text == expected
        assert reading.confidence is not None


def test_ambiguous_layout_and_manual_selection() -> None:
    template = TEMPLATES[1]
    first = page("RADIOLOGIA", 0.3, True, 0, False)
    last = page("DIGITALIZADOR", 0.35, False, 0, False)
    pdf = PdfReading(Path("synthetic.pdf"), "", 2, first, last)
    ambiguous = [template, template]
    assert extract(pdf, ambiguous).review_fields == ("layout",)
    corrected = extract(pdf, ambiguous, manual_template=template)
    assert corrected.medical_record and corrected.medical_record.text == "123456"
    assert corrected.review_fields == ()


def test_default_templates_share_undated_operator_page() -> None:
    from prontuarios.domain.templates import TEMPLATES as measured

    canvas = np.full((1684, 1191), 255, np.uint8)
    cv2.putText(
        canvas,
        "DOCUMENTO DIGITALIZADO POR: ANA TESTE",
        (100, 352),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.1,
        0,
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        "SETOR: TESTE",
        (300, 392),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.1,
        0,
        2,
        cv2.LINE_AA,
    )
    last = PageImage(1191, 1684, np.repeat(canvas[:, :, None], 3, axis=2).tobytes())
    canvas.fill(255)
    cv2.putText(
        canvas,
        "SERVICO DE HEMODINAMICA",
        (300, 110),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.2,
        0,
        3,
        cv2.LINE_AA,
    )
    first = PageImage(1191, 1684, np.repeat(canvas[:, :, None], 3, axis=2).tobytes())
    pdf = PdfReading(Path("synthetic.pdf"), "", 2, first, last)
    result = extract(pdf)
    assert result.template == measured[2]
    assert result.operator and result.operator.text == "ANA TESTE"
    assert result.scan_date is None
    assert result.review_fields == ("medical_record", "registration")


def test_ambulatory_form_with_shifted_fields_and_operator_line() -> None:
    from prontuarios.domain.templates import TEMPLATES as measured

    def render(lines: list[tuple[str, int, int, float]]) -> PageImage:
        canvas = np.full((1680, 1200), 255, np.uint8)
        for text, x, y, scale in lines:
            cv2.putText(
                canvas, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, 0, 1, cv2.LINE_AA
            )
        return PageImage(1200, 1680, np.repeat(canvas[:, :, None], 3, axis=2).tobytes())

    first = render(
        [
            ("FICHA DE ATENDIMENTO AMBULATORIAL", 310, 198, 0.9),
            ("Prontuario:", 58, 259, 0.55),
            ("001234", 168, 259, 0.62),
            ("Registro:", 303, 259, 0.55),
            ("789012", 397, 259, 0.62),
        ]
    )
    last = render(
        [
            ("DOCUMENTO DIGITALIZADO POR: ANA TESTE", 170, 300, 1.0),
            ("SETOR: TESTE", 300, 340, 1.0),
        ]
    )
    result = extract(PdfReading(Path("synthetic.pdf"), "", 2, first, last))
    assert result.template == measured[3]
    assert result.medical_record and result.medical_record.text == "001234"
    assert result.registration and result.registration.text == "789012"
    assert result.operator and result.operator.text == "ANA TESTE"


def test_mixed_headers_real_ocr(tmp_path: Path) -> None:
    import pypdfium2 as pdfium  # type: ignore[import-untyped]

    from prontuarios.infrastructure.ocr import check_patients
    from prontuarios.infrastructure.pdf import read_pdf

    path = tmp_path / "headers.pdf"
    # Build the PDF with PDFium to avoid requiring a desktop session.
    with pdfium.PdfDocument.new() as doc:
        for number in ["001", "001", "", "002", "002", ""]:
            page_obj = doc.new_page(600, 900)
            canvas = np.full((1800, 1200, 3), 255, np.uint8)
            if number:
                cv2.putText(
                    canvas,
                    "Prontuario: " + number,
                    (75, 150),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    1.5,
                    (0, 0, 0),
                    3,
                )
            cv2.putText(
                canvas,
                "Prontuario: 999",
                (75, 900),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.5,
                (0, 0, 0),
                3,
            )
            bitmap = pdfium.PdfBitmap.new_native(1200, 1800, pdfium.raw.FPDFBitmap_BGR)
            bitmap.to_numpy()[:] = canvas
            image = pdfium.PdfImage.new(doc)
            image.set_bitmap(bitmap)
            image.set_matrix(pdfium.PdfMatrix().scale(600, 900))
            page_obj.insert_obj(image)
            page_obj.gen_content()
            page_obj.close()
        doc.save(path)
    pdf = read_pdf(path)
    assert isinstance(pdf, PdfReading)
    from unittest.mock import patch

    with patch("prontuarios.infrastructure.ocr.following_headers") as headers:
        extract(pdf)
        headers.assert_not_called()
    assert check_patients(pdf) == (4,)


@pytest.mark.parametrize(
    "index,baseline", [(i, None) for i in range(4)] + [(0, 237), (0, 271), (2, 205)]
)
def test_mixed_check_uses_each_layout_without_field_labels(
    index: int, baseline: int | None
) -> None:
    from prontuarios.domain.ocr import normalize_title
    from prontuarios.domain.templates import TEMPLATES as measured
    from prontuarios.infrastructure.ocr import _header

    template = measured[index]
    # A cropped third of a 1200 x 1680 page. Only the layout identifies the numbers.
    image = np.full((560, 1200), 255, np.uint8)
    cv2.putText(
        image,
        normalize_title(template.title).upper(),
        (292, 112),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.78,
        0,
        2,
        cv2.LINE_AA,
    )
    for region, value in (
        (template.medical_record, "001234"),
        (template.registration, "789012"),
    ):
        x = int(600 * (region.left + region.right)) - 38
        y = baseline or int(840 * (region.top + region.bottom)) + 7
        cv2.putText(
            image, value, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.62, 0, 1, cv2.LINE_AA
        )
    assert _header(image) == ("001234", "789012")
