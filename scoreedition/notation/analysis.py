"""Statistics for the notes printed in a part."""

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from statistics import median

from . import midi


@dataclass(frozen=True)
class PitchUse:
    pitch: str
    number: int
    attacks: int
    beats: Fraction


@dataclass(frozen=True)
class LineStats:
    attacks: int
    rests: int
    pitched_beats: Fraction
    rest_beats: Fraction
    lowest: PitchUse | None
    highest: PitchUse | None
    largest_leap: int
    median_leap: float | None
    histogram: tuple[PitchUse, ...]


def line_stats(lines):
    samples = {}
    counts = Counter()
    durations = Counter()
    leaps = []
    previous = None
    rests = 0
    rest_beats = Fraction()
    for line in lines:
        for event in line:
            if event.pitch == "R":
                rests += 1
                rest_beats += event.beats
                previous = None
                continue
            number = midi(event.pitch)
            samples.setdefault(number, event.pitch)
            counts[number] += 1
            durations[number] += event.beats
            if previous is not None:
                leaps.append(abs(number - previous))
            previous = number
    histogram = tuple(
        PitchUse(samples[number], number, counts[number], durations[number])
        for number in sorted(samples)
    )
    return LineStats(
        attacks=sum(counts.values()),
        rests=rests,
        pitched_beats=sum(durations.values(), Fraction()),
        rest_beats=rest_beats,
        lowest=histogram[0] if histogram else None,
        highest=histogram[-1] if histogram else None,
        largest_leap=max(leaps, default=0),
        median_leap=float(median(leaps)) if leaps else None,
        histogram=histogram,
    )


def quarter_weighted_percentile(histogram, fraction):
    """Return the pitch at the requested rank by sounding duration."""
    if not 0 <= fraction <= 1:
        raise ValueError("A percentile must be between zero and one.")
    if not histogram:
        return None
    target = sum((row.beats for row in histogram), Fraction()) * fraction
    elapsed = Fraction()
    for row in histogram:
        elapsed += row.beats
        if elapsed >= target:
            return row
    return histogram[-1]


@dataclass(frozen=True)
class Range:
    low: str
    high: str

    def limits(self):
        low, high = midi(self.low), midi(self.high)
        if low > high:
            raise ValueError("The low pitch must be at or below the high pitch.")
        return low, high


def interval_description(distance):
    names = (
        "unison", "minor second", "major second", "minor third", "major third",
        "perfect fourth", "tritone", "perfect fifth", "minor sixth",
        "major sixth", "minor seventh", "major seventh",
    )
    octaves, step = divmod(abs(distance), 12)
    if not octaves:
        return names[step]
    unit = "octave" if octaves == 1 else "octaves"
    if not step:
        return f"{octaves} {unit}"
    return f"{octaves} {unit} and a {names[step]}"
