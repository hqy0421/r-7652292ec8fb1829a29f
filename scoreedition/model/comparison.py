"""Read-only differences between editions of the same manuscript."""

from collections import Counter
from dataclasses import dataclass

from ..notation import format_line
from ..playback import performed


@dataclass(frozen=True)
class MeasureChange:
    measure_id: str
    before_label: str | None
    after_label: str | None
    kind: str
    fields: tuple[str, ...]
    voices: tuple[str, ...]
    old_occurrences: tuple[int, ...]
    new_occurrences: tuple[int, ...]


@dataclass(frozen=True)
class Diff:
    before: str
    after: str
    new_measures: int
    removed_measures: int
    altered: int
    header: tuple[str, ...]
    rows: tuple[MeasureChange, ...]


def occurrence_index(score):
    result = {}
    for item in performed(score):
        result.setdefault(item.measure.id, []).append(item.ordinal)
    return {key: tuple(value) for key, value in result.items()}


def list_voices(score, measure):
    return dict(zip(score.voices, measure.lines, strict=True))


def compare_revisions(before, after):
    left, right = before.score, after.score
    old_rows = {measure.id: measure for measure in left.measures}
    new_rows = {measure.id: measure for measure in right.measures}
    order = dict.fromkeys((*new_rows, *old_rows))
    old_route = occurrence_index(left)
    new_route = occurrence_index(right)
    headers = tuple(label for field, label in [
        ("title", "Title changed"),
        ("voices", "Voice list changed"),
        ("tempo", "Default playback tempo changed"),
        ("repeats", "Written repeat settings changed"),
    ] if getattr(left, field) != getattr(right, field))
    changes = tuple(
        delta for key in order
        if (delta := compare_measure(key, left, right, old_rows, new_rows, old_route, new_route))
    )
    kinds = Counter(change.kind for change in changes)
    return Diff(before.id, after.id, kinds["added"], kinds["removed"], kinds["changed"], headers, changes)


def compare_measure(key, left, right, old_rows, new_rows, old_route, new_route):
    old, new = old_rows.get(key), new_rows.get(key)
    old_visits, new_visits = old_route.get(key, ()), new_route.get(key, ())
    names = (old.label if old else None, new.label if new else None)
    if old is None:
        return MeasureChange(key, *names, "added", (), right.voices, (), new_visits)
    if new is None:
        return MeasureChange(key, *names, "removed", (), left.voices, old_visits, ())
    old_lines = list_voices(left, old)
    new_lines = list_voices(right, new)
    all_names = dict.fromkeys((*new_lines, *old_lines))
    voices = tuple(name for name in all_names if old_lines.get(name) != new_lines.get(name))
    fields = [field for field in ("label", "meter", "mark", "source")
              if getattr(old, field) != getattr(new, field)]
    if old_visits != new_visits:
        fields.append("performed positions")
    if voices:
        fields.append("voice lines")
    if not fields:
        return None
    return MeasureChange(key, *names, "changed", tuple(fields), voices, old_visits, new_visits)


def measure_lines(revision, measure_id):
    for measure in revision.score.measures:
        if measure.id == measure_id:
            return {voice: format_line(line) for voice, line in list_voices(revision.score, measure).items()}
    return {}


def filter_rows(diff, kind=None, query=None, voice=None):
    terms = (query or "").casefold().split()
    output = []
    for change in diff.rows:
        if kind and change.kind != kind:
            continue
        if voice and voice not in change.voices:
            continue
        haystack = " ".join(filter(None, (
            change.measure_id, change.before_label, change.after_label,
            change.kind, *change.fields, *change.voices,
        ))).casefold()
        if all(term in haystack for term in terms):
            output.append(change)
    return tuple(output)
