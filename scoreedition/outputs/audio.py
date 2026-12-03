"""Stream monochannel PCM rehearsal audio with exact absolute frame boundaries."""

from array import array
from bisect import bisect_left
from fractions import Fraction
from math import exp, pi, sin
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
import wave

from ..notation import coalesce_ties, midi
from ..playback.guide import Guide, metronome_times

SAMPLE_RATE = 22050
MAX_SECONDS = 30 * 60
MAX_FRAMES = SAMPLE_RATE * MAX_SECONDS
CHUNK = 4096


def write_guide(guide: Guide, path, include_clicks, timbre="sine"):
    """Replace the destination only after a complete WAV has been written."""
    if timbre not in {"sine", "reed", "triangle"}:
        raise ValueError("Choose the sine, reed or triangle sound.")
    frames = frame_at(guide.duration)
    if frames > MAX_FRAMES:
        raise ValueError("Select a rehearsal passage that is at most 30 minutes long.")
    path = Path(path)
    with NamedTemporaryFile(prefix=".rehearsal-", suffix=".wav", dir=path.parent, delete=False) as file:
        staged = Path(file.name)
    try:
        with wave.open(str(staged), "wb") as writer:
            writer.setnchannels(1)
            writer.setsampwidth(2)
            writer.setframerate(SAMPLE_RATE)
            writer.setnframes(frames)
            render_audio(writer, guide, include_clicks, timbre)
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def frame_at(seconds: Fraction):
    return round(seconds * SAMPLE_RATE)


def render_audio(writer, guide, include_clicks, timbre):
    clicks = [(frame_at(instant), accent) for instant, accent in metronome_times(guide, include_clicks)]
    elapsed = guide.lead_seconds
    output_range(writer, 0, frame_at(elapsed), None, clicks, timbre)
    seconds_per_beat = Fraction(60, guide.tempo)
    for event in coalesce_ties(event for _, line in guide.selected for event in line):
        end = elapsed + seconds_per_beat * event.beats
        pitch = midi(event.pitch) if event.pitch != "R" else None
        output_range(writer, frame_at(elapsed), frame_at(end), pitch, clicks, timbre)
        elapsed = end
    if elapsed != guide.duration:
        raise ValueError("The selected notes do not fill the rehearsal duration.")


def output_range(writer, start, end, pitch, clicks, timbre):
    if start >= end:
        return
    width = min(round(0.024 * SAMPLE_RATE), end - start)
    click_width = round(0.04 * SAMPLE_RATE)
    index = bisect_left(clicks, (start - click_width, False))
    frequency = 440 * 2 ** ((pitch - 69) / 12) if pitch is not None else 0
    phase_per_frame = 2 * pi * frequency / SAMPLE_RATE
    envelope_frames = min(end - start, max(2, width))
    for block in range(start, end, CHUNK):
        stop = min(block + CHUNK, end)
        samples = array("h")
        for frame in range(block, stop):
            while index < len(clicks) and clicks[index][0] + click_width < frame:
                index += 1
            click = 0.0
            if index < len(clicks):
                at, accented = clicks[index]
                if at <= frame < at + click_width:
                    dt = (frame - at) / SAMPLE_RATE
                    click = exp(-95 * dt) * sin(2 * pi * (1600 if accented else 950) * dt)
            tone = 0.0
            if pitch is not None:
                progress = frame - start
                envelope = min(progress / envelope_frames, (end - frame - 1) / envelope_frames, 1)
                tone = envelope * wave_sample(progress * phase_per_frame, timbre)
            samples.append(round(10500 * tone + 5800 * click))
        if sys.byteorder != "little":
            samples.byteswap()
        writer.writeframesraw(samples.tobytes())


def wave_sample(phase, timbre):
    raw = sin(phase)
    if timbre == "reed":
        return 0.70 * raw + 0.22 * sin(3 * phase) + 0.08 * sin(5 * phase)
    if timbre == "triangle":
        return 0.9 * raw - 0.1 * sin(3 * phase)
    return raw
