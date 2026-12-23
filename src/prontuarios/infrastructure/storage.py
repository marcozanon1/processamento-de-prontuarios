"""Local history for one workstation. Each write method owns its transaction."""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from prontuarios.application.batch import (
    DUPLICATE,
    WAITING,
    Archived,
    Review,
)
from prontuarios.application.documents import CheckResult, Part
from prontuarios.application.filing import destination_path
from prontuarios.application.lookup import Encounter, LookupIssue
from prontuarios.application.reports import (
    OperatorTotals,
    ProductivityReport,
    ReportFilter,
)
from prontuarios.domain.ocr import Extraction
from prontuarios.infrastructure.pdf import PdfError, PdfReading, read_pdf
from prontuarios.infrastructure.schema import MIGRATE_V2, MIGRATE_V3, MIGRATE_V4, SCHEMA
from prontuarios.infrastructure.transfer import (
    TransferStatus,
    matches_archive,
    move_pdf,
)

PART_PENDING = "Parte gerada aguardando processamento"


@contextmanager
def open_store(path: Path, *, read_only: bool = False) -> Iterator["LocalStore"]:
    # Create new databases with owner-only permissions on POSIX.
    if not read_only and os.name == "posix" and not path.exists():
        path.touch(mode=0o600, exist_ok=False)
    target = path.absolute().as_uri() + "?mode=ro" if read_only else path
    with closing(sqlite3.connect(target, uri=read_only)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA synchronous = FULL")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if read_only and version != 4:
            raise ValueError("Versão do banco local incompatível")
        if version == 0 and not db.execute("SELECT 1 FROM sqlite_master").fetchone():
            db.executescript(SCHEMA)
        elif (
            version not in (1, 2, 3, 4)
            or not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='view' AND name='history'"
            ).fetchone()
        ):
            raise ValueError("Banco local desconhecido ou versão incompatível")
        elif version == 1:
            db.executescript(MIGRATE_V2)
        if version in (1, 2):
            db.executescript(MIGRATE_V3)
        if version in (1, 2, 3):
            db.executescript(MIGRATE_V4)
        yield LocalStore(db)


class LocalStore:
    def __init__(self, db: sqlite3.Connection) -> None:
        self._db = db

    @property
    def database_path(self) -> Path:
        return Path(self._db.execute("PRAGMA database_list").fetchone()[2])

    def configure(
        self, destination_root: Path | None, retention_days: int | None
    ) -> None:
        with self._db:
            self._db.execute(
                "UPDATE settings SET destination_root=?, retention_days=? WHERE id=1",
                (str(destination_root) if destination_root else None, retention_days),
            )

    def settings(self) -> sqlite3.Row:
        row: sqlite3.Row = self._db.execute("SELECT * FROM settings").fetchone()
        return row

    def start_batch(self) -> int:
        with self._db:
            cursor = self._db.execute("INSERT INTO batches DEFAULT VALUES")
            assert cursor.lastrowid is not None
            return cursor.lastrowid

    def finish_batch(self, batch_id: int) -> None:
        with self._db:
            self._db.execute(
                """UPDATE batches SET finished_at=CURRENT_TIMESTAMP
                   WHERE id=? AND finished_at IS NULL""",
                (batch_id,),
            )

    def batches(self) -> list[sqlite3.Row]:
        return self._db.execute("SELECT * FROM batches ORDER BY id").fetchall()

    def add_operator(self, name: str) -> int:
        with self._db:
            cursor = self._db.execute(
                "INSERT INTO operators(name) VALUES (?)", (name.strip(),)
            )
            assert cursor.lastrowid is not None
            return cursor.lastrowid

    def operators(self) -> list[sqlite3.Row]:
        return self._db.execute(
            "SELECT id, name FROM operators WHERE active=1 ORDER BY name, id"
        ).fetchall()

    def delete_operator(self, operator_id: int) -> None:
        with self._db:
            removed = self._db.execute(
                """DELETE FROM operators WHERE id=? AND NOT EXISTS
                   (SELECT 1 FROM attempts WHERE operator_id=operators.id)""",
                (operator_id,),
            )
            if not removed.rowcount:
                self._db.execute(
                    "UPDATE operators SET active=0 WHERE id=?", (operator_id,)
                )

    def operator_candidates(self, pattern: str) -> list[sqlite3.Row]:
        return self._db.execute(
            """SELECT id, ocr_operator, operator_name FROM history
               WHERE ocr_operator LIKE ? ORDER BY id""",
            (pattern,),
        ).fetchall()

    def correct_operator(self, attempt_ids: list[int], operator_id: int) -> None:
        """Only apply a correction to explicitly selected history entries."""
        with self._db:
            for attempt_id in attempt_ids:
                updated = self._db.execute(
                    "UPDATE attempts SET operator_id=? WHERE id=?",
                    (operator_id, attempt_id),
                )
                if updated.rowcount != 1:
                    raise ValueError("Tentativa não encontrada")
                self._db.execute(
                    """UPDATE issues SET resolved_at=CURRENT_TIMESTAMP
                       WHERE attempt_id=? AND kind='review' AND reason='operator'
                       AND resolved_at IS NULL""",
                    (attempt_id,),
                )

    def save_check(self, result: CheckResult) -> None:
        path = str(result.path.absolute())
        with self._db:
            self._db.execute("DELETE FROM mixed_alerts WHERE source=?", (path,))
            if result.starts:
                self._db.execute(
                    "INSERT INTO mixed_alerts VALUES(?,?,?,?,?)",
                    (
                        path,
                        result.digest,
                        result.scanned.isoformat() if result.scanned else None,
                        result.pages,
                        json.dumps(result.starts),
                    ),
                )

    def mixed_alerts(self) -> list[CheckResult]:
        return [
            CheckResult(
                Path(path),
                digest,
                date.fromisoformat(scanned) if scanned else None,
                pages,
                tuple(json.loads(starts)),
            )
            for path, digest, scanned, pages, starts in self._db.execute(
                "SELECT source,sha256,scanned_on,pages,starts FROM mixed_alerts "
                "ORDER BY source"
            )
        ]

    def dismiss_check(self, result: CheckResult) -> None:
        with self._db:
            self._delete_alert(result)

    def _delete_alert(self, result: CheckResult) -> None:
        self._db.execute(
            "DELETE FROM mixed_alerts WHERE source=? AND sha256=?",
            (str(result.path.absolute()), result.digest),
        )

    def register_split(self, parts: list[Part], result: CheckResult) -> None:
        """Keep the scan date without creating processing attempts or issues."""
        scanned = result.scanned
        with self._db:
            self._delete_alert(result)
            self._db.executemany(
                "INSERT INTO split_parts(source,sha256,scanned_on) VALUES(?,?,?)",
                [
                    (
                        str(part.path.absolute()),
                        part.sha256,
                        scanned.isoformat() if scanned else None,
                    )
                    for part in parts
                ],
            )

    def read_document(self, path: Path) -> PdfReading | PdfError:
        pdf = read_pdf(path)
        if isinstance(pdf, PdfError):
            return pdf
        origin = self._db.execute(
            """SELECT scanned_on FROM split_parts WHERE source=?1 AND sha256=?2
               UNION ALL
               SELECT scanned_on FROM attempts a JOIN issues i ON a.id=i.attempt_id
               WHERE a.source=?1 AND a.sha256=?2 AND i.reason=?3 LIMIT 1""",
            (str(path.absolute()), pdf.sha256, PART_PENDING),
        ).fetchone()
        if origin:
            return replace(
                pdf, creation_date=date.fromisoformat(origin[0]) if origin[0] else None
            )
        return pdf

    def save_attempt(
        self,
        batch_id: int,
        pdf: PdfReading | PdfError,
        processed_on: date,
        extraction: Extraction | None = None,
        lookup: Encounter | LookupIssue | None = None,
        *,
        staged: bool = False,
        review: Review | None = None,
    ) -> int:
        reading = pdf if isinstance(pdf, PdfReading) else None
        encounter = lookup if isinstance(lookup, Encounter) else None
        scanned = reading.creation_date if reading else None
        record = extraction.medical_record if extraction else None
        registration = extraction.registration if extraction else None
        operator = extraction.operator if extraction else None
        with self._db:
            cursor = self._db.execute(
                """INSERT INTO attempts(
                    batch_id,source,sha256,pages,processed_on,scanned_on,layout,
                    ocr_record,record_confidence,ocr_registration,registration_confidence,
                    ocr_operator,operator_confidence,medical_record,registration,
                    patient_name,cpf,insurance_code,insurance_name,record_type,filing_date,
                    encounter_id
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    batch_id,
                    str(pdf.path.absolute()),
                    reading.sha256 if reading else None,
                    reading.page_count if reading else None,
                    processed_on.isoformat(),
                    scanned.isoformat() if scanned else None,
                    extraction.template.title
                    if extraction and extraction.template
                    else None,
                    record.text if record else None,
                    record.confidence if record else None,
                    registration.text if registration else None,
                    registration.confidence if registration else None,
                    operator.text if operator else None,
                    operator.confidence if operator else None,
                    encounter.medical_record if encounter else None,
                    encounter.registration if encounter else None,
                    encounter.patient_name if encounter else None,
                    encounter.cpf if encounter else None,
                    encounter.insurance_code if encounter else None,
                    encounter.insurance_name if encounter else None,
                    encounter.clinical.record_type.value if encounter else None,
                    encounter.clinical.filing_date.isoformat() if encounter else None,
                    encounter.encounter_id if encounter else None,
                ),
            )
            attempt = cursor.lastrowid
            assert attempt is not None
            if review:
                if not reading or reading.sha256 != review.digest:
                    raise ValueError("Arquivo de revisão divergente")
                changed = self._db.execute(
                    """UPDATE issues SET resolved_at=CURRENT_TIMESTAMP
                       WHERE attempt_id=? AND resolved_at IS NULL
                       AND EXISTS (SELECT 1 FROM history WHERE id=?
                         AND source=? AND sha256=? AND (transfer_started_at IS NULL
                         OR (outcome IS NOT NULL AND outcome NOT IN
                             ('CHECK_DESTINATION','MOVED','REPLACED','SUPERSEDED'))))""",
                    (
                        review.attempt,
                        review.attempt,
                        str(reading.path.absolute()),
                        review.digest,
                    ),
                )
                if not changed.rowcount:
                    raise ValueError("A pendência mudou. Atualize a lista.")
                if review.operator_id is not None:
                    self._db.execute(
                        "UPDATE attempts SET operator_id=? WHERE id=?",
                        (review.operator_id, attempt),
                    )
            if reading:
                self._db.execute(
                    """UPDATE issues SET resolved_at=CURRENT_TIMESTAMP
                       WHERE reason=? AND resolved_at IS NULL AND attempt_id IN
                       (SELECT id FROM attempts WHERE source=? AND sha256=?)""",
                    (PART_PENDING, str(reading.path.absolute()), reading.sha256),
                )
            if staged:
                self._issue(attempt, "review", WAITING)
            if isinstance(pdf, PdfError):
                self._issue(attempt, "error", pdf.reason)
            if extraction:
                for field in extraction.review_fields:
                    if (
                        field == "operator"
                        and review
                        and review.operator_id is not None
                    ):
                        continue
                    self._issue(attempt, "review", field)
            if isinstance(lookup, LookupIssue):
                kind = "error" if lookup is LookupIssue.UNAVAILABLE else "review"
                self._issue(attempt, kind, lookup.value)
            return attempt

    def encounter_status(self, identifiers: list[str]) -> tuple[set[str], set[str]]:
        """Read both sets in one snapshot, independent of the scan date."""
        archived: set[str] = set()
        review: set[str] = set()
        rows = self._db.execute(
            """SELECT a.encounter_id,
                      t.outcome IN ('MOVED','REPLACED') AND t.verified_at IS NOT NULL
                        AND c.sha256 IS NOT NULL AS archived,
                      t.outcome='CHECK_DESTINATION' OR
                        (t.attempt_id IS NOT NULL AND t.outcome IS NULL) OR
                        EXISTS (SELECT 1 FROM issues i
                                WHERE i.attempt_id=a.id AND i.resolved_at IS NULL)
                        AS unresolved
               FROM attempts a
               LEFT JOIN transfers t ON t.attempt_id=a.id
               LEFT JOIN completed c ON c.sha256=a.sha256
                 AND c.medical_record=a.medical_record AND c.registration=a.registration
               WHERE a.encounter_id IN (SELECT value FROM json_each(?))""",
            (json.dumps(identifiers),),
        )
        for identifier, completed, unresolved in rows:
            if completed:
                archived.add(identifier)
            elif unresolved:
                review.add(identifier)
        return archived, review

    def productivity(self, filters: ReportFilter) -> ProductivityReport:
        start, end = filters.period or (date.min, date.max)
        # Only the current completion contributes, even after replacement.
        rows = self._db.execute(
            """SELECT operator_name, sum(record_type='interno'),
                      sum(record_type='externo'), sum(pages), sum(used_processing_date)
               FROM history
               WHERE outcome IN ('MOVED','REPLACED') AND reporting_date BETWEEN ? AND ?
                 AND (? IS NULL OR record_type=?)
               GROUP BY operator_name
               ORDER BY operator_name COLLATE NOCASE, operator_name""",
            (
                start.isoformat(),
                end.isoformat(),
                filters.record_type,
                filters.record_type,
            ),
        )
        return ProductivityReport(filters, tuple(OperatorTotals(*row) for row in rows))

    def history(self, batch_id: int | None = None) -> list[sqlite3.Row]:
        if batch_id is None:
            return self._db.execute("SELECT * FROM history ORDER BY id").fetchall()
        return self._db.execute(
            "SELECT * FROM history WHERE batch_id=? ORDER BY id", (batch_id,)
        ).fetchall()

    def _issue(self, attempt: int, kind: str, reason: str) -> None:
        self._db.execute(
            "INSERT INTO issues(attempt_id,kind,reason) VALUES (?,?,?)",
            (attempt, kind, reason),
        )

    def add_issue(
        self, attempt: int, kind: Literal["error", "review"], reason: str
    ) -> None:
        with self._db:
            self._issue(attempt, kind, reason)

    def issues(self, *, open_only: bool = True) -> list[sqlite3.Row]:
        return self._db.execute(
            "SELECT * FROM issues WHERE ?=0 OR resolved_at IS NULL ORDER BY id",
            (open_only,),
        ).fetchall()

    def resolve_issue(self, issue_id: int) -> None:
        with self._db:
            self._db.execute(
                """UPDATE issues SET resolved_at=CURRENT_TIMESTAMP
                   WHERE id=? AND resolved_at IS NULL""",
                (issue_id,),
            )

    def expired_attempts(self, today: date) -> list[int]:
        """Preview only. No identifiers, history or PDFs are deleted."""
        days = self.settings()["retention_days"]
        if days is None or days >= today.toordinal():
            return []
        cutoff = today - timedelta(days=days)
        return [
            row[0]
            for row in self._db.execute(
                """SELECT h.id FROM history h JOIN batches b ON b.id=h.batch_id
               WHERE h.processed_on < ? AND b.finished_at IS NOT NULL
               AND NOT EXISTS (SELECT 1 FROM issues i
                   WHERE i.attempt_id=h.id AND i.resolved_at IS NULL)
               AND (h.transfer_started_at IS NULL OR
                    (h.outcome IS NOT NULL AND h.outcome <> 'CHECK_DESTINATION'))
               ORDER BY h.id""",
                (cutoff.isoformat(),),
            )
        ]

    def has_completed(self, sha256: str) -> bool:
        return (
            self._db.execute(
                "SELECT 1 FROM completed WHERE sha256=?", (sha256,)
            ).fetchone()
            is not None
        )

    def hashes_for(self, medical_record: str, registration: str) -> set[str]:
        return {
            row[0]
            for row in self._db.execute(
                "SELECT sha256 FROM completed"
                " WHERE medical_record=? AND registration=?",
                (medical_record, registration),
            )
        }

    def transfers_to_check(self) -> list[sqlite3.Row]:
        return self._db.execute(
            """SELECT * FROM history WHERE transfer_started_at IS NOT NULL
               AND (outcome IS NULL OR outcome='CHECK_DESTINATION') ORDER BY id"""
        ).fetchall()

    def _mark_verified(self, attempt: int) -> None:
        with self._db:
            cursor = self._db.execute(
                """UPDATE transfers SET verified_at=CURRENT_TIMESTAMP
                   WHERE attempt_id=? AND outcome IS NULL""",
                (attempt,),
            )
            if cursor.rowcount != 1:
                raise ValueError("Transferência não encontrada")

    def transfer(
        self, attempt: int, pdf: PdfReading, encounter: Encounter, root: Path
    ) -> TransferStatus:
        """Commit intent and verification separately, outside network operations."""
        number = (
            len(self.hashes_for(encounter.medical_record, encounter.registration)) + 1
        )
        try:
            destination = destination_path(encounter, root, number=number).absolute()
            while os.path.lexists(destination):
                if pdf.path.samefile(destination) or matches_archive(
                    destination, pdf.sha256
                ):
                    break
                number += 1
                destination = destination_path(
                    encounter, root, number=number
                ).absolute()
        except OSError:
            self.hold(attempt, TransferStatus.IO_ERROR.value)
            return TransferStatus.IO_ERROR
        except ValueError:
            self.hold(attempt, TransferStatus.INVALID_NAME.value)
            return TransferStatus.INVALID_NAME

        with self._db:
            self._clear_waiting(attempt)
            intent = self._db.execute(
                """INSERT INTO transfers(attempt_id, destination)
                   SELECT a.id, ? FROM attempts a
                   WHERE a.id=? AND a.source=? AND a.sha256=?
                     AND a.medical_record=? AND a.registration=?
                     AND a.patient_name=? AND a.cpf IS ? AND a.insurance_name=?
                     AND a.record_type=? AND a.filing_date=? AND a.encounter_id=?
                     AND NOT EXISTS (SELECT 1 FROM transfers own
                         WHERE own.attempt_id=a.id)
                     AND NOT EXISTS (SELECT 1 FROM issues i
                         WHERE i.attempt_id=a.id AND i.resolved_at IS NULL)
                     AND NOT EXISTS (SELECT 1 FROM completed c
                         WHERE c.sha256=a.sha256)
                     AND NOT EXISTS (SELECT 1 FROM transfers t
                         JOIN attempts prior ON prior.id=t.attempt_id
                         WHERE (t.outcome IS NULL OR t.outcome='CHECK_DESTINATION')
                         AND (prior.sha256=a.sha256 OR t.destination=?
                              OR (prior.medical_record=a.medical_record
                                  AND prior.registration=a.registration)))""",
                (
                    str(destination),
                    attempt,
                    str(pdf.path.absolute()),
                    pdf.sha256,
                    encounter.medical_record,
                    encounter.registration,
                    encounter.patient_name,
                    encounter.cpf,
                    encounter.insurance_name,
                    encounter.clinical.record_type.value,
                    encounter.clinical.filing_date.isoformat(),
                    encounter.encounter_id,
                    str(destination),
                ),
            )
            if intent.rowcount != 1:
                raise ValueError("Conferir tentativa, pendências ou duplicidade")

        status = move_pdf(
            pdf,
            encounter,
            root,
            number=number,
            on_verified=lambda: self._mark_verified(attempt),
        )
        with self._db:
            self._db.execute(
                """UPDATE transfers SET outcome=?, finished_at=CURRENT_TIMESTAMP
                   WHERE attempt_id=?""",
                (status.name, attempt),
            )
            if status is TransferStatus.MOVED:
                self._db.execute(
                    "INSERT INTO completed VALUES (?,?,?)",
                    (pdf.sha256, encounter.medical_record, encounter.registration),
                )
            else:
                kind = (
                    "error"
                    if status
                    in (TransferStatus.IO_ERROR, TransferStatus.INTEGRITY_ERROR)
                    else "review"
                )
                self._issue(attempt, kind, status.value)
        return status

    def _clear_waiting(self, attempt: int) -> None:
        self._db.execute(
            """UPDATE issues SET resolved_at=CURRENT_TIMESTAMP
               WHERE attempt_id=? AND reason=? AND resolved_at IS NULL""",
            (attempt, WAITING),
        )

    def hold(self, attempt: int, reason: str) -> None:
        with self._db:
            self._clear_waiting(attempt)
            self._issue(attempt, "review", reason)

    def _archived(self, attempt: int) -> Archived | None:
        prior = self._db.execute(
            """SELECT h.id, h.destination FROM attempts a
               JOIN completed c ON c.sha256=a.sha256
                 AND c.medical_record=a.medical_record AND c.registration=a.registration
               JOIN history h ON h.sha256=c.sha256 AND h.medical_record=c.medical_record
                 AND h.registration=c.registration
               WHERE a.id=? AND a.encounter_id=h.encounter_id
                 AND h.outcome IN ('MOVED','REPLACED')
                 AND h.verified_at IS NOT NULL""",
            (attempt,),
        ).fetchall()
        if len(prior) != 1:
            return None
        return Archived(prior[0]["id"], Path(prior[0]["destination"]))

    def replace_completion(self, attempt: int, archived: Archived) -> None:
        row = self._db.execute(
            "SELECT sha256, medical_record, registration FROM attempts WHERE id=?",
            (attempt,),
        ).fetchone()
        if not row or not matches_archive(archived.destination, row["sha256"]):
            raise ValueError("Arquivo arquivado divergente")
        with self._db:
            # Acquire the write lock before rechecking the confirmed completion.
            waiting = self._db.execute(
                """UPDATE issues SET resolved_at=CURRENT_TIMESTAMP
                   WHERE attempt_id=? AND reason=? AND resolved_at IS NULL""",
                (attempt, WAITING),
            )
            if waiting.rowcount != 1 or self._archived(attempt) != archived:
                raise ValueError("A conclusão mudou")
            inserted = self._db.execute(
                """INSERT INTO transfers
                   (attempt_id,destination,verified_at,finished_at,outcome)
                   SELECT ?,?,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP,'REPLACED'
                   WHERE NOT EXISTS (SELECT 1 FROM issues
                     WHERE attempt_id=? AND resolved_at IS NULL)
                   AND NOT EXISTS (SELECT 1 FROM history WHERE
                     (sha256=? OR (medical_record=? AND registration=?))
                     AND transfer_started_at IS NOT NULL
                     AND (outcome IS NULL OR outcome='CHECK_DESTINATION'))""",
                (attempt, str(archived.destination), attempt, *row),
            )
            if inserted.rowcount != 1:
                raise ValueError("Conferir pendências e transferências")
            self._db.execute(
                "UPDATE transfers SET outcome='SUPERSEDED' WHERE attempt_id=?",
                (archived.attempt,),
            )
            self._db.execute("DELETE FROM completed WHERE sha256=?", (row["sha256"],))
            self._db.execute("INSERT INTO completed VALUES (?,?,?)", tuple(row))

    def conflict(self, attempt: int, manual: bool) -> str | Archived | None:
        row = self._db.execute(
            "SELECT * FROM attempts WHERE id=?", (attempt,)
        ).fetchone()
        if self.has_completed(row["sha256"]):
            return self._archived(attempt) or DUPLICATE
        if not manual:
            prior = self._db.execute(
                """SELECT 1 FROM attempts a JOIN issues i ON i.attempt_id=a.id
                   WHERE i.resolved_at IS NULL AND a.id<>? AND a.sha256=? LIMIT 1""",
                (attempt, row["sha256"]),
            ).fetchone()
            if prior:
                return DUPLICATE
        return None

    def reconcile(self) -> None:
        """Check interrupted operations without removing or overwriting any file."""
        from prontuarios.infrastructure.transfer import inspect_transfer

        for row in self.transfers_to_check():
            status = inspect_transfer(
                Path(row["source"]),
                Path(row["destination"]),
                row["sha256"],
                row["verified_at"] is not None,
            )
            if row["outcome"] == status.name:
                continue
            with self._db:
                updated = self._db.execute(
                    """UPDATE transfers SET outcome=?,finished_at=CURRENT_TIMESTAMP
                       WHERE attempt_id=? AND (outcome IS NULL OR
                       outcome='CHECK_DESTINATION')""",
                    (status.name, row["id"]),
                )
                if not updated.rowcount:
                    continue
                self._db.execute(
                    """UPDATE issues SET resolved_at=CURRENT_TIMESTAMP
                       WHERE attempt_id=? AND reason=? AND resolved_at IS NULL""",
                    (row["id"], TransferStatus.CHECK_DESTINATION.value),
                )
                if status is TransferStatus.MOVED:
                    self._db.execute(
                        "INSERT INTO completed VALUES (?,?,?)",
                        (row["sha256"], row["medical_record"], row["registration"]),
                    )
                else:
                    self._issue(row["id"], "review", status.value)
