"""Shared print/preview layout and MusicXML serialization."""

from dataclasses import dataclass
from html import escape
from xml.etree import ElementTree as ET

from ..model import atomic_write, repeat_positions
from ..notation import DURATIONS, pitch_parts, staff_offset, written_accidentals


@dataclass(frozen=True)
class Bar:
    width: int
    shapes: tuple


def _repeat_marks(score):
    left, right = {}, {}
    for start, stop, repeat, endings in repeat_positions(score):
        left.setdefault(start, []).append(("repeat", "forward"))
        if not endings:
            right.setdefault(stop, []).append(("repeat", "backward", repeat.passes))
        for number, (first, last) in enumerate(endings, 1):
            left.setdefault(first, []).append(("ending", "start", number))
            final = number == repeat.passes
            right.setdefault(last, []).append(("ending", "discontinue" if final else "stop", number))
            if not final:
                right[last].append(("repeat", "backward", repeat.passes))
    return left, right


def tie_maps(part):
    """Return ``(tie_start, tie_stop)`` coordinate sets over part events.

    Coordinates are ``(occurrence/bar index, event index)``. A tie marker on
    an event joins it to the next flattened event when that event has the same
    pitched name; ties may cross the barline between two split halves.
    """
    flat = [(bar_index, event_index, event)
            for bar_index, (_occurrence, events) in enumerate(zip(part.occurrences, part.lines))
            for event_index, event in enumerate(events)]
    tie_start, tie_stop = set(), set()
    for position, (bar_index, event_index, event) in enumerate(flat):
        if not event.tie or position + 1 >= len(flat):
            continue
        next_bar, next_index, following = flat[position + 1]
        if event.pitch != "R" and following.pitch == event.pitch:
            tie_start.add((bar_index, event_index))
            tie_stop.add((next_bar, next_index))
    return tie_start, tie_stop


def layout_bars(part):
    left, right = ({}, {}) if part.expanded else _repeat_marks(part.revision.score)
    tie_start, tie_stop = tie_maps(part)
    bars = []
    for index, (occurrence, events) in enumerate(zip(part.occurrences, part.lines)):
        measure = occurrence.measure
        width = max(230, 80 + len(events) * 33)
        height = 91
        notes = [staff_offset(event.pitch) for event in events if event.pitch != "R"]
        headroom = max(0, (max(notes, default=8) - 11) * 4)
        staff_base = height + headroom
        shapes = [("text", 10, 17, f"{measure.label}   {measure.mark}".strip())]
        time = f"{measure.meter[0]}/{measure.meter[1]}"
        if occurrence.pass_no is not None:
            time += f"   pass {occurrence.pass_no}"
        if index in left:
            for item in left[index]:
                time += f"   ending {item[2]}" if item[0] == "ending" else "   repeat start"
        if any(item[0] == "repeat" for item in right.get(index, ())):
            time += "   repeat back"
        shapes.append(("text", 10, 35, time))
        for offset in range(0, 9, 2):
            y = staff_base - offset * 4
            shapes.append(("line", 10, y, width - 10, y))
        shapes.append(("line", width - 10, staff_base - 32, width - 10, staff_base))
        shapes.append(("text", 13, staff_base - 5, "𝄞"))
        spacing = (width - 76) / max(1, len(events))
        for i, (event, accidental) in enumerate(zip(events, written_accidentals(events))):
            x = 48 + i * spacing
            note_type, dotted = DURATIONS[event.beats]
            if event.pitch == "R":
                shapes.append(("text", x - 4, staff_base - 12, "R"))
                shapes.append(("text", x - 4, staff_base + 14, str(event.beats)))
                continue
            offset = staff_offset(event.pitch)
            y = staff_base - offset * 4
            for ledger in range(-2, offset - 1, -2) if offset < 0 else range(10, offset + 1, 2):
                ledger_y = staff_base - ledger * 4
                shapes.append(("line", x - 9, ledger_y, x + 9, ledger_y))
            shapes.append(("note", x, y, note_type in ("whole", "half")))
            if note_type != "whole":
                direction = -1 if offset < 4 else 1
                stem_x = x - direction * 5
                end_y = y + direction * 23
                shapes.append(("line", stem_x, y, stem_x, end_y))
                flags = {"eighth": 1, "16th": 2}.get(note_type, 0)
                for flag in range(flags):
                    flag_y = end_y - direction * flag * 5
                    shapes.append(("line", stem_x, flag_y, stem_x + 7, flag_y - direction * 7))
            if accidental:
                symbol = {"sharp": "♯", "flat": "♭", "natural": "♮"}[accidental]
                shapes.append(("text", x - 17, y + 4, symbol))
            if dotted:
                shapes.append(("text", x + 8, y + 2, "·"))
            if (index, i) in tie_start:
                if (index, i + 1) in tie_stop and i + 1 < len(events):
                    x2 = 48 + (i + 1) * spacing
                    shapes.append(("tie", x + 4, y - 3, x2 - 4, y - 3))
                else:
                    # Tie crosses the barline into the next split half: run the
                    # arc to the bar edge; the next bar draws the matching arc.
                    shapes.append(("tie", x + 4, y - 3, width - 16, y - 3))
            if (index, i) in tie_stop and (index, i - 1) not in tie_start:
                shapes.append(("tie", 16, y - 3, x - 4, y - 3))
        low = max(0, -min(notes, default=0) * 4)
        bars.append(Bar(width, tuple(shapes + [("extent", staff_base + low + 26)])))
    return tuple(bars)


def _svg_shape(shape):
    kind, *values = shape
    if kind == "text":
        x, y, label = values
        return f'<text x="{x}" y="{y}">{escape(label)}</text>'
    if kind == "line":
        x, y, x2, y2 = values
        return f'<line x1="{x}" y1="{y}" x2="{x2}" y2="{y2}"/>'
    if kind == "tie":
        x1, y1, x2, y2 = values
        middle_x = (x1 + x2) / 2
        middle_y = min(y1, y2) - 8
        return (f'<path d="M {x1:.1f} {y1:.1f} Q {middle_x:.1f} {middle_y:.1f} '
                f'{x2:.1f} {y2:.1f}" fill="none" stroke="currentColor" stroke-width="1.4"/>')
    x, y, hollow = values
    fill = "white" if hollow else "currentColor"
    return f'<ellipse cx="{x}" cy="{y}" rx="5" ry="3.5" fill="{fill}"/>'


def print_html(part):
    title = escape(part.revision.score.title)
    voice = escape(part.voice)
    revision = escape(part.revision.id)
    mode = "Performed order" if part.expanded else "Written order"
    bars = []
    for bar in layout_bars(part):
        extent = bar.shapes[-1][1]
        shapes = "".join(_svg_shape(shape) for shape in bar.shapes[:-1])
        bars.append(f'<svg viewBox="0 0 {bar.width} {extent}" width="{bar.width}" '
                    f'height="{extent}">{shapes}</svg>')
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><title>{title} — {voice}</title>
<style>
body {{ font: 15px system-ui; margin: 2rem; color: #151c23 }}
h1 {{ margin: 0 0 .4rem }}
section {{ display: flex; flex-wrap: wrap; align-items: flex-start }}
svg {{ max-width: 100%; height: auto; break-inside: avoid }}
svg line, svg ellipse {{ stroke: currentColor }}
svg text {{ font: 12px system-ui }}
@media print {{ body {{ margin: 0 }} }}
</style>
<h1>{title} — {voice}</h1>
<p>{mode} · shift {part.semitones:+d} semitones · revision {revision}</p>
<section>{"".join(bars)}</section></html>
"""


def _node(parent, tag, text=None, **attributes):
    node = ET.SubElement(parent, tag, {key: str(value) for key, value in attributes.items()})
    if text is not None:
        node.text = str(text)
    return node


def _barline(measure, location, marks):
    if not marks:
        return
    barline = _node(measure, "barline", location=location)
    for kind, action, *argument in sorted(marks, key=lambda mark: mark[0]):
        if kind == "ending":
            _node(barline, kind, number=argument[0], type=action)
        else:
            attrs = {"times": argument[0]} if argument else {}
            _node(barline, kind, direction=action, **attrs)


def musicxml(part):
    root = ET.Element("score-partwise", version="4.0")
    _node(root, "movement-title", part.revision.score.title)
    identification = _node(root, "identification")
    miscellaneous = _node(identification, "miscellaneous")
    _node(miscellaneous, "miscellaneous-field", part.revision.id, name="source-revision")
    _node(miscellaneous, "miscellaneous-field", part.semitones, name="written-semitone-shift")
    part_list = _node(root, "part-list")
    _node(_node(part_list, "score-part", id="P1"), "part-name", part.voice)
    xml_part = _node(root, "part", id="P1")
    left, right = ({}, {}) if part.expanded else _repeat_marks(part.revision.score)
    tie_start, tie_stop = tie_maps(part)
    previous_meter = None
    for index, (occurrence, events) in enumerate(zip(part.occurrences, part.lines)):
        measure = occurrence.measure
        number = occurrence.ordinal if part.expanded else measure.label
        bar = _node(xml_part, "measure", number=number)
        if previous_meter != measure.meter:
            attributes = _node(bar, "attributes")
            if index == 0:
                _node(attributes, "divisions", 4)
            time = _node(attributes, "time")
            _node(time, "beats", measure.meter[0])
            _node(time, "beat-type", measure.meter[1])
            if index == 0:
                clef = _node(attributes, "clef")
                _node(clef, "sign", "G")
                _node(clef, "line", 2)
            previous_meter = measure.meter
        _barline(bar, "left", left.get(index, ()))
        if index == 0 or measure.mark or part.expanded:
            direction = _node(bar, "direction", placement="above")
            direction_type = _node(direction, "direction-type")
            if measure.mark:
                _node(direction_type, "rehearsal", measure.mark)
            if part.expanded:
                source_type = _node(direction, "direction-type") if measure.mark else direction_type
                _node(source_type, "words", f"Source {measure.label}")
            elif not measure.mark:
                _node(direction_type, "words", f"Tempo {part.revision.score.tempo}")
            if index == 0:
                _node(direction, "sound", tempo=part.revision.score.tempo)
        for event_index, (event, accidental) in enumerate(
                zip(events, written_accidentals(events))):
            note = _node(bar, "note")
            if event.pitch == "R":
                _node(note, "rest")
            else:
                step, alter, octave = pitch_parts(event.pitch)
                pitch = _node(note, "pitch")
                _node(pitch, "step", step)
                if alter:
                    _node(pitch, "alter", alter)
                _node(pitch, "octave", octave)
            _node(note, "duration", int(event.beats * 4))
            is_tie_start = (index, event_index) in tie_start
            is_tie_stop = (index, event_index) in tie_stop
            if is_tie_stop:
                _node(note, "tie", type="stop")
            if is_tie_start:
                _node(note, "tie", type="start")
            _node(note, "voice", 1)
            note_type, dotted = DURATIONS[event.beats]
            _node(note, "type", note_type)
            if dotted:
                _node(note, "dot")
            if accidental:
                _node(note, "accidental", accidental)
            if is_tie_start or is_tie_stop:
                notations = _node(note, "notations")
                if is_tie_stop:
                    _node(notations, "tied", type="stop")
                if is_tie_start:
                    _node(notations, "tied", type="start")
        _barline(bar, "right", right.get(index, ()))
    ET.indent(root)
    return ET.tostring(root, encoding="unicode", xml_declaration=True) + "\n"


def save_musicxml(part, path):
    atomic_write(path, musicxml(part))


def save_print(part, path):
    atomic_write(path, print_html(part))
