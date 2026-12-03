"""Read and check a signed bundle before it is passed to the ensemble."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import PurePosixPath
from zipfile import BadZipFile, ZipFile


@dataclass(frozen=True)
class BundleEntry:
    release: str
    revision: str
    name: str
    size: int
    status: str


def inspect_bundle(path):
    try:
        with ZipFile(path) as archive:
            return inspect_members(archive)
    except (BadZipFile, KeyError, TypeError, UnicodeDecodeError, RuntimeError) as error:
        raise ValueError("The selected file is not a readable ScoreEdition rehearsal bundle.") from error


def inspect_members(archive):
    members = archive.namelist()
    if len(members) != len(set(members)):
        raise ValueError("Several archive members share the same name.")
    manifest = archive.getinfo("manifest.json")
    if manifest.file_size > 2_000_000:
        raise ValueError("The bundle manifest exceeds 2 MB.")
    data = json.loads(archive.read(manifest))
    if not isinstance(data, dict) or data.get("schema") != "scoreedition-rehearsal/1":
        raise ValueError("This is not a supported rehearsal bundle.")
    releases = data["releases"]
    if not isinstance(releases, list) or not releases:
        raise ValueError("There are no signed editions in the manifest.")
    indexed = {"manifest.json"}
    rows = []
    for release in releases:
        for name, details in release["files"].items():
            if not portable_member(name) or name in indexed:
                raise ValueError(f"Invalid or repeated manifest entry {name!r}.")
            indexed.add(name)
            size = details["bytes"]
            checksum = details["sha256"]
            actual, status = check_member(archive, name, size, checksum)
            rows.append(BundleEntry(release["name"], release["revision"], name, actual, status))
    for name in members:
        if name not in indexed:
            rows.append(BundleEntry("", "", name, archive.getinfo(name).file_size, "Unlisted"))
    return tuple(rows)


def portable_member(value):
    path = PurePosixPath(value)
    return (len(path.parts) >= 2 and not path.is_absolute() and ".." not in path.parts
            and path.as_posix() == value and not any(c in value for c in "\\:"))


def check_member(archive, name, size, checksum):
    try:
        information = archive.getinfo(name)
    except KeyError:
        return 0, "Missing"
    actual_size = information.file_size
    if size != actual_size:
        return actual_size, "Wrong size"
    if actual_size > 64 * 1024 * 1024:
        return actual_size, "Skipped: over 64 MB"
    digest = sha256()
    with archive.open(information) as contents:
        for chunk in iter(lambda: contents.read(65536), b""):
            digest.update(chunk)
    return actual_size, "Valid" if digest.hexdigest() == checksum else "Different contents"
