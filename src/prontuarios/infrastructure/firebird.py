from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum, auto
from socket import gaierror

import fdb  # type: ignore[import-untyped]
from firebird import driver  # type: ignore[import-untyped]

from prontuarios.application.lookup import (
    Encounter,
    InvalidEncounter,
    LookupUnavailable,
)
from prontuarios.application.reports import EligibleEncounter, ReportFilter
from prontuarios.domain.dates import ClinicalRecord, RecordType

_INTERNAL_FROM = """
FROM ATCABECATEND CA
INNER JOIN RICADINT RI ON RI.ID_ATCABECATEND = CA.ID
INNER JOIN RICADPAC PA ON PA.ID = CA.ID_RICADPAC
INNER JOIN TBCONVEN CONV ON RI.conv = CONV.cod
"""
_EXTERNAL_FROM = """
FROM ATCABECATEND CA
INNER JOIN RECADATE RE ON RE.ID_ATCABECATEND = CA.ID
INNER JOIN RICADPAC PA ON PA.ID = CA.ID_RICADPAC
INNER JOIN TBCONVEN CONV ON RE.conv = CONV.cod
"""
_ACCOUNT = """
  AND EXISTS (SELECT 1 FROM FCCTAEXT EXT WHERE EXT.MATRICULA = RE.matricula)
"""

INTERNAL_SQL = f"""
SELECT CA.tp_atendimento, PA.pront, RI.reg, PA.nome, PA.CPF,
       RI.conv, CONV.nome, CA.data_hora_entrada, CA.ID
{_INTERNAL_FROM}
WHERE RI.PRONT = ? AND RI.reg = ?
"""

EXTERNAL_SQL = f"""
SELECT CA.tp_atendimento, PA.pront, RE.reg, PA.nome, PA.CPF,
       RE.conv, CONV.nome, CA.data_hora_entrada, CA.ID
{_EXTERNAL_FROM}
WHERE RE.PRONT = ? AND RE.reg = ? {_ACCOUNT}
"""

_PERIOD = "CA.data_hora_entrada >= ? AND CA.data_hora_entrada < ?"
ELIGIBLE_SQL = {
    RecordType.INTERNAL: f"""
        SELECT CA.ID, PA.pront, RI.reg, PA.nome, CA.tp_atendimento, CA.data_hora_entrada
        {_INTERNAL_FROM}
        WHERE CA.tp_atendimento = 'I' AND RI.PRONT = PA.pront AND {_PERIOD}
    """,
    RecordType.EXTERNAL: f"""
        SELECT CA.ID, PA.pront, RE.reg, PA.nome, CA.tp_atendimento, CA.data_hora_entrada
        {_EXTERNAL_FROM}
        WHERE CA.tp_atendimento = 'E' AND RE.PRONT = PA.pront AND {_PERIOD} {_ACCOUNT}
    """,
}


class ConnectionIssue(Enum):
    AUTHENTICATION = auto()
    SERVER = auto()
    NETWORK = auto()
    TIMEOUT = auto()
    DATABASE = auto()
    PERMISSION = auto()
    CHARSET = auto()
    CLIENT = auto()
    PROTOCOL = auto()
    UNKNOWN = auto()


class FirebirdUnavailable(LookupUnavailable):
    def __init__(self, issue: ConnectionIssue):
        super().__init__(issue)
        self.issue = issue


# Firebird status codes from iberror.h. More specific causes take precedence
# over a generic network or I/O error in the same status vector.
_STATUS_GROUPS = {
    ConnectionIssue.AUTHENTICATION: {335544472, 335544748, 335544750, 335545106},
    ConnectionIssue.PERMISSION: {335544352, 335544831},
    ConnectionIssue.CHARSET: {335544509, 335545104},
    ConnectionIssue.SERVER: {335544704, 335544705, 335544706, 335544972},
    ConnectionIssue.PROTOCOL: {335544421, 335544751, 335545039, 335545064},
    ConnectionIssue.NETWORK: {335544721, 335544722, 335544726, 335544727, 335544741},
    ConnectionIssue.DATABASE: {
        335544323,
        335544344,
        335544375,
        335544379,
        335544528,
        335544734,
        335544791,
    },
}


def _connection_issue(error: Exception) -> ConnectionIssue:
    if isinstance(error, TimeoutError):
        return ConnectionIssue.TIMEOUT
    if isinstance(error, gaierror):
        return ConnectionIssue.SERVER
    if isinstance(error, ConnectionError):
        return ConnectionIssue.NETWORK
    if isinstance(error, FileNotFoundError) or getattr(error, "winerror", None) in (
        126,
        193,
    ):
        return ConnectionIssue.CLIENT
    if isinstance(error, driver.DatabaseError):
        codes = error.gds_codes
    elif isinstance(error, fdb.DatabaseError) and len(error.args) >= 3:
        # FDB returns (message, SQLCODE, primary GDS code).
        codes = (error.args[2],)
    else:
        return ConnectionIssue.UNKNOWN
    for issue, group in _STATUS_GROUPS.items():
        if not group.isdisjoint(codes):
            return issue
    return ConnectionIssue.UNKNOWN


def _required(value: object) -> str:
    if value is None or not str(value).strip():
        raise InvalidEncounter
    return str(value).strip()


def _clinical(kind: object, entry: object) -> ClinicalRecord:
    if not isinstance(entry, date):
        raise InvalidEncounter
    day = entry.date() if isinstance(entry, datetime) else entry
    match _required(kind):
        case "I":
            return ClinicalRecord(RecordType.INTERNAL, admission_date=day)
        case "E":
            return ClinicalRecord(RecordType.EXTERNAL, visit_date=day)
        case _:
            raise InvalidEncounter


def _encounter(row: tuple[object, ...]) -> Encounter:
    if len(row) != 9:
        raise InvalidEncounter
    kind, record, registration, name, cpf, code, insurance, entry, identifier = row
    return Encounter(
        _required(record),
        _required(registration),
        _required(name),
        (str(cpf).strip() or None) if cpf is not None else None,
        _required(code),
        _required(insurance),
        _clinical(kind, entry),
        _required(identifier),
    )


@dataclass(frozen=True, repr=False)
class FirebirdSource:
    database: str
    user: str
    password: str
    charset: str | None = None
    legacy: bool = True

    @contextmanager
    def _cursor(self) -> Iterator[fdb.Cursor | driver.Cursor]:
        """Use the selected API once, with one read-only snapshot for both queries."""
        try:
            if self.legacy:
                tpb = bytes(
                    (
                        fdb.isc_tpb_version3,
                        fdb.isc_tpb_read,
                        fdb.isc_tpb_wait,
                        fdb.isc_tpb_concurrency,
                    )
                )
                connection = fdb.connect(
                    dsn=self.database,
                    user=self.user,
                    password=self.password,
                    charset=self.charset,
                    fb_library_name=driver.driver_config.fb_client_library.value
                    or None,
                    isolation_level=tpb,
                )
            else:
                tpb = driver.tpb(
                    driver.Isolation.SNAPSHOT, access_mode=driver.TraAccessMode.READ
                )
                connection = driver.connect(
                    self.database,
                    user=self.user,
                    password=self.password,
                    charset=self.charset,
                )
            with closing(connection):
                connection.begin(tpb)
                try:
                    with closing(connection.cursor()) as cursor:
                        yield cursor
                finally:
                    connection.rollback()
        except (
            fdb.Error,
            driver.Error,
            OSError,
            ValueError,
            RuntimeError,
            TypeError,
            AttributeError,
            LookupError,
        ) as error:
            raise FirebirdUnavailable(_connection_issue(error)) from None

    def find(self, medical_record: str, registration: str) -> list[Encounter]:
        rows: list[tuple[object, ...]] = []
        with self._cursor() as cursor:
            for sql in (INTERNAL_SQL, EXTERNAL_SQL):
                cursor.execute(sql, (medical_record, registration))
                rows.extend(cursor.fetchmany(2))
        return [_encounter(row) for row in rows]

    def eligible(
        self, filters: ReportFilter, *, stop: Callable[[], bool] = lambda: False
    ) -> list[EligibleEncounter]:
        if not filters.period:
            raise ValueError("Informe o período de atendimento.")
        start, end = filters.period
        bounds = (start, end + timedelta(days=1))
        encounters = []
        with self._cursor() as cursor:
            for kind, sql in ELIGIBLE_SQL.items():
                if filters.record_type and filters.record_type != kind:
                    continue
                if stop():
                    return []
                cursor.execute(sql, bounds)
                for identifier, record, registration, name, code, entry in cursor:
                    if stop():
                        return []
                    encounters.append(
                        EligibleEncounter(
                            _required(identifier),
                            _required(record),
                            _required(registration),
                            _required(name),
                            _clinical(code, entry),
                        )
                    )
        return encounters

    def check_connection(self) -> None:
        """Test read access without fetching any patient data."""
        try:
            with self._cursor() as cursor:
                cursor.execute("SELECT 1 FROM RDB$DATABASE")
                if cursor.fetchone() != (1,):
                    raise LookupUnavailable
        except LookupUnavailable:
            raise
        except Exception as error:
            # FDB raises a plain Exception when it cannot locate fbclient.
            if str(error).startswith(
                (
                    "The location of Firebird Client Library",
                    "Firebird Client Library '",
                )
            ):
                raise FirebirdUnavailable(ConnectionIssue.CLIENT) from None
            raise LookupUnavailable from None
