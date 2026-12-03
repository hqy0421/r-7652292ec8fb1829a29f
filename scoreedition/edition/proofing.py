"""Proofing exposed to the editor and to rehearsal-part exports."""

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction

from ..notation import midi
from ..notation.analysis import Range, line_stats, quarter_weighted_percentile


@dataclass(frozen=True)
class Finding:
    code: str
    occurrence: int
    measure_id: str
    label: str
    pass_no: int | None
    beat: Fraction
    pitch: str
    detail: str


@dataclass(frozen=True)
class Proof:
    title: str
    revision: str
    voice: str
    expanded: bool
    measures: int
    beats: Fraction
    sounding: Fraction
    low: str | None
    high: str | None
    central_range: tuple[str, str] | None
    findings: tuple[Finding, ...]


def review_part(part, register: Range | None = None, max_leap=12, continuous_beats=16):
    if not 1 <= max_leap <= 48:
        raise ValueError("The leap limit must be between 1 and 48 semitones.")
    if not 1 <= continuous_beats <= 128:
        raise ValueError("The continuous phrase limit must be between 1 and 128 quarter beats.")
    limits = register.limits() if register else None
    stats = line_stats(part.lines)
    findings = []
    last_note = None
    phrase_beats = Fraction()
    warned = False
    for occurrence, events in zip(part.occurrences, part.lines, strict=True):
        beat = Fraction()
        for event in events:
            if event.pitch == "R":
                last_note, phrase_beats, warned = None, Fraction(), False
                beat += event.beats
                continue
            number = midi(event.pitch)
            if limits and not limits[0] <= number <= limits[1]:
                findings.append(finding(
                    "outside range", occurrence, beat, event.pitch,
                    f"Outside the chosen range {register.low}–{register.high}.",
                ))
            if last_note:
                distance = abs(number - last_note[1])
                if distance > max_leap:
                    findings.append(finding(
                        "large leap", occurrence, beat, event.pitch,
                        f"{last_note[0]} to {event.pitch} spans {distance} semitones.",
                    ))
            phrase_beats += event.beats
            if phrase_beats > continuous_beats and not warned:
                findings.append(finding(
                    "long phrase", occurrence, beat, event.pitch,
                    f"More than {continuous_beats} quarter beats without a written rest.",
                ))
                warned = True
            last_note = event.pitch, number
            beat += event.beats
    low = quarter_weighted_percentile(stats.histogram, Fraction(1, 10))
    high = quarter_weighted_percentile(stats.histogram, Fraction(9, 10))
    return Proof(
        title=part.revision.score.title,
        revision=part.revision.id,
        voice=part.voice,
        expanded=part.expanded,
        measures=len(part.lines),
        beats=stats.pitched_beats + stats.rest_beats,
        sounding=stats.pitched_beats,
        low=stats.lowest.pitch if stats.lowest else None,
        high=stats.highest.pitch if stats.highest else None,
        central_range=(low.pitch, high.pitch) if low and high else None,
        findings=tuple(findings),
    )


def finding(code, occurrence, beat, pitch, detail):
    bar = occurrence.measure
    return Finding(code, occurrence.ordinal, bar.id, bar.label, occurrence.pass_no, beat, pitch, detail)


def issue_counts(proof):
    counts = Counter(item.code for item in proof.findings)
    return dict(sorted(counts.items()))


def pick_findings(proof, code=None, phrase=None):
    terms = (phrase or "").casefold().split()
    return tuple(row for row in proof.findings
                 if (not code or row.code == code)
                 and all(term in f"{row.label} {row.pitch} {row.detail}".casefold() for term in terms))
