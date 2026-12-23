import os
import shutil
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pypdfium2 as pdfium  # type: ignore[import-untyped]
import pytest

from prontuarios.application.filing import destination_path
from prontuarios.application.lookup import Encounter
from prontuarios.domain.dates import ClinicalRecord, RecordType
from prontuarios.infrastructure import transfer
from prontuarios.infrastructure.pdf import PdfReading, read_pdf
from prontuarios.infrastructure.transfer import TransferStatus, move_pdf

INTERNAL = Encounter(
    "00123",
    "456",
    "  José da Silva  ",
    "001.234.567-89",
    "71",
    " Saúde/Plano: A ",
    ClinicalRecord(RecordType.INTERNAL, date(2020, 12, 1), date(2025, 4, 9)),
    encounter_id="101",
)
EXTERNAL = replace(
    INTERNAL,
    cpf=None,
    clinical=replace(INTERNAL.clinical, record_type=RecordType.EXTERNAL),
)


@pytest.fixture
def pdf(tmp_path: Path) -> PdfReading:
    path = tmp_path / "input.pdf"
    with pdfium.PdfDocument.new() as doc:
        doc.new_page(595, 842)
        doc.save(path)
    result = read_pdf(path)
    assert isinstance(result, PdfReading)
    return result


@pytest.mark.parametrize(
    ("record", "relative"),
    [
        (
            INTERNAL,
            "interno/2020/12/"
            "JOSE DA SILVA_00123456789_2020-12-01_456_00123_SAUDE-PLANO- A.pdf",
        ),
        (
            EXTERNAL,
            "externo/2025/4/"
            "JOSE DA SILVA_SEM-CPF_2025-04-09_456_00123_SAUDE-PLANO- A.pdf",
        ),
    ],
)
def test_move_verified_pdf(
    pdf: PdfReading, tmp_path: Path, record: Encounter, relative: str
) -> None:
    root = tmp_path / "new"
    original = pdf.path.read_bytes()
    target = root / relative
    assert destination_path(record, root) == target
    assert not root.exists()
    digest = transfer._digest
    verified = []

    def check(path: Path) -> str:
        assert pdf.path.exists()
        verified.append(path)
        return digest(path)

    with patch.object(transfer, "_digest", side_effect=check):
        assert move_pdf(pdf, record, root) is TransferStatus.MOVED
    assert verified[0].suffix == ".tmp"
    assert target in verified and pdf.path in verified
    assert target.read_bytes() == original
    assert not pdf.path.exists()
    assert not list(root.rglob("*.tmp"))


def test_windows_characters(tmp_path: Path) -> None:
    record = replace(INTERNAL, patient_name='A<>:"/\\|?*\x01B')
    assert destination_path(record, tmp_path).name.startswith("A----------B_")


@pytest.mark.parametrize(
    "record",
    [
        replace(INTERNAL, patient_name="X" * 260),
        replace(INTERNAL, cpf="---"),
        replace(INTERNAL, insurance_name=" "),
    ],
)
def test_invalid_name_keeps_source(
    pdf: PdfReading, tmp_path: Path, record: Encounter
) -> None:
    assert move_pdf(pdf, record, tmp_path) is TransferStatus.INVALID_NAME
    assert pdf.path.is_file()


def test_same_file(pdf: PdfReading, tmp_path: Path) -> None:
    target = destination_path(INTERNAL, tmp_path)
    target.parent.mkdir(parents=True)
    pdf.path.rename(target)
    same = replace(pdf, path=target)
    assert move_pdf(same, INTERNAL, tmp_path) is TransferStatus.SAME_FILE
    assert target.is_file()


@pytest.mark.parametrize("identical", [True, False])
def test_existing_destination(pdf: PdfReading, tmp_path: Path, identical: bool) -> None:
    target = destination_path(INTERNAL, tmp_path)
    target.parent.mkdir(parents=True)
    original = pdf.path.read_bytes()
    existing = original if identical else b"other"
    target.write_bytes(existing)
    assert move_pdf(pdf, INTERNAL, tmp_path) is TransferStatus.CONFLICT
    assert target.read_bytes() == existing
    assert pdf.path.read_bytes() == original


def test_collision_during_publication(pdf: PdfReading, tmp_path: Path) -> None:
    publish = transfer._publish

    def race(temporary: Path, destination: Path) -> None:
        destination.write_bytes(b"another writer")
        publish(temporary, destination)

    with patch.object(transfer, "_publish", side_effect=race):
        assert move_pdf(pdf, INTERNAL, tmp_path) is TransferStatus.CONFLICT
    assert destination_path(INTERNAL, tmp_path).read_bytes() == b"another writer"
    assert pdf.path.exists()
    assert not list(tmp_path.rglob("*.tmp"))


def test_changed_before_transfer(pdf: PdfReading, tmp_path: Path) -> None:
    pdf.path.write_bytes(b"changed since OCR")
    assert move_pdf(pdf, INTERNAL, tmp_path) is TransferStatus.SOURCE_CHANGED
    assert pdf.path.read_bytes() == b"changed since OCR"
    assert not destination_path(INTERNAL, tmp_path).exists()


def test_corrupt_copy(pdf: PdfReading, tmp_path: Path) -> None:
    with patch.object(shutil, "copyfileobj"):
        assert move_pdf(pdf, INTERNAL, tmp_path) is TransferStatus.INTEGRITY_ERROR
    assert pdf.path.exists()
    assert not destination_path(INTERNAL, tmp_path).exists()
    assert not list(tmp_path.rglob("*.tmp"))


def test_network_failure(pdf: PdfReading, tmp_path: Path) -> None:
    original = pdf.path.read_bytes()
    with patch.object(os, "fsync", side_effect=OSError):
        assert move_pdf(pdf, INTERNAL, tmp_path) is TransferStatus.IO_ERROR
    assert pdf.path.read_bytes() == original
    assert not destination_path(INTERNAL, tmp_path).exists()
    assert not list(tmp_path.rglob("*.tmp"))


@pytest.mark.parametrize("failure", ["network", "source", "destination", "delete"])
def test_after_publication(pdf: PdfReading, tmp_path: Path, failure: str) -> None:
    publish = transfer._publish
    target = destination_path(INTERNAL, tmp_path)
    unlink = Path.unlink

    def interrupt(temporary: Path, destination: Path) -> None:
        publish(temporary, destination)
        if failure == "network":
            raise OSError
        if failure == "source":
            pdf.path.write_bytes(b"modified")
        if failure == "destination":
            destination.write_bytes(b"corrupt")

    def remove(path: Path, missing_ok: bool = False) -> None:
        if failure == "delete" and path == pdf.path:
            raise PermissionError
        unlink(path, missing_ok=missing_ok)

    with (
        patch.object(transfer, "_publish", side_effect=interrupt),
        patch.object(Path, "unlink", remove),
    ):
        assert move_pdf(pdf, INTERNAL, tmp_path) is TransferStatus.CHECK_DESTINATION
    assert pdf.path.exists() and target.exists()
    if failure == "source":
        assert pdf.path.read_bytes() == b"modified"
