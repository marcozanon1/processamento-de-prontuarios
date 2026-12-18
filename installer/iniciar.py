"""Windows embedded interpreter entry point."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def setup() -> None:
    from firebird import driver  # type: ignore[import-untyped]

    from prontuarios.infrastructure import ocr

    ocr.TESSERACT = str(ROOT / "ocr" / "tesseract.exe")
    os.environ["TESSDATA_PREFIX"] = str(ROOT / "ocr" / "tessdata")
    driver.driver_config.fb_client_library.value = str(ROOT / "client" / "fbclient.dll")


def check() -> None:
    """Offline installation check using only synthetic temporary files."""
    from tempfile import TemporaryDirectory

    import cv2
    import fdb  # type: ignore[import-untyped]
    import numpy as np
    from firebird import driver
    from PySide6.QtWidgets import QApplication

    from prontuarios.application.reports import ReportFilter
    from prontuarios.infrastructure import ocr
    from prontuarios.infrastructure.backup import create_backup, restore_backup
    from prontuarios.infrastructure.pdf import PdfReading, read_pdf
    from prontuarios.infrastructure.report_pdf import export_pdf
    from prontuarios.infrastructure.storage import open_store
    from prontuarios.presentation.window import MainWindow

    app = QApplication([])
    driver.get_api()
    fdb.load_api(driver.driver_config.fb_client_library.value)
    image = np.full((110, 490), 255, np.uint8)
    cv2.putText(image, "123456", (40, 80), cv2.FONT_HERSHEY_SIMPLEX, 2, 0, 4)
    if ocr._read(image, line=True).text != "123456":
        raise RuntimeError("OCR")
    with TemporaryDirectory() as work:
        folder = Path(work)
        database = folder / "test.sqlite"
        pdf = folder / "test.pdf"
        password = os.urandom(32).hex()
        with open_store(database) as store:
            window = MainWindow(store)
            window.show()
            app.processEvents()
            window.close()
            export_pdf(store.productivity(ReportFilter()), pdf)
            if not isinstance(read_pdf(pdf), PdfReading):
                raise RuntimeError("PDF")
            store.add_operator("TESTE")
            archive = create_backup(database, folder, password)
            store.add_operator("TESTE 2")
        restore_backup(database, archive, password)
        with open_store(database) as store:
            if len(store.operators()) != 1:
                raise RuntimeError("SQLite")
    print("OK - Qt, Firebird (cliente), OCR, PDF, SQLite e backup")


if __name__ == "__main__":
    setup()
    if sys.argv[1:] == ["--verificar"]:
        check()
    else:
        from prontuarios.main import main

        sys.exit(main())
