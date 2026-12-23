import sqlite3
from contextlib import AbstractContextManager
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import pypdfium2 as pdfium  # type: ignore[import-untyped]
import pytest

from prontuarios.application.filing import destination_path
from prontuarios.application.lookup import Encounter, LookupIssue
from prontuarios.domain.dates import ClinicalRecord, RecordType
from prontuarios.domain.ocr import Extraction, Reading
from prontuarios.domain.templates import TEMPLATES
from prontuarios.infrastructure.pdf import PdfError, PdfReading, read_pdf
from prontuarios.infrastructure.storage import LocalStore, open_store
from prontuarios.infrastructure.transfer import TransferStatus

DAY = date(2025, 5, 7)
SCAN = date(2025, 4, 30)
ENCOUNTER = Encounter(
    "001",
    "987",
    "Paciente Teste",
    None,
    "07",
    "Plano",
    ClinicalRecord(RecordType.INTERNAL, admission_date=date(2024, 1, 2)),
    encounter_id="101",
)
OCR = Extraction(
    TEMPLATES[0], Reading("001", 12), Reading("987", 99), Reading("MARC0", 41), SCAN
)


@pytest.fixture
def pdf(tmp_path: Path) -> PdfReading:
    path = tmp_path / "synthetic.pdf"
    with pdfium.PdfDocument.new() as doc:
        doc.new_page(595, 842)
        doc.save(path)
    result = read_pdf(path)
    assert isinstance(result, PdfReading)
    return replace(result, creation_date=SCAN)


def test_reopen_history_settings_and_corrections(
    pdf: PdfReading, tmp_path: Path
) -> None:
    db = tmp_path / "history.sqlite"
    with open_store(db) as store:
        assert store.settings()["retention_days"] is None
        store.configure(tmp_path, 30)
        batch = store.start_batch()
        operator = store.add_operator("MARCO TESTE")
        first = store.save_attempt(batch, pdf, DAY, OCR, ENCOUNTER)
        second = store.save_attempt(
            batch,
            replace(pdf, creation_date=None),
            DAY,
            replace(OCR, operator=Reading("MARIA", 86), scan_date=None),
            ENCOUNTER,
        )
        assert [r["id"] for r in store.operator_candidates("MAR%")] == [first, second]
        store.correct_operator([first], operator)
        store.finish_batch(batch)
    with open_store(db) as reopened:
        assert dict(reopened.settings()) == {
            "id": 1,
            "destination_root": str(tmp_path),
            "retention_days": 30,
        }
        assert reopened.batches()[0]["finished_at"]
        assert reopened.operators()[0]["name"] == "MARCO TESTE"
        a, b = reopened.history(batch)
        assert a["ocr_operator"] == "MARC0" and a["operator_name"] == "MARCO TESTE"
        assert a["operator_confidence"] == 41
        assert b["operator_name"] == "MARIA"
        assert a["patient_name"] == "Paciente Teste" and a["cpf"] is None
        assert a["record_type"] == "interno" and a["filing_date"] == "2024-01-02"
        assert a["medical_record"] == "001" and a["registration"] == "987"
        assert a["insurance_name"] == "Plano" and a["pages"] == 1
        assert a["sha256"] == pdf.sha256 == b["sha256"]
        assert a["scanned_on"] == a["reporting_date"] == SCAN.isoformat()
        assert a["used_processing_date"] == 0 and b["used_processing_date"] == 1
        assert b["scanned_on"] is None and b["reporting_date"] == DAY.isoformat()
        assert not reopened.has_completed(pdf.sha256)
    assert b"%PDF-" not in db.read_bytes()


def test_atomic_corrections_and_invalid_settings(
    pdf: PdfReading, tmp_path: Path
) -> None:
    with open_store(tmp_path / "local.db") as store:
        attempt = store.save_attempt(store.start_batch(), pdf, DAY, OCR)
        operator = store.add_operator("MARCO")
        with pytest.raises(ValueError):
            store.correct_operator([attempt, 999], operator)
        assert store.history()[0]["operator_id"] is None
        with pytest.raises(sqlite3.IntegrityError):
            store.correct_operator([attempt], 999)
        with pytest.raises(sqlite3.IntegrityError):
            store.configure(tmp_path, -1)
        assert store.settings()["destination_root"] is None
        with pytest.raises(sqlite3.IntegrityError):
            store.save_attempt(999, pdf, DAY)
        assert len(store.history()) == 1


def test_pending_and_errors_survive_reopening(pdf: PdfReading, tmp_path: Path) -> None:
    db = tmp_path / "history.db"
    with open_store(db) as store:
        batch = store.start_batch()
        store.save_attempt(
            batch, pdf, DAY, replace(OCR, operator=None), LookupIssue.NOT_FOUND
        )
        store.save_attempt(batch, PdfError(tmp_path / "bad.pdf", "PDF inválido"), DAY)
        store.save_attempt(batch, pdf, DAY, OCR, LookupIssue.UNAVAILABLE)
        store.finish_batch(batch)
    with open_store(db) as store:
        assert [(r["kind"], r["reason"]) for r in store.issues()] == [
            ("review", "operator"),
            ("review", LookupIssue.NOT_FOUND.value),
            ("error", "PDF inválido"),
            ("error", LookupIssue.UNAVAILABLE.value),
        ]
        store.resolve_issue(store.issues()[0]["id"])
    with open_store(db) as store:
        assert len(store.issues()) == 3
        assert len(store.issues(open_only=False)) == 4


def test_expiry_preview_only(pdf: PdfReading, tmp_path: Path) -> None:
    original = pdf.path.read_bytes()
    with open_store(tmp_path / "local.db") as store:
        batch = store.start_batch()
        old = store.save_attempt(batch, pdf, DAY, OCR, ENCOUNTER)
        store.save_attempt(batch, pdf, DAY, Extraction(None))
        store.finish_batch(batch)
        store.save_attempt(store.start_batch(), pdf, DAY)
        assert store.expired_attempts(date.max) == []
        store.configure(tmp_path, 30)
        assert store.expired_attempts(DAY + timedelta(days=30)) == []
        assert store.expired_attempts(DAY + timedelta(days=31)) == [old]
        assert len(store.history()) == 3
    assert pdf.path.read_bytes() == original


def test_verified_transfer_and_repeat(pdf: PdfReading, tmp_path: Path) -> None:
    db = tmp_path / "history.db"
    data = pdf.path.read_bytes()
    with open_store(db) as store:
        attempt = store.save_attempt(store.start_batch(), pdf, DAY, OCR, ENCOUNTER)
        assert store.transfer(attempt, pdf, ENCOUNTER, tmp_path) is TransferStatus.MOVED
    assert not pdf.path.exists()
    with open_store(db) as store:
        row = store.history()[0]
        assert row["outcome"] == "MOVED" and row["verified_at"]
        assert Path(row["destination"]).read_bytes() == data
        assert not store.transfers_to_check()
        assert store.hashes_for("001", "987") == {pdf.sha256}
        assert store.has_completed(pdf.sha256)
        pdf.path.write_bytes(data)
        repeat = store.save_attempt(store.start_batch(), pdf, DAY, OCR, ENCOUNTER)
        with pytest.raises(ValueError):
            store.transfer(repeat, pdf, ENCOUNTER, tmp_path / "other")
        assert pdf.path.read_bytes() == data


@pytest.mark.parametrize("stage", ["before_copy", "confirmation", "after_confirmation"])
def test_interrupted_transfer(pdf: PdfReading, tmp_path: Path, stage: str) -> None:
    db = tmp_path / "local.db"
    target = destination_path(ENCOUNTER, tmp_path)
    data = pdf.path.read_bytes()
    with open_store(db) as store:
        batch = store.start_batch()
        attempt = store.save_attempt(batch, pdf, DAY, OCR, ENCOUNTER)
        store.configure(tmp_path, 1)
        interruption: AbstractContextManager[object]
        if stage == "before_copy":
            interruption = patch(
                "prontuarios.infrastructure.storage.move_pdf",
                side_effect=InterruptedError,
            )
        elif stage == "confirmation":
            interruption = patch.object(
                LocalStore, "_mark_verified", side_effect=sqlite3.OperationalError
            )
        else:

            def stop(self: LocalStore, attempt_id: int) -> None:
                original(self, attempt_id)
                raise InterruptedError

            original = LocalStore._mark_verified
            interruption = patch.object(LocalStore, "_mark_verified", stop)
        with interruption:
            if stage == "after_confirmation":
                assert (
                    store.transfer(attempt, pdf, ENCOUNTER, tmp_path)
                    is TransferStatus.CHECK_DESTINATION
                )
            else:
                with pytest.raises((sqlite3.OperationalError, InterruptedError)):
                    store.transfer(attempt, pdf, ENCOUNTER, tmp_path)
        store.finish_batch(batch)
    with open_store(db) as store:
        (row,) = store.transfers_to_check()
        assert row["source"] == str(pdf.path) and row["destination"] == str(target)
        assert bool(row["verified_at"]) == (stage == "after_confirmation")
        assert not store.has_completed(pdf.sha256)
        assert store.expired_attempts(date.max) == []
    assert pdf.path.read_bytes() == data
    assert target.exists() == (stage != "before_copy")


def test_conflict_and_pending_block_transfer(pdf: PdfReading, tmp_path: Path) -> None:
    target = destination_path(ENCOUNTER, tmp_path)
    target.parent.mkdir(parents=True)
    target.write_bytes(pdf.path.read_bytes())
    with open_store(tmp_path / "local.db") as store:
        attempt = store.save_attempt(store.start_batch(), pdf, DAY, OCR, ENCOUNTER)
        store.add_issue(attempt, "review", "conferir")
        with pytest.raises(ValueError):
            store.transfer(attempt, pdf, ENCOUNTER, tmp_path)
        store.resolve_issue(store.issues()[0]["id"])
        assert (
            store.transfer(attempt, pdf, ENCOUNTER, tmp_path) is TransferStatus.CONFLICT
        )
        assert store.issues()[0]["kind"] == "review"
        assert not store.has_completed(pdf.sha256)
    assert pdf.path.exists() and target.read_bytes() == pdf.path.read_bytes()


def test_final_commit_failure_remains_recoverable(
    pdf: PdfReading, tmp_path: Path
) -> None:
    db = tmp_path / "local.db"
    original = pdf.path.read_bytes()
    with open_store(db) as store:
        attempt = store.save_attempt(store.start_batch(), pdf, DAY, OCR, ENCOUNTER)
    with sqlite3.connect(db) as fault:
        fault.execute("""CREATE TRIGGER simulate_failure BEFORE INSERT ON completed
                      BEGIN SELECT RAISE(ABORT,'failure'); END""")
    fault.close()
    with open_store(db) as store, pytest.raises(sqlite3.IntegrityError):
        store.transfer(attempt, pdf, ENCOUNTER, tmp_path)
    with open_store(db) as store:
        (row,) = store.transfers_to_check()
        assert row["verified_at"] and row["outcome"] is None
        assert Path(row["destination"]).read_bytes() == original
        assert not pdf.path.exists()
        assert not store.has_completed(pdf.sha256)


def test_unrelated_sqlite_database_is_rejected(tmp_path: Path) -> None:
    db = tmp_path / "unrelated.db"
    with sqlite3.connect(db) as other:
        other.execute("CREATE TABLE unrelated(id INTEGER)")
    other.close()
    original = db.read_bytes()
    with pytest.raises(ValueError), open_store(db):
        pytest.fail("Unexpected database accepted")
    assert db.read_bytes() == original


def test_deleted_operator_preserves_history_and_report(
    pdf: PdfReading, tmp_path: Path
) -> None:
    from prontuarios.application.reports import ReportFilter

    path = tmp_path / "history.sqlite"
    with open_store(path) as store:
        operator = store.add_operator("MARCO TESTE")
        attempt = store.save_attempt(store.start_batch(), pdf, DAY, OCR, ENCOUNTER)
        store.correct_operator([attempt], operator)
        assert store.transfer(attempt, pdf, ENCOUNTER, tmp_path) is TransferStatus.MOVED
        report = store.productivity(ReportFilter())
        store.delete_operator(operator)
    with open_store(path) as store:
        assert not store.operators()
        assert store.history()[0]["operator_name"] == "MARCO TESTE"
        assert store.history()[0]["ocr_operator"] == "MARC0"
        assert store.productivity(ReportFilter()) == report


def test_bulk_status_uses_current_verified_completions_and_open_issues(
    pdf: PdfReading, tmp_path: Path
) -> None:
    database = tmp_path / "local.sqlite"
    with open_store(database) as store:
        batch = store.start_batch()
        first = store.save_attempt(batch, pdf, DAY, OCR, ENCOUNTER)
        assert store.transfer(first, pdf, ENCOUNTER, tmp_path) is TransferStatus.MOVED
        for identifier in ("101", "102", "102", "103", "104"):
            attempt = store.save_attempt(
                batch, pdf, DAY, OCR, replace(ENCOUNTER, encounter_id=identifier)
            )
            store.add_issue(attempt, "review", "Revisar")
        store.resolve_issue(store.issues()[-1]["id"])
        store.save_attempt(batch, pdf, DAY, OCR, LookupIssue.UNAVAILABLE)
        store.finish_batch(batch)
    with open_store(database, read_only=True) as reader:
        identifiers = ["101", "102", "104", "105"] * 10000
        assert reader.encounter_status(identifiers) == ({"101"}, {"101", "102"})
        assert reader.encounter_status(["103"]) == (set(), {"103"})
        assert reader.encounter_status([]) == (set(), set())
        with pytest.raises(sqlite3.OperationalError):
            reader.start_batch()


def test_missing_report_database_cannot_be_recreated(tmp_path: Path) -> None:
    database = tmp_path / "missing.sqlite"
    with pytest.raises(sqlite3.OperationalError), open_store(database, read_only=True):
        pass
    assert not database.exists()
