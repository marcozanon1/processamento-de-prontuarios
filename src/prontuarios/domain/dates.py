from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class RecordType(StrEnum):
    INTERNAL = "interno"
    EXTERNAL = "externo"


@dataclass(frozen=True)
class ClinicalRecord:
    """Classification and clinical dates supplied by Firebird."""

    record_type: RecordType
    admission_date: date | None = None
    visit_date: date | None = None

    @property
    def filing_date(self) -> date:
        """Date shared by the filename and destination directory."""
        if self.record_type is RecordType.INTERNAL:
            selected = self.admission_date
        elif self.record_type is RecordType.EXTERNAL:
            selected = self.visit_date
        else:
            raise ValueError("Unknown record type")

        if selected is None:
            raise ValueError("Missing clinical date for the record type")
        return selected


@dataclass(frozen=True)
class ProcessingDates:
    filing_date: date
    processing_date: date
    scan_date: date | None

    @property
    def used_processing_date(self) -> bool:
        return self.scan_date is None

    @property
    def reporting_date(self) -> date:
        return self.scan_date if self.scan_date is not None else self.processing_date
