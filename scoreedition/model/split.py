"""Split one written bar into two bars at a shared beat point.

Every voice line is cut at the same quarter-note offset so the extracted parts
(分谱) break on the same beat. Events ending at the cut stay in the left half,
events starting at the cut begin the right half, and a note crossing the cut
is re-notated as two fragments joined by a tie. Playback coalesces the tied
fragments, so the crossed note is attacked and sustained only once.

Repeat regions and alternate endings are rewritten together with the split:
a bar that was performed only in the first ending becomes two bars that both
belong to that same first pass. The transformation is a single immutable
revision; an invalid cut raises before any project state changes.
"""

from dataclasses import dataclass, replace
from fractions import Fraction
from uuid import uuid4

from ..notation import DURATIONS, bar_beats
from . import Ending, Measure, Repeat, commit


class SplitError(ValueError):
    """The bar cannot be divided at the requested beat with the supported notation."""


@dataclass(frozen=True)
class SplitRequest:
    measure_id: str
    cut: object  # Fraction, int or parseable beat string, in quarter beats
    left_label: str | None = None
    right_label: str | None = None


@dataclass(frozen=True)
class SplitVoice:
    voice: str
    left: tuple
    right: tuple
    tied_pitch: str | None


@dataclass(frozen=True)
class SplitPlan:
    original: Measure
    cut: Fraction
    left: Measure
    right: Measure
    voices: tuple[SplitVoice, ...]


def coerce_cut(cut, length):
    """Normalize a beat offset and require it to lie strictly inside the bar."""
    if isinstance(cut, bool):
        raise SplitError("The split point must be a number of quarter beats.")
    if isinstance(cut, Fraction):
        value = cut
    elif isinstance(cut, int):
        value = Fraction(cut)
    elif isinstance(cut, str):
        try:
            value = Fraction(cut.strip())
        except (ValueError, ZeroDivisionError) as exc:
            raise SplitError(f"Invalid split beat {cut!r}; use a beat such as 1, 2 or 1/2.") from exc
    else:
        try:
            value = Fraction(cut)
        except (ValueError, ZeroDivisionError, TypeError) as exc:
            raise SplitError(f"Invalid split beat {cut!r}.") from exc
    if not 0 < value < length:
        raise SplitError(
            f"Split point {value} is outside the bar (the bar lasts {length} quarter beats); "
            "choose a beat between its start and end.")
    return value


def half_meter(meter, beats):
    """Meter whose bar length equals ``beats`` quarter notes.

    The original beat unit is preferred; if the fragment only notates on a
    finer grid (for example an eighth-half of a one-quarter bar), a smaller
    beat unit is chosen.
    """
    _numerator, denominator = meter
    candidates = []
    for unit in (denominator, 8, 16, 4, 2):
        if unit not in candidates:
            candidates.append(unit)
    for unit in candidates:
        count = Fraction(beats) * unit / 4
        if count.denominator == 1 and 1 <= count.numerator <= 16:
            return count.numerator, unit
    raise SplitError(
        f"Cannot notate a {beats}-quarter-beat half of meter {meter[0]}/{denominator} "
        "with a supported meter.")


def split_line(events, cut, voice, label):
    """Cut one monophonic line at ``cut`` quarter beats.

    Returns ``(left_events, right_events)``. A crossing pitched event becomes a
    tied pair (the left fragment carries the tie-out marker); crossing rests
    are simply divided. Raises :class:`SplitError` when a fragment would use a
    duration outside the notation's supported value set.
    """
    left, right = [], []
    position = Fraction()
    for event in events:
        start = position
        end = position + event.beats
        if end <= cut:
            left.append(event)
        elif start >= cut:
            right.append(event)
        else:
            left_beats = cut - start
            right_beats = end - cut
            if left_beats not in DURATIONS or right_beats not in DURATIONS:
                raise SplitError(
                    f"Measure {label}, voice {voice}: the cut at beat {cut} crosses "
                    f"{event.pitch}:{event.beats} and would leave fragment lengths "
                    f"{left_beats} and {right_beats}; choose a beat where both halves "
                    "use supported note values.")
            tied = event.pitch != "R"
            left.append(replace(event, beats=left_beats, tie=tied))
            right.append(replace(event, beats=right_beats))
        position = end
    total = sum(event.beats for event in events)
    if sum(event.beats for event in left) != cut:
        raise SplitError(f"Measure {label}, voice {voice}: the left half does not fill the cut.")
    if sum(event.beats for event in right) != total - cut:
        raise SplitError(f"Measure {label}, voice {voice}: the right half does not fill the bar remainder.")
    return tuple(left), tuple(right)


def build_halves(measure, voices, cut, left_label, right_label, taken_labels):
    """Construct the two replacement measures for one original measure."""
    length = bar_beats(measure.meter)
    cut = coerce_cut(cut, length)
    left_label = (left_label or f"{measure.label}a").strip()
    right_label = (right_label or f"{measure.label}b").strip()
    if not left_label or not right_label:
        raise SplitError("Both split halves need a nonempty label.")
    if left_label == right_label:
        raise SplitError("The two split halves must have distinct labels.")
    for label in (left_label, right_label):
        if ":" in label or "," in label:
            raise SplitError("Measure labels cannot contain repeat-range separators (: or ,).")
        if label in taken_labels:
            raise SplitError(f"Label {label!r} is already used by another measure; choose distinct half labels.")

    left_lines, right_lines, voice_views = [], [], []
    for voice, line in zip(voices, measure.lines, strict=True):
        left_events, right_events = split_line(line, cut, voice, measure.label)
        left_lines.append(left_events)
        right_lines.append(right_events)
        tied_pitch = next((event.pitch for event in left_events if event.tie), None)
        voice_views.append(SplitVoice(voice, left_events, right_events, tied_pitch))

    left_meter = half_meter(measure.meter, cut)
    right_meter = half_meter(measure.meter, length - cut)
    # The rehearsal mark stays with the beginning of the original bar; the
    # second half is the continuation and carries no new mark.
    left = Measure(uuid4().hex[:12], left_label, left_meter, measure.mark,
                   measure.source, tuple(left_lines))
    right = Measure(uuid4().hex[:12], right_label, right_meter, "",
                    measure.source, tuple(right_lines))
    return SplitPlan(measure, cut, left, right, tuple(voice_views))


def plan_split(score, measure_id, cut, left_label=None, right_label=None):
    """Return the full split plan without committing a revision."""
    measure_id = _measure_id(measure_id)
    measure = next((item for item in score.measures if item.id == measure_id), None)
    if measure is None:
        raise SplitError(f"Unknown measure {measure_id}.")
    taken = {item.label for item in score.measures if item.id != measure.id}
    return build_halves(measure, score.voices, cut, left_label, right_label, taken)


def rewrite_repeats(repeats, remap):
    """Point repeat ranges at the halves after a split.

    A split id used as a range start maps to the left half; used as a range
    end it maps to the right half, so an ending consisting of one bar becomes
    an inclusive range covering both halves.
    """
    rewritten = []
    for repeat in repeats:
        first = remap.get(repeat.first, (repeat.first, repeat.first))[0]
        last = remap.get(repeat.last, (repeat.last, repeat.last))[1]
        endings = tuple(
            Ending(
                remap.get(ending.first, (ending.first, ending.first))[0],
                remap.get(ending.last, (ending.last, ending.last))[1],
            )
            for ending in repeat.endings
        )
        rewritten.append(Repeat(first, last, repeat.passes, endings))
    return tuple(rewritten)


def _measure_id(value):
    """Accept either a measure id string or a :class:`Measure` instance."""
    if isinstance(value, Measure):
        return value.id
    return value


def normalize_requests(requests):
    normalized = []
    seen = set()
    for request in requests:
        if isinstance(request, SplitRequest):
            measure_id, cut = _measure_id(request.measure_id), request.cut
            left_label, right_label = request.left_label, request.right_label
        else:
            try:
                measure_id, cut = _measure_id(request[0]), request[1]
            except (IndexError, TypeError) as exc:
                raise SplitError("Each split request needs a measure id and a beat point.") from exc
            left_label = request[2] if len(request) > 2 else None
            right_label = request[3] if len(request) > 3 else None
        if measure_id in seen:
            raise SplitError("Each measure can only be split once in a single batch.")
        seen.add(measure_id)
        normalized.append(SplitRequest(measure_id, cut, left_label, right_label))
    if not normalized:
        raise SplitError("Choose at least one measure to split.")
    return tuple(normalized)


def split_score(score, requests):
    """Return a new score with every requested split applied atomically."""
    requests = normalize_requests(requests)
    measures = list(score.measures)
    labels = {measure.label for measure in measures}
    remap = {}
    for request in requests:
        index = next((i for i, measure in enumerate(measures)
                      if measure.id == request.measure_id), None)
        if index is None:
            raise SplitError(f"A selected measure is missing from the manuscript: {request.measure_id}.")
        original = measures[index]
        labels.discard(original.label)
        plan = build_halves(original, score.voices, request.cut,
                           request.left_label, request.right_label, labels)
        measures[index:index + 1] = [plan.left, plan.right]
        labels.add(plan.left.label)
        labels.add(plan.right.label)
        remap[original.id] = (plan.left.id, plan.right.id)
    repeats = rewrite_repeats(score.repeats, remap)
    return replace(score, measures=tuple(measures), repeats=repeats)


def split_measures(project, requests, note, *, expected_revision=None):
    """Apply a batch of splits as one new revision.

    All requests are validated against the same starting score; if any voice
    cannot be split at its chosen beat, no revision is created and the
    project (and every signed release on older revisions) stays usable.
    """
    current = project.current
    if expected_revision is not None and current.id != expected_revision:
        raise SplitError("The working score changed while the split was open. Reload and review it.")
    candidate = split_score(current.score, requests)
    return commit(project, candidate, note)


def split_measure(project, measure_id, cut, note, *, left_label=None, right_label=None,
                  expected_revision=None):
    """Split one measure at ``cut`` quarter beats and commit one revision."""
    return split_measures(
        project,
        [SplitRequest(_measure_id(measure_id), cut, left_label, right_label)],
        note,
        expected_revision=expected_revision,
    )


def apply_splits(project, expected_revision, requests, reason):
    """Batch-split with the same signature shape as :func:`apply_sources`.

    ``expected_revision`` is the revision id the editor was opened on; a
    mismatch raises :class:`SplitError` before anything is committed.
    """
    return split_measures(project, requests, reason, expected_revision=expected_revision)
