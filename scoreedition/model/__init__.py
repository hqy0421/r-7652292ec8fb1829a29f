"""Immutable score revisions and the native project format."""

from dataclasses import dataclass, replace
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from ..notation import bar_beats, format_line, parse_line, transpose


@dataclass(frozen=True)
class Measure:
    id: str
    label: str
    meter: tuple[int, int]
    mark: str
    source: str
    lines: tuple


@dataclass(frozen=True)
class Ending:
    first: str
    last: str


@dataclass(frozen=True)
class Repeat:
    first: str
    last: str
    passes: int
    endings: tuple[Ending, ...]


@dataclass(frozen=True)
class Score:
    title: str
    voices: tuple[str, ...]
    tempo: int
    measures: tuple[Measure, ...]
    repeats: tuple[Repeat, ...]


@dataclass(frozen=True)
class Revision:
    id: str
    parent: str | None
    note: str
    score: Score


@dataclass(frozen=True)
class Release:
    name: str
    revision: str
    voice: str
    semitones: int
    expanded: bool


@dataclass(frozen=True)
class Project:
    revisions: tuple[Revision, ...]
    releases: tuple[Release, ...] = ()

    @property
    def current(self):
        return self.revisions[-1]

    def revision(self, revision_id):
        for revision in self.revisions:
            if revision.id == revision_id:
                return revision
        raise ValueError(f"Unknown revision {revision_id}.")


def repeat_positions(score):
    positions = {measure.id: index for index, measure in enumerate(score.measures)}
    spans = []
    for repeat in score.repeats:
        try:
            start, stop = positions[repeat.first], positions[repeat.last]
            endings = tuple((positions[e.first], positions[e.last]) for e in repeat.endings)
        except KeyError as exc:
            raise ValueError(f"Repeat references unknown measure {exc.args[0]}.") from exc
        if start > stop or not 2 <= repeat.passes <= 8:
            raise ValueError("Repeat must go forward and have 2–8 passes.")
        if endings:
            if len(endings) != repeat.passes or endings[0][0] <= start or endings[-1][1] != stop:
                raise ValueError("Each pass needs one ending after a shared body; the last must end the repeat.")
            for index, (first, last) in enumerate(endings):
                if first > last or (index and first != endings[index - 1][1] + 1):
                    raise ValueError("Endings must be contiguous and ordered by pass.")
        spans.append((start, stop, repeat, endings))
    spans.sort(key=lambda span: span[0])
    if any(left[1] >= right[0] for left, right in zip(spans, spans[1:])):
        raise ValueError("Repeat regions cannot overlap.")
    return tuple(spans)


def validate_score(score):
    if not score.title.strip() or not score.voices or not 20 <= score.tempo <= 300:
        raise ValueError("A score needs a title, at least one voice and a tempo from 20 to 300.")
    if len(set(score.voices)) != len(score.voices) or any(not name.strip() for name in score.voices):
        raise ValueError("Voice names must be nonempty and distinct.")
    if not score.measures:
        raise ValueError("A score needs at least one measure.")
    seen_ids, seen_labels = set(), set()
    for measure in score.measures:
        if not measure.id or measure.id in seen_ids or not measure.label or measure.label in seen_labels:
            raise ValueError("Measure IDs and labels must be nonempty and distinct.")
        if ":" in measure.label or "," in measure.label:
            raise ValueError("Measure labels cannot contain repeat-range separators (: or ,).")
        if not measure.source.strip() or len(measure.lines) != len(score.voices):
            raise ValueError(f"Measure {measure.label} needs a source reference and one line per voice.")
        length = bar_beats(measure.meter)
        for voice, events in zip(score.voices, measure.lines):
            if sum(event.beats for event in events) != length:
                raise ValueError(f"Measure {measure.label}, {voice}: events must fill {length} quarter beats.")
        seen_ids.add(measure.id)
        seen_labels.add(measure.label)
    repeat_positions(score)


def commit(project, score, note):
    if not note.strip():
        raise ValueError("Enter a source correction or editorial reason.")
    validate_score(score)
    revision = Revision(uuid4().hex, project.current.id, note.strip(), score)
    return replace(project, revisions=project.revisions + (revision,))


def edit_measure(project, measure, note, after=None):
    score = project.current.score
    measures = list(score.measures)
    positions = {existing.id: i for i, existing in enumerate(measures)}
    if measure.id in positions:
        measures[positions[measure.id]] = measure
    elif after in positions:
        measures.insert(positions[after] + 1, measure)
    else:
        raise ValueError("Choose the measure after which to insert.")
    return commit(project, replace(score, measures=tuple(measures)), note)


def set_repeat(project, repeat, note):
    score = project.current.score
    repeats = tuple(old for old in score.repeats if old.first != repeat.first) + (repeat,)
    return commit(project, replace(score, repeats=repeats), note)


def remove_repeat(project, start, note):
    score = project.current.score
    repeats = tuple(old for old in score.repeats if old.first != start)
    if repeats == score.repeats:
        raise ValueError("The selected measure is not a repeat start.")
    return commit(project, replace(score, repeats=repeats), note)


def _read_score(raw):
    measures = tuple(
        Measure(m["id"], m["label"], tuple(m["meter"]), m["mark"], m["source"],
                tuple(parse_line(m["lines"][voice]) for voice in raw["voices"]))
        for m in raw["measures"]
    )
    repeats = tuple(
        Repeat(r["first"], r["last"], r["passes"],
               tuple(Ending(*ending) for ending in r["endings"]))
        for r in raw["repeats"]
    )
    score = Score(raw["title"], tuple(raw["voices"]), raw["tempo"], measures, repeats)
    validate_score(score)
    return score


def _write_score(score):
    return {
        "title": score.title,
        "voices": score.voices,
        "tempo": score.tempo,
        "measures": [
            {"id": m.id, "label": m.label, "meter": m.meter, "mark": m.mark,
             "source": m.source, "lines": dict(zip(score.voices, map(format_line, m.lines)))}
            for m in score.measures
        ],
        "repeats": [
            {"first": r.first, "last": r.last, "passes": r.passes,
             "endings": [(e.first, e.last) for e in r.endings]}
            for r in score.repeats
        ],
    }


def load_project(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data["format"] != 1:
        raise ValueError("Unsupported ScoreEdition project format.")
    revisions = []
    for raw in data["revisions"]:
        previous = revisions[-1].id if revisions else None
        if not raw["id"] or raw["parent"] != previous or any(r.id == raw["id"] for r in revisions):
            raise ValueError("Invalid revision chain.")
        revisions.append(Revision(raw["id"], previous, raw["note"], _read_score(raw["score"])))
    if not revisions:
        raise ValueError("A project must contain a source revision.")
    releases = tuple(Release(**raw) for raw in data["releases"])
    if len({release.name for release in releases}) != len(releases):
        raise ValueError("Release names must be distinct.")
    project = Project(tuple(revisions), releases)
    for release in releases:
        score = project.revision(release.revision).score
        if not release.name.strip() or release.voice not in score.voices:
            raise ValueError("Release has an invalid name or voice.")
        if type(release.expanded) is not bool or type(release.semitones) is not int or not -24 <= release.semitones <= 24:
            raise ValueError("Release has an invalid projection.")
        voice = score.voices.index(release.voice)
        for measure in score.measures:
            for event in measure.lines[voice]:
                transpose(event, release.semitones)
    return project


def atomic_write(path, text):
    path = Path(path)
    temp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent,
                                prefix=f".{path.name}.", delete=False) as stream:
            temp = Path(stream.name)
            stream.write(text)
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def save_project(project, path):
    data = {
        "format": 1,
        "revisions": [
            {"id": r.id, "parent": r.parent, "note": r.note, "score": _write_score(r.score)}
            for r in project.revisions
        ],
        "releases": [vars(release) for release in project.releases],
    }
    atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


# Bar-splitting editorial operation (see model/split.py). Imported last because
# split.py imports the model dataclasses and commit defined above.
from .split import (  # noqa: E402
    SplitError,
    SplitPlan,
    SplitRequest,
    SplitVoice,
    apply_splits,
    coerce_cut,
    plan_split,
    split_measure,
    split_measures,
    split_score,
)

__all__ = [
    "Measure", "Ending", "Repeat", "Score", "Revision", "Release", "Project",
    "repeat_positions", "validate_score", "commit", "edit_measure", "set_repeat",
    "remove_repeat", "load_project", "atomic_write", "save_project",
    "SplitError", "SplitPlan", "SplitRequest", "SplitVoice",
    "apply_splits", "coerce_cut", "plan_split", "split_score",
    "split_measure", "split_measures",
]
