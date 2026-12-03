"""Monophonic event notation. Durations are measured in quarter notes."""

from dataclasses import dataclass, replace
from fractions import Fraction
import re

PITCH = re.compile(r"([A-G])([#b]?)([0-8])")
NATURAL = dict(zip("CDEFGAB", (0, 2, 4, 5, 7, 9, 11)))
SHARP_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
DURATIONS = {
    Fraction(4): ("whole", False),
    Fraction(3): ("half", True),
    Fraction(2): ("half", False),
    Fraction(3, 2): ("quarter", True),
    Fraction(1): ("quarter", False),
    Fraction(3, 4): ("eighth", True),
    Fraction(1, 2): ("eighth", False),
    Fraction(3, 8): ("16th", True),
    Fraction(1, 4): ("16th", False),
}


@dataclass(frozen=True)
class Event:
    pitch: str
    beats: Fraction
    # True when this note is tied across the following boundary to the next
    # event of the same pitch (used when a bar is split through a note).
    tie: bool = False


def pitch_parts(pitch):
    match = PITCH.fullmatch(pitch)
    if not match:
        raise ValueError(f"Invalid pitch {pitch!r}; use a note such as Bb4 or R for a rest.")
    step, accidental, octave = match.groups()
    return step, {"": 0, "#": 1, "b": -1}[accidental], int(octave)


def midi(pitch):
    step, alter, octave = pitch_parts(pitch)
    return 12 * (octave + 1) + NATURAL[step] + alter


def transpose(event, semitones):
    if event.pitch == "R" or not semitones:
        return event
    octave, index = divmod(midi(event.pitch) + semitones, 12)
    if not 1 <= octave <= 9:
        raise ValueError(f"Transposition takes {event.pitch} outside octaves 0–8.")
    return replace(event, pitch=f"{SHARP_NAMES[index]}{octave - 1}")


def parse_line(text):
    events = []
    for token in text.split():
        try:
            pitch, duration = token.split(":", 1)
            tied = duration.endswith("~")
            if tied:
                duration = duration[:-1]
            beats = Fraction(duration)
        except (ValueError, ZeroDivisionError) as exc:
            raise ValueError(f"Invalid event {token!r}; use a token such as G4:1 or G4:1~ for a tie.") from exc
        if pitch != "R":
            pitch_parts(pitch)
        if beats not in DURATIONS:
            raise ValueError(f"Unsupported note duration {beats}.")
        events.append(Event(pitch, beats, tied))
    return tuple(events)


def format_line(events):
    return " ".join(f"{event.pitch}:{event.beats}" + ("~" if event.tie else "") for event in events)


def coalesce_ties(events):
    """Merge tied note fragments into one sounding event.

    An event flagged ``tie`` is joined to the next event when that event is a
    pitched note of the same pitch; chains collapse into a single event whose
    duration is the sum. Rests and pitch changes break the tie. The returned
    sequence is what playback renders: a tied note attacks exactly once.
    """
    merged = []
    for event in events:
        if (merged and merged[-1].tie and event.pitch != "R"
                and merged[-1].pitch == event.pitch):
            previous = merged[-1]
            merged[-1] = replace(previous, beats=previous.beats + event.beats, tie=event.tie)
        else:
            merged.append(event)
    return tuple(merged)


def coalesce_lines(lines):
    """Coalesce ties across adjacent measure lines (including bar boundaries)."""
    return coalesce_ties(event for line in lines for event in line)


def bar_beats(meter):
    numerator, denominator = meter
    if not 1 <= numerator <= 16 or denominator not in (2, 4, 8, 16):
        raise ValueError("Use a meter from 1 to 16 beats with unit 2, 4, 8 or 16.")
    return Fraction(numerator * 4, denominator)


def staff_offset(pitch):
    step, _, octave = pitch_parts(pitch)
    return (octave - 4) * 7 + "CDEFGAB".index(step) - 2


def written_accidentals(events):
    """Accidental signs for a single bar in the baseline key of C."""
    previous = {}
    for event in events:
        if event.pitch == "R":
            yield None
            continue
        step, alter, octave = pitch_parts(event.pitch)
        key = step, octave
        symbol = {-1: "flat", 0: "natural", 1: "sharp"}[alter] if alter != previous.get(key, 0) else None
        previous[key] = alter
        yield symbol
