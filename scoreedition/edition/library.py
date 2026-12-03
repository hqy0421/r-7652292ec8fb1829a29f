"""Summaries and inventories of immutable release entries."""

from dataclasses import dataclass
from fractions import Fraction

from ..model.comparison import compare_revisions
from ..notation.analysis import line_stats
from . import released_part


@dataclass(frozen=True)
class LibraryRow:
    release: object
    title: str
    voice: str
    revision: str
    note: str
    performed: bool
    shift: int
    measure_count: int
    sounding_beats: Fraction
    print_range: tuple[str, str] | None
    behind_working: bool
    changed_measures: int


def released_inventory(project):
    current = project.current
    compared = {}
    rows = []
    for release in project.releases:
        part = released_part(project, release)
        revision = part.revision
        current_revision = revision.id == current.id
        if not current_revision and revision.id not in compared:
            compared[revision.id] = compare_revisions(revision, current)
        difference = compared.get(revision.id)
        stats = line_stats(part.lines)
        pitch_range = (stats.lowest.pitch, stats.highest.pitch) if stats.lowest and stats.highest else None
        rows.append(LibraryRow(
            release=release,
            title=revision.score.title,
            voice=release.voice,
            revision=revision.id,
            note=revision.note,
            performed=release.expanded,
            shift=release.semitones,
            measure_count=len(part.lines),
            sounding_beats=stats.pitched_beats,
            print_range=pitch_range,
            behind_working=not current_revision,
            changed_measures=(difference.altered + difference.new_measures + difference.removed_measures
                              if difference else 0),
        ))
    return tuple(rows)


def browse_releases(rows, query="", voice=None, *, previous_only=False, latest_by_voice=False):
    terms = query.casefold().split()
    seen = set()
    result = []
    for row in reversed(rows):
        if latest_by_voice and row.voice in seen:
            continue
        seen.add(row.voice)
        if voice and row.voice != voice:
            continue
        if previous_only and not row.behind_working:
            continue
        haystack = f"{row.release.name} {row.revision} {row.title} {row.voice} {row.note}".casefold()
        if all(term in haystack for term in terms):
            result.append(row)
    return tuple(result)


def release_choices(project, *, only_voice=None):
    if only_voice is None:
        return tuple(project.releases)
    return tuple(release for release in project.releases if release.voice == only_voice)
