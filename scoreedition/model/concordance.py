"""Find the measures associated with existing source references."""

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction

from ..notation import bar_beats
from ..playback import performed


@dataclass(frozen=True)
class Locator:
    measure_id: str
    label: str
    mark: str
    source: str
    meter: tuple[int, int]
    written: int
    played: tuple[int, ...]
    duration: Fraction
    voices_with_notes: tuple[str, ...]


@dataclass(frozen=True)
class LocatorGroup:
    source: str
    rows: tuple[Locator, ...]
    written_beats: Fraction
    performed_beats: Fraction
    marks: tuple[str, ...]


def make_concordance(score):
    played = {}
    for occurrence in performed(score):
        played.setdefault(occurrence.measure.id, []).append(occurrence.ordinal)
    result = []
    for number, measure in enumerate(score.measures, 1):
        sounding = tuple(voice for voice, line in zip(score.voices, measure.lines, strict=True)
                         if any(event.pitch != "R" for event in line))
        result.append(Locator(
            measure_id=measure.id,
            label=measure.label,
            mark=measure.mark,
            source=measure.source,
            meter=measure.meter,
            written=number,
            played=tuple(played.get(measure.id, ())),
            duration=bar_beats(measure.meter),
            voices_with_notes=sounding,
        ))
    return tuple(result)


def find_locators(rows, query="", voice=None, repeated_only=False, exact_source=None):
    terms = query.casefold().split()
    for row in rows:
        if exact_source and row.source != exact_source:
            continue
        if repeated_only and len(row.played) <= 1:
            continue
        if voice and voice not in row.voices_with_notes:
            continue
        haystack = " ".join((row.label, row.mark, row.source, *row.voices_with_notes)).casefold()
        if all(word in haystack for word in terms):
            yield row


def group_locators(rows):
    groups = {}
    for row in rows:
        groups.setdefault(row.source, []).append(row)
    return tuple(LocatorGroup(
        source,
        tuple(entries),
        sum((row.duration for row in entries), Fraction()),
        sum((row.duration * len(row.played) for row in entries), Fraction()),
        tuple(dict.fromkeys(row.mark for row in entries if row.mark)),
    ) for source, entries in groups.items())


def meter_inventory(rows):
    return dict(Counter(row.meter for row in rows))
