import os
from collections.abc import Callable
from datetime import date
from pathlib import Path
from threading import Event
from time import monotonic, sleep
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
        for index in range(6):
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
    for index in (1, 2, 3, 4, 5, 0):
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


def test_resume_batch_preserves_pair_comparison(tmp_path: Path) -> None:
    from PySide6.QtWidgets import QMessageBox

    from prontuarios.application.batch import PAIR_CONFLICT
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
        window.group.button(4).click()
        window.name.setText("TESTE")
        window.add_operator()
        window.operators.selectRow(0)
        assert not window.remove_operator.isEnabled()
        window.group.button(0).click()
        window.resume.click()
        window.group.button(5).click()
        wait_for(lambda: window.batch is None)
        assert window.pages.currentIndex() == 5
        assert window.recheck.isEnabled() and window.backups.recover.isEnabled()
        assert lookup.call_count == extract.call_count == 2
        for index, path in enumerate(paths):
            status = window.results.item(index, 1)
            assert status and status.text() == PAIR_CONFLICT
            assert path.exists()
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
                str(number), "12", "Paciente Teste", None, "01", "Teste", record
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
        window.group.button(5).click()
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
        window.group.button(4).click()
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
