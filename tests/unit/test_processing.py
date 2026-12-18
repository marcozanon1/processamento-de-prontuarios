from datetime import date

import pytest

from prontuarios.application.processing import resolve_processing_dates
from prontuarios.domain.dates import ClinicalRecord, RecordType

ADMISSION = date(2024, 12, 31)
VISIT = date(2025, 1, 1)
SCAN = date(2025, 2, 3)
PROCESSING = date(2025, 3, 4)


@pytest.mark.parametrize(
    ("record_type", "expected_filing"),
    [(RecordType.INTERNAL, ADMISSION), (RecordType.EXTERNAL, VISIT)],
)
@pytest.mark.parametrize(
    ("scan_date", "expected_reporting", "substituted"),
    [(SCAN, SCAN, False), (None, PROCESSING, True), (PROCESSING, PROCESSING, False)],
)
def test_processing_dates(
    record_type: RecordType,
    expected_filing: date,
    scan_date: date | None,
    expected_reporting: date,
    substituted: bool,
) -> None:
    record = ClinicalRecord(record_type, admission_date=ADMISSION, visit_date=VISIT)

    result = resolve_processing_dates(
        record, scan_date=scan_date, processing_date=PROCESSING
    )

    assert result.filing_date == expected_filing
    assert result.reporting_date == expected_reporting
    assert result.used_processing_date is substituted
    assert result.scan_date == scan_date
    assert result.processing_date == PROCESSING


@pytest.mark.parametrize(
    "record",
    [
        ClinicalRecord(RecordType.INTERNAL, visit_date=VISIT),
        ClinicalRecord(RecordType.EXTERNAL, admission_date=ADMISSION),
    ],
)
def test_missing_clinical_date_has_no_substitute(record: ClinicalRecord) -> None:
    with pytest.raises(ValueError, match="Missing clinical date"):
        resolve_processing_dates(record, scan_date=SCAN, processing_date=PROCESSING)
