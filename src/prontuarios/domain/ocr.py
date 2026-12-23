import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date


def normalize_title(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return " ".join(re.findall(r"[a-z0-9]+", plain))


@dataclass(frozen=True)
class Region:
    left: float
    top: float
    right: float
    bottom: float

    def __post_init__(self) -> None:
        if not (0 <= self.left < self.right <= 1 and 0 <= self.top < self.bottom <= 1):
            raise ValueError("Invalid relative region")


@dataclass(frozen=True)
class IdentifierVariant:
    title: str
    labels: Region
    medical_record: Region
    registration: Region


@dataclass(frozen=True)
class Template:
    title: str
    medical_record: Region
    registration: Region
    operator: Region
    last_page_title: str
    header: Region | None = None
    operator_label: str | None = None
    compact_identifiers: bool = False
    variant: IdentifierVariant | None = None

    def __post_init__(self) -> None:
        if not normalize_title(self.title) or not normalize_title(self.last_page_title):
            raise ValueError("Missing template title")


@dataclass(frozen=True)
class Reading:
    text: str = field(repr=False)
    confidence: float | None

    @property
    def is_identifier(self) -> bool:
        return self.text.isascii() and self.text.isdecimal()


@dataclass(frozen=True)
class Extraction:
    template: Template | None
    medical_record: Reading | None = None
    registration: Reading | None = None
    operator: Reading | None = None
    scan_date: date | None = None

    @property
    def review_fields(self) -> tuple[str, ...]:
        if self.template is None:
            return ("layout",)
        issues = []
        if not self.medical_record or not self.medical_record.is_identifier:
            issues.append("medical_record")
        if not self.registration or not self.registration.is_identifier:
            issues.append("registration")
        if not self.operator or not self.operator.text.strip():
            issues.append("operator")
        return tuple(issues)


type Identity = tuple[str, str]


def header_identity(text: str) -> Identity:
    """Only accept unambiguous, labelled, whole numbers."""
    plain = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(char for char in plain if not unicodedata.combining(char))

    def number(label: str) -> str:
        values = set(
            re.findall(
                rf"\b(?:{label})\b[.\s:#-]*(?:n[o°]?\s*)?([0-9]+)\b(?![./-]\d)", plain
            )
        )
        return values.pop() if len(values) == 1 else ""

    return number("prontuario|pront"), number("registro|reg")


def patient_changes(headers: Iterable[Identity]) -> tuple[int, ...]:
    record = registration = ""
    changes = []
    for page, (current, visit) in enumerate(headers, 1):
        # A patient can have several visits. Prefer the patient number.
        if record and current:
            changed = record != current
        else:
            changed = bool(registration and visit and registration != visit)
        if changed:
            changes.append(page)
            record = registration = ""
        record = current or record
        registration = visit or registration
    return tuple(changes)
