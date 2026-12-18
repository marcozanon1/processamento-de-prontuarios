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
    PAIR_CONFLICT,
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
)
EXTERNAL = replace(
    INTERNAL,
    registration="67",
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
        assert store.issues()[-1]["reason"] == PAIR_CONFLICT
        assert len(store.hashes_for("123", "45")) == 1
        assert copy.exists() and other.exists()
        assert destination_path(INTERNAL, tmp_path).read_bytes() == first


@pytest.mark.parametrize("identical", [True, False])
def test_both_held_before_transfer(tmp_path: Path, identical: bool) -> None:
    a, b = sample(tmp_path, "a"), sample(tmp_path, "b")
    if identical:
        b.write_bytes(a.read_bytes())
    with open_store(tmp_path / "db") as store:
        processor(store).run([a, b], tmp_path)
        assert [i["reason"] for i in store.issues()] == [
            DUPLICATE if identical else PAIR_CONFLICT
        ] * 2
        assert not store.hashes_for("123", "45")
        assert a.exists() and b.exists()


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


def test_collision_then_manual_retry_to_new_root(tmp_path: Path) -> None:
    pdf = sample(tmp_path, "a")
    target = destination_path(INTERNAL, tmp_path)
    target.parent.mkdir(parents=True)
    target.write_bytes(b"another PDF")
    with open_store(tmp_path / "local.db") as store:
        processor(store).run([pdf], tmp_path)
        row = store.history()[0]
        assert row["outcome"] == "CONFLICT" and store.issues()
        assert pdf.exists() and target.read_bytes() == b"another PDF"
        processor(store).run(
            [pdf],
            tmp_path / "other",
            review=Review(row["id"], row["sha256"], TEMPLATES[0]),
        )
        assert not store.issues() and not pdf.exists()
        assert target.read_bytes() == b"another PDF"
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
        assert target.exists()
