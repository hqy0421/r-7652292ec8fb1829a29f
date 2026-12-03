import json
import tempfile
import unittest
import wave
from pathlib import Path

from scoreedition import edition, model, outputs
from scoreedition.edition.delivery import PackagePart, write_package
from scoreedition.edition.bundle_inspection import inspect_bundle
from scoreedition.edition.library import browse_releases, released_inventory
from scoreedition.edition.proofing import review_part
from scoreedition.model.comparison import compare_revisions, filter_rows
from scoreedition.model.concordance import find_locators, make_concordance
from scoreedition.model.corrections import apply_sources, source_proposal
from scoreedition.notation.analysis import line_stats
from scoreedition.outputs.audio import frame_at, write_guide
from scoreedition.outputs.midi import midi_bytes
from scoreedition.playback.guide import prepare_guide
from scoreedition.playback.selection import rehearsal_sections
from scoreedition.edition.routing import describe_route, filter_route

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "reed-study.score.json"


class EditorialReports(unittest.TestCase):
    def setUp(self):
        self.project = model.load_project(SAMPLE)
        self.revision = self.project.current
        self.part = edition.project_part(self.project, self.revision.id, "Clarinet", 2, True)

    def test_concordance_and_route_have_same_performed_order(self):
        rows = make_concordance(self.revision.score)
        route = describe_route(self.revision.score)
        self.assertEqual(len(route), len(self.part.occurrences))
        self.assertEqual([row.ordinal for row in route], list(range(1, len(route) + 1)))
        self.assertEqual([row.measure_id for row in rows], [m.id for m in self.revision.score.measures])
        self.assertTrue(tuple(find_locators(rows, repeated_only=True)))
        self.assertTrue(rehearsal_sections(self.revision.score))
        selected = tuple(filter_route(route, transitions_only=True))
        self.assertTrue(all(row.transition not in {"Start", "Next written bar"} for row in selected))

    def test_revision_correction_and_comparison_keep_history(self):
        measure = self.revision.score.measures[2]
        proposed = source_proposal(self.revision.score, [measure.id], "Reed Study / corrected folio 3")
        changed = apply_sources(self.project, self.revision.id, proposed, "Correct source against the conductor folio")
        diff = compare_revisions(self.project.current, changed.current)
        self.assertEqual(diff.altered, 1)
        self.assertIn("source", diff.rows[0].fields)
        self.assertEqual(filter_rows(diff, query="source")[0].measure_id, measure.id)
        self.assertEqual(changed.current.parent, self.revision.id)

    def test_proofing_and_analysis_find_real_findings(self):
        proof = review_part(self.part, max_leap=1, continuous_beats=2)
        self.assertGreater(len(proof.findings), 0)
        stats = line_stats(self.part.lines)
        self.assertGreater(stats.attacks, 0)
        self.assertGreaterEqual(stats.rests, 0)
        self.assertEqual(proof.measures, len(self.part.lines))

    def test_audio_and_midi_have_exact_guide_duration(self):
        guide = prepare_guide(self.part, start=1, through=min(3, len(self.part.occurrences)), tempo=120, count_in=True)
        self.assertGreater(frame_at(guide.duration), 0)
        midi = midi_bytes(guide, clicks=True)
        self.assertEqual(midi[14:18], b"MTrk")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "guide.wav"
            write_guide(guide, path, True, "triangle")
            with wave.open(str(path), "rb") as stream:
                self.assertEqual(stream.getnframes(), frame_at(guide.duration))

    def test_release_library_and_package_manifest(self):
        published = edition.publish(self.project, self.revision.id, "Clarinet rehearsal", "Clarinet", 2, True)
        rows = released_inventory(published)
        self.assertEqual(rows[-1].release.name, "Clarinet rehearsal")
        self.assertTrue(all(row.behind_working for row in browse_releases(rows, previous_only=True)))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "parts.zip"
            manifest = write_package(published, [PackagePart(published.releases[-1], True, True, True, True)], path)
            self.assertEqual(manifest["releases"][0]["name"], "Clarinet rehearsal")
            observed = inspect_bundle(path)
            self.assertEqual({row.status for row in observed}, {"Valid"})
            self.assertEqual(len(observed), 4)
            with __import__("zipfile").ZipFile(path) as archive:
                names = set(archive.namelist())
                self.assertIn("manifest.json", names)
                self.assertIn("001-clarinet-rehearsal/rehearsal.mid", names)


if __name__ == "__main__":
    unittest.main()
