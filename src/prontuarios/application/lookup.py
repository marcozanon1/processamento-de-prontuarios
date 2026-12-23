from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from prontuarios.domain.dates import ClinicalRecord
from prontuarios.domain.ocr import Extraction


@dataclass(frozen=True, repr=False)
class Encounter:
    medical_record: str
    registration: str
    patient_name: str
    cpf: str | None
    insurance_code: str
    insurance_name: str
    clinical: ClinicalRecord
    encounter_id: str


class LookupIssue(StrEnum):
    INVALID_IDENTIFIERS = "Identificadores ausentes ou inválidos"
    NOT_FOUND = "Atendimento não localizado"
    AMBIGUOUS = "Mais de um atendimento encontrado"
    INCONSISTENT = "Dados do atendimento inconsistentes"
    UNAVAILABLE = "Falha na conexão ou consulta ao Firebird"


class LookupUnavailable(Exception):
    """The source could not complete both queries."""


class InvalidEncounter(Exception):
    """The source returned a malformed row."""


class EncounterSource(Protocol):
    def find(self, medical_record: str, registration: str) -> Sequence[Encounter]: ...


def lookup_encounter(
    extraction: Extraction, source: EncounterSource
) -> Encounter | LookupIssue:
    record = extraction.medical_record
    registration = extraction.registration
    if not (
        record and record.is_identifier and registration and registration.is_identifier
    ):
        return LookupIssue.INVALID_IDENTIFIERS

    try:
        matches = source.find(record.text, registration.text)
    except LookupUnavailable:
        return LookupIssue.UNAVAILABLE
    except InvalidEncounter:
        return LookupIssue.INCONSISTENT

    if not matches:
        return LookupIssue.NOT_FOUND
    if len(matches) > 1:
        return LookupIssue.AMBIGUOUS
    match = matches[0]
    if match.medical_record != record.text or match.registration != registration.text:
        return LookupIssue.INCONSISTENT
    return match
