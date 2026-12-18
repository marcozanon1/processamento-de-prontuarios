import sys
from pathlib import Path
from sqlite3 import Error

from PySide6.QtCore import QLibraryInfo, QLockFile, QStandardPaths, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from prontuarios.infrastructure.backup import restore_backup
from prontuarios.infrastructure.connection_file import ConnectionFile
from prontuarios.infrastructure.storage import open_store
from prontuarios.presentation.backups import BackupJob
from prontuarios.presentation.widgets import APP_NAME, LOGO
from prontuarios.presentation.window import MainWindow


def recover(database: Path, archive: Path, password: str) -> bool:
    progress = QProgressDialog("Verificando e restaurando o banco local…", "", 0, 0)
    progress.setCancelButton(None)
    progress.setWindowTitle("Recuperação")
    worker = BackupJob(lambda: restore_backup(database, archive, password))
    worker.finished.connect(progress.accept)
    worker.start()
    progress.exec()
    worker.wait()
    return worker.ok


def main() -> int:
    app = QApplication(sys.argv)
    # Keep the original AppLocalDataLocation for existing installations.
    app.setApplicationName("Prontuarios")
    app.setApplicationDisplayName(APP_NAME)
    app.setWindowIcon(QIcon(str(LOGO)))
    app.setStyle("Fusion")
    translator = QTranslator(app)
    folder_qt = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if translator.load("qtbase_pt_BR", folder_qt):
        app.installTranslator(translator)
    folder = Path(
        QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppLocalDataLocation
        )
    )
    try:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        lock = QLockFile(str(folder / "historico.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            QMessageBox.warning(None, APP_NAME, "Banco em uso ou pasta indisponível.")
            return 1
        database = folder / "historico.sqlite"
        while True:
            with open_store(database) as store:
                credentials = (
                    ConnectionFile(folder / "firebird.dpapi")
                    if sys.platform == "win32"
                    else None
                )
                window = MainWindow(store, credentials)
                window.show()
                result = app.exec()
            if not window.restore_request:
                return result
            ok = recover(database, *window.restore_request)
            window.restore_request = None
            window.deleteLater()
            if ok:
                QMessageBox.information(
                    None,
                    "Recuperação",
                    "Histórico restaurado. Confira os registros e os PDFs arquivados "
                    "após a data da cópia antes de retomar os lotes.",
                )
            else:
                QMessageBox.critical(
                    None,
                    "Recuperação",
                    "Falha ao restaurar. Confira a chave, a cópia e o espaço local.",
                )
    except (OSError, Error, ValueError):
        QMessageBox.critical(None, APP_NAME, "Não foi possível abrir o banco local.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
