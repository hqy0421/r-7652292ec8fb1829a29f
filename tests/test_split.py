"""Acceptance tests for splitting a written bar at a shared beat point.

Covers the editorial brief:
* a four-beat bar split mid-bar with one voice changing at the cut and another
  note crossing it; every part breaks on the same beat and the crossed note
  is tied and performed once;
* a bar that only occurs in the first repeat ending becomes two bars that both
  stay in that first pass;
* an unsplittable cut fails atomically and previously signed parts still open;
* a publisher batch splits several mis-marked bars in one revision while proof
  references stay traceable to the original publication position;
* split scores feed the daily rehearsal outputs (MIDI, WAV, MusicXML, bundles).
"""

import tempfile
import unittest
import wave
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree as ET

from scoreedition import edition, model, outputs
from scoreedition.edition.bundle_inspection import inspect_bundle
from scoreedition.edition.delivery import PackagePart, write_package
from scoreedition.model.concordance import make_concordance
from scoreedition.notation import coalesce_ties, format_line, parse_line
from scoreedition.outputs.audio import frame_at, write_guide
from scoreedition.outputs.midi import midi_bytes, timed_events
from scoreedition.playback import performed
from scoreedition.playback.guide import prepare_guide

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "reed-study.score.json"


def note_events(guide):
    """Return ``(on_times, off_times)`` keyed by MIDI pitch from raw MIDI events."""
    ons, offs = {}, {}
    for when, _order, data in timed_events(guide, program=0, level=80, clicks=False):
        if len(data) == 3:
            status, pitch, velocity = data
            if status == 0x90 and velocity > 0:
                ons.setdefault(pitch, []).append(when)
            elif status == 0x80:
                offs.setdefault(pitch, []).append(when)
    return ons, offs


class SplitCore(unittest.TestCase):
    def setUp(self):
        self.project = model.load_project(SAMPLE)

    def test_tie_tokens_round_trip_and_coalesce(self):
        events = parse_line("D3:2~ D3:2 C4:1~ C4:1~ C4:2")
        self.assertEqual(format_line(events), "D3:2~ D3:2 C4:1~ C4:1~ C4:2")
        merged = coalesce_ties(events)
        self.assertEqual([(event.pitch, event.beats, event.tie) for event in merged],
                         [("D3", Fraction(4), False), ("C4", Fraction(4), False)])

    def test_four_beat_bar_splits_at_same_beat_with_single_sounding_crossed_note(self):
        updated = model.split_measure(
            self.project, "a1", 2, "Split the four-beat bar at its midpoint for the press trial.")
        score = updated.current.score
        self.assertEqual([m.label for m in score.measures],
                         ["1a", "1b", "2", "3", "4", "5", "6", "7", "8"])
        left, right = score.measures[0], score.measures[1]
        self.assertEqual(left.meter, (2, 4))
        self.assertEqual(right.meter, (2, 4))
        # Publication provenance is copied to both halves; the rehearsal mark
        # stays at the beginning of the original bar.
        self.assertEqual(left.source, "f. 1, system 1")
        self.assertEqual(right.source, "f. 1, system 1")
        self.assertEqual(left.mark, "A")
        self.assertEqual(right.mark, "")

        by_voice = {voice: (left.lines[i], right.lines[i])
                    for i, voice in enumerate(score.voices)}
        flute_l, flute_r = by_voice["Flute"]
        clar_l, clar_r = by_voice["Clarinet"]
        bass_l, bass_r = by_voice["Bassoon"]
        # Voices that change exactly at the cut are re-barred without a tie.
        self.assertEqual(format_line(flute_l), "D5:1 E5:1")
        self.assertEqual(format_line(flute_r), "F5:1 A5:1")
        self.assertEqual(format_line(clar_l), "A4:2")
        self.assertEqual(format_line(clar_r), "F4:2")
        # The Bassoon whole note crosses the cut: tied halves, one pitch.
        self.assertEqual(format_line(bass_l), "D3:2~")
        self.assertEqual(format_line(bass_r), "D3:2")
        self.assertTrue(bass_l[0].tie and bass_l[0].pitch == "D3" and bass_l[0].beats == 2)
        self.assertFalse(bass_r[0].tie)
        self.assertEqual((bass_r[0].pitch, bass_r[0].beats), ("D3", 2))

        route = performed(score)
        self.assertEqual([o.measure.label for o in route],
                         ["1a", "1b", "2", "3", "1a", "1b", "2", "4",
                          "5", "6", "5", "6", "7", "8"])
        self.assertEqual([o.pass_no for o in route],
                         [1, 1, 1, 1, 2, 2, 2, 2, 1, 1, 2, 2, None, None])

        # Every voice part breaks on the same two written measures and keeps
        # the same total performed duration.
        parts = {voice: edition.project_part(updated, updated.current.id, voice, 0, True)
                 for voice in score.voices}
        ids_per_part = {voice: [o.measure.id for o in part.occurrences]
                        for voice, part in parts.items()}
        self.assertEqual(len({tuple(ids) for ids in ids_per_part.values()}), 1)
        for part in parts.values():
            total = sum(model.bar_beats(o.measure.meter) for o in part.occurrences)
            self.assertEqual(total, Fraction(42))
            self.assertEqual(len(part.occurrences), 14)

        # The crossed Bassoon note is one MIDI note spanning the full 4 beats.
        bass = parts["Bassoon"]
        guide = prepare_guide(bass, start=1, through=4, tempo=120)
        ons, offs = note_events(guide)
        self.assertEqual(ons[50][0], 0)          # D3 attack at the bar start
        self.assertEqual(offs[50][0], 1920)     # 4 quarter beats * 480 ticks
        self.assertNotIn(960, ons[50])          # no re-attack at the split

        # MusicXML carries the tie across the two new bars.
        xml = ET.fromstring(outputs.musicxml(bass))
        bars = xml.findall("./part/measure")
        self.assertEqual(len(bars), 14)
        self.assertEqual([t.get("type") for t in bars[0].findall("./note/tie")], ["start"])
        self.assertEqual([t.get("type") for t in bars[1].findall("./note/tie")], ["stop"])
        self.assertEqual(bars[0].find(".//notations/tied").get("type"), "start")
        self.assertEqual(bars[1].find(".//notations/tied").get("type"), "stop")
        self.assertEqual(bars[0].findtext("./note/duration"), "8")
        self.assertEqual(bars[1].findtext("./note/duration"), "8")

        # Print HTML draws the tie arcs and one SVG per performed bar.
        html = outputs.print_html(bass)
        self.assertEqual(html.count("<svg "), 14)
        self.assertIn("<path", html)

        # The rehearsal WAV has the exact guide frame count.
        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "split-guide.wav"
            write_guide(guide, wav_path, False, "triangle")
            with wave.open(str(wav_path), "rb") as stream:
                self.assertEqual(stream.getnframes(), frame_at(guide.duration))

    def test_first_ending_bar_halves_only_appear_in_first_pass(self):
        updated = model.split_measure(
            self.project, "a3", Fraction(1), "Split the first-ending bar into two halves.")
        score = updated.current.score
        self.assertEqual([m.label for m in score.measures],
                         ["1", "2", "3a", "3b", "4", "5", "6", "7", "8"])
        first_half, second_half = score.measures[2], score.measures[3]
        self.assertEqual(first_half.meter, (1, 4))
        self.assertEqual(second_half.meter, (2, 4))
        self.assertEqual(first_half.source, second_half.source, "f. 1, system 2")
        self.assertEqual(format_line(first_half.lines[0]), "F5:1~")
        self.assertEqual(format_line(second_half.lines[0]), "F5:2")

        repeat = next(r for r in score.repeats if r.first == "a1")
        self.assertEqual([(e.first, e.last) for e in repeat.endings],
                         [(first_half.id, second_half.id), ("a4", "a4")])

        route = performed(score)
        self.assertEqual([o.measure.label for o in route],
                         ["1", "2", "3a", "3b", "1", "2", "4",
                          "5", "6", "5", "6", "7", "8"])
        half_occurrences = [o for o in route if o.measure.id in {first_half.id, second_half.id}]
        self.assertEqual(len(half_occurrences), 2)
        self.assertTrue(all(o.pass_no == 1 and o.repeat_start == "a1" for o in half_occurrences))

        # Concordance still traces both halves to the original publication spot.
        rows = make_concordance(score)
        at_source = [row for row in rows if row.source == "f. 1, system 2"]
        self.assertEqual({row.label for row in at_source}, {"3a", "3b", "4"})
        by_label = {row.label: row for row in at_source}
        self.assertEqual(by_label["3a"].played, (3,))
        self.assertEqual(by_label["3b"].played, (4,))

        # Native project round-trip preserves the tie markers and revision chain.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "split.score.json"
            model.save_project(updated, path)
            reloaded = model.load_project(path)
            self.assertEqual(reloaded, updated)
            reloaded_route = performed(reloaded.current.score)
            self.assertEqual([o.measure.label for o in reloaded_route],
                             [o.measure.label for o in route])

        # Written-order MusicXML keeps the first ending spanning both halves.
        part = edition.project_part(updated, updated.current.id, "Flute")
        xml = ET.fromstring(outputs.musicxml(part))
        bars = xml.findall("./part/measure")
        self.assertEqual(len(bars), 9)
        first_endings = bars[2].findall("./barline/ending")
        self.assertEqual([(e.get("type"), e.get("number")) for e in first_endings],
                         [("start", "1")])
        second_half_endings = bars[3].findall("./barline/ending")
        self.assertEqual([(e.get("type"), e.get("number")) for e in second_half_endings],
                         [("stop", "1")])
        final_endings = bars[4].findall("./barline/ending")
        self.assertEqual([(e.get("type"), e.get("number")) for e in final_endings],
                         [("start", "2"), ("discontinue", "2")])


class SplitFailureAndHistory(unittest.TestCase):
    def setUp(self):
        self.project = model.load_project(SAMPLE)

    def test_unsplittable_cut_rejects_whole_operation(self):
        # At beat 1/2 the Bassoon whole note (D3:4) would fragment into 1/2
        # and 7/2, and 7/2 is not a supported written duration.
        with self.assertRaises(model.SplitError) as context:
            model.split_measure(self.project, "a1", Fraction(1, 2), "Try an impossible cut.")
        self.assertIn("Bassoon", str(context.exception))
        self.assertIn("7/2", str(context.exception))

        # No revision was created and the working score is the original one.
        self.assertEqual(self.project.current.id, "reed-correction-02")
        self.assertEqual(len(self.project.revisions), 2)

        # Out-of-range and malformed cuts are rejected too.
        with self.assertRaises(ValueError):
            model.split_measure(self.project, "a1", 9, "Outside bar.")
        with self.assertRaises(ValueError):
            model.split_measure(self.project, "a1", 0, "At the start.")
        with self.assertRaises(ValueError):
            model.split_measure(self.project, "missing", 1, "Unknown bar.")

    def test_failed_save_leaves_working_score_and_signed_parts_open(self):
        with self.assertRaises(ValueError):
            model.split_measure(self.project, "a1", Fraction(1, 2), "Rejected cut.")

        # The bundled signed edition is pinned to the earlier revision and
        # still opens with its original route, notes and export.
        release = self.project.releases[0]
        self.assertEqual(release.name, "Clarinet desk proof")
        part = edition.released_part(self.project, release)
        self.assertEqual(part.revision.id, "reed-source-01")
        self.assertEqual(len(part.occurrences), 12)
        self.assertEqual(format_line(part.lines[5]), "C5:3")
        xml = ET.fromstring(outputs.musicxml(part))
        self.assertEqual(len(xml.findall("./part/measure")), 12)
        html = outputs.print_html(part)
        self.assertIn("reed-source-01", html)

        # The editor can continue from the untouched working score and apply a
        # valid split afterwards.
        continued = model.split_measure(
            self.project, "a3", 1, "Retry the first-ending split at a valid beat.")
        self.assertEqual(continued.current.parent, "reed-correction-02")
        self.assertEqual(len(continued.revisions), 3)
        self.assertEqual([m.label for m in continued.current.score.measures][2:4], ["3a", "3b"])

        # Saving the untouched-then-extended project keeps the signed release.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "project.score.json"
            model.save_project(continued, path)
            reloaded = model.load_project(path)
            self.assertEqual(len(reloaded.releases), 1)
            reopened = edition.released_part(reloaded, reloaded.releases[0])
            self.assertEqual(len(reopened.occurrences), 12)

    def test_line_splitter_reports_unsupported_fragments(self):
        from scoreedition.model.split import split_line
        events = parse_line("C5:1/4 D5:1/2 E5:2 R:1 R:1/4")
        with self.assertRaisesRegex(model.SplitError, "5/4"):
            split_line(events, Fraction(2), "Test Voice", "9")


class PublisherBatch(unittest.TestCase):
    def setUp(self):
        self.project = model.load_project(SAMPLE)

    def test_batch_splits_marked_bars_in_one_revision_and_traces_sources(self):
        requests = [model.SplitRequest("a3", 1), model.SplitRequest("c2", 2)]
        batch = model.split_measures(
            self.project, requests, "Publisher batch: split the customer-marked bars.")
        self.assertEqual(len(batch.revisions), 3)  # source + correction + batch
        self.assertEqual(batch.current.parent, "reed-correction-02")
        labels = [m.label for m in batch.current.score.measures]
        self.assertEqual(labels,
                         ["1", "2", "3a", "3b", "4", "5", "6", "7", "8a", "8b"])
        tail_left, tail_right = batch.current.score.measures[-2:]
        self.assertEqual((tail_left.label, tail_right.label), ("8a", "8b"))
        self.assertEqual((tail_left.meter, tail_right.meter), ((2, 4), (2, 4)))
        self.assertEqual(tail_left.source, "f. 2, system 2")
        self.assertEqual(tail_right.source, "f. 2, system 2")

        route = performed(batch.current.score)
        self.assertEqual([o.measure.label for o in route][-3:], ["7", "8a", "8b"])
        self.assertIsNone(route[-1].pass_no)

        rows = make_concordance(batch.current.score)
        folio_two = {row.label for row in rows if row.source == "f. 2, system 2"}
        self.assertEqual(folio_two, {"7", "8a", "8b"})

    def test_batch_is_atomic_when_one_bar_cannot_split(self):
        requests = [model.SplitRequest("a3", 1),
                    model.SplitRequest("a1", Fraction(1, 2))]
        with self.assertRaises(model.SplitError):
            model.split_measures(self.project, requests, "Mixed batch with one bad cut.")
        self.assertEqual(len(self.project.revisions), 2)
        self.assertEqual(self.project.current.id, "reed-correction-02")
        self.assertNotIn("3a", [m.label for m in self.project.current.score.measures])

    def test_consecutive_splits_across_revisions_feed_daily_rehearsal(self):
        first = model.split_measure(self.project, "a3", 1, "Publisher pass: split bar 3.")
        second = model.split_measure(first, "c1", 2, "Publisher pass: split bar 7.")
        self.assertEqual(len(second.revisions), 4)
        labels = [m.label for m in second.current.score.measures]
        self.assertIn("3a", labels)
        self.assertIn("3b", labels)
        self.assertIn("7a", labels)
        self.assertIn("7b", labels)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "daily.score.json"
            model.save_project(second, path)
            reloaded = model.load_project(path)
            self.assertEqual(reloaded, second)

        # The rehearsal group's new-score audition works end to end.
        part = edition.project_part(second, second.current.id, "Clarinet", 0, True)
        guide = prepare_guide(part, tempo=100, count_in=True)
        midi = midi_bytes(guide, clicks=True)
        self.assertEqual(midi[14:18], b"MTrk")
        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "daily.wav"
            write_guide(guide, wav_path, True, "reed")
            with wave.open(str(wav_path), "rb") as stream:
                self.assertEqual(stream.getnframes(), frame_at(guide.duration))

        published = edition.publish(second, second.current.id, "Daily rehearsal new split",
                                    "Clarinet", 0, True)
        with tempfile.TemporaryDirectory() as directory:
            zip_path = Path(directory) / "daily-bundle.zip"
            manifest = write_package(
                published, [PackagePart(published.releases[-1], True, True, True, True)], zip_path)
            self.assertEqual(manifest["releases"][0]["name"], "Daily rehearsal new split")
            observed = inspect_bundle(zip_path)
            self.assertEqual({row.status for row in observed}, {"Valid"})
            self.assertEqual(len(observed), 4)


if __name__ == "__main__":
    unittest.main()
