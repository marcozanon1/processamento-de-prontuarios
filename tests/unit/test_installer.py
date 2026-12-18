from pathlib import Path

import pytest

from installer.build import HERE, ROOT, inventory, needed


def test_module_list_is_complete_and_only_includes_application_code() -> None:
    package = ROOT / "src/prontuarios"
    included = (HERE / "modules.txt").read_text().splitlines()
    assert included == sorted(
        p.relative_to(package).as_posix() for p in package.rglob("*.py")
    )
    assert needed("PySide6/plugins/platforms/qwindows.dll")
    assert needed("PySide6/QtPdfWidgets.pyd")
    assert not needed("PySide6/designer.exe")


@pytest.mark.parametrize(
    "name",
    [
        "test.PDF",
        "db.sqlite",
        "db.sqlite-wal",
        "test.bak",
        "test.fdb",
        ".env",
        "test.key",
    ],
)
def test_reject_local_data(tmp_path: Path, name: str) -> None:
    (tmp_path / name).touch()
    with pytest.raises(ValueError):
        inventory(tmp_path)
