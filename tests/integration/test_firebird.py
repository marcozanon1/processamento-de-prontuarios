import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import date, datetime
from unittest.mock import MagicMock, call, patch

import fdb  # type: ignore[import-untyped]
import pytest
from firebird import driver  # type: ignore[import-untyped]

from prontuarios.application.lookup import Encounter, LookupIssue, lookup_encounter
from prontuarios.application.reports import ReportFilter
from prontuarios.domain.dates import RecordType
from prontuarios.domain.ocr import Extraction, Reading
from prontuarios.domain.templates import TEMPLATES
from prontuarios.infrastructure.firebird import (
    ELIGIBLE_SQL,
    EXTERNAL_SQL,
    INTERNAL_SQL,
    ConnectionIssue,
    FirebirdSource,
    FirebirdUnavailable,
)


@pytest.fixture(params=[True, False], ids=["2.x", "3+"])
def source(request: pytest.FixtureRequest) -> FirebirdSource:
    return FirebirdSource(
        "synthetic", "test", "fake-password", "UTF8", legacy=request.param
    )


OCR = Extraction(
    TEMPLATES[0], Reading("123", 1), Reading("456", 2), Reading("TESTE", 4)
)
INTERNAL = (
    "I",
    123,
    456,
    "TESTE ",
    None,
    10,
    "PLANO ",
    datetime(2025, 2, 3, 23, 59),
    101,
)
EXTERNAL = (
    "E",
    "123 ",
    "456 ",
    "TESTE",
    "00000000000",
    "10",
    "PLANO",
    date(2025, 2, 3),
    102,
)


@pytest.fixture
def connection(source: FirebirdSource) -> Iterator[MagicMock]:
    with (
        patch.object(driver, "connect") as modern,
        patch.object(fdb, "connect") as legacy,
        patch.object(driver, "tpb", return_value=b"read") as tpb,
    ):
        active, unused = (legacy, modern) if source.legacy else (modern, legacy)
        con = active.return_value
        yield con
        unused.assert_not_called()
        if source.legacy:
            tpb.assert_not_called()
            readonly = bytes(
                (
                    fdb.isc_tpb_version3,
                    fdb.isc_tpb_read,
                    fdb.isc_tpb_wait,
                    fdb.isc_tpb_concurrency,
                )
            )
            legacy.assert_called_once_with(
                dsn=source.database,
                user=source.user,
                password=source.password,
                charset=source.charset,
                fb_library_name=None,
                isolation_level=readonly,
            )
        else:
            tpb.assert_called_once_with(
                driver.Isolation.SNAPSHOT, access_mode=driver.TraAccessMode.READ
            )
            readonly = b"read"
            modern.assert_called_once_with(
                source.database,
                user=source.user,
                password=source.password,
                charset=source.charset,
            )
        con.begin.assert_called_once_with(readonly)
        con.cursor.return_value.close.assert_called_once_with()
        con.rollback.assert_called_once_with()
        con.commit.assert_not_called()
        con.close.assert_called_once_with()


def cursor(connection: MagicMock) -> MagicMock:
    result: MagicMock = connection.cursor.return_value
    return result


def test_external_accounts_only_check_membership() -> None:
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE ATCABECATEND (
                ID, ID_RICADPAC, tp_atendimento, data_hora_entrada
            );
            CREATE TABLE RECADATE (ID_ATCABECATEND, PRONT, reg, conv, matricula);
            CREATE TABLE RICADPAC (ID, pront, nome, CPF);
            CREATE TABLE TBCONVEN (cod, nome);
            CREATE TABLE FCCTAEXT (MATRICULA);
            INSERT INTO RICADPAC VALUES (1, '123', 'TESTE', NULL);
            INSERT INTO TBCONVEN VALUES (10, 'PLANO');
            INSERT INTO ATCABECATEND VALUES (2, 1, 'E', '2025-02-03');
            INSERT INTO RECADATE VALUES (2, '123', '456', 10, 7);
            INSERT INTO FCCTAEXT VALUES (8);
        """)
        pair = ("123", "456")
        period = ("2025-02-03", "2025-02-04")
        external = ELIGIBLE_SQL[RecordType.EXTERNAL]
        assert db.execute(external, period).fetchall() == []
        assert db.execute(EXTERNAL_SQL, pair).fetchall() == []
        db.execute("INSERT INTO FCCTAEXT VALUES (7), (7)")
        assert len(db.execute(EXTERNAL_SQL, pair).fetchall()) == 1

        assert len(db.execute(external, period).fetchall()) == 1

        # Distinct encounters can have the same patient and registration.
        db.execute("INSERT INTO ATCABECATEND VALUES (3, 1, 'E', '2025-02-03')")
        db.execute("INSERT INTO RECADATE VALUES (3, '123', '456', 10, 7)")
        assert len(db.execute(EXTERNAL_SQL, pair).fetchall()) == 2
        assert len(db.execute(external, period).fetchall()) == 2

        db.executescript("""
            CREATE TABLE RICADINT (ID_ATCABECATEND, PRONT, reg, conv);
            INSERT INTO ATCABECATEND VALUES
                (4, 1, 'I', '2025-02-02 23:59:59'),
                (5, 1, 'I', '2025-02-03 00:00:00'),
                (6, 1, 'I', '2025-02-03 23:59:59.9999'),
                (7, 1, 'I', '2025-02-04 00:00:00'),
                (8, 1, 'I', '2025-02-03 12:00:00');
            INSERT INTO RICADINT VALUES
                (2, '123', '001', 10), (4, '123', '002', 10),
                (5, '123', '003', 10), (6, '123', '004', 10),
                (7, '123', '005', 10), (8, '999', '006', 10);
        """)
        internal = db.execute(ELIGIBLE_SQL[RecordType.INTERNAL], period)
        assert {row[0] for row in internal} == {5, 6}


@pytest.mark.parametrize("internal", [True, False])
def test_same_low_confidence_ocr_for_both_types(
    source: FirebirdSource, connection: MagicMock, internal: bool
) -> None:
    cur = cursor(connection)
    cur.fetchmany.side_effect = [[INTERNAL], []] if internal else [[], [EXTERNAL]]
    result = lookup_encounter(OCR, source)
    assert isinstance(result, Encounter)
    assert result.encounter_id == ("101" if internal else "102")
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
    assert "fake-password" not in repr(source)
    assert cur.execute.call_args_list == [
        call(INTERNAL_SQL, ("123", "456")),
        call(EXTERNAL_SQL, ("123", "456")),
    ]
    for sql in (INTERNAL_SQL, EXTERNAL_SQL):
        assert sql.strip().startswith("SELECT")
        assert ".PRONT = ? AND " in sql and ".reg = ?" in sql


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
    source: FirebirdSource,
    connection: MagicMock,
    rows: list[list[tuple[object, ...]]],
    issue: LookupIssue,
) -> None:
    cursor(connection).fetchmany.side_effect = rows
    assert lookup_encounter(OCR, source) is issue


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
        (8, None),
    ],
)
def test_inconsistent_result(
    source: FirebirdSource, connection: MagicMock, index: int, value: object
) -> None:
    row: list[object] = list(INTERNAL)
    row[index] = value
    cursor(connection).fetchmany.side_effect = [[tuple(row)], []]
    assert lookup_encounter(OCR, source) is LookupIssue.INCONSISTENT


def test_second_query_failure_discards_first(
    source: FirebirdSource, connection: MagicMock
) -> None:
    cursor(connection).fetchmany.side_effect = [
        [INTERNAL],
        (fdb if source.legacy else driver).DatabaseError("test"),
    ]
    assert lookup_encounter(OCR, source) is LookupIssue.UNAVAILABLE


def test_connection_failure(source: FirebirdSource) -> None:
    active, other = (fdb, driver) if source.legacy else (driver, fdb)
    with (
        patch.object(active, "connect", side_effect=active.DatabaseError("test")),
        patch.object(other, "connect") as unused,
        patch.object(driver, "tpb", return_value=b"read"),
    ):
        assert lookup_encounter(OCR, source) is LookupIssue.UNAVAILABLE
        unused.assert_not_called()


@pytest.mark.parametrize("invalid", [None, Reading("1O3", 99), Reading("", None)])
def test_invalid_input_skips_connection(
    source: FirebirdSource, invalid: Reading | None
) -> None:
    with (
        patch.object(driver, "connect") as connect,
        patch.object(fdb, "connect") as legacy,
    ):
        extraction = Extraction(TEMPLATES[1], invalid, OCR.registration)
        assert lookup_encounter(extraction, source) is LookupIssue.INVALID_IDENTIFIERS
        connect.assert_not_called()
        legacy.assert_not_called()


def test_connection_only_queries_constant(
    source: FirebirdSource, connection: MagicMock
) -> None:
    cur = cursor(connection)
    cur.fetchone.return_value = (1,)
    source.check_connection()
    cur.execute.assert_called_once_with("SELECT 1 FROM RDB$DATABASE")


@pytest.mark.parametrize(
    ("code", "issue"),
    [
        (335544472, ConnectionIssue.AUTHENTICATION),
        (335544721, ConnectionIssue.NETWORK),
        (335544706, ConnectionIssue.SERVER),
        (335544344, ConnectionIssue.DATABASE),
        (335544352, ConnectionIssue.PERMISSION),
        (335544509, ConnectionIssue.CHARSET),
        (335544421, ConnectionIssue.PROTOCOL),
        (999, ConnectionIssue.UNKNOWN),
    ],
)
def test_connection_diagnostics(
    source: FirebirdSource, code: int, issue: ConnectionIssue
) -> None:
    active, other = (fdb, driver) if source.legacy else (driver, fdb)
    error = (
        fdb.DatabaseError("secret", -902, code)
        if source.legacy
        else driver.DatabaseError("secret", gds_codes=(code,))
    )
    with (
        patch.object(active, "connect", side_effect=error) as connect,
        patch.object(other, "connect") as unused,
        patch.object(driver, "tpb", return_value=b"read"),
        pytest.raises(FirebirdUnavailable) as caught,
    ):
        source.check_connection()
    assert caught.value.issue is issue
    assert "secret" not in str(caught.value)
    connect.assert_called_once()
    unused.assert_not_called()


@pytest.mark.parametrize("kind", [None, RecordType.INTERNAL, RecordType.EXTERNAL])
def test_bulk_snapshot(
    source: FirebirdSource, connection: MagicMock, kind: RecordType | None
) -> None:
    cur = cursor(connection)
    start = date(2025, 2, 3)
    end = date(2025, 2, 28)
    rows = {
        RecordType.INTERNAL: (101, "001 ", "003", "TESTE ", "I", start),
        RecordType.EXTERNAL: (
            102,
            "001",
            "003",
            "TESTE",
            "E",
            datetime(2025, 2, 28, 23, 59),
        ),
    }
    kinds = [kind] if kind else list(RecordType)
    cur.__iter__.side_effect = [iter([rows[k]]) for k in kinds]
    result = source.eligible(ReportFilter((start, end), kind))
    assert cur.execute.call_args_list == [
        call(ELIGIBLE_SQL[k], (start, date(2025, 3, 1))) for k in kinds
    ]
    for item, selected in zip(result, kinds, strict=True):
        assert item.encounter_id == str(rows[selected][0])
        assert item.patient_name == "TESTE" and "TESTE" not in repr(item)
        assert item.medical_record == "001" and item.registration == "003"
        assert item.clinical.record_type is selected
        assert item.clinical.filing_date == (
            start if selected == RecordType.INTERNAL else end
        )


def test_bulk_discards_partial_result(
    source: FirebirdSource, connection: MagicMock
) -> None:
    day = date(2025, 2, 3)
    cur = cursor(connection)
    cur.__iter__.side_effect = [
        iter([(101, "001", "003", "TESTE", "I", day)]),
        ConnectionError("secret"),
    ]
    with pytest.raises(FirebirdUnavailable) as caught:
        source.eligible(ReportFilter((day, day)))
    assert caught.value.issue is ConnectionIssue.NETWORK
    assert "secret" not in str(caught.value)


def test_cancel_bulk_discards_rows_and_skips_second_type(
    source: FirebirdSource, connection: MagicMock
) -> None:
    cur = cursor(connection)
    day = date(2025, 2, 3)
    row = (101, "001", "003", "TESTE", "I", day)
    cur.__iter__.side_effect = [iter([row, row])]
    checks = iter([False, False, True])
    assert source.eligible(ReportFilter((day, day)), stop=lambda: next(checks)) == []
    cur.execute.assert_called_once()
