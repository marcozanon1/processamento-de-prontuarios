import re
import unicodedata
from pathlib import Path

from prontuarios.application.lookup import Encounter


def _component(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.strip().upper())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    if not plain:
        raise ValueError("Empty filename component")
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", plain)


def destination_path(encounter: Encounter, root: Path, *, number: int = 1) -> Path:
    """Plan a Windows-compatible destination without touching the filesystem."""
    day = encounter.clinical.filing_date
    raw_cpf = (encounter.cpf or "").strip()
    cpf = re.sub("[^0-9]", "", raw_cpf) if raw_cpf else "SEM-CPF"
    if not cpf:
        raise ValueError("CPF contains no digits")
    fields = (
        _component(encounter.patient_name),
        cpf,
        day.isoformat(),
        _component(encounter.registration),
        _component(encounter.medical_record),
        _component(encounter.insurance_name),
    )
    if number < 1:
        raise ValueError("Invalid document number")
    suffix = f"_{number:02d}" if number > 1 else ""
    filename = "_".join(fields) + suffix + ".pdf"
    if len(filename.encode("utf-16-le")) > 255 * 2:
        raise ValueError("Filename exceeds 255 UTF-16 code units")
    return (
        root
        / encounter.clinical.record_type.value
        / f"{day.year:04d}"
        / str(day.month)
        / filename
    )
