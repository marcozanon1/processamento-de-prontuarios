import subprocess
from collections.abc import Sequence

import cv2
import numpy as np
from numpy.typing import NDArray

from prontuarios.domain.ocr import (
    Extraction,
    Reading,
    Region,
    Template,
    normalize_title,
)
from prontuarios.domain.templates import TEMPLATES
from prontuarios.infrastructure.pdf import PageImage, PdfReading

type Image = NDArray[np.uint8]
TESSERACT = "tesseract"


class OcrError(RuntimeError):
    """Local OCR failed, without exposing document contents."""


def _prepare(page: PageImage) -> Image:
    pixels = np.frombuffer(page.rgb, np.uint8).reshape(page.height, page.width, 3)
    gray = cv2.cvtColor(pixels, cv2.COLOR_RGB2GRAY)
    clean = cv2.medianBlur(gray, 3)
    _, binary = cv2.threshold(clean, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    return np.asarray(binary, dtype=np.uint8)


def _rotate(image: Image, angle: float) -> Image:
    h, w = image.shape
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1)
    rotated = cv2.warpAffine(image, matrix, (w, h), borderValue=255)
    return np.asarray(rotated, dtype=np.uint8)


def _deskew(image: Image) -> Image:
    # Horizontal text concentrates ink in fewer rows when aligned.
    sample = np.asarray(
        cv2.resize(image, (500, 700), interpolation=cv2.INTER_AREA), dtype=np.uint8
    )

    def score(angle: float) -> float:
        rows = (255 - _rotate(sample, angle)).sum(axis=1)
        return float(rows.var())

    angle = max(range(-5, 6), key=score)
    return _rotate(image, angle) if angle else image


def _read(image: Image, *, line: bool = False, label: str | None = None) -> Reading:
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise OcrError("Falha ao preparar a imagem.")
    try:
        process = subprocess.run(
            [
                TESSERACT,
                "stdin",
                "stdout",
                "-l",
                "por",
                "--psm",
                "7" if line else "6",
                "tsv",
            ],
            input=encoded.tobytes(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            capture_output=True,
            timeout=30,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        raise OcrError("Verifique o Tesseract e o idioma português.") from None

    words = []
    scores = []
    for row in process.stdout.decode("utf-8").splitlines():
        columns = row.split("\t", 11)
        if len(columns) == 12 and columns[0] == "5" and columns[11].strip():
            words.append(columns[11].strip())
            scores.append(float(columns[10]))
    if label:
        count = len(label.split())
        if normalize_title(" ".join(words[:count])) != normalize_title(label):
            return Reading("", None)
        words = words[count:]
        scores = scores[count:]
        if words and words[0] == ":":
            words, scores = words[1:], scores[1:]
    return Reading(" ".join(words), min(scores, default=None))


def _crop(image: Image, region: Region) -> Image:
    h, w = image.shape
    return image[
        int(region.top * h) : int(region.bottom * h),
        int(region.left * w) : int(region.right * w),
    ]


def _field(image: Image, region: Region, label: str | None = None) -> Reading:
    crop = _crop(image, region)
    if not crop.size or not np.any(crop < 128):
        return Reading("", None)
    return _read(crop, line=True, label=label)


def _identify(
    image: Image, templates: Sequence[Template], *, last: bool = False
) -> tuple[Template, Image] | None:
    headers = {t.header for t in templates}
    header = None if last or len(headers) != 1 else headers.pop()
    for turns in (0, 2, 1, 3):
        aligned = _deskew(np.rot90(image, turns))
        area = _crop(aligned, header) if header else aligned
        for scale in (1.0, 0.8):
            sample = (
                area
                if scale == 1
                else np.asarray(
                    cv2.resize(area, None, fx=scale, fy=scale), dtype=np.uint8
                )
            )
            title = normalize_title(_read(sample).text)
            matches = [
                t
                for t in templates
                if f" {normalize_title(t.last_page_title if last else t.title)} "
                in f" {title} "
            ]
            if len(matches) > 1:
                return None
            if matches:
                return matches[0], aligned
    return None


def extract(
    pdf: PdfReading,
    templates: Sequence[Template] = TEMPLATES,
    *,
    manual_template: Template | None = None,
    manual_turns: int = 0,
) -> Extraction:
    """Manual turns are counterclockwise quarter turns of the first page."""
    first = _prepare(pdf.first_page)
    if manual_template is None:
        match = _identify(first, templates)
        if match is None:
            return Extraction(None, scan_date=pdf.creation_date)
        template, aligned = match
    else:
        template = manual_template
        aligned = _deskew(np.rot90(first, manual_turns))

    last = first if pdf.last_page is pdf.first_page else _prepare(pdf.last_page)
    end = _identify(last, [template], last=True)
    return Extraction(
        template,
        _field(aligned, template.medical_record),
        _field(aligned, template.registration),
        _field(end[1], template.operator, template.operator_label) if end else None,
        scan_date=pdf.creation_date,
    )
