"""Compare sounding workload and register across voices and performance sections."""

from dataclasses import dataclass
from fractions import Fraction

from ..notation import midi
from ..notation.analysis import line_stats
from ..playback import performed, written
from ..playback.selection import rehearsal_sections


@dataclass(frozen=True)
class VoiceReadout:
    name: str
    sounding: Fraction
    silent: Fraction
    attacks: int
    compass: tuple[str, str] | None
    largest_leap: int


@dataclass(frozen=True)
class VoiceOverlap:
    first: str
    second: str
    together: Fraction
    crossing: Fraction
    first_alone: Fraction
    second_alone: Fraction
    both_quiet: Fraction


@dataclass(frozen=True)
class BalanceReport:
    name: str
    first: int
    last: int
    totals: Fraction
    voices: tuple[VoiceReadout, ...]
    pairs: tuple[VoiceOverlap, ...]


def selected_bars(score, expanded, section=None):
    route = performed(score) if expanded else written(score)
    if section is None:
        return route
    first, last = section
    if not 1 <= first <= last <= len(route):
        raise ValueError("The selected passage does not exist in this view.")
    return route[first - 1:last]


def measure_balance(score, expanded, section=None, voice_names=None):
    chosen = tuple(score.voices if voice_names is None else voice_names)
    if not chosen or len(set(chosen)) != len(chosen) or any(voice not in score.voices for voice in chosen):
        raise ValueError("Choose distinct voices from the score.")
    bars = selected_bars(score, expanded, section)
    indices = [score.voices.index(name) for name in chosen]
    lines = [tuple(bar.measure.lines[i] for bar in bars) for i in indices]
    voices = tuple(voice_stats(name, line) for name, line in zip(chosen, lines, strict=True))
    pairs = tuple(compare_voices(left, right, lines[a], lines[b])
                  for a, left in enumerate(chosen) for b, right in enumerate(chosen) if a < b)
    totals = voices[0].sounding + voices[0].silent
    return BalanceReport(score.title, bars[0].ordinal, bars[-1].ordinal, totals, voices, pairs)


def voice_stats(name, lines):
    stats = line_stats(lines)
    compass = (stats.lowest.pitch, stats.highest.pitch) if stats.lowest and stats.highest else None
    return VoiceReadout(name, stats.pitched_beats, stats.rest_beats, stats.attacks, compass, stats.largest_leap)


def score_sections(score, expanded):
    if not expanded:
        return {}
    return {
        f"{row.start}–{row.stop} {row.label}": (row.start, row.stop)
        for row in rehearsal_sections(score)
    }


def compare_voices(first, second, first_lines, second_lines):
    together = crossing = first_alone = second_alone = both_quiet = Fraction()
    for left, right in zip(first_lines, second_lines, strict=True):
        timed_left = timed_pitches(left)
        timed_right = timed_pitches(right)
        for length, left_pitch, right_pitch in aligned(timed_left, timed_right):
            if left_pitch is None and right_pitch is None:
                both_quiet += length
            elif right_pitch is None:
                first_alone += length
            elif left_pitch is None:
                second_alone += length
            else:
                together += length
                if right_pitch > left_pitch:
                    crossing += length
    return VoiceOverlap(first, second, together, crossing, first_alone, second_alone, both_quiet)


def timed_pitches(line):
    time = Fraction()
    for note in line:
        time += note.beats
        yield time, None if note.pitch == "R" else midi(note.pitch)


def aligned(left, right):
    first = next(left, None)
    second = next(right, None)
    previous = Fraction()
    while first is not None and second is not None:
        mark = min(first[0], second[0])
        yield mark - previous, first[1], second[1]
        previous = mark
        if first[0] == mark:
            first = next(left, None)
        if second[0] == mark:
            second = next(right, None)
    if first is not None or second is not None:
        raise ValueError("Voice lines have different durations.")
