from collections.abc import Iterator
from datetime import date, datetime
from unittest.mock import MagicMock, call, patch

import pytest
from firebird import driver  # type: ignore[import-untyped]

from prontuarios.application.lookup import Encounter, LookupIssue, lookup_encounter
from prontuarios.domain.dates import RecordType
from prontuarios.domain.ocr import Extraction, Reading
from prontuarios.domain.templates import TEMPLATES
from prontuarios.infrastructure.firebird import (
    EXTERNAL_SQL,
    INTERNAL_SQL,
    FirebirdSource,
)

SOURCE = FirebirdSource("synthetic", "test", "fake-password", "UTF8")
OCR = Extraction(
    TEMPLATES[0], Reading("123", 1), Reading("456", 2), Reading("TESTE", 4)
)
INTERNAL = ("I", 123, 456, "TESTE ", None, 10, "PLANO ", datetime(2025, 2, 3, 23, 59))
EXTERNAL = (
    "E",
    "123 ",
    "456 ",
    "TESTE",
    "00000000000",
    "10",
    "PLANO",
    date(2025, 2, 3),
)


@pytest.fixture
def connection() -> Iterator[MagicMock]:
    with patch.object(driver, "connect") as connect, patch.object(driver, "tpb") as tpb:
        tpb.return_value = b"read"
        yield connect.return_value.__enter__.return_value


def cursor(connection: MagicMock) -> MagicMock:
    result: MagicMock = connection.cursor.return_value.__enter__.return_value
    return result


@pytest.mark.parametrize("internal", [True, False])
def test_same_low_confidence_ocr_for_both_types(
    connection: MagicMock, internal: bool
) -> None:
    cur = cursor(connection)
    cur.fetchmany.side_effect = [[INTERNAL], []] if internal else [[], [EXTERNAL]]
    result = lookup_encounter(OCR, SOURCE)
    assert isinstance(result, Encounter)
    assert result.patient_name == "TESTE"
    assert result.cpf == (None if internal else "00000000000")
    assert (result.insurance_code, result.insurance_name) == ("10", "PLANO")
    assert (result.medical_record, result.registration) == ("123", "456")
    assert result.clinical.record_type == (
        RecordType.INTERNAL if internal else RecordType.EXTERNAL
    )
    assert result.clinical.filing_date == date(2025, 2, 3)
    assert (result.clinical.visit_date is None) == internal
    assert (result.clinical.admission_date is None) != internal
    assert "TESTE" not in repr(result)
    assert "fake-password" not in repr(SOURCE)
    driver.tpb.assert_called_once_with(
        driver.Isolation.SNAPSHOT, access_mode=driver.TraAccessMode.READ
    )
    connection.begin.assert_called_once_with(b"read")
    assert cur.execute.call_args_list == [
        call(INTERNAL_SQL, ("123", "456")),
        call(EXTERNAL_SQL, ("123", "456")),
    ]
    for sql in (INTERNAL_SQL, EXTERNAL_SQL):
        assert sql.strip().startswith("SELECT")
        assert ".PRONT = ? AND " in sql and ".reg = ?" in sql
    connection.rollback.assert_called_once_with()
    connection.commit.assert_not_called()


@pytest.mark.parametrize(
    ("rows", "issue"),
    [
        ([[], []], LookupIssue.NOT_FOUND),
        ([[INTERNAL, INTERNAL], []], LookupIssue.AMBIGUOUS),
        ([[INTERNAL], [EXTERNAL]], LookupIssue.AMBIGUOUS),
        ([[], [EXTERNAL, EXTERNAL]], LookupIssue.AMBIGUOUS),
    ],
)
def test_no_unique_result(
    connection: MagicMock, rows: list[list[tuple[object, ...]]], issue: LookupIssue
) -> None:
    cursor(connection).fetchmany.side_effect = rows
    assert lookup_encounter(OCR, SOURCE) is issue


@pytest.mark.parametrize(
    ("index", "value"),
    [
        (0, "?"),
        (1, 999),
        (2, 999),
        (1, "00123"),
        (3, "  "),
        (5, None),
        (6, None),
        (7, None),
    ],
)
def test_inconsistent_result(connection: MagicMock, index: int, value: object) -> None:
    row: list[object] = list(INTERNAL)
    row[index] = value
    cursor(connection).fetchmany.side_effect = [[tuple(row)], []]
    assert lookup_encounter(OCR, SOURCE) is LookupIssue.INCONSISTENT


def test_second_query_failure_discards_first(connection: MagicMock) -> None:
    cursor(connection).fetchmany.side_effect = [
        [INTERNAL],
        driver.DatabaseError("test"),
    ]
    assert lookup_encounter(OCR, SOURCE) is LookupIssue.UNAVAILABLE
    connection.rollback.assert_called_once_with()


def test_connection_failure() -> None:
    with patch.object(driver, "connect", side_effect=driver.DatabaseError("test")):
        assert lookup_encounter(OCR, SOURCE) is LookupIssue.UNAVAILABLE


@pytest.mark.parametrize("invalid", [None, Reading("1O3", 99), Reading("", None)])
def test_invalid_input_skips_connection(invalid: Reading | None) -> None:
    with patch.object(driver, "connect") as connect:
        extraction = Extraction(TEMPLATES[1], invalid, OCR.registration)
        assert lookup_encounter(extraction, SOURCE) is LookupIssue.INVALID_IDENTIFIERS
        connect.assert_not_called()


def test_connection_only_queries_constant(connection: MagicMock) -> None:
    cur = cursor(connection)
    cur.fetchone.return_value = (1,)
    SOURCE.check_connection()
    cur.execute.assert_called_once_with("SELECT 1 FROM RDB$DATABASE")
    driver.tpb.assert_called_once_with(
        driver.Isolation.SNAPSHOT, access_mode=driver.TraAccessMode.READ
    )
    connection.rollback.assert_called_once_with()
