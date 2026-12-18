import sys
from pathlib import Path
from sqlite3 import Error

from PySide6.QtCore import QLibraryInfo, QStandardPaths, QTranslator
from PySide6.QtWidgets import QApplication, QMessageBox

from prontuarios.infrastructure.storage import open_store
from prontuarios.presentation.window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Prontuarios")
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
        with open_store(folder / "historico.sqlite") as store:
            window = MainWindow(store)
            window.show()
            return app.exec()
    except (OSError, Error, ValueError):
        QMessageBox.critical(
            None, "Prontuários", "Não foi possível abrir o banco local."
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
