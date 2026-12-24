from unittest.mock import patch

import numpy as np
import pytest

from prontuarios.domain.ocr import (
    Extraction,
    Reading,
    Region,
    Template,
    normalize_title,
)
from prontuarios.infrastructure.ocr import OcrError, _read


def test_invalid_fields_are_not_silently_corrected() -> None:
    box = Region(0, 0, 1, 1)
    template = Template("Teste", box, box, box, "Digitalizador")
    result = Extraction(template, Reading("1O3", 92), Reading("", None))
    assert result.review_fields == ("medical_record", "registration", "operator")
    assert result.medical_record and result.medical_record.text == "1O3"
    assert Reading("00123", 80).is_identifier


def test_title_and_bounds() -> None:
    assert normalize_title("  AUTORIZAÇÃO — internação") == "autorizacao internacao"
    with pytest.raises(ValueError):
        Region(0.8, 0, 0.5, 1)


def test_unavailable_engine() -> None:
    with (
        patch("subprocess.run", side_effect=FileNotFoundError),
        pytest.raises(OcrError),
    ):
        _read(np.zeros((12, 12), dtype=np.uint8))


def test_operator_score_excludes_label_and_preserves_accents() -> None:
    words = ["DOCUMENTO", "DIGITALIZADO", "POR:", "ANA", "JÚLIA"]
    scores = [71, 78, 65, 92, 96]
    rows = [
        f"5\t1\t1\t1\t1\t1\t0\t0\t20\t10\t{score}\t{word}"
        for word, score in zip(words, scores, strict=True)
    ]
    with patch("subprocess.run") as run:
        run.return_value.stdout = "\n".join(rows).encode()
        result = _read(
            np.zeros((12, 12), dtype=np.uint8),
            line=True,
            label="DOCUMENTO DIGITALIZADO POR",
        )
        assert result.text == "ANA JÚLIA"
        assert result.confidence == 92
        run.return_value.stdout = "\n".join(rows[:3]).encode()
        assert _read(
            np.zeros((12, 12), dtype=np.uint8),
            line=True,
            label="DOCUMENTO DIGITALIZADO POR",
        ) == Reading("", None)


def test_low_confidence_does_not_discard_names_or_numeric_pair() -> None:
    box = Region(0, 0, 1, 1)
    template = Template("Teste", box, box, box, "Digitalizador")
    pair = (Reading("00123", 4), Reading("00456", 13))
    name = Reading("AN4 TESTE", 0)
    result = Extraction(template, *pair, name)
    assert result.operator == name
    assert result.review_fields == ()
    for missing in (None, Reading("  ", None)):
        assert Extraction(template, *pair, missing).review_fields == ("operator",)


def test_radiology_variant_requires_both_labels_in_order() -> None:
    from prontuarios.domain.templates import TEMPLATES
    from prontuarios.infrastructure.ocr import _identify

    radiology = TEMPLATES[1]
    variant = radiology.variant
    assert variant
    image = np.full((1120, 800), 255, dtype=np.uint8)
    with patch("prontuarios.infrastructure.ocr._read") as read:
        read.side_effect = [
            Reading(variant.title, 90),
            Reading("Prontuário Registro", 80),
        ]
        match = _identify(image, TEMPLATES)
        assert match and match[0] == radiology and match[2] == variant
        read.side_effect = [Reading(variant.title, 90), Reading("Registro", 80)] * 8
        assert _identify(image, TEMPLATES) is None


@pytest.mark.parametrize("text", ["00123", "12A34", "12-34", "12 34"])
def test_numeric_ocr_preserves_zeros_and_rejects_mixed_readings(text: str) -> None:
    with patch("subprocess.run") as run:
        run.return_value.stdout = f"5\t1\t1\t1\t1\t1\t0\t0\t20\t10\t90\t{text}".encode()
        result = _read(np.zeros((12, 12), dtype=np.uint8), line=True, digits_only=True)
        assert run.call_args.args[0][-3:] == [
            "-c",
            "tessedit_char_whitelist=0123456789",
            "tsv",
        ]
        assert result == (
            Reading("00123", 90) if text == "00123" else Reading("", None)
        )


def test_changes_require_comparable_numbers() -> None:
    from prontuarios.domain.ocr import header_identity, patient_changes

    headers = [
        "Prontuário: 001 Registro 89",
        "",
        "Prontuario: O02 Registro: 89",
        "Pront. 001 Reg. 90",
        "Prontuario 002",
        "",
        "Prontuario 002",
        "Prontuario: 12A",
        "Prontuario 001",
    ]
    assert patient_changes(map(header_identity, headers)) == (5, 9)
    assert patient_changes([("", "01"), ("", ""), ("", "02")]) == (3,)
    assert header_identity("Prontuario: 12-03 Registro 01B") == ("", "")
    assert header_identity("Prontuario 1 Prontuario 2") == ("", "")


def test_inpatient_title_retry_requires_specific_words() -> None:
    from prontuarios.domain.templates import inpatient_title_matches

    assert inpatient_title_matches("Ficha de autorizaçao de internação")
    assert inpatient_title_matches("Ficha de autorizaç de internação")
    assert not inpatient_title_matches("Ficha de atendimento de internação")
    assert not inpatient_title_matches("Ficha de autorização de cirurgia")


def test_ambiguous_registration_rows_keep_original_regions() -> None:
    from prontuarios.domain.templates import TEMPLATES
    from prontuarios.infrastructure.ocr import _aligned_fields

    template = TEMPLATES[0]
    image = np.full((1120, 800), 255, dtype=np.uint8)
    image[146:156, 690:710] = 0
    image[169:179, 690:710] = 0
    assert _aligned_fields(image, template) is template


@pytest.mark.parametrize("score,expected", [(80, "0012"), (50, "00127")])
def test_noisy_stroke_retry_preserves_zeros_and_best_reading(
    score: int, expected: str
) -> None:
    from prontuarios.infrastructure.ocr import _identifier

    image = np.full((32, 80), 255, dtype=np.uint8)
    image[9:24, 15:55] = 0
    image[5:28, 68:70] = 0
    with patch("prontuarios.infrastructure.ocr._read") as read:
        read.side_effect = [Reading("00127", 60), Reading("0012", score)]
        result = _identifier(image, Region(0, 0, 1, 1), compact=True, denoise=True)
        assert result.text == expected
        assert read.call_count == 2
        assert np.all(read.call_args.args[0][:, -40:] == 255)


def test_operator_outside_default_region_still_requires_label() -> None:
    from prontuarios.domain.templates import TEMPLATES
    from prontuarios.infrastructure.ocr import _operator
    from prontuarios.infrastructure.pdf import PageImage

    image = np.full((1120, 800, 3), 255, dtype=np.uint8)
    image[300:312, 100:400] = 0
    page = PageImage(800, 1120, image.tobytes())
    with patch("prontuarios.infrastructure.ocr._read") as read:
        read.return_value = Reading("ANA TESTE", 90)
        assert _operator(page, TEMPLATES[0]) == read.return_value
        assert read.call_args.kwargs["label"] == "DOCUMENTO DIGITALIZADO POR"
        assert np.any(read.call_args.args[0] < 150)
