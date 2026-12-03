"""Cross-domain project audit used before publishing a rehearsal edition."""

from dataclasses import dataclass
from fractions import Fraction

from . import validate_score
from .comparison import compare_revisions
from ..edition import released_part
from ..edition.proofing import review_part


@dataclass(frozen=True)
class AuditFinding:
    code: str
    severity: str
    message: str
    references: tuple[str, ...]


@dataclass(frozen=True)
class ProjectAudit:
    project_revisions: int
    releases: int
    current_revision: str
    findings: tuple[AuditFinding, ...]
    sounding_beats: Fraction
    signed_behind: int


def audit_project(project):
    findings = []
    try:
        validate_score(project.current.score)
    except ValueError as error:
        findings.append(AuditFinding("invalid-current", "error", str(error), (project.current.id,)))
    seen_names = set()
    behind = 0
    sounding = Fraction()
    for release in project.releases:
        if release.name in seen_names:
            findings.append(AuditFinding("duplicate-release", "error",
                                         f"Release {release.name!r} is duplicated.", (release.name,)))
        seen_names.add(release.name)
        try:
            part = released_part(project, release)
            proof = review_part(part)
            sounding += proof.sounding
            behind += release.revision != project.current.id
            if proof.measures == 0:
                findings.append(AuditFinding("empty-release", "error",
                                             f"Release {release.name!r} has no measures.", (release.name,)))
        except (ValueError, KeyError) as error:
            findings.append(AuditFinding("release-invalid", "error",
                                         f"Release {release.name!r}: {error}", (release.name,)))
    for previous, current in zip(project.revisions, project.revisions[1:]):
        if current.parent != previous.id:
            findings.append(AuditFinding("broken-history", "error",
                                         f"Revision {current.id} does not follow {previous.id}.",
                                         (previous.id, current.id)))
        diff = compare_revisions(previous, current)
        if not diff.rows and previous.score != current.score:
            findings.append(AuditFinding("unreported-change", "warning",
                                         f"Revision {current.id} has a change without measure details.",
                                         (current.id,)))
    findings.sort(key=lambda item: (item.severity != "error", item.code, item.references))
    return ProjectAudit(len(project.revisions), len(project.releases), project.current.id,
                        tuple(findings), sounding, behind)


def audit_summary(audit):
    errors = sum(item.severity == "error" for item in audit.findings)
    warnings = sum(item.severity == "warning" for item in audit.findings)
    return {
        "revisions": audit.project_revisions,
        "releases": audit.releases,
        "current_revision": audit.current_revision,
        "errors": errors,
        "warnings": warnings,
        "sounding_beats": audit.sounding_beats,
        "signed_behind_working": audit.signed_behind,
    }

