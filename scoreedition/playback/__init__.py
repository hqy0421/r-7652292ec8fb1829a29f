"""Compile written repeat structure into navigable performed occurrences."""

from dataclasses import dataclass

from ..model import Measure, repeat_positions
from ..notation import bar_beats


@dataclass(frozen=True)
class Occurrence:
    measure: Measure
    ordinal: int
    pass_no: int | None = None
    repeat_start: str | None = None


def performed(score):
    spans = {start: (stop, repeat, endings)
             for start, stop, repeat, endings in repeat_positions(score)}
    ordered = []

    def append(index, pass_no=None, repeat_start=None):
        ordered.append(Occurrence(score.measures[index], len(ordered) + 1, pass_no, repeat_start))

    index = 0
    while index < len(score.measures):
        span = spans.get(index)
        if span is None:
            append(index)
            index += 1
            continue
        stop, repeat, endings = span
        body_stop = endings[0][0] if endings else stop + 1
        for pass_no in range(1, repeat.passes + 1):
            for body_index in range(index, body_stop):
                append(body_index, pass_no, repeat.first)
            if endings:
                first, last = endings[pass_no - 1]
                for ending_index in range(first, last + 1):
                    append(ending_index, pass_no, repeat.first)
        index = stop + 1
    return tuple(ordered)


def written(score):
    return tuple(Occurrence(measure, index) for index, measure in enumerate(score.measures, 1))


def beat_starts(occurrences):
    beat = 0
    starts = []
    for occurrence in occurrences:
        starts.append(beat)
        beat += bar_beats(occurrence.measure.meter)
    return tuple(starts)


def describe(occurrence):
    measure = occurrence.measure
    text = f"{occurrence.ordinal}. {measure.label}"
    if measure.mark:
        text += f" · {measure.mark}"
    if occurrence.pass_no is not None:
        text += f" · pass {occurrence.pass_no}"
    return text
