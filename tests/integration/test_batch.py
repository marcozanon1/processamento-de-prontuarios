from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pypdfium2 as pdfium  # type: ignore[import-untyped]
import pytest

from prontuarios.application.batch import (
    CHANGED,
    DUPLICATE,
    INTERRUPTED,
    BatchProcessor,
    Review,
    Update,
)
from prontuarios.application.filing import destination_path
from prontuarios.application.lookup import Encounter, LookupUnavailable
from prontuarios.domain.dates import ClinicalRecord, RecordType
from prontuarios.domain.ocr import Extraction, Reading, Template
from prontuarios.domain.templates import TEMPLATES
from prontuarios.infrastructure.pdf import PdfReading, read_pdf
from prontuarios.infrastructure.storage import LocalStore, open_store

DATA = Extraction(TEMPLATES[0], Reading("123", 1), Reading("45", 2), Reading("ANA", 80))
INTERNAL = Encounter(
    "123",
    "45",
    "PACIENTE",
    None,
    "1",
    "PLANO",
    ClinicalRecord(RecordType.INTERNAL, admission_date=date(2025, 4, 3)),
    encounter_id="101",
)
EXTERNAL = replace(
    INTERNAL,
    registration="67",
    encounter_id="102",
    clinical=ClinicalRecord(RecordType.EXTERNAL, visit_date=date(2024, 12, 25)),
)


class FakeSource:
    def find(self, medical_record: str, registration: str) -> list[Encounter]:
        if registration == "99":
            raise LookupUnavailable
        return [
            item
            for item in (INTERNAL, EXTERNAL)
            if (item.medical_record, item.registration)
            == (medical_record, registration)
        ]


def sample(root: Path, name: str) -> Path:
    path = root / (name + ".pdf")
    with pdfium.PdfDocument.new() as doc:
        doc.new_page(595, 842)
        doc.save(path)
    with path.open("ab") as stream:
        stream.write(b"\n%" + name.encode())
    return path


def recognize(pdf: PdfReading, template: Template | None) -> Extraction:
    name = pdf.path.stem
    if name == "error":
        raise RuntimeError
    if name == "unknown" and not template:
        return Extraction(None)
    result = replace(DATA, template=template or DATA.template)
    if name == "missing":
        return replace(result, operator=None)
    number = {"external": "67", "unavailable": "99", "absent": "88", "bad": "x"}.get(
        name, "45"
    )
    return replace(result, registration=Reading(number, 0))


def processor(store: LocalStore) -> BatchProcessor:
    return BatchProcessor(store, FakeSource(), read_pdf, recognize)


def test_mixed_batch_errors_and_repeated_binary(tmp_path: Path) -> None:
    db = tmp_path / "db.sqlite"
    paths = [
        sample(tmp_path, name)
        for name in ("internal", "error", "unavailable", "bad", "absent", "external")
    ]
    first = paths[0].read_bytes()
    with open_store(db) as store:
        processor(store).run(paths, tmp_path)
        assert len(store.history()) == 6
        assert len(store.issues()) == 4
        assert store.batches()[0]["finished_at"]
        assert destination_path(INTERNAL, tmp_path).read_bytes() == first
        assert destination_path(EXTERNAL, tmp_path).exists()
        assert not paths[0].exists() and not paths[-1].exists()
        assert all(p.exists() for p in paths[1:-1])
    copy = tmp_path / "again.pdf"
    copy.write_bytes(first)
    other = sample(tmp_path, "other")
    with open_store(db) as store:
        processor(store).run([copy], tmp_path)
        assert store.issues()[-1]["reason"] == DUPLICATE
        processor(store).run([other], tmp_path)
        assert len(store.issues()) == 5
        assert len(store.hashes_for("123", "45")) == 2
        assert copy.exists() and not other.exists()
        assert destination_path(INTERNAL, tmp_path, number=2).exists()
        assert destination_path(INTERNAL, tmp_path).read_bytes() == first


def test_identical_copies_held_before_transfer(tmp_path: Path) -> None:
    a, b = sample(tmp_path, "a"), sample(tmp_path, "b")
    b.write_bytes(a.read_bytes())
    with open_store(tmp_path / "db") as store:
        processor(store).run([a, b], tmp_path)
        assert [i["reason"] for i in store.issues()] == [DUPLICATE] * 2
        assert not store.hashes_for("123", "45")
        assert a.exists() and b.exists()


def test_number_same_pair_in_batch_and_after_restart(tmp_path: Path) -> None:
    paths = [sample(tmp_path, name) for name in ("a", "b", "c", "d")]
    contents = [path.read_bytes() for path in paths]
    base = destination_path(INTERNAL, tmp_path)
    db = tmp_path / "db"
    with open_store(db) as store:
        processor(store).run(paths[:3], tmp_path)
        assert not store.issues()
    occupied = destination_path(INTERNAL, tmp_path, number=4)
    occupied.write_bytes(b"existing")
    with open_store(db) as store:
        processor(store).run(paths[3:], tmp_path)
        assert not store.issues()
        assert len(store.hashes_for("123", "45")) == 4
        assert occupied.read_bytes() == b"existing"
        for row, suffix, content in zip(
            store.history(), ("", "_02", "_03", "_05"), contents, strict=True
        ):
            target = base.with_stem(base.stem + suffix)
            assert Path(row["destination"]) == target
            assert row["verified_at"] and row["outcome"] == "MOVED"
            assert target.read_bytes() == content
        assert not any(path.exists() for path in paths)


def test_retry_after_restart_revalidates(tmp_path: Path) -> None:
    p = sample(tmp_path, "unknown")
    db = tmp_path / "db"
    with open_store(db) as store:
        processor(store).run([p], tmp_path)
        assert store.issues()[0]["reason"] == "layout"
        row = store.history()[0]
    with open_store(db) as store:
        review = Review(row["id"], row["sha256"], TEMPLATES[1], "123", "88")
        processor(store).run([p], tmp_path, review=review)
        assert p.exists() and len(store.issues()) == 1
        assert store.history()[-1]["layout"] == TEMPLATES[1].title
        corrected = replace(
            review, attempt=store.history()[-1]["id"], registration="67"
        )
        processor(store).run([p], tmp_path, review=corrected)
        assert not store.issues()
        assert destination_path(EXTERNAL, tmp_path).exists()
        assert store.history()[0]["layout"] is None


def test_operator_and_integrity(tmp_path: Path) -> None:
    p = sample(tmp_path, "missing")
    with open_store(tmp_path / "local") as store:
        processor(store).run([p], tmp_path)
        assert store.issues()[0]["reason"] == "operator"
        row = store.history()[0]
        review = Review(
            row["id"],
            row["sha256"],
            TEMPLATES[0],
            operator_id=store.add_operator("ANA"),
        )
        original = p.read_bytes()
        p.write_bytes(original + b"\n%changed")
        processor(store).run([p], tmp_path, review=review)
        assert store.issues()[-1]["reason"] == CHANGED
        assert p.exists()
        p.write_bytes(original)
        processor(store).run([p], tmp_path, review=review)
        assert store.history()[-1]["operator_name"] == "ANA"
        assert not p.exists()


@pytest.mark.parametrize("during_transfer", [False, True])
def test_stop_between_documents(tmp_path: Path, during_transfer: bool) -> None:
    paths = [sample(tmp_path, "a"), sample(tmp_path, "external")]
    events: list[Update] = []

    def stop() -> bool:
        return any(e.final == during_transfer for e in events)

    with open_store(tmp_path / "db") as store:
        processor(store).run(paths, tmp_path, notify=events.append, stop=stop)
        assert store.issues()[-1]["reason"] == INTERRUPTED
        assert paths[1].exists()
        assert paths[0].exists() != during_transfer


@pytest.mark.parametrize("failure", ["before", "both", "after"])
def test_reconcile_without_automatic_deletion(tmp_path: Path, failure: str) -> None:
    p = sample(tmp_path, "a")
    db = tmp_path / "db"
    dest = destination_path(INTERNAL, tmp_path)
    dest.parent.mkdir(parents=True)

    def crash(*args: object, **kwargs: object) -> None:
        if failure != "before":
            dest.write_bytes(p.read_bytes())
            verified = kwargs["on_verified"]
            assert callable(verified)
            verified()
            if failure == "after":
                p.unlink()
        raise KeyboardInterrupt

    with (
        open_store(db) as store,
        patch("prontuarios.infrastructure.storage.move_pdf", crash),
        pytest.raises(KeyboardInterrupt),
    ):
        processor(store).run([p], tmp_path)
    with open_store(db) as store:
        store.reconcile()
        store.reconcile()
        assert bool(store.hashes_for("123", "45")) == (failure == "after")
        assert bool(store.transfers_to_check()) == (failure == "both")
        assert len(store.issues()) == int(failure != "after")
        assert p.exists() == (failure != "after")
        assert dest.exists() == (failure != "before")


def test_skip_occupied_numbers_without_history(tmp_path: Path) -> None:
    pdf = sample(tmp_path, "a")
    content = pdf.read_bytes()
    first = destination_path(INTERNAL, tmp_path)
    first.parent.mkdir(parents=True)
    first.write_bytes(b"existing")
    with open_store(tmp_path / "db") as store:
        processor(store).run([pdf], tmp_path)
        assert not store.issues()
        assert first.read_bytes() == b"existing"
        assert destination_path(INTERNAL, tmp_path, number=2).read_bytes() == content


def test_collision_then_manual_retry_to_new_root(tmp_path: Path) -> None:
    pdf = sample(tmp_path, "a")
    target = destination_path(INTERNAL, tmp_path)
    target.parent.mkdir(parents=True)
    content = pdf.read_bytes()
    target.write_bytes(content)
    with open_store(tmp_path / "local.db") as store:
        processor(store).run([pdf], tmp_path)
        row = store.history()[0]
        assert row["outcome"] == "CONFLICT" and store.issues()
        assert pdf.exists() and target.read_bytes() == content
        processor(store).run(
            [pdf],
            tmp_path / "other",
            review=Review(row["id"], row["sha256"], TEMPLATES[0]),
        )
        assert not store.issues() and not pdf.exists()
        assert target.read_bytes() == content
        assert destination_path(INTERNAL, tmp_path / "other").exists()


def test_interrupted_review_and_changed_original(tmp_path: Path) -> None:
    source = sample(tmp_path, "a")
    with open_store(tmp_path / "db") as store:

        def change(event: Update) -> None:
            if not event.final:
                source.write_bytes(b"replaced")

        processor(store).run([source], tmp_path, notify=change)
        assert store.issues()[0]["reason"] == CHANGED
        assert not destination_path(INTERNAL, tmp_path).exists()
        assert source.read_bytes() == b"replaced"


def test_unverified_destination_never_marks_completion(tmp_path: Path) -> None:
    source = sample(tmp_path, "a")
    target = destination_path(INTERNAL, tmp_path)

    def uncertain(*args: object, **kwargs: object) -> None:
        target.parent.mkdir(parents=True)
        target.write_bytes(source.read_bytes())
        source.unlink()
        raise KeyboardInterrupt

    with open_store(tmp_path / "db") as store:
        with (
            patch("prontuarios.infrastructure.storage.move_pdf", uncertain),
            pytest.raises(KeyboardInterrupt),
        ):
            processor(store).run([source], tmp_path)
        store.reconcile()
        assert len(store.transfers_to_check()) == 1
        assert len(store.issues()) == 1
        assert not store.hashes_for("123", "45")
        assert store.encounter_status(["101"]) == (set(), {"101"})
        assert target.exists()


@pytest.mark.parametrize("change", ["source", "archive", "missing"])
def test_replacement_rechecks_files(tmp_path: Path, change: str) -> None:
    original = sample(tmp_path, "internal")
    content = original.read_bytes()
    destination = destination_path(INTERNAL, tmp_path)

    def approve(index: int) -> bool:
        assert index == 0
        if change == "missing":
            destination.rename(tmp_path / "offline.pdf")
        else:
            (original if change == "source" else destination).write_bytes(b"changed")
        return True

    with open_store(tmp_path / "db") as store:
        processor(store).run([original], tmp_path)
        original.write_bytes(content)
        processor(store).run([original], tmp_path, confirm_replace=approve)
        assert [r["outcome"] for r in store.history()] == ["MOVED", None]
        assert len(store.issues()) == 1
        assert store.has_completed(store.history()[0]["sha256"])


def test_no_replacement_for_batch_duplicates_or_distinct_documents(
    tmp_path: Path,
) -> None:
    path = sample(tmp_path, "internal")
    other = sample(tmp_path, "other")
    copy = tmp_path / "copy.pdf"
    copy.write_bytes(path.read_bytes())

    def unexpected(index: int) -> bool:
        raise AssertionError("Unexpected replacement")

    with open_store(tmp_path / "db") as store:
        processor(store).run([path], tmp_path)
        path.write_bytes(copy.read_bytes())
        processor(store).run([path, copy], tmp_path, confirm_replace=unexpected)
        processor(store).run([other], tmp_path, confirm_replace=unexpected)
        assert [i["reason"] for i in store.issues()] == [DUPLICATE, DUPLICATE]
        assert destination_path(INTERNAL, tmp_path, number=2).is_file()


def test_replacement_rollback_and_retry(tmp_path: Path) -> None:
    import sqlite3
    from contextlib import closing

    from prontuarios.application.reports import ReportFilter

    path = sample(tmp_path, "internal")
    content = path.read_bytes()
    db = tmp_path / "db"
    with open_store(db) as store, closing(sqlite3.connect(db)) as admin:
        processor(store).run([path], tmp_path)
        path.write_bytes(content)
        admin.executescript("""
            CREATE TRIGGER fail_completion BEFORE INSERT ON completed
            BEGIN SELECT RAISE(ABORT, 'synthetic'); END;
        """)
        with pytest.raises(sqlite3.IntegrityError):
            processor(store).run([path], tmp_path, confirm_replace=lambda _: True)
        assert [r["outcome"] for r in store.history()] == ["MOVED", None]
        assert store.has_completed(store.history()[0]["sha256"])
        assert len(store.issues()) == 1
        admin.execute("DROP TRIGGER fail_completion")
        updated = replace(DATA, operator=Reading("BIA", 99))
        for _ in range(2):
            BatchProcessor(store, FakeSource(), read_pdf, lambda *_: updated).run(
                [path], tmp_path, confirm_replace=lambda _: True
            )
        report = store.productivity(ReportFilter())
        assert report.total.documents == 1 and report.rows[0].name == "BIA"
        assert [r["outcome"] for r in store.history()] == [
            "SUPERSEDED",
            None,
            "SUPERSEDED",
            "REPLACED",
        ]
