"""Create rehearsal delivery bundles from already signed parts."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

from . import released_part
from ..outputs import musicxml, print_html
from ..outputs.midi import midi_bytes
from ..outputs.tables import cues_table
from ..playback.guide import prepare_guide


@dataclass(frozen=True)
class PackagePart:
    release: object
    musicxml: bool
    print_score: bool
    guide_csv: bool
    midi: bool


def safe_label(name):
    label = re.sub(r"[^a-zA-Z0-9]+", "-", name).strip("-").lower()
    return label[:45].rstrip("-") or "part"


def package_files(project, selection):
    seen = set()
    for number, request in enumerate(selection, 1):
        release = request.release
        if release.name in seen:
            raise ValueError(f"Edition {release.name} was selected twice.")
        if release not in project.releases:
            raise ValueError(f"Edition {release.name} is unavailable.")
        seen.add(release.name)
        part = released_part(project, release)
        base = f"{number:03d}-{safe_label(release.name)}"
        outputs = {}
        if request.musicxml:
            outputs[f"{base}/part.musicxml"] = musicxml(part).encode("utf-8")
        if request.print_score:
            outputs[f"{base}/print.html"] = print_html(part).encode("utf-8")
        if request.guide_csv or request.midi:
            performed_part = (part if part.expanded else as_performed(project, part))
            guide = prepare_guide(performed_part, count_in=True)
            if request.guide_csv:
                outputs[f"{base}/cues.csv"] = cues_table(guide).encode("utf-8-sig")
            if request.midi:
                outputs[f"{base}/rehearsal.mid"] = midi_bytes(guide, clicks=True)
        if not outputs:
            raise ValueError("Choose at least one file type for each edition.")
        yield release, outputs


def as_performed(project, part):
    from . import project_part
    return project_part(project, part.revision.id, part.voice, part.semitones, True)


def write_package(project, selection, destination):
    if not selection:
        raise ValueError("Select one or more signed editions.")
    destination = Path(destination)
    with NamedTemporaryFile(prefix=".scoreedition-", suffix=".zip", dir=destination.parent, delete=False) as file:
        staged = Path(file.name)
    manifest = {"schema": "scoreedition-rehearsal/1", "releases": []}
    try:
        with ZipFile(staged, "w", compression=ZIP_DEFLATED) as archive:
            for release, files in package_files(project, selection):
                inventory = {}
                for name, contents in files.items():
                    archive.writestr(name, contents)
                    inventory[name] = {"bytes": len(contents), "sha256": sha256(contents).hexdigest()}
                manifest["releases"].append({
                    "name": release.name,
                    "revision": release.revision,
                    "voice": release.voice,
                    "semitones": release.semitones,
                    "order": "performed" if release.expanded else "written",
                    "files": inventory,
                })
            archive.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8"))
        staged.replace(destination)
    finally:
        staged.unlink(missing_ok=True)
    return manifest
