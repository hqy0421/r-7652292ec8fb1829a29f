import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from xml.etree import ElementTree as ET

from scoreedition import edition, model, notation, outputs, playback


SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "reed-study.score.json"


class Workflows(unittest.TestCase):
    def setUp(self):
        self.project = model.load_project(SAMPLE)

    def test_mixed_meter_and_two_repeat_regions(self):
        route = playback.performed(self.project.current.score)
        self.assertEqual([item.measure.label for item in route],
                         ["1", "2", "3", "1", "2", "4", "5", "6", "5", "6", "7", "8"])
        self.assertEqual([item.pass_no for item in route], [1, 1, 1, 2, 2, 2, 1, 1, 2, 2, None, None])
        self.assertEqual(playback.beat_starts(route), (0, 4, 8, 11, 15, 19, 22, 25, 28, 31, 34, 38))

    def test_correction_and_release_round_trip(self):
        score = self.project.current.score
        corrected = replace(score.measures[3], label="4a", mark="Second ending",
                            source="Folio 1, amended proof", lines=score.measures[3].lines)
        project = model.edit_measure(self.project, corrected, "Confirm re-numbering against the folio.")
        project = edition.publish(project, project.current.id, "Corrected desk", "Clarinet", 2, True)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.score.json"
            model.save_project(project, path)
            reloaded = model.load_project(path)
            self.assertEqual(project, reloaded)
        previous, latest = (edition.released_part(reloaded, release) for release in reloaded.releases)
        self.assertEqual(previous.occurrences[5].measure.mark, "B")
        self.assertEqual(latest.occurrences[5].measure.label, "4a")
        self.assertEqual(latest.occurrences[5].measure.mark, "Second ending")
        self.assertEqual(notation.format_line(previous.lines[5]), "C5:3")
        self.assertEqual(notation.format_line(latest.lines[5]), "C#5:1 B4:2")
        for part in (previous, latest):
            xml = ET.fromstring(outputs.musicxml(part))
            html = outputs.print_html(part)
            self.assertEqual(xml.findtext(".//miscellaneous-field"), part.revision.id)
            self.assertIn(part.revision.id, html)
            self.assertEqual(len(xml.findall("./part/measure")), 12)
            self.assertEqual(html.count("<svg "), 12)
            self.assertFalse(xml.findall(".//repeat"))
            self.assertIn(part.occurrences[5].measure.mark, html)

    def test_written_repeat_and_ending_musicxml(self):
        part = edition.project_part(self.project, self.project.current.id, "Flute")
        xml = ET.fromstring(outputs.musicxml(part))
        self.assertEqual(xml.findtext("./part-list/score-part/part-name"), "Flute")
        bars = xml.findall("./part/measure")
        self.assertEqual(len(bars), 8)
        self.assertEqual(bars[0].find("./barline/repeat").get("direction"), "forward")
        self.assertEqual([e.get("type") for e in bars[2].findall("./barline/ending")], ["start", "stop"])
        self.assertEqual([e.get("number") for e in bars[3].findall("./barline/ending")], ["2", "2"])
        self.assertEqual(bars[5].find("./barline/repeat").get("times"), "2")
        self.assertEqual(bars[4].findtext("./attributes/time/beat-type"), "8")
        self.assertEqual([n.text for n in bars[4].findall("./note/duration")], ["2", "2", "2", "6"])

    def test_invalid_corrections_do_not_advance_revision(self):
        score = self.project.current.score
        bad = replace(score.measures[0], meter=(3, 4))
        with self.assertRaisesRegex(ValueError, "must fill"):
            model.edit_measure(self.project, bad, "Meter")
        with self.assertRaisesRegex(ValueError, "cannot overlap"):
            model.set_repeat(self.project, model.Repeat("a2", "b1", 2, ()), "Overlap")
        self.assertEqual(self.project.current.id, "reed-correction-02")

    def test_inserted_measure_follows_source_repeat_refs(self):
        score = self.project.current.score
        inserted = replace(score.measures[0], id="inserted", label="1bis", mark="")
        revised = model.edit_measure(self.project, inserted, "Recover omitted bar.", after="a1")
        route = playback.performed(revised.current.score)
        self.assertEqual([item.measure.label for item in route[:8]],
                         ["1", "1bis", "2", "3", "1", "1bis", "2", "4"])

    def test_output_writers_and_rest_preservation(self):
        part = edition.project_part(self.project, self.project.current.id, "Flute", -2, True)
        self.assertEqual(part.lines[7][0].pitch, "R")
        with tempfile.TemporaryDirectory() as directory:
            musicxml, html = Path(directory) / "part.musicxml", Path(directory) / "part.html"
            outputs.save_musicxml(part, musicxml)
            outputs.save_print(part, html)
            self.assertIsNotNone(ET.parse(musicxml).find("./part/measure[8]/note/rest"))
            self.assertIn("Performed order", html.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
