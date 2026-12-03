"""Write a format-0 Standard MIDI file from the rehearsal guide."""

from io import BytesIO
from pathlib import Path
from struct import pack
from tempfile import NamedTemporaryFile

from ..notation import coalesce_ties, midi
from ..playback.guide import metronome_times

TICKS_PER_BEAT = 480


def velocity(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 127:
        raise ValueError("Velocity must be an integer between 1 and 127.")
    return value


def vlq(number):
    if not 0 <= number <= 0x0FFFFFFF:
        raise ValueError("The MIDI event time is outside the supported range.")
    result = [number & 127]
    number >>= 7
    while number:
        result.append((number & 127) | 128)
        number >>= 7
    return bytes(reversed(result))


def tick_at(guide, seconds):
    return round(seconds * guide.tempo * TICKS_PER_BEAT / 60)


def timed_events(guide, program, level, clicks):
    if isinstance(program, bool) or not isinstance(program, int) or not 0 <= program <= 127:
        raise ValueError("Select a MIDI program between 0 and 127.")
    level = velocity(level)
    tempo = round(60_000_000 / guide.tempo)
    yield 0, 0, b"\xff\x51\x03" + tempo.to_bytes(3, "big")
    part_name = guide.part.voice.encode("utf-8")
    yield 0, 1, b"\xff\x03" + vlq(len(part_name)) + part_name
    yield 0, 2, bytes((0xC0, program))
    cursor = tick_at(guide, guide.lead_seconds)
    previous_meter = None
    for cue, (occurrence, _events) in zip(guide.ticks, guide.selected, strict=True):
        meter = occurrence.measure.meter
        if meter != previous_meter:
            since = 0 if previous_meter is None else tick_at(guide, cue.seconds)
            yield since, 1, bytes((0xFF, 0x58, 4, meter[0], meter[1].bit_length() - 1, 24, 8))
            previous_meter = meter
    # Tied fragments created by a bar split are merged across barlines so the
    # crossed note emits a single note-on/note-off pair.
    notes = coalesce_ties(event for _occurrence, line in guide.selected for event in line)
    for note in notes:
        duration = round(note.beats * TICKS_PER_BEAT)
        if note.pitch != "R":
            number = midi(note.pitch)
            if not 0 <= number <= 127:
                raise ValueError(f"Pitch {note.pitch} is outside the MIDI note range.")
            yield cursor, 4, bytes((0x90, number, level))
            yield cursor + duration, 3, bytes((0x80, number, 0))
        cursor += duration
    if cursor != tick_at(guide, guide.duration):
        raise ValueError("The performed notes do not fill the rehearsal guide.")
    for instant, strong in metronome_times(guide, clicks):
        start = tick_at(guide, instant)
        stop = min(cursor, start + 40)
        note = 76 if strong else 77
        yield start, 4, bytes((0x99, note, 88 if strong else 64))
        yield stop, 3, bytes((0x89, note, 0))
    yield cursor, 5, b"\xff\x2f\x00"


def midi_bytes(guide, program=0, level=80, clicks=False):
    stream = BytesIO()
    previous = 0
    for when, _, value in sorted(timed_events(guide, program, level, clicks)):
        stream.write(vlq(when - previous))
        stream.write(value)
        previous = when
    data = stream.getvalue()
    header = b"MThd" + pack(">IHHH", 6, 0, 1, TICKS_PER_BEAT)
    return header + b"MTrk" + pack(">I", len(data)) + data


def write_midi(guide, path, program=0, level=80, clicks=False):
    path = Path(path)
    data = midi_bytes(guide, program, level, clicks)
    staged_path = None
    try:
        with NamedTemporaryFile(prefix=".rehearsal-", suffix=".mid", dir=path.parent, delete=False) as staged:
            staged_path = Path(staged.name)
            staged.write(data)
        staged_path.replace(path)
    finally:
        if staged_path is not None:
            staged_path.unlink(missing_ok=True)
