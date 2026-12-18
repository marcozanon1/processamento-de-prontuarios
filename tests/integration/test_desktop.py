import os
from collections.abc import Callable
from datetime import date
from pathlib import Path
from threading import Event
from unittest.mock import patch

import pypdfium2 as pdfium  # type: ignore[import-untyped]
import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from prontuarios.domain.ocr import Extraction, Reading
from prontuarios.domain.templates import TEMPLATES
from prontuarios.infrastructure.firebird import FirebirdSource
from prontuarios.infrastructure.pdf import PdfReading, read_pdf
from prontuarios.infrastructure.storage import open_store
from prontuarios.presentation.jobs import Preview
from prontuarios.presentation.window import MainWindow


@pytest.fixture(scope="module", autouse=True)
def app() -> QApplication:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    return QApplication([])


def wait_for(done: Callable[[], bool]) -> None:
    for _ in range(500):
        QTest.qWait(10)
        if done():
            return
    pytest.fail("Tempo de espera excedido")


def make_pdf(path: Path) -> PdfReading:
    with pdfium.PdfDocument.new() as doc:
        doc.new_page(595, 842)
        doc.save(path)
    pdf = read_pdf(path)
    assert isinstance(pdf, PdfReading)
    return pdf


def test_settings_and_registration(tmp_path: Path) -> None:
    path = tmp_path / "local.sqlite"
    with open_store(path) as store:
        window = MainWindow(store)
        window.show()
        for index in range(5):
            window.group.button(index).click()
            assert window.pages.currentIndex() == index
        window.destination.setText(str(tmp_path))
        window.days.setValue(42)
        window.save_settings()
        window.name.setText("ANA TESTE")
        window.add_operator()
        window.close()
    with open_store(path) as store:
        reopened = MainWindow(store)
        cell = reopened.operators.item(0, 0)
        assert cell is not None and cell.text() == "ANA TESTE"
        assert reopened.destination.text() == str(tmp_path)
        assert reopened.days.value() == 42
        reopened.close()


def test_pending_operator(tmp_path: Path) -> None:
    path = tmp_path / "local.sqlite"
    pdf = make_pdf(tmp_path / "test.pdf")
    with open_store(path) as store:
        store.add_operator("ANA TESTE")
        store.save_attempt(
            store.start_batch(),
            pdf,
            date.today(),
            Extraction(TEMPLATES[0], Reading("001", 80), Reading("002", 90)),
        )
    with open_store(path) as store:
        window = MainWindow(store)
        window.pending.selectRow(0)
        wait_for(lambda: window.original is None)
        assert window.document.pageCount() == 1
        window.operator_choice.setCurrentIndex(1)
        window.assign.click()
        assert not store.issues()
        cell = window.history.item(0, 4)
        assert cell is not None and cell.text() == "ANA TESTE"
        assert store.history()[0]["ocr_operator"] is None
        window.close()


def test_background_preview(tmp_path: Path) -> None:
    folder = tmp_path / "nested"
    folder.mkdir()
    (folder / "a.pdf").write_bytes(b"broken")
    pdf = make_pdf(folder / "b.pdf")
    with (
        open_store(tmp_path / "local.sqlite") as store,
        patch(
            "prontuarios.presentation.jobs.extract",
            return_value=Extraction(TEMPLATES[1]),
        ) as extract,
    ):
        window = MainWindow(store)
        window.template.setCurrentIndex(2)
        window.start_preview([tmp_path])
        wait_for(lambda: window.preview is None)
        assert window.results.rowCount() == window.progress.value() == 2
        cell = window.results.item(1, 2)
        assert cell is not None and cell.text() == TEMPLATES[1].title
        assert extract.call_args.kwargs["manual_template"] == TEMPLATES[1]
        assert pdf.path.exists() and not store.history()
        window.close()


def test_stop_after_current(tmp_path: Path) -> None:
    started = Event()
    release = Event()

    def hold(entry: object) -> list[str]:
        started.set()
        release.wait(timeout=4)
        return ["a.pdf", "ok"]

    with (
        open_store(tmp_path / "db.sqlite") as store,
        patch.object(Preview, "inspect_pdf", side_effect=hold),
    ):
        window = MainWindow(store)
        window.start_preview([tmp_path / "a.pdf", tmp_path / "b.pdf"])
        wait_for(started.is_set)
        window.stop.click()
        release.set()
        wait_for(lambda: window.preview is None)
        assert window.results.rowCount() == 1
        assert window.files.isEnabled()
        window.close()


@pytest.mark.parametrize("success", [True, False])
def test_firebird_test_never_saves_password(tmp_path: Path, success: bool) -> None:
    path = tmp_path / "db.sqlite"
    with (
        open_store(path) as store,
        patch.object(
            FirebirdSource, "check_connection", side_effect=None if success else OSError
        ),
    ):
        window = MainWindow(store)
        window.database.setText("test")
        window.login.setText("tester")
        window.password.setText("synthetic-secret")
        window.test_button.click()
        wait_for(lambda: window.test_job is None)
        assert not window.password.text()
        assert ("confirmada" in window.connection_status.text()) == success
        window.close()
    assert b"synthetic-secret" not in path.read_bytes()


def test_replaced_pdf_blocks_correction(tmp_path: Path) -> None:
    pdf = make_pdf(tmp_path / "synthetic.pdf")
    with open_store(tmp_path / "history.sqlite") as store:
        store.save_attempt(
            store.start_batch(),
            pdf,
            date.today(),
            Extraction(TEMPLATES[0], Reading("001", 80), Reading("002", 90)),
        )
        pdf.path.write_bytes(b"changed")
        window = MainWindow(store)
        window.pending.selectRow(0)
        wait_for(lambda: window.original is None)
        assert not window.assign.isEnabled()
        assert window.document.pageCount() == 0
        assert store.issues()
        window.close()


def test_full_batch_then_correct_after_restart(tmp_path: Path) -> None:
    from PySide6.QtWidgets import QMessageBox

    from prontuarios.application.lookup import Encounter
    from prontuarios.domain.dates import ClinicalRecord, RecordType

    path = tmp_path / "local.sqlite"
    pdf = make_pdf(tmp_path / "synthetic.pdf")
    root = tmp_path / "destination"
    encounter = Encounter(
        "001",
        "002",
        "TESTE",
        None,
        "01",
        "PLANO",
        ClinicalRecord(RecordType.EXTERNAL, visit_date=date(2024, 2, 1)),
    )
    bad = Extraction(None)
    good = Extraction(
        TEMPLATES[2], Reading("9", 98), Reading("7", 88), Reading("TESTE", 22)
    )

    def connect(w: MainWindow) -> None:
        w.database.setText("fake")
        w.login.setText("user")
        w.password.setText("fake")
        w.test_connection()
        wait_for(lambda: w.test_job is None)
        assert w.source is not None

    with (
        patch.object(FirebirdSource, "check_connection"),
        patch.object(FirebirdSource, "find", return_value=[encounter]) as find,
        patch("prontuarios.presentation.jobs.extract", return_value=bad) as extract,
        patch.object(
            QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes
        ),
    ):
        with open_store(path) as store:
            store.configure(root, None)
            window = MainWindow(store)
            connect(window)
            window.start_preview([pdf.path])
            wait_for(lambda: window.preview is None)
            assert window.process.isEnabled()
            window.process.click()
            wait_for(lambda: window.batch is None)
            assert window.pending.rowCount() == 1 and pdf.path.exists()
            find.assert_not_called()
            window.close()
        with open_store(path) as store:
            window = MainWindow(store)
            connect(window)
            window.group.button(1).click()
            window.pending.selectRow(0)
            wait_for(lambda: window.original is None)
            assert window.retry.isEnabled()
            window.layout_choice.setCurrentIndex(3)
            window.record.setText("001")
            window.registration.setText("002")
            extract.return_value = good
            window.retry.click()
            wait_for(lambda: window.batch is None)
            assert extract.call_args.kwargs["manual_template"] == TEMPLATES[2]
            find.assert_called_once_with("001", "002")
            assert not pdf.path.exists()
            assert window.pending.rowCount() == 0 and window.history.rowCount() == 2
            assert window.moved == 1
            assert len(list((root / "externo" / "2024" / "2").glob("*.pdf"))) == 1
            window.close()


def test_preview_hash_prevents_moving_changed_file(tmp_path: Path) -> None:
    from PySide6.QtWidgets import QMessageBox

    pdf = make_pdf(tmp_path / "a.pdf")
    with (
        open_store(tmp_path / "local.sqlite") as store,
        patch("prontuarios.presentation.jobs.extract", return_value=Extraction(None)),
        patch.object(FirebirdSource, "find") as lookup,
        patch.object(
            QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes
        ),
    ):
        store.configure(tmp_path / "dest", None)
        window = MainWindow(store)
        window.source = FirebirdSource("fake", "fake", "fake")
        window.start_preview([pdf.path])
        wait_for(lambda: window.preview is None)
        pdf.path.write_bytes(pdf.path.read_bytes() + b"\n%changed")
        window.process.click()
        wait_for(lambda: window.batch is None)
        assert pdf.path.exists()
        assert window.pending.rowCount() == 1
        lookup.assert_not_called()
        window.close()
