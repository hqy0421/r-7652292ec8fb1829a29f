"""Portable editorial tables from the same reports exposed in the desktop."""

from csv import writer
from fractions import Fraction
from io import StringIO

from ..model import atomic_write


def csv_text(columns, rows):
    buffer = StringIO(newline="")
    csv = writer(buffer, lineterminator="\r\n")
    csv.writerow(columns)
    for row in rows:
        csv.writerow([csv_value(cell) for cell in row])
    return buffer.getvalue()


def csv_value(value):
    if value is None:
        return ""
    if isinstance(value, Fraction):
        return str(value)
    if isinstance(value, str) and value.lstrip("\ufeff \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def as_spaced(values):
    return ", ".join(map(str, values))


def proof_table(proof, findings):
    columns = ("revision", "voice", "order", "measure", "occurrence", "pass", "beat",
               "pitch", "check", "details")
    rows = ((proof.revision, proof.voice, "performed" if proof.expanded else "written", finding.label,
             finding.occurrence, finding.pass_no, finding.beat, finding.pitch, finding.code, finding.detail)
            for finding in findings)
    return csv_text(columns, rows)


def changes_table(diff, changes):
    columns = ("before_revision", "after_revision", "measure_id", "before_measure", "after_measure",
               "change", "affected_fields", "affected_voices", "previous_occurrences", "new_occurrences")
    rows = ((diff.before, diff.after, row.measure_id, row.before_label, row.after_label, row.kind,
             as_spaced(row.fields), as_spaced(row.voices), as_spaced(row.old_occurrences),
             as_spaced(row.new_occurrences)) for row in changes)
    return csv_text(columns, rows)


def source_table(revision_id, rows):
    columns = ("revision", "source", "measure", "measure_id", "mark", "written_order", "performed_occurrences",
               "meter", "quarter_beats", "sounding_voices")
    records = ((revision_id, row.source, row.label, row.measure_id, row.mark, row.written, as_spaced(row.played),
                f"{row.meter[0]}/{row.meter[1]}", row.duration, as_spaced(row.voices_with_notes))
               for row in rows)
    return csv_text(columns, records)


def releases_table(rows):
    columns = ("release", "revision", "title", "voice", "part_order", "semitones", "measures",
               "sounding_quarter_beats", "low_pitch", "high_pitch", "relation_to_working", "affected_measures",
               "editorial_note")
    records = ((row.release.name, row.revision, row.title, row.voice, "performed" if row.performed else "written",
                row.shift, row.measure_count, row.sounding_beats,
                *(row.print_range or (None, None)), "previous" if row.behind_working else "current",
                row.changed_measures, row.note) for row in rows)
    return csv_text(columns, records)


def cues_table(guide):
    columns = ("revision", "voice", "bpm", "measure", "occurrence", "pass", "start_seconds", "duration_seconds")
    revision = guide.part.revision.id
    voice = guide.part.voice
    rows = ((revision, voice, guide.tempo, row.label, row.ordinal, row.pass_no,
             f"{float(row.seconds):.9f}", f"{float(row.duration_seconds):.9f}") for row in guide.ticks)
    return csv_text(columns, rows)


def save_table(path, text):
    atomic_write(path, "\ufeff" + text)
