"""Two-pass document processing, independent of the GUI and database drivers."""

from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Literal, Protocol

from prontuarios.application.documents import PdfError, PdfReading, TransferStatus
from prontuarios.application.lookup import (
    Encounter,
    EncounterSource,
    LookupIssue,
    lookup_encounter,
)
from prontuarios.domain.ocr import Extraction, Reading, Template

DUPLICATE = "PDF idêntico já identificado"
PAIR_CONFLICT = "PDFs diferentes para o mesmo prontuário e registro"
WAITING = "Aguardando movimentação"
CHANGED = "PDF alterado desde a leitura"
INTERRUPTED = "Movimentação interrompida"


@dataclass(frozen=True, repr=False)
class Review:
    attempt: int
    digest: str
    template: Template
    medical_record: str = ""
    registration: str = ""
    operator_id: int | None = None


@dataclass(frozen=True, repr=False)
class Archived:
    attempt: int
    destination: Path


class Journal(Protocol):
    def start_batch(self) -> int: ...
    def finish_batch(self, batch_id: int) -> None: ...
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
    ) -> int: ...
    def add_issue(
        self, attempt: int, kind: Literal["review", "error"], reason: str
    ) -> None: ...
    def hold(self, attempt: int, reason: str) -> None: ...
    def conflict(self, attempt: int, manual: bool) -> str | Archived | None: ...
    def replace_completion(self, attempt: int, archived: Archived) -> None: ...
    def transfer(
        self, attempt: int, pdf: PdfReading, encounter: Encounter, root: Path
    ) -> TransferStatus: ...


@dataclass(frozen=True, repr=False)
class Update:
    index: int
    path: Path
    status: str
    extraction: Extraction | None = None
    encounter: Encounter | None = None
    pages: int | None = None
    final: bool = True


@dataclass(frozen=True)
class Candidate:
    attempt: int
    digest: str
    update: Update
    pair: tuple[str, str] | None


class BatchProcessor:
    def __init__(
        self,
        journal: Journal,
        source: EncounterSource,
        read: Callable[[Path], PdfReading | PdfError],
        recognize: Callable[[PdfReading, Template | None], Extraction],
    ):
        self.journal = journal
        self.source = source
        self.read = read
        self.recognize = recognize

    def run(
        self,
        entries: Sequence[Path | PdfError],
        root: Path,
        *,
        template: Template | None = None,
        review: Review | None = None,
        stop: Callable[[], bool] = lambda: False,
        notify: Callable[[Update], None] = lambda _: None,
        expected: dict[Path, str] | None = None,
        confirm_replace: Callable[[int], bool] = lambda _: False,
    ) -> None:
        if review and len(entries) != 1:
            raise ValueError("A revisão exige um único documento")
        if not root.is_absolute():
            raise ValueError("Informe uma pasta de destino absoluta")
        if not entries:
            return
        batch = self.journal.start_batch()
        candidates: list[Candidate] = []
        try:
            for index, entry in enumerate(entries):
                if stop():
                    break
                path = entry if isinstance(entry, Path) else entry.path
                candidate = self._prepare(
                    batch,
                    index,
                    entry,
                    template,
                    review,
                    review.digest if review else (expected or {}).get(path),
                    notify,
                )
                if candidate:
                    candidates.append(candidate)
            self._publish(
                candidates, root, review is not None, stop, notify, confirm_replace
            )
        finally:
            self.journal.finish_batch(batch)

    def _prepare(
        self,
        batch: int,
        index: int,
        entry: Path | PdfError,
        template: Template | None,
        review: Review | None,
        expected: str | None,
        notify: Callable[[Update], None],
    ) -> Candidate | None:
        path = entry if isinstance(entry, Path) else entry.path
        today = date.today()
        try:
            pdf = self.read(entry) if isinstance(entry, Path) else entry
        except Exception:
            pdf = PdfError(path, "Falha ao ler o PDF")
        if isinstance(pdf, PdfError):
            self.journal.save_attempt(batch, pdf, today)
            notify(Update(index, path, pdf.reason))
            return None
        if expected is not None and pdf.sha256 != expected:
            attempt = self.journal.save_attempt(batch, pdf, today)
            self.journal.add_issue(attempt, "review", CHANGED)
            notify(Update(index, path, CHANGED))
            return None
        try:
            data = self.recognize(pdf, review.template if review else template)
        except Exception:
            attempt = self.journal.save_attempt(batch, pdf, today)
            self.journal.add_issue(attempt, "error", "Falha no OCR")
            notify(Update(index, path, "Falha no OCR"))
            return None
        if review:
            data = replace(
                data,
                medical_record=Reading(review.medical_record, None)
                if review.medical_record
                else data.medical_record,
                registration=Reading(review.registration, None)
                if review.registration
                else data.registration,
            )
        fields = set(data.review_fields)
        if review and review.operator_id is not None:
            fields.discard("operator")
        result: Encounter | LookupIssue | None = None
        if not fields.intersection({"layout", "medical_record", "registration"}):
            try:
                result = lookup_encounter(data, self.source)
            except Exception:
                result = LookupIssue.UNAVAILABLE
        match = result if isinstance(result, Encounter) else None
        ready = match is not None and not fields
        attempt = self.journal.save_attempt(
            batch, pdf, today, data, result, staged=ready, review=review
        )
        status = WAITING if ready else "Revisar campos"
        if isinstance(result, LookupIssue):
            status = result.value
        update = Update(index, path, status, data, match, pdf.page_count, not ready)
        notify(update)
        pair = None
        if (
            data.medical_record
            and data.registration
            and data.medical_record.is_identifier
            and data.registration.is_identifier
        ):
            pair = (data.medical_record.text, data.registration.text)
        return Candidate(attempt, pdf.sha256, update, pair)

    def _publish(
        self,
        candidates: list[Candidate],
        root: Path,
        manual: bool,
        stop: Callable[[], bool],
        notify: Callable[[Update], None],
        confirm_replace: Callable[[int], bool],
    ) -> None:
        hashes = Counter(c.digest for c in candidates)
        pairs: dict[tuple[str, str], set[str]] = defaultdict(set)
        for c in candidates:
            if c.pair:
                pairs[c.pair].add(c.digest)
        for c in candidates:
            row = c.update
            reason: str | None = None
            archived = None
            if c.pair and len(pairs[c.pair]) > 1:
                reason = PAIR_CONFLICT
            elif hashes[c.digest] > 1:
                reason = DUPLICATE
            elif not row.final:
                conflict = self.journal.conflict(c.attempt, manual)
                if isinstance(conflict, Archived):
                    archived = conflict
                else:
                    reason = conflict
            if reason is None and row.final:
                continue
            if not reason and stop():
                reason = INTERRUPTED
            if not reason and archived and not confirm_replace(row.index):
                reason = DUPLICATE
            if reason:
                self.journal.hold(c.attempt, reason)
                status = reason
            else:
                assert row.encounter is not None
                try:
                    pdf = self.read(row.path)
                    if isinstance(pdf, PdfError) or pdf.sha256 != c.digest:
                        status = CHANGED
                        self.journal.hold(c.attempt, status)
                    elif archived:
                        self.journal.replace_completion(c.attempt, archived)
                        status = TransferStatus.REPLACED.value
                    else:
                        status = self.journal.transfer(
                            c.attempt, pdf, row.encounter, root
                        ).value
                except (ValueError, OSError):
                    status = "Conferir arquivo e pendências antes de repetir"
                    self.journal.hold(c.attempt, status)
            notify(replace(row, status=status, final=True))
