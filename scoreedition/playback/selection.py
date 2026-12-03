"""Bounded selections of performed score with stable validation."""

from dataclasses import dataclass
from fractions import Fraction

from ..notation import bar_beats
from . import performed


@dataclass(frozen=True)
class RangeRow:
    start: int
    stop: int
    label: str
    pass_no: int | None
    beats: Fraction


def rehearsal_sections(score):
    route = performed(score)
    boundaries = [0]
    for index, occurrence in enumerate(route[1:], 1):
        above = route[index - 1]
        if occurrence.measure.mark or above.repeat_start != occurrence.repeat_start or above.pass_no != occurrence.pass_no:
            boundaries.append(index)
    boundaries.append(len(route))
    sections = []
    for first, next_first in zip(boundaries, boundaries[1:]):
        if first == next_first:
            continue
        rows = route[first:next_first]
        leading = rows[0]
        title = leading.measure.mark or f"Bar {leading.measure.label}"
        sections.append(RangeRow(leading.ordinal, rows[-1].ordinal, title, leading.pass_no,
                                 sum((bar_beats(row.measure.meter) for row in rows), Fraction())))
    return tuple(sections)


def to_seconds(beats, tempo):
    return beats * Fraction(60, tempo)


def format_clock(value):
    minutes, remainder = divmod(float(value), 60)
    if round(remainder, 3) >= 60:
        minutes, remainder = minutes + 1, 0.0
    return f"{int(minutes)}:{remainder:06.3f}"
