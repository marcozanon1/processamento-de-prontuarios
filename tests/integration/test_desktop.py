import os
from collections.abc import Callable
from datetime import date
from pathlib import Path
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch

import pypdfium2 as pdfium  # type: ignore[import-untyped]
import pytest
from PySide6.QtCore import Qt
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
    # Use the native Windows font database when printing the report.
    if os.name != "nt":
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
        for index in range(8):
            window.group.button(index).click()
            assert window.pages.currentIndex() == index
            wait_for(lambda: window.reports.query is None)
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


def check_navigation(window: MainWindow) -> None:
    for index in (1, 2, 3, 4, 5, 6, 7, 0):
        window.group.button(index).click()
        assert window.pages.currentIndex() == index
    assert not window.retry.isEnabled()
    assert not window.recheck.isEnabled()
    assert not window.backups.recover.isEnabled()
    assert not window.process.isEnabled()


@pytest.mark.parametrize("resume", [True, False])
def test_stop_after_current(tmp_path: Path, resume: bool) -> None:
    started = Event()
    release = Event()

    def hold(entry: object) -> list[str]:
        started.set()
        release.wait(timeout=4)
        return ["a.pdf", "ok"]

    with (
        open_store(tmp_path / "db.sqlite") as store,
        patch.object(Preview, "inspect_pdf", side_effect=hold) as inspect,
    ):
        window = MainWindow(store)
        window.start_preview([tmp_path / "a.pdf", tmp_path / "b.pdf"])
        wait_for(started.is_set)
        check_navigation(window)
        window.stop.click()
        release.set()
        wait_for(lambda: not window.resume.isHidden())
        assert window.results.rowCount() == window.progress.value() == 1
        assert not window.process.isEnabled()
        if resume:
            window.resume.click()
        else:
            window.stop.click()
        wait_for(lambda: window.preview is None)
        assert window.resume.isHidden()
        assert window.process.isEnabled() == resume
        assert window.results.rowCount() == inspect.call_count == (2 if resume else 1)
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
        assert window.server_version.currentData() is True
        window.charset.setText(" win1252 ")
        window.database.setText("test")
        window.login.setText("tester")
        window.password.setText("synthetic-secret")
        window.test_button.click()
        wait_for(lambda: window.test_job is None)
        assert not window.password.text()
        assert ("confirmada" in window.connection_status.text()) == success
        if success:
            assert window.source and window.source.legacy
            assert window.source.charset == "WIN1252"
            window.server_version.setCurrentIndex(1)
            assert window.source is None
            window.password.setText("synthetic-secret")
            window.test_button.click()
            wait_for(lambda: window.test_job is None)
            assert window.source and not window.source.legacy
            QTest.keyClicks(window.charset, "x")
            assert window.source is None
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
        encounter_id="101",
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
            assert window.pages.currentIndex() == 1
            assert window.pending_summary.text() == "Revalidando PDF…"
            wait_for(lambda: window.batch is None)
            assert window.pages.currentIndex() == 1
            assert window.pending_summary.text() == "Movido"
            assert window.pending_progress.value() == window.pending_progress.maximum()
            assert extract.call_args.kwargs["manual_template"] == TEMPLATES[2]
            find.assert_called_once_with("001", "002")
            assert not pdf.path.exists()
            assert window.pending.rowCount() == 0 and window.history.rowCount() == 2
            history = window.history
            assert history.columnCount() == 8
            for index, title in enumerate(("Arquivo", "Paciente", "Prontuário")):
                header = history.horizontalHeaderItem(index)
                assert header and header.text() == title
            filename = history.item(0, 0)
            patient = history.item(0, 1)
            unknown = history.item(1, 1)
            assert filename and filename.text() == pdf.path.name
            assert patient and patient.text() == encounter.patient_name
            assert unknown and unknown.text() == "—"
            assert patient.background() != filename.background()
            assert history.styleSheet() == window.results.styleSheet()
            assert window.moved == 1
            assert len(list((root / "externo" / "2024" / "2").glob("*.pdf"))) == 1
            window.close()


def test_resume_batch_numbers_same_pair(tmp_path: Path) -> None:
    from PySide6.QtWidgets import QMessageBox

    from prontuarios.application.lookup import Encounter
    from prontuarios.domain.dates import ClinicalRecord, RecordType

    paths = [make_pdf(tmp_path / name).path for name in ("a.pdf", "b.pdf")]
    with paths[1].open("ab") as stream:
        stream.write(b"\n% synthetic")
    started, release = Event(), Event()
    data = Extraction(
        TEMPLATES[0], Reading("1", 99), Reading("2", 99), Reading("TESTE", 99)
    )

    def find(record: str, registration: str) -> list[Encounter]:
        started.set()
        release.wait(timeout=4)
        return [
            Encounter(
                record,
                registration,
                "TESTE",
                None,
                "01",
                "PLANO",
                ClinicalRecord(RecordType.EXTERNAL, visit_date=date(2024, 2, 1)),
                encounter_id="101",
            )
        ]

    with (
        open_store(tmp_path / "local.sqlite") as store,
        patch.object(FirebirdSource, "find", side_effect=find) as lookup,
        patch("prontuarios.presentation.jobs.extract", return_value=data) as extract,
        patch.object(
            QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes
        ),
    ):
        store.configure(tmp_path / "destination", None)
        window = MainWindow(store)
        window.source = FirebirdSource("fake", "test", "fake", "UTF8", legacy=True)
        window.start_preview(paths)
        wait_for(lambda: window.preview is None)
        window.process.click()
        wait_for(started.is_set)
        check_navigation(window)
        window.stop.click()
        release.set()
        wait_for(lambda: not window.resume.isHidden())
        assert lookup.call_count == 1
        assert window.pending_progress.value() == window.progress.value() == 1
        assert "Lote pausado" in window.pending_summary.text()
        check_navigation(window)
        window.group.button(5).click()
        window.name.setText("TESTE")
        window.add_operator()
        window.operators.selectRow(0)
        assert not window.remove_operator.isEnabled()
        window.group.button(0).click()
        window.resume.click()
        window.group.button(7).click()
        wait_for(lambda: window.batch is None)
        assert window.pages.currentIndex() == 7
        assert window.recheck.isEnabled() and window.backups.recover.isEnabled()
        assert lookup.call_count == extract.call_count == 2
        for index, path in enumerate(paths):
            status = window.results.item(index, 1)
            assert status and status.text() == "Movido"
            assert not path.exists()
        first, second = [Path(row["destination"]) for row in store.history()]
        assert first.name.endswith("_PLANO.pdf")
        assert second == first.with_stem(first.stem + "_02")
        assert first.is_file() and second.is_file()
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


def test_productivity_screen_and_export(tmp_path: Path) -> None:
    from dataclasses import replace

    from PySide6.QtCore import QDate

    from prontuarios.application.lookup import Encounter
    from prontuarios.domain.dates import ClinicalRecord, RecordType
    from prontuarios.infrastructure.transfer import TransferStatus

    first = date(2025, 4, 30)
    last = date(2025, 5, 1)
    clinical = date(2024, 1, 1)
    internal = ClinicalRecord(RecordType.INTERNAL, admission_date=clinical)
    external = ClinicalRecord(RecordType.EXTERNAL, visit_date=clinical)
    with open_store(tmp_path / "reports.sqlite") as store:
        batch = store.start_batch()
        for number, (name, scan, record) in enumerate(
            [
                ("ERRO OCR", first, internal),
                ("Equipe A", None, external),
                ("Equipe B", last, external),
                ("Equipe B", clinical, external),
            ],
            1,
        ):
            path = tmp_path / f"{number}.pdf"
            with pdfium.PdfDocument.new() as doc:
                for _ in range(number):
                    doc.new_page(595, 842)
                doc.save(path)
            pdf = read_pdf(path)
            assert isinstance(pdf, PdfReading)
            pdf = replace(pdf, creation_date=scan)
            encounter = Encounter(
                str(number),
                "12",
                "Paciente Teste",
                None,
                "01",
                "Teste",
                record,
                str(number),
            )
            ocr = Extraction(
                TEMPLATES[0],
                Reading(str(number), 85),
                Reading("12", 90),
                Reading(name, 80),
                scan,
            )
            attempt = store.save_attempt(batch, pdf, last, ocr, encounter)
            if number == 1:
                store.correct_operator([attempt], store.add_operator("Equipe A"))
            assert (
                store.transfer(attempt, pdf, encounter, tmp_path)
                is TransferStatus.MOVED
            )
            repeated = store.save_attempt(batch, pdf, last, ocr, encounter)
            store.add_issue(repeated, "error", "Erro de teste")
        store.finish_batch(batch)
        window = MainWindow(store)
        window.show()
        window.group.button(3).click()
        view = window.reports
        wait_for(lambda: view.query is None)
        assert [c.text() for c in view.counts] == ["4", "10", "1", "3"]
        view.period.setCurrentIndex(1)
        view.start.setDate(QDate(2025, 4, 30))
        view.end.setDate(QDate(2025, 5, 1))
        wait_for(lambda: view.query is None)
        assert [c.text() for c in view.counts] == ["3", "6", "1", "2"]
        assert view.note.text().endswith("1")
        assert view.table.rowCount() == 2
        for index, expected in enumerate(
            [["Equipe A", "1", "1", "2", "3"], ["Equipe B", "0", "1", "1", "3"]]
        ):
            for column, text in enumerate(expected):
                cell = view.table.item(index, column)
                assert cell and cell.text() == text
        view.kind.setCurrentIndex(2)
        wait_for(lambda: view.query is None)
        assert [c.text() for c in view.counts] == ["2", "5", "0", "2"]
        target = tmp_path / "report.pdf"
        with patch(
            "prontuarios.presentation.reports.QFileDialog.getSaveFileName",
            return_value=(str(target.with_suffix("")), ""),
        ):
            view.export.click()
            wait_for(lambda: view.job is None)
            data = target.read_bytes()
            view.export.click()
            wait_for(lambda: view.job is None)
            assert "existente" in view.status.text() and target.read_bytes() == data
        with pdfium.PdfDocument(data) as document:
            assert len(document) == 1
            page = document[0]
            content = " ".join(page.get_textpage().get_text_bounded().split())
        assert content, f"PDF sem texto extraível (Qt: {QApplication.platformName()})"
        for snippet in (
            "30/04/2025 a 01/05/2025",
            "Tipo Externo",
            "substituta: 1",
            "Equipe A 0 1 1 2",
            "Equipe B 0 1 1 3",
            "Total 0 2 2 5",
        ):
            assert snippet in content
        assert "Paciente" not in content
        view.kind.setCurrentIndex(1)
        wait_for(lambda: view.query is None)
        assert [c.text() for c in view.counts] == ["1", "1", "1", "0"]
        view.start.setDate(view.end.date())
        wait_for(lambda: view.query is None)
        assert not view.table.rowCount() and not view.export.isEnabled()
        view.start.setDate(QDate(2025, 5, 2))
        assert "inicial" in view.note.text() and not view.export.isEnabled()
        window.close()


def test_passwordless_backup_and_restore(tmp_path: Path) -> None:
    from PySide6.QtWidgets import QMessageBox, QTabWidget

    from prontuarios.main import recover

    path = tmp_path / "historico.sqlite"
    with open_store(path) as store:
        store.add_operator("TESTE A")
        window = MainWindow(store)
        window.show()
        window.group.button(7).click()
        tabs = window.findChild(QTabWidget)
        assert tabs
        tabs.setCurrentIndex(1)
        view = window.backups

        def wait_for_backup(operation: str) -> None:
            deadline = monotonic() + 30
            while view.job is not None:
                # The finished signal can start the daily backup after setup.
                sleep(0.01)
                QApplication.processEvents()
                job = view.job
                if job is not None and monotonic() >= deadline:
                    pytest.fail(
                        f"Tempo excedido após 30 s em {operation} "
                        f"(ativa={job.isRunning()}, finalizada={job.isFinished()})"
                    )

        view.folder.setText(str(tmp_path))
        view.daily.setChecked(True)
        from PySide6.QtWidgets import QDialog, QTextBrowser

        view.help_button.click()
        dialog = view.findChild(QDialog)
        assert dialog and dialog.isVisible()
        guide = dialog.findChild(QTextBrowser)
        assert guide
        text = guide.toPlainText()
        assert "Backup manual" in text and "same-backup.key" in text
        assert text.index("Como funcionam os backups") < text.index("Como restaurar")
        assert "Restaurar" in text and "estação" not in text
        dialog.accept()
        view.apply.click()
        wait_for_backup("configuração e backup automático")
        assert view.settings.last_success == date.today()
        view.check_daily()
        assert view.job is None
        assert len(list(tmp_path.glob("*-automatico-*.bak"))) == 1
        view.daily.setChecked(False)
        view.apply.click()
        wait_for_backup("desativar diário")
        view.manual.click()
        wait_for_backup("backup manual")
        archive = next(tmp_path.glob("*-manual-*.bak"))
        store.add_operator("TESTE B")
        with patch(
            "prontuarios.presentation.backups.QFileDialog.getOpenFileName",
            return_value=(str(archive), ""),
        ):
            view.verify.click()
            wait_for_backup("verificação do backup")
            assert "íntegra" in view.status.text()
            with patch.object(
                QMessageBox, "question", return_value=QMessageBox.StandardButton.No
            ):
                view.recover.click()
                wait_for_backup("seleção")
                assert window.isVisible() and not window.restore_request
            with patch.object(
                QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes
            ):
                view.recover.click()
                wait_for_backup("seleção")
        assert not window.isVisible()
        request = window.restore_request
        assert request is not None
    assert recover(path, *request)
    with open_store(path) as reopened:
        assert len(reopened.operators()) == 1
        new_window = MainWindow(reopened)
        assert not new_window.backups.daily.isChecked()
        assert new_window.backups.settings.last_success == date.today()
        new_window.close()


def test_connection_reports_login_failure_without_driver_details(
    tmp_path: Path,
) -> None:
    import fdb  # type: ignore[import-untyped]

    with (
        open_store(tmp_path / "test.sqlite") as store,
        patch.object(
            fdb,
            "connect",
            side_effect=fdb.DatabaseError("private-details", -902, 335544472),
        ),
    ):
        window = MainWindow(store)
        window.database.setText("test")
        window.login.setText("tester")
        window.password.setText("synthetic-secret")
        window.test_button.click()
        wait_for(lambda: window.test_job is None)
        message = window.connection_status.text()
        assert "autenticação" in message and "private-details" not in message
        assert window.source is None and not window.password.text()
        assert window.test_button.isEnabled()
        window.close()


def test_saved_connection(tmp_path: Path) -> None:
    from contextlib import ExitStack

    from cryptography.fernet import Fernet

    from prontuarios.infrastructure.connection_file import ConnectionFile

    cipher = Fernet(Fernet.generate_key())

    def protect(data: bytes, *, decrypt: bool) -> bytes:
        return cipher.decrypt(data) if decrypt else cipher.encrypt(data)

    path = tmp_path / "firebird.dpapi"
    credentials = ConnectionFile(path)
    with ExitStack() as stack:
        if os.name != "nt":
            stack.enter_context(
                patch("prontuarios.infrastructure.connection_file._dpapi", protect)
            )
        store = stack.enter_context(open_store(tmp_path / "db.sqlite"))
        check = stack.enter_context(patch.object(FirebirdSource, "check_connection"))
        first = MainWindow(store, credentials)
        first.server_version.setCurrentIndex(1)
        first.database.setText("test")
        first.login.setText("tester")
        first.charset.setText("utf8")
        first.password.setText("synthetic-secret")
        first.test_button.click()
        wait_for(lambda: first.test_job is None)
        first.close()
        assert b"synthetic-secret" not in path.read_bytes()
        window = MainWindow(store, credentials)
        assert window.source == FirebirdSource(
            "test", "tester", "synthetic-secret", "UTF8", False
        )
        assert not window.password.text()
        check.assert_called_once()
        window.test_button.click()
        wait_for(lambda: window.test_job is None)
        assert check.call_count == 2
        window.database.setText("other")
        window.test_button.click()
        assert window.source is None and window.test_job is None
        check.side_effect = OSError
        window.password.setText("invalid")
        window.test_button.click()
        wait_for(lambda: window.test_job is None)
        assert credentials.load() == first.source
        window.delete_button.click()
        assert not path.exists() and window.source is None
        window.close()


def test_unavailable_credentials(tmp_path: Path) -> None:
    from prontuarios.infrastructure.connection_file import ConnectionFile

    credentials = ConnectionFile(tmp_path / "firebird.dpapi")
    with (
        open_store(tmp_path / "db.sqlite") as store,
        patch.object(ConnectionFile, "load", side_effect=OSError("secret")),
        patch.object(ConnectionFile, "save", side_effect=OSError("secret")),
        patch.object(FirebirdSource, "check_connection"),
    ):
        window = MainWindow(store, credentials)
        assert "ler" in window.connection_status.text()
        assert window.source is None
        window.database.setText("test")
        window.login.setText("tester")
        window.password.setText("synthetic-secret")
        window.test_button.click()
        wait_for(lambda: window.test_job is None)
        assert window.source is not None
        assert "Não foi possível salvar" in window.connection_status.text()
        assert "secret" not in window.connection_status.text()
        assert not credentials.path.exists()
        window.close()


def test_daily_on_startup(tmp_path: Path) -> None:
    from prontuarios.infrastructure.backup_schedule import configure_backups

    path = tmp_path / "historico.sqlite"
    with open_store(path) as store:
        configure_backups(path, tmp_path, True)
        window = MainWindow(store)
        wait_for(lambda: window.backups.job is None)
        assert window.backups.settings.last_success == date.today()
        window.close()
        second = MainWindow(store)
        assert second.backups.job is None
        assert len(list(tmp_path.glob("*-automatico-*.bak"))) == 1
        second.close()


def test_delete_selected_operator(tmp_path: Path) -> None:
    from PySide6.QtWidgets import QMessageBox

    path = tmp_path / "history.sqlite"
    with open_store(path) as store:
        first = store.add_operator("TESTE")
        store.add_operator("TESTE")
        window = MainWindow(store)
        window.group.button(5).click()
        assert not window.remove_operator.isEnabled()
        window.operators.selectRow(1)
        assert window.remove_operator.isEnabled()
        with patch.object(
            QMessageBox, "question", return_value=QMessageBox.StandardButton.No
        ):
            window.remove_operator.click()
        assert len(store.operators()) == 2
        with patch.object(
            QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes
        ):
            window.remove_operator.click()
        assert window.operators.rowCount() == 1
        assert not window.remove_operator.isEnabled()
        assert window.operator_choice.count() == 2
        assert window.operator_choice.itemData(1) == first
        window.close()
    with open_store(path) as store:
        assert [row["id"] for row in store.operators()] == [first]


@pytest.mark.parametrize("accept", [True, False])
def test_confirm_archived_pdf(tmp_path: Path, accept: bool) -> None:
    from PySide6.QtWidgets import QMessageBox

    from prontuarios.application.lookup import Encounter
    from prontuarios.application.reports import ReportFilter
    from prontuarios.domain.dates import ClinicalRecord, RecordType

    pdf = make_pdf(tmp_path / "teste.pdf")
    content = pdf.path.read_bytes()
    data = Extraction(
        TEMPLATES[0], Reading("1", 99), Reading("2", 99), Reading("TESTE", 99)
    )
    encounter = Encounter(
        "1",
        "2",
        "TESTE",
        None,
        "01",
        "PLANO",
        ClinicalRecord(RecordType.EXTERNAL, visit_date=date(2024, 2, 1)),
        encounter_id="101",
    )
    yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
    with (
        open_store(tmp_path / "db") as store,
        patch.object(FirebirdSource, "find", return_value=[encounter]),
        patch("prontuarios.presentation.jobs.extract", return_value=data),
        patch.object(
            QMessageBox, "question", side_effect=[yes, yes, yes if accept else no]
        ) as ask,
    ):
        store.configure(tmp_path / "destination", None)
        window = MainWindow(store)
        window.source = FirebirdSource("fake", "test", "fake", "UTF8", legacy=True)
        for path in (pdf.path, tmp_path / "copia.pdf"):
            path.write_bytes(content)
            window.start_preview([path])
            wait_for(lambda: window.preview is None)
            window.process.click()
            wait_for(lambda: window.batch is None)
        assert ask.call_count == 3
        assert ask.call_args.args[-1] == no
        old, new = store.history()
        assert old["outcome"] == ("SUPERSEDED" if accept else "MOVED")
        assert new["outcome"] == ("REPLACED" if accept else None)
        assert len(store.issues()) == (0 if accept else 1)
        assert store.productivity(ReportFilter()).total.documents == 1
        archived, review = store.encounter_status([encounter.encounter_id])
        assert archived == {"101"}
        assert review == (set() if accept else {"101"})
        assert store.has_completed(pdf.sha256)
        assert Path(old["destination"]).read_bytes() == content
        assert path.read_bytes() == content
        assert window.replaced == int(accept)
        window.close()


def test_pending_table_groups_reasons_by_attempt(tmp_path: Path) -> None:
    with open_store(tmp_path / "local.sqlite") as store:
        batch = store.start_batch()
        for index in range(6):
            store.save_attempt(
                batch,
                make_pdf(tmp_path / f"{index}.pdf"),
                date.today(),
                Extraction(TEMPLATES[0], Reading(str(index), 90)),
            )
        window = MainWindow(store)
        window.group.button(1).click()
        window.show()
        QTest.qWait(50)
        table = window.pending
        assert table.columnCount() == 2 and table.rowCount() == 6
        assert table.height() > 128
        for column, name in enumerate(("Arquivo", "Motivo")):
            header = table.horizontalHeaderItem(column)
            assert header and header.text() == name
        reason = table.item(2, 1)
        assert reason and reason.text() == "registro · digitalizador"
        table.selectRow(2)
        wait_for(lambda: window.original is None)
        assert window.record.text() == "2" and window.document.pageCount() == 1
        window.close()


@pytest.mark.parametrize("divide", [True, False])
def test_patient_review(tmp_path: Path, divide: bool) -> None:
    from PySide6.QtWidgets import QMessageBox

    path = tmp_path / "misto.pdf"
    with pdfium.PdfDocument.new() as doc:
        for _ in range(6):
            doc.new_page(595, 842)
        doc.save(path)
    original = path.read_bytes()
    with (
        open_store(tmp_path / "db.sqlite") as store,
        patch.object(FirebirdSource, "find") as lookup,
        patch("prontuarios.presentation.jobs.extract") as extract,
        patch("prontuarios.presentation.mixed.check_patients", return_value=(2, 4)),
        patch.object(
            QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes
        ) as ask,
    ):
        window = MainWindow(store)
        window.show()
        window.group.button(6).click()
        view = window.mixed
        view.start([tmp_path])
        wait_for(lambda: view.job is None)
        assert view.alerts == 1
        assert store.mixed_alerts()[0].starts == (2, 4)
        view.saved.click()
        assert window.results.rowCount() == 0 and window.pending.rowCount() == 0
        table = view.table
        point = table.visualRect(table.model().index(0, 0)).center()
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=point)
        assert view.job is None and not view.document.pageCount()
        QTest.mouseDClick(table.viewport(), Qt.MouseButton.LeftButton, pos=point)
        wait_for(lambda: view.job is None)
        assert view.cuts.text() == "2, 4"
        assert view.viewer.pageNavigator().currentPage() == 1
        view.pages.activated.emit(1)
        assert view.viewer.pageNavigator().currentPage() == 3
        if divide:
            view.cuts.setText("6")
            view.divide.click()
            ask.assert_not_called()
            view.cuts.setText("3, 5")
            ask.return_value = QMessageBox.StandardButton.No
            view.divide.click()
            assert view.job is None and not (tmp_path / "Originais SAME").exists()
            ask.return_value = QMessageBox.StandardButton.Yes
            view.divide.click()
            wait_for(lambda: view.job is None)
            parts = sorted(tmp_path.glob("misto-parte-*.pdf"))
            assert len(parts) == 3
            assert not path.exists()
            assert (tmp_path / "Originais SAME" / path.name).read_bytes() == original
            for part, count in zip(parts, [3, 3, 2], strict=True):
                pdf = read_pdf(part)
                assert isinstance(pdf, PdfReading) and pdf.page_count == count
        else:
            view.dismiss.click()
            assert path.read_bytes() == original
            assert not (tmp_path / "Originais SAME").exists()
        assert view.alerts == 0 and not store.mixed_alerts()
        assert not store.issues() and not store.history() and not store.batches()
        assert window.batch is None and window.preview is None
        lookup.assert_not_called()
        extract.assert_not_called()
        window.close()


@pytest.mark.parametrize("cancel", [False, True])
def test_multiple_selection_shutdown_after_batch(tmp_path: Path, cancel: bool) -> None:
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    paths = [tmp_path / f"teste-{i}.pdf" for i in range(3)]
    for i, path in enumerate(paths):
        with pdfium.PdfDocument.new() as doc:
            for _ in range(3 + i):
                doc.new_page(595, 842)
            doc.save(path)
    with (
        open_store(tmp_path / "db.sqlite") as store,
        patch.object(
            QFileDialog, "getOpenFileNames", return_value=([str(p) for p in paths], "")
        ),
        patch.object(
            QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes
        ),
        patch(
            "prontuarios.presentation.jobs.extract",
            side_effect=[
                Extraction(None),
                Extraction(None),
                Extraction(
                    TEMPLATES[0], Reading("1", 88), Reading("2", 88), Reading("ANA", 99)
                ),
            ],
        ) as extract,
        patch.object(FirebirdSource, "find", return_value=[]) as lookup,
        patch(
            "prontuarios.presentation.window.shutdown_windows", return_value=True
        ) as power,
    ):
        store.configure(tmp_path / "destino", None)
        window = MainWindow(store)
        window.show()
        window.source = FirebirdSource("fake", "fake", "fake")
        assert not window.shutdown.isChecked()
        window.shutdown.setEnabled(True)
        window.shutdown.click()
        window.files.click()
        wait_for(lambda: window.preview is None)
        assert window.results.rowCount() == 3 and not window.shutdown_timer.isActive()
        window.process.click()
        wait_for(lambda: window.batch is None)
        assert extract.call_count == 3
        lookup.assert_called_once_with("1", "2")
        assert window.pending.rowCount() == 3
        assert not window.shutdown.isChecked() and window.shutdown_timer.isActive()
        power.assert_not_called()
        if cancel:
            window.countdown.reject()
            window._shutdown_tick()
            power.assert_not_called()
        else:
            window.shutdown_seconds = 1
            window._shutdown_tick()
            power.assert_called_once_with()
        assert not window.shutdown_timer.isActive()
        window.close()


def test_resume_parts_with_original_creation_date(tmp_path: Path) -> None:
    from dataclasses import replace

    from prontuarios.application.documents import CheckResult, SplitRequest
    from prontuarios.infrastructure.pdf import split_pdf

    path = tmp_path / "original.pdf"
    with pdfium.PdfDocument.new() as doc:
        for _ in range(3):
            doc.new_page(595, 842)
        doc.save(path)
    pdf = read_pdf(path)
    assert isinstance(pdf, PdfReading)
    original = replace(pdf, creation_date=date(2020, 3, 10))
    db = tmp_path / "db.sqlite"
    with open_store(db) as store:
        request = SplitRequest(original.sha256, (2,))
        result = CheckResult(path, original.sha256, original.creation_date, 3, (2,))
        parts = split_pdf(
            path, request, lambda items: store.register_split(items, result)
        )
    with (
        open_store(db) as store,
        patch(
            "prontuarios.presentation.jobs.extract",
            side_effect=lambda pdf, **kw: Extraction(None, scan_date=pdf.creation_date),
        ),
    ):
        assert not store.issues() and not store.history()
        window = MainWindow(store)
        window.start_preview([part.path for part in parts])
        wait_for(lambda: window.preview is None)
        for i in range(2):
            cell = window.results.item(i, 6)
            assert cell and cell.text() == "10/03/2020"
        window.close()


@pytest.mark.parametrize("error", [True, False])
def test_interrupted_batch_does_not_start_shutdown(tmp_path: Path, error: bool) -> None:
    from prontuarios.presentation.jobs import BatchJob

    with open_store(tmp_path / "db.sqlite") as store:
        window = MainWindow(store)
        window.shutdown.setChecked(True)
        job = BatchJob(store.database_path, entries=[tmp_path / "fake.pdf"])
        job.error = error
        if not error:
            job.cancel()
        window.completed_rows.add(0)
        window.batch = job
        window._batch_done()
        assert not window.shutdown_timer.isActive()
        assert not window.shutdown.isChecked()
        window.close()


def test_encounters_snapshot_filters_and_pending_export(tmp_path: Path) -> None:
    from dataclasses import replace

    from PySide6.QtCore import QDate

    from prontuarios.application.lookup import Encounter
    from prontuarios.application.reports import EligibleEncounter, ReportFilter
    from prontuarios.domain.dates import ClinicalRecord, RecordType
    from prontuarios.infrastructure.transfer import TransferStatus

    day = date(2024, 2, 29)
    internal = ClinicalRecord(RecordType.INTERNAL, admission_date=day)
    external = ClinicalRecord(RecordType.EXTERNAL, visit_date=day)
    match = Encounter("001", "002", "ARQUIVADO", None, "1", "TESTE", internal, "11")
    first = EligibleEncounter("11", "001", "002", "ARQUIVADO", internal)
    second = EligibleEncounter("12", "003", "004", "REVISAR", external)
    third = EligibleEncounter("13", "001", "002", "TESTE & FILHOS", internal)
    pdf = make_pdf(tmp_path / "sintetico.pdf")
    with (
        open_store(tmp_path / "local.sqlite") as store,
        patch.object(
            FirebirdSource,
            "eligible",
            return_value=[first, second, third, first, third],
        ) as eligible,
        patch.object(FirebirdSource, "find") as lookup,
    ):
        batch = store.start_batch()
        attempt = store.save_attempt(batch, pdf, date.today(), lookup=match)
        assert store.transfer(attempt, pdf, match, tmp_path) is TransferStatus.MOVED
        store.hold(store.save_attempt(batch, pdf, day, lookup=match), "Duplicado")
        review = replace(
            match,
            encounter_id="12",
            medical_record="003",
            registration="004",
            patient_name="REVISAR",
            clinical=external,
        )
        store.hold(store.save_attempt(batch, pdf, day, lookup=review), "Verificar")
        store.finish_batch(batch)
        window = MainWindow(store)
        window.show()
        window.source = FirebirdSource("fake", "fake", "fake")
        window.group.button(4).click()
        view = window.encounters
        view.start.setDate(QDate(2024, 2, 29))
        view.end.setDate(view.start.date())
        view.kind.setCurrentText("Todos")
        view.consult.click()
        wait_for(lambda: view.query is None)
        assert [count.text() for count in view.counts] == ["3", "1", "1", "1", "33,3%"]
        assert view.model.rowCount() == 3 and view.export.isEnabled()
        view.search.setText("001")
        assert view.model.rowCount() == 2
        view.state.setCurrentText("Pendente")
        assert view.model.rowCount() == 1
        assert [view.model.data(view.model.index(0, col)) for col in range(6)] == [
            "TESTE & FILHOS",
            "002",
            "001",
            "29/02/2024",
            "Interno",
            "Pendente",
        ]
        view.search.setText("teste")
        assert view.model.rowCount() == 1
        view.search.setText("004")
        view.state.setCurrentText("Em revisão")
        assert view.model.rowCount() == 1
        assert view.model.data(view.model.index(0, 0)) == "REVISAR"
        target = tmp_path / "pending.pdf"
        with patch(
            "prontuarios.presentation.reports.QFileDialog.getSaveFileName",
            return_value=(str(target), ""),
        ):
            view.export.click()
            wait_for(lambda: view.job is None)
        with pdfium.PdfDocument(target) as document:
            content = " ".join(document[0].get_textpage().get_text_bounded().split())
        assert "TESTE & FILHOS" in content
        assert "002 001 29/02/2024 Interno" in content
        assert "ARQUIVADO" not in content and "REVISAR" not in content
        eligible.assert_called_once()
        assert eligible.call_args.args == (ReportFilter((day, day)),)
        lookup.assert_not_called()
        eligible.side_effect = ConnectionError("private")
        view.consult.click()
        wait_for(lambda: view.query is None)
        assert "Firebird" in view.note.text() and "private" not in view.note.text()
        assert view.model.rowCount() == 0 and not view.export.isEnabled()
        assert all(c.text() == "—" for c in view.counts)
        eligible.side_effect = None
        eligible.return_value = [first, replace(first, registration="999")]
        view.consult.click()
        wait_for(lambda: view.query is None)
        assert "inconsistentes" in view.note.text()
        assert view.report is None and not view.export.isEnabled()
        window.close()


def test_encounters_ignore_stale_query_and_distinguish_empty_from_failure(
    tmp_path: Path,
) -> None:
    from PySide6.QtCore import QThread

    from prontuarios.application.reports import EligibleEncounter, ReportFilter
    from prontuarios.domain.dates import RecordType
    from prontuarios.infrastructure.storage import LocalStore

    started, release = Event(), Event()

    def delayed(
        filters: ReportFilter, *, stop: Callable[[], bool]
    ) -> list[EligibleEncounter]:
        assert not QThread.isMainThread()
        if filters.record_type == RecordType.INTERNAL:
            started.set()
            release.wait(timeout=4)
            assert stop()
        return []

    with (
        open_store(tmp_path / "local.sqlite") as store,
        patch.object(FirebirdSource, "eligible", side_effect=delayed) as eligible,
    ):
        window = MainWindow(store)
        window.show()
        window.group.button(4).click()
        view = window.encounters
        assert view.kind.currentIndex() == -1
        view.consult.click()
        assert "tipo de atendimento" in view.note.text()
        assert view.query is None
        view.kind.setCurrentText("Interno")
        view.consult.click()
        assert "Configurações" in view.note.text()
        window.source = FirebirdSource("fake", "fake", "fake")
        view.start.setDate(view.end.date().addDays(1))
        view.consult.click()
        assert "inicial" in view.note.text()
        eligible.assert_not_called()
        view.start.setDate(view.end.date())
        view.consult.click()
        wait_for(started.is_set)
        assert view.consult.text() == "Cancelar" and not window.close()
        window.group.button(0).click()
        assert window.pages.currentIndex() == 0 and window.files.isEnabled()
        window.group.button(4).click()
        view.consult.click()
        assert view.query is None and "cancelada" in view.note.text()
        assert view.running and not window.close()
        view.kind.setCurrentText("Externo")
        assert view.report is None and all(c.text() == "—" for c in view.counts)
        view.consult.click()
        wait_for(lambda: view.query is None)
        assert view.running
        assert eligible.call_args.args[0].record_type == RecordType.EXTERNAL
        release.set()
        wait_for(lambda: not view.running)
        assert "Nenhum" in view.note.text() and not view.export.isEnabled()
        assert [c.text() for c in view.counts] == ["0", "0", "0", "0", "0,0%"]
        with patch.object(LocalStore, "encounter_status", side_effect=OSError):
            view.consult.click()
            wait_for(lambda: view.query is None)
        assert "histórico local" in view.note.text()
        assert all(c.text() == "—" for c in view.counts)
        assert view.report is None and not view.export.isEnabled()
        window.close()


def test_independent_check_preserves_preview_and_saved_alert(tmp_path: Path) -> None:
    path = tmp_path / "misto.pdf"
    with pdfium.PdfDocument.new() as doc:
        for _ in range(4):
            doc.new_page(595, 842)
        doc.save(path)
    database = tmp_path / "local.sqlite"
    with (
        open_store(database) as store,
        patch("prontuarios.presentation.jobs.extract", return_value=Extraction(None)),
        patch(
            "prontuarios.presentation.mixed.check_patients", return_value=(2,)
        ) as check,
    ):
        window = MainWindow(store)
        window.show()
        window.start_preview([path])
        wait_for(lambda: window.preview is None)
        check.assert_not_called()
        window.group.button(6).click()
        window.mixed.start([path])
        assert not window.process.isEnabled()
        wait_for(lambda: window.mixed.job is None)
        assert window.process.isEnabled() and window.entries == [path]
        assert window.mixed.alerts == 1 and not store.history()
        window.close()
    path.write_bytes(b"changed")
    with open_store(database) as store:
        window = MainWindow(store)
        window.show()
        window.group.button(6).click()
        view = window.mixed
        view.saved.click()
        assert view.table.rowCount() == 1
        table = view.table
        point = table.visualRect(table.model().index(0, 0)).center()
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=point)
        assert view.job is None and not view.document.pageCount()
        QTest.mouseDClick(table.viewport(), Qt.MouseButton.LeftButton, pos=point)
        wait_for(lambda: view.job is None)
        assert not view.divide.isEnabled() and "alterado" in view.notice.text()
        view.dismiss.click()
        assert not store.mixed_alerts() and path.read_bytes() == b"changed"
        window.close()


@pytest.mark.parametrize("cancel", [True, False])
def test_shutdown_after_verification_with_alerts(tmp_path: Path, cancel: bool) -> None:
    path = tmp_path / "teste.pdf"
    with pdfium.PdfDocument.new() as doc:
        for _ in range(3):
            doc.new_page(595, 842)
        doc.save(path)
    with (
        open_store(tmp_path / "local.sqlite") as store,
        patch("prontuarios.presentation.mixed.check_patients", return_value=(2,)),
        patch(
            "prontuarios.presentation.window.shutdown_windows", return_value=True
        ) as power,
    ):
        window = MainWindow(store)
        window.show()
        window.group.button(6).click()
        view = window.mixed
        assert not view.shutdown.isChecked()
        view.shutdown.setEnabled(True)
        view.shutdown.click()
        assert not window.shutdown.isChecked()
        view.start([path])
        wait_for(lambda: view.job is None)
        assert store.mixed_alerts() and not view.shutdown.isChecked()
        assert window.shutdown_timer.isActive() and window.shutdown_seconds == 30
        assert "Verificação concluída" in window.countdown.text()
        with patch.object(window, "_running", return_value=True):
            window._shutdown_tick()
        assert window.shutdown_seconds == 30
        power.assert_not_called()
        if cancel:
            window.countdown.reject()
            window._shutdown_tick()
            power.assert_not_called()
        else:
            for _ in range(30):
                window._shutdown_tick()
            power.assert_called_once_with()
        assert not window.shutdown_timer.isActive()
        window.close()


@pytest.mark.parametrize(
    "case", ["empty", "failed", "interrupted", "unreadable", "off"]
)
def test_verification_skips_shutdown(tmp_path: Path, case: str) -> None:
    with (
        open_store(tmp_path / "local.sqlite") as store,
        patch("prontuarios.presentation.window.shutdown_windows") as power,
    ):
        window = MainWindow(store)
        view = window.mixed
        window.shutdown.setChecked(True)
        view.shutdown.setChecked(case != "off")
        path = tmp_path / "teste.pdf"
        if case != "unreadable":
            make_pdf(path)
        if case == "failed":
            with patch(
                "prontuarios.presentation.mixed.discover_pdfs", side_effect=OSError
            ):
                view.start([path])
                wait_for(lambda: view.job is None)
        else:
            view.start([] if case == "empty" else [path])
            if case == "interrupted":
                view.stop.click()
            wait_for(lambda: view.job is None)
        assert window.shutdown.isChecked() and not view.shutdown.isChecked()
        assert not window.shutdown_timer.isActive()
        power.assert_not_called()
        window.close()


def test_encounters_require_selection_and_replace_waiting_query(tmp_path: Path) -> None:
    release = Event()

    def delayed(*args: object, **kwargs: object) -> list[object]:
        release.wait(5)
        return []

    with (
        open_store(tmp_path / "local.sqlite") as store,
        patch.object(FirebirdSource, "eligible", side_effect=delayed) as eligible,
    ):
        window = MainWindow(store)
        window.source = FirebirdSource("fake", "fake", "fake")
        view = window.encounters
        view.consult.click()
        assert not view.query and not view.running
        eligible.assert_not_called()
        try:
            for kind in ("Interno", "Externo"):
                view.kind.setCurrentText(kind)
                view.consult.click()
                wait_for(lambda: eligible.call_count == len(view.running))
            view.start.setDate(view.start.date().addDays(-1))
            assert view.query is None and view.consult.text() == "Consultar"
            view.consult.click()
            assert "Aguardando" in view.note.text()
            view.kind.setCurrentText("Todos")
            view.consult.click()
            assert len(view.running) == 2
        finally:
            release.set()
            wait_for(lambda: not view.running)
        assert eligible.call_count == 3
        assert view.report and view.report.filters.record_type is None
        window.close()
