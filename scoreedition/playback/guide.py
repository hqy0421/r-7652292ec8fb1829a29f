"""Fixed-tempo rehearsal guides for a selected part and score passage."""

from dataclasses import dataclass
from fractions import Fraction

from ..notation import bar_beats


@dataclass(frozen=True)
class Cue:
    ordinal: int
    label: str
    pass_no: int | None
    seconds: Fraction
    duration_seconds: Fraction


@dataclass(frozen=True)
class Guide:
    part: object
    tempo: int
    ticks: tuple[Cue, ...]
    lead_seconds: Fraction
    duration: Fraction
    selected: tuple


def prepare_guide(part, start=None, through=None, tempo=None, count_in=False):
    bpm = part.revision.score.tempo if tempo is None else tempo
    if isinstance(bpm, bool) or not isinstance(bpm, int) or not 20 <= bpm <= 300:
        raise ValueError("The rehearsal speed must be an integer between 20 and 300 BPM.")
    ordinals = [item.ordinal for item in part.occurrences]
    if not ordinals:
        raise ValueError("There are no measures to rehearse.")
    first = ordinals[0] if start is None else start
    last = ordinals[-1] if through is None else through
    if first not in ordinals or last not in ordinals or first > last:
        raise ValueError("Select a valid first and last occurrence.")
    seconds_per_beat = Fraction(60, bpm)
    selected = tuple((occurrence, line) for occurrence, line in
                     zip(part.occurrences, part.lines, strict=True)
                     if first <= occurrence.ordinal <= last)
    initial_meter = selected[0][0].measure.meter
    elapsed = lead = bar_beats(initial_meter) * seconds_per_beat if count_in else Fraction()
    ticks = []
    for occurrence, _ in selected:
        duration = bar_beats(occurrence.measure.meter) * seconds_per_beat
        ticks.append(Cue(
            ordinal=occurrence.ordinal,
            label=occurrence.measure.label,
            pass_no=occurrence.pass_no,
            seconds=elapsed,
            duration_seconds=duration,
        ))
        elapsed += duration
    return Guide(part, bpm, tuple(ticks), lead, elapsed, selected)


def metronome_times(guide, use_pass=True):
    """Yield (time, accent) for the count-in and, optionally, the score."""
    seconds_per_beat = Fraction(60, guide.tempo)
    if guide.lead_seconds:
        numerator, denominator = guide.selected[0][0].measure.meter
        subdivision = Fraction(4, denominator) * seconds_per_beat
        for index in range(numerator):
            yield index * subdivision, index == 0
    if use_pass:
        for tick, (occurrence, _) in zip(guide.ticks, guide.selected, strict=True):
            numerator, denominator = occurrence.measure.meter
            subdivision = Fraction(4, denominator) * seconds_per_beat
            for index in range(numerator):
                yield tick.seconds + index * subdivision, index == 0
