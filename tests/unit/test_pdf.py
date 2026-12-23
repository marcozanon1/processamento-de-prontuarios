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


def test_split_moves_original_and_appends_final_page_once(tmp_path: Path) -> None:
    from prontuarios.application.documents import SplitRequest
    from prontuarios.infrastructure.pdf import (
        discover_pdfs,
        following_headers,
        split_pdf,
    )

    path = tmp_path / "source.pdf"
    original = make_pdf("1 0 0", "0 1 0", "0 0 1", "1 0 1", "0 0 0")
    path.write_bytes(original)
    request = SplitRequest(sha256(original).hexdigest(), (3, 4))
    parts = split_pdf(path, request, lambda _: None)
    assert not path.exists()
    assert (tmp_path / "Originais SAME" / path.name).read_bytes() == original
    assert (
        [p.path for p in parts]
        == list(discover_pdfs([tmp_path]))
        == [tmp_path / f"source-parte-{number:03}.pdf" for number in range(1, 4)]
    )
    assert [p.pages for p in parts] == [3, 2, 2]
    for part, color in zip(
        parts, [b"\xff\0\0", b"\0\0\xff", b"\xff\0\xff"], strict=True
    ):
        pdf = read_pdf(part.path)
        assert isinstance(pdf, PdfReading)
        assert pdf.sha256 == part.sha256 and pdf.page_count == part.pages
        assert pdf.first_page.rgb[:3] == color
        assert pdf.last_page.rgb[:3] == b"\0\0\0"
        if part.pages == 3:
            middle, last = following_headers(pdf)
            assert middle.rgb[:3] == b"\0\xff\0"
            assert middle.height == last.height == pdf.first_page.height // 3
    for starts in [(), (1,), (5,), (4, 3), (2, 2)]:
        with pytest.raises(ValueError):
            SplitRequest(request.digest, starts).ranges(5)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError):
        split_pdf(path, request, lambda _: None)


def test_failed_split_does_not_expose_partial_batch(tmp_path: Path) -> None:
    from unittest.mock import patch

    from prontuarios.application.documents import SplitRequest
    from prontuarios.infrastructure.pdf import discover_pdfs, split_pdf

    path = tmp_path / "source.pdf"
    original = make_pdf("1 0 0", "0 1 0", "0 0 1")
    path.write_bytes(original)
    with patch("os.fsync", side_effect=[None, OSError]), pytest.raises(OSError):
        split_pdf(
            path, SplitRequest(sha256(original).hexdigest(), (2,)), lambda _: None
        )
    assert path.read_bytes() == original
    assert list(discover_pdfs([tmp_path])) == [path]


@pytest.mark.parametrize(
    "existing", ["Originais SAME/source.pdf", "source-parte-002.pdf"]
)
def test_split_refuses_collisions(tmp_path: Path, existing: str) -> None:
    from prontuarios.application.documents import SplitRequest
    from prontuarios.infrastructure.pdf import split_pdf

    path = tmp_path / "source.pdf"
    original = make_pdf("1 0 0", "0 1 0", "0 0 1")
    path.write_bytes(original)
    occupied = tmp_path / existing
    occupied.parent.mkdir(exist_ok=True)
    occupied.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        split_pdf(
            path, SplitRequest(sha256(original).hexdigest(), (2,)), lambda _: None
        )
    assert path.read_bytes() == original
    assert occupied.read_bytes() == b"existing"
    assert not (tmp_path / "source-parte-001.pdf").exists()


def test_split_keeps_source_if_registration_fails(tmp_path: Path) -> None:
    from prontuarios.application.documents import Part, SplitRequest
    from prontuarios.infrastructure.pdf import split_pdf

    archive = tmp_path / "Originais SAME"
    archive.mkdir()
    path = tmp_path / "source.pdf"
    original = make_pdf("1 0 0", "0 1 0", "0 0 1")
    path.write_bytes(original)

    def fail(parts: list[Part]) -> None:
        assert all(part.path.is_file() for part in parts)
        assert (archive / path.name).read_bytes() == original
        raise RuntimeError

    with pytest.raises(RuntimeError):
        split_pdf(path, SplitRequest(sha256(original).hexdigest(), (2,)), fail)
    assert path.read_bytes() == original
