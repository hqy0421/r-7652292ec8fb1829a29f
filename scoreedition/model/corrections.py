"""Grouped editorial corrections that preserve a single revision boundary."""

from dataclasses import dataclass, replace

from . import commit


@dataclass(frozen=True)
class SourceCorrection:
    measure_id: str
    original: str
    replacement: str


@dataclass(frozen=True)
class HeaderCorrection:
    title: str
    tempo: int


def source_proposal(score, measure_ids, source):
    replacement = source.strip()
    if not replacement:
        raise ValueError("Provide the manuscript reference.")
    ids = frozenset(measure_ids)
    selected = [measure for measure in score.measures if measure.id in ids]
    if len(selected) != len(ids):
        raise ValueError("A selected measure is missing from the manuscript.")
    return tuple(SourceCorrection(measure.id, measure.source, replacement)
                 for measure in selected if measure.source != replacement)


def apply_sources(project, expected_revision, corrections, reason):
    original = project.current
    if original.id != expected_revision:
        raise ValueError("The score changed while this correction was open. Reload and review the changes.")
    by_id = {}
    for correction in corrections:
        if correction.measure_id in by_id:
            raise ValueError("Choose one source correction per measure.")
        by_id[correction.measure_id] = correction
    if not by_id:
        raise ValueError("No manuscript references would change.")
    measures = tuple(revised_reference(measure, by_id.pop(measure.id, None))
                     for measure in original.score.measures)
    if by_id:
        raise ValueError("A selected measure was removed.")
    return commit(project, replace(original.score, measures=measures), reason)


def revised_reference(measure, entry):
    if entry is None:
        return measure
    if measure.source != entry.original:
        raise ValueError(f"Measure {measure.label} no longer has the expected source.")
    return replace(measure, source=entry.replacement)


def apply_header(project, expected_revision, data, reason):
    current = project.current
    if current.id != expected_revision:
        raise ValueError("The score header changed. Reopen its settings.")
    next_score = replace(current.score, title=data.title.strip(), tempo=data.tempo)
    if next_score == current.score:
        raise ValueError("The title and tempo are already the same.")
    return commit(project, next_score, reason)
