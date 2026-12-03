"""Read views of performance landmarks, also used by the route inspector."""

from dataclasses import dataclass
from fractions import Fraction

from ..notation import bar_beats
from ..playback import describe, performed


@dataclass(frozen=True)
class RouteRow:
    ordinal: int
    label: str
    mark: str
    description: str
    repeat: str | None
    pass_no: int | None
    beat: Fraction
    duration: Fraction
    elapsed: Fraction
    source: str
    transition: str


@dataclass(frozen=True)
class RouteGroup:
    key: tuple[str | None, int | None]
    rows: tuple[RouteRow, ...]
    first_beat: Fraction
    through_beat: Fraction


def describe_route(score):
    written = {measure.id: i for i, measure in enumerate(score.measures)}
    previous = None
    elapsed = Fraction()
    rows = []
    for occurrence in performed(score):
        measure = occurrence.measure
        position = written[measure.id]
        difference = position - previous if previous is not None else None
        duration = bar_beats(measure.meter)
        if difference is None:
            transition = "Start"
        elif difference < 0:
            transition = "Repeat back"
        elif difference == 0:
            transition = "Same written bar"
        elif difference == 1:
            transition = "Next written bar"
        else:
            transition = f"Skip {difference - 1} written bars"
        rows.append(RouteRow(
            ordinal=occurrence.ordinal,
            label=measure.label,
            mark=measure.mark,
            description=describe(occurrence),
            repeat=occurrence.repeat_start,
            pass_no=occurrence.pass_no,
            beat=elapsed,
            duration=duration,
            elapsed=elapsed * Fraction(60, score.tempo),
            source=measure.source,
            transition=transition,
        ))
        elapsed += duration
        previous = position
    return tuple(rows)


def group_passes(rows):
    groups = []
    current = []
    last = None
    for row in rows:
        key = row.repeat, row.pass_no
        if current and key != last:
            groups.append(make_group(last, current))
            current = []
        last = key
        current.append(row)
    if current:
        groups.append(make_group(last, current))
    return tuple(groups)


def make_group(key, rows):
    return RouteGroup(key, tuple(rows), rows[0].beat, rows[-1].beat + rows[-1].duration)


def filter_route(rows, text="", transitions_only=False, rehearsal_marks=False):
    words = text.casefold().split()
    return tuple(row for row in rows
                 if (not transitions_only or row.transition not in {"Start", "Next written bar"})
                 and (not rehearsal_marks or row.mark)
                 and all(word in f"{row.description} {row.source} {row.transition}".casefold() for word in words))
