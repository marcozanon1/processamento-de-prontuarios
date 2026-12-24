import subprocess
from collections.abc import Iterator, Sequence
from dataclasses import replace

import cv2
import numpy as np
from numpy.typing import NDArray

from prontuarios.domain.ocr import (
    Extraction,
    IdentifierVariant,
    Identity,
    Reading,
    Region,
    Template,
    header_identity,
    normalize_title,
    patient_changes,
)
from prontuarios.domain.templates import (
    IDENTIFIER_ROWS,
    INPATIENT_TITLE,
    TEMPLATES,
    WIDE_OPERATOR_LINE,
    inpatient_title_matches,
)
from prontuarios.infrastructure.pdf import PageImage, PdfReading, following_headers

type Image = NDArray[np.uint8]
TESSERACT = "tesseract"


class OcrError(RuntimeError):
    """Local OCR failed, without exposing document contents."""


def _prepare(page: PageImage, *, binary: bool = True) -> Image:
    pixels = np.frombuffer(page.rgb, np.uint8).reshape(page.height, page.width, 3)
    gray = cv2.cvtColor(pixels, cv2.COLOR_RGB2GRAY)
    if not binary:
        return np.asarray(gray, dtype=np.uint8)
    clean = cv2.medianBlur(gray, 3)
    _, thresholded = cv2.threshold(clean, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    return np.asarray(thresholded, dtype=np.uint8)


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


def _read(
    image: Image,
    *,
    line: bool = False,
    label: str | None = None,
    digits_only: bool = False,
) -> Reading:
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise OcrError("Falha ao preparar a imagem.")
    options = ["-c", "tessedit_char_whitelist=0123456789"] if digits_only else []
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
                *options,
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

    lines: dict[tuple[str, ...], list[tuple[str, float]]] = {}
    for row in process.stdout.decode("utf-8").splitlines():
        columns = row.split("\t", 11)
        if len(columns) == 12 and columns[0] == "5" and columns[11].strip():
            key = tuple(columns[1:5])
            lines.setdefault(key, []).append((columns[11].strip(), float(columns[10])))
    tokens = [token for group in lines.values() for token in group]
    if label:
        count = len(label.split())
        matches = [
            group[count:]
            for group in lines.values()
            if normalize_title(" ".join(word for word, _ in group[:count]))
            == normalize_title(label)
        ]
        if len(matches) != 1:
            return Reading("", None)
        tokens = matches[0]
    words = [word for word, _ in tokens]
    scores = [score for _, score in tokens]
    if label and words and words[0] == ":":
        words, scores = words[1:], scores[1:]
    reading = Reading(" ".join(words), min(scores, default=None))
    if digits_only and not reading.is_identifier:
        return Reading("", None)
    return reading


def _crop(image: Image, region: Region) -> Image:
    h, w = image.shape
    return image[
        int(region.top * h) : int(region.bottom * h),
        int(region.left * w) : int(region.right * w),
    ]


def _field(
    image: Image, region: Region, label: str | None = None, *, digits_only: bool = False
) -> Reading:
    crop = _crop(image, region)
    if not crop.size or not np.any(crop < 128):
        return Reading("", None)
    return _read(crop, line=True, label=label, digits_only=digits_only)


def _enlarge(crop: Image, scale: int = 3) -> Image:
    sample = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    padded = cv2.copyMakeBorder(sample, 15, 15, 15, 15, cv2.BORDER_CONSTANT, value=255)
    return np.asarray(padded, dtype=np.uint8)


def _aligned_fields(image: Image, template: Template) -> Template:
    """Center both fields on a single complete registration line, if visible."""
    search = IDENTIFIER_ROWS.get(template)
    if not search:
        return template
    area = _crop(image, search)
    width = area.shape[1]
    rows = (area[:, width // 3 : 2 * width // 3] < 128).sum(axis=1) > 1
    spans = np.flatnonzero(np.diff(np.r_[0, rows, 0])).reshape(-1, 2)
    height = len(image)
    lines = [
        (a, b)
        for a, b in spans
        if 0 < a and b < len(rows) and 7 <= (b - a) * 1120 / height <= 17
    ]
    if len(lines) != 1:
        return template
    a, b = lines[0]
    center = (int(search.top * height) + (a + b) / 2) / height

    def shift(region: Region) -> Region:
        return replace(region, top=center - 14 / 1120, bottom=center + 14 / 1120)

    return replace(
        template,
        medical_record=shift(template.medical_record),
        registration=shift(template.registration),
    )


def _identifier(
    image: Image, region: Region, *, compact: bool, denoise: bool = False
) -> Reading:
    if not compact:
        return _field(image, region, digits_only=True)
    crop = _crop(image, region)
    h, w = crop.shape
    if not crop.size:
        return Reading("", None)
    # Discard rules and fragments crossing the top or bottom of the window.
    _, components, boxes, _ = cv2.connectedComponentsWithStats(
        (crop < 150).astype(np.uint8)
    )
    edges = (boxes[:, 1] == 0) | (boxes[:, 1] + boxes[:, 3] == h)
    edges[0] = False
    crop = crop.copy()
    crop[edges[components]] = 255
    # Locate the line nearest the middle, ignoring adjacent rows at the edges.
    rows = (crop[:, w // 3 : 2 * w // 3] < 128).sum(axis=1) > 1
    spans = np.flatnonzero(np.diff(np.r_[0, rows, 0])).reshape(-1, 2)
    if not len(spans):
        return Reading("", None)
    top, bottom = max(
        spans, key=lambda span: span[1] - span[0] - 0.4 * abs(sum(span) - h)
    )
    crop = crop[max(0, top - 2) : bottom + 2]
    # A shifted label can end inside the crop. Locate its colon or word gap.
    ink = crop < 150
    _, _, stats, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8))
    dots = [
        (x, y, b)
        for x, y, b, d, _ in stats[1:]
        if x < w * 0.45 and max(b, d) <= crop.shape[0] * 0.30
    ]
    ends = [
        max(x + b, u + c)
        for x, y, b in dots
        for u, v, c in dots
        if abs(x - u) <= 1 and v - y > crop.shape[0] * 0.25
    ]
    blank = ~ink.any(axis=0)
    gaps = np.flatnonzero(np.diff(np.r_[0, blank, 0])).reshape(-1, 2)
    left = max(
        ends,
        default=max((b for a, b in gaps if b - a >= 6 and b < w * 0.46), default=0),
    )
    # Ignore isolated marks separated from the number by a full line height.
    right = min(
        (
            a
            for a, b in gaps
            if a > max(left, w * 0.4) and b < w and b - a > crop.shape[0]
        ),
        default=w,
    )
    crop = crop[:, left:right]
    if not crop.size:
        return Reading("", None)
    original = crop.copy()
    crop[crop > 165] = 255
    result = _read(_enlarge(crop), line=True, digits_only=True)
    if denoise and (result.confidence or 0) < 85:
        # A trailing stroke crossing both margins can look like another digit.
        _, labels, boxes, _ = cv2.connectedComponentsWithStats(
            (original < 150).astype(np.uint8)
        )
        strokes = (boxes[:, 3] == len(original)) & (
            boxes[:, 0] > original.shape[1] * 0.75
        )
        if strokes.any():
            clean = original.copy()
            clean[strokes[labels]] = 255
        else:
            clean = np.asarray(cv2.medianBlur(original, 3), dtype=np.uint8)
        retry = _read(_enlarge(clean, 2), line=True, digits_only=True)
        if retry.is_identifier and (retry.confidence or 0) > (result.confidence or 0):
            return retry
    if result.is_identifier:
        return result
    retry = _read(_enlarge(original), line=True, digits_only=True)
    return retry if retry.is_identifier else result


def _operator(page: PageImage, template: Template) -> Reading | None:
    if (
        not template.operator_label
        or template.last_page_title != template.operator_label
    ):
        image = _prepare(page)
        end = _identify(image, [template], last=True)
        return (
            _field(end[1], template.operator, template.operator_label) if end else None
        )
    image = _prepare(page, binary=False)
    for turns in (0, 2, 1, 3):
        aligned = _deskew(np.rot90(image, turns))
        area = _crop(aligned, template.operator).copy()
        if not area.size or not np.any(area < 150):
            if template not in IDENTIFIER_ROWS:
                continue
            area = _crop(aligned, WIDE_OPERATOR_LINE).copy()
            if not area.size or not np.any(area < 150):
                continue
        _, components, boxes, _ = cv2.connectedComponentsWithStats(
            (area < 150).astype(np.uint8)
        )
        area[
            boxes[:, cv2.CC_STAT_AREA][np.asarray(components, dtype=np.int32)] < 12
        ] = 255
        for scale in (1.0, 1.5, 0.8):
            sample = cv2.resize(area, None, fx=scale, fy=scale)
            reading = _read(
                np.asarray(sample, dtype=np.uint8), label=template.operator_label
            )
            if reading.text:
                return reading
        if template in IDENTIFIER_ROWS:
            reading = _read(
                _crop(aligned, WIDE_OPERATOR_LINE), label=template.operator_label
            )
            if reading.text:
                return reading
    return None


def _variant(image: Image, template: Template) -> IdentifierVariant | None:
    variant = template.variant
    if variant:
        labels = _crop(image, variant.labels)
        if labels.size and normalize_title(_read(labels).text) == "prontuario registro":
            return variant
    return None


def _identify(
    image: Image,
    templates: Sequence[Template],
    *,
    last: bool = False,
    orientations: Sequence[int] = (0, 2, 1, 3),
) -> tuple[Template, Image, IdentifierVariant | None] | None:
    headers = {t.header for t in templates}
    header = None if last or len(headers) != 1 else headers.pop()
    for turns in orientations:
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
            matches: list[tuple[Template, Image, IdentifierVariant | None]] = []
            for template in templates:
                expected = template.last_page_title if last else template.title
                if f" {normalize_title(expected)} " in f" {title} ":
                    matches.append((template, aligned, None))
                elif not last and template.variant:
                    alternate = normalize_title(template.variant.title)
                    if f" {alternate} " in f" {title} ":
                        variant = _variant(aligned, template)
                        if variant:
                            matches.append((template, aligned, variant))
            if len(matches) > 1:
                return None
            if matches:
                return matches[0]
        if not last and TEMPLATES[0] in templates:
            band = _crop(aligned, INPATIENT_TITLE)
            if np.any(band < 150) and inpatient_title_matches(_read(band).text):
                return TEMPLATES[0], aligned, None
    return None


def _identifiers(
    image: Image, template: Template, variant: IdentifierVariant | None
) -> tuple[Reading, Reading]:
    fields = variant or _aligned_fields(image, template)

    def read(region: Region) -> Reading:
        return _identifier(
            image,
            region,
            compact=template.compact_identifiers,
            denoise=template in IDENTIFIER_ROWS,
        )

    return read(fields.medical_record), read(fields.registration)


def extract(
    pdf: PdfReading,
    templates: Sequence[Template] = TEMPLATES,
    *,
    manual_template: Template | None = None,
    manual_turns: int = 0,
) -> Extraction:
    """Manual turns are counterclockwise quarter turns of the first page."""
    candidates = (manual_template,) if manual_template else templates
    first = _prepare(
        pdf.first_page, binary=not any(t.compact_identifiers for t in candidates)
    )
    if manual_template is None:
        match = _identify(first, templates)
        if match is None:
            return Extraction(None, scan_date=pdf.creation_date)
        template, aligned, variant = match
    else:
        template = manual_template
        aligned = _deskew(np.rot90(first, manual_turns))
        variant = _variant(aligned, template)

    return Extraction(
        template,
        *_identifiers(aligned, template, variant),
        _operator(pdf.last_page, template),
        scan_date=pdf.creation_date,
    )


def _header(image: Image) -> Identity:
    if not image.size or not np.any(image < 150):
        return "", ""
    # Templates use full-page coordinates. Keep the missing two thirds blank.
    page = np.full((3 * len(image), image.shape[1]), 255, dtype=np.uint8)
    page[: len(image)] = image
    match = _identify(page, TEMPLATES, orientations=(0,))
    if match is None:
        return header_identity(_read(image).text)

    template, aligned, variant = match
    first, second = _identifiers(aligned, template, variant)
    record = first.text if first.is_identifier else ""
    registration = second.text if second.is_identifier else ""
    if record and registration:
        return record, registration
    fallback = header_identity(_read(image).text)
    return record or fallback[0], registration or fallback[1]


def _identities(pdf: PdfReading) -> Iterator[Identity]:
    first = _prepare(pdf.first_page, binary=False)
    yield _header(first[: len(first) // 3])
    for page in following_headers(pdf):
        yield _header(_prepare(page, binary=False))


def check_patients(pdf: PdfReading) -> tuple[int, ...]:
    """Inspect headers only when explicitly checking for mixed records."""
    return patient_changes(_identities(pdf)) if pdf.page_count > 1 else ()
