from hashlib import sha256
from pathlib import Path

import pytest

from prontuarios.infrastructure.pdf import (
    PdfError,
    PdfReading,
    read_pdf,
    read_selection,
)


def make_pdf(*colors: str) -> bytes:
    """Build synthetic pages with solid RGB fills and a valid cross-reference table."""
    kids = " ".join(f"{3 + i * 2} 0 R" for i in range(len(colors)))
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Count {len(colors)} /Kids [{kids}] >>",
    ]
    for color in colors:
        stream = f"{color} rg 0 0 595 842 re f\n"
        objects.extend(
            [
                "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                f"/Resources << >> /Contents {len(objects) + 2} 0 R >>",
                f"<< /Length {len(stream)} >>\nstream\n{stream}endstream",
            ]
        )
    data = "%PDF-1.4\n"
    offsets = ""
    for number, obj in enumerate(objects, 1):
        offsets += f"{len(data):010} 00000 n \n"
        data += f"{number} 0 obj\n{obj}\nendobj\n"
    size = len(objects) + 1
    xref = len(data)
    data += f"xref\n0 {size}\n0000000000 65535 f \n{offsets}"
    data += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return data.encode("ascii")


def test_individual_standard_name_and_page_order(tmp_path: Path) -> None:
    path = tmp_path / "TESTE_SEM-CPF_2025-04-09_123_456_TESTE.pdf"
    original = make_pdf("1 0 0", "0 1 0", "0 0 1")
    path.write_bytes(original)
    (tmp_path / "ignored.pdf").write_bytes(b"invalid")

    (result,) = read_selection([path])

    assert isinstance(result, PdfReading)
    assert result.path == path
    assert result.page_count == 3
    assert result.sha256 == sha256(original).hexdigest()
    assert (result.first_page.width, result.first_page.height) == (1190, 1684)
    assert result.first_page.rgb == b"\xff\x00\x00" * (1190 * 1684)
    assert result.last_page.rgb == b"\x00\x00\xff" * (1190 * 1684)
    assert path.read_bytes() == original


@pytest.mark.parametrize("count", [1, 100])
def test_recursive_selection(tmp_path: Path, count: int) -> None:
    nested = tmp_path / "sub" / "nested"
    nested.mkdir(parents=True)
    (nested / "ignored.txt").write_text("test")
    original = make_pdf("0 1 0")
    paths = {nested / f"{i}.PDF" for i in range(count)}
    for path in paths:
        path.write_bytes(original)

    remaining = paths.copy()
    for item in read_selection([tmp_path]):
        remaining.remove(item.path)
        assert isinstance(item, PdfReading)
        assert item.page_count == 1
        assert item.first_page is item.last_page
        assert item.path.read_bytes() == original
    assert not remaining


@pytest.mark.parametrize("data", [b"", b"invalid PDF"])
def test_invalid_file_does_not_hide_next_result(tmp_path: Path, data: bytes) -> None:
    invalid = tmp_path / "invalid.pdf"
    valid = tmp_path / "valid.pdf"
    invalid.write_bytes(data)
    valid.write_bytes(make_pdf("1 1 1"))

    failure, success = read_selection([invalid, valid])

    assert isinstance(failure, PdfError)
    assert failure.path == invalid
    assert invalid.read_bytes() == data
    assert isinstance(success, PdfReading)
    assert success.path == valid


def test_missing_file(tmp_path: Path) -> None:
    path = tmp_path / "missing.pdf"
    result = read_pdf(path)
    assert isinstance(result, PdfError)
    assert result.path == path


def test_creation_time_precedes_modification_time_as_source(tmp_path: Path) -> None:
    from datetime import date, datetime
    from types import SimpleNamespace
    from unittest.mock import patch

    path = tmp_path / "test.pdf"
    path.write_bytes(make_pdf("1 1 1"))
    created = datetime(2025, 4, 8, 23, 59).timestamp()
    metadata = SimpleNamespace(st_birthtime=created, st_mtime=1, st_ctime=2)
    with patch("os.fstat", return_value=metadata):
        result = read_pdf(path)
    assert isinstance(result, PdfReading)
    assert result.creation_date == date(2025, 4, 8)


def test_unavailable_creation_time_preserves_pdf(tmp_path: Path) -> None:
    from unittest.mock import patch

    path = tmp_path / "test.pdf"
    path.write_bytes(make_pdf("1 1 1"))
    with patch("os.fstat", side_effect=OSError):
        result = read_pdf(path)
    assert isinstance(result, PdfReading)
    assert result.creation_date is None
