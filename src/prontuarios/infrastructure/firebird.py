from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import date, datetime

import fdb  # type: ignore[import-untyped]
from firebird import driver  # type: ignore[import-untyped]

from prontuarios.application.lookup import (
    Encounter,
    InvalidEncounter,
    LookupUnavailable,
)
from prontuarios.domain.dates import ClinicalRecord, RecordType

# Preserve the source joins. Fetch only the fields used to identify the encounter.
INTERNAL_SQL = """
SELECT CA.tp_atendimento, PA.pront, RI.reg, PA.nome, PA.CPF,
       RI.conv, CONV.nome, CA.data_hora_entrada
FROM ATCABECATEND CA
INNER JOIN RICADINT RI ON RI.ID_ATCABECATEND = CA.ID
INNER JOIN RICADPAC PA ON PA.ID = CA.ID_RICADPAC
INNER JOIN TBCONVEN CONV ON RI.conv = CONV.cod
WHERE RI.PRONT = ? AND RI.reg = ?
"""

EXTERNAL_SQL = """
SELECT CA.tp_atendimento, PA.pront, RE.reg, PA.nome, PA.CPF,
       RE.conv, CONV.nome, CA.data_hora_entrada
FROM ATCABECATEND CA
INNER JOIN RECADATE RE ON RE.ID_ATCABECATEND = CA.ID
INNER JOIN RICADPAC PA ON PA.ID = CA.ID_RICADPAC
INNER JOIN TBCONVEN CONV ON RE.conv = CONV.cod
INNER JOIN FCCTAEXT EXT ON RE.matricula = EXT.MATRICULA
WHERE RE.PRONT = ? AND RE.reg = ?
"""


def _required(value: object) -> str:
    if value is None or not str(value).strip():
        raise InvalidEncounter
    return str(value).strip()


def _encounter(row: tuple[object, ...]) -> Encounter:
    if len(row) != 8:
        raise InvalidEncounter
    kind, record, registration, name, cpf, code, insurance, entry = row
    if not isinstance(entry, date):
        raise InvalidEncounter
    day = entry.date() if isinstance(entry, datetime) else entry
    match _required(kind):
        case "I":
            clinical = ClinicalRecord(RecordType.INTERNAL, admission_date=day)
        case "E":
            clinical = ClinicalRecord(RecordType.EXTERNAL, visit_date=day)
        case _:
            raise InvalidEncounter
    return Encounter(
        _required(record),
        _required(registration),
        _required(name),
        (str(cpf).strip() or None) if cpf is not None else None,
        _required(code),
        _required(insurance),
        clinical,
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
        ):
            raise LookupUnavailable from None

    def find(self, medical_record: str, registration: str) -> list[Encounter]:
        rows: list[tuple[object, ...]] = []
        with self._cursor() as cursor:
            for sql in (INTERNAL_SQL, EXTERNAL_SQL):
                cursor.execute(sql, (medical_record, registration))
                rows.extend(cursor.fetchmany(2))
        return [_encounter(row) for row in rows]

    def check_connection(self) -> None:
        """Test read access without fetching any patient data."""
        with self._cursor() as cursor:
            cursor.execute("SELECT 1 FROM RDB$DATABASE")
            if cursor.fetchone() != (1,):
                raise LookupUnavailable
