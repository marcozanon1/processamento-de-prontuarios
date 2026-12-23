"""Productivity by scan date and digitization coverage by clinical date."""

from collections import Counter
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from prontuarios.application.lookup import InvalidEncounter
from prontuarios.domain.dates import ClinicalRecord, RecordType


@dataclass(frozen=True)
class ReportFilter:
    period: tuple[date, date] | None = None
    record_type: RecordType | None = None

    def __post_init__(self) -> None:
        if self.period and self.period[0] > self.period[1]:
            raise ValueError("A data inicial deve ser anterior ou igual à final.")


@dataclass(frozen=True)
class OperatorTotals:
    name: str
    internal: int
    external: int
    pages: int
    substitutions: int

    @property
    def documents(self) -> int:
        return self.internal + self.external


@dataclass(frozen=True)
class ProductivityReport:
    filters: ReportFilter
    rows: tuple[OperatorTotals, ...]

    @property
    def total(self) -> OperatorTotals:
        return OperatorTotals(
            "Total",
            sum(row.internal for row in self.rows),
            sum(row.external for row in self.rows),
            sum(row.pages for row in self.rows),
            sum(row.substitutions for row in self.rows),
        )


@dataclass(frozen=True, repr=False)
class EligibleEncounter:
    encounter_id: str
    medical_record: str
    registration: str
    patient_name: str
    clinical: ClinicalRecord


class DigitizationStatus(StrEnum):
    ARCHIVED = "Digitalizado"
    PENDING = "Pendente"
    REVIEW = "Em revisão"


@dataclass(frozen=True, repr=False)
class EncounterReport:
    filters: ReportFilter
    rows: tuple[tuple[EligibleEncounter, DigitizationStatus], ...]
    archived: int
    pending: int
    review: int

    @property
    def percentage(self) -> float:
        return 100 * self.archived / len(self.rows) if self.rows else 0.0


def compare_encounters(
    filters: ReportFilter,
    encounters: list[EligibleEncounter],
    archived: set[str],
    review: set[str],
) -> EncounterReport:
    unique: dict[str, EligibleEncounter] = {}
    for encounter in encounters:
        if unique.setdefault(encounter.encounter_id, encounter) != encounter:
            raise InvalidEncounter

    counts: Counter[DigitizationStatus] = Counter()
    rows = []
    for item in sorted(
        unique.values(),
        key=lambda e: (e.clinical.filing_date, e.patient_name, e.registration),
    ):
        if item.encounter_id in archived:
            status = DigitizationStatus.ARCHIVED
        elif item.encounter_id in review:
            status = DigitizationStatus.REVIEW
        else:
            status = DigitizationStatus.PENDING
        rows.append((item, status))
        counts[status] += 1
    return EncounterReport(
        filters,
        tuple(rows),
        counts[DigitizationStatus.ARCHIVED],
        counts[DigitizationStatus.PENDING],
        counts[DigitizationStatus.REVIEW],
    )
