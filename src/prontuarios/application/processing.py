from datetime import date

from prontuarios.domain.dates import ClinicalRecord, ProcessingDates


def resolve_processing_dates(
    record: ClinicalRecord, *, scan_date: date | None, processing_date: date
) -> ProcessingDates:
    return ProcessingDates(
        filing_date=record.filing_date,
        processing_date=processing_date,
        scan_date=scan_date,
    )
