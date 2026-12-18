"""Productivity of completed documents, grouped by effective operator name."""

from dataclasses import dataclass
from datetime import date

from prontuarios.domain.dates import RecordType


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
