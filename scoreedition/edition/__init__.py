"""Release creation and the revision-bound part projection."""

from dataclasses import dataclass, replace

from ..model import Release, Revision
from ..notation import transpose
from ..playback import performed, written


@dataclass(frozen=True)
class Part:
    revision: Revision
    voice: str
    semitones: int
    expanded: bool
    occurrences: tuple
    lines: tuple


def project_part(project, revision_id, voice, semitones=0, expanded=False):
    revision = project.revision(revision_id)
    if voice not in revision.score.voices:
        raise ValueError("Select a voice from the chosen revision.")
    if not -24 <= semitones <= 24:
        raise ValueError("Transposition must be between -24 and +24 semitones.")
    index = revision.score.voices.index(voice)
    occurrences = performed(revision.score) if expanded else written(revision.score)
    lines = tuple(tuple(transpose(e, semitones) for e in item.measure.lines[index])
                  for item in occurrences)
    return Part(revision, voice, semitones, expanded, occurrences, lines)


def publish(project, revision_id, name, voice, semitones, expanded):
    name = name.strip()
    if not name or any(release.name == name for release in project.releases):
        raise ValueError("Enter a distinct release name.")
    project_part(project, revision_id, voice, semitones, expanded)
    release = Release(name, revision_id, voice, semitones, expanded)
    return replace(project, releases=project.releases + (release,))


def released_part(project, release):
    return project_part(project, release.revision, release.voice, release.semitones, release.expanded)
