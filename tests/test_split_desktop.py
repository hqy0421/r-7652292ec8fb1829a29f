"""Desktop coverage for the Measure → Split measure at beat workflow."""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

try:
    import tkinter as tk
except ImportError:
    tk = None

from scoreedition import model


SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "reed-study.score.json"


@unittest.skipIf(tk is None, "Tkinter is unavailable")
class DesktopSplitWorkflow(unittest.TestCase):
    def setUp(self):
        from scoreedition.ui import Workbench

        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Desktop display unavailable: {exc}")
        self.addCleanup(self.root.destroy)
        self.work = Workbench(self.root, model.load_project(SAMPLE))
        self.root.update()

    def test_split_dialog_splits_selected_first_ending_bar(self):
        # Route index 2 is written bar label "3", the first ending (3/4).
        self.work.move(absolute=2)
        self.assertIn("3. 3", self.work.status.get())
        original_revision = self.work.revision.id

        def split_dialog(parent, title, fields, parse):
            values = dict(fields)
            self.assertIn("Split at beat (quarter beats)", values)
            values["Split at beat (quarter beats)"] = "1"
            values["Correction reason"] = "Split the first ending at the first beat."
            return SimpleNamespace(result=parse(values))

        with patch("scoreedition.ui.Fields", side_effect=split_dialog):
            self.work.split_measure()
        self.root.update()

        self.assertNotEqual(self.work.revision.id, original_revision)
        labels = [m.label for m in self.work.project.current.score.measures]
        self.assertEqual(labels[2:4], ["3a", "3b"])
        # The workspace reselects the left half and redraws without error.
        self.assertEqual(self.work.route[self.work.cursor].measure.label, "3a")
        self.assertIn("3a", self.work.status.get())
        self.assertTrue(self.work.canvas.find_all())
        route_labels = [o.measure.label for o in self.work.route]
        self.assertEqual(route_labels[2:5], ["3a", "3b", "1"])
        self.assertEqual([o.pass_no for o in self.work.route[2:4]], [1, 1])

    def test_split_repeat_body_reselects_the_same_pass(self):
        # Written bar "1" is the shared repeat body: it occurs at performed
        # indices 0 (pass 1) and 3 (pass 2). Splitting it must reopen the
        # second-pass half the editor was looking at.
        self.work.move(absolute=3)
        self.assertEqual(self.work.route[3].measure.label, "1")
        self.assertEqual(self.work.route[3].pass_no, 2)

        def split_dialog(parent, title, fields, parse):
            values = dict(fields)  # default cut 2 on the 4/4 bar, labels 1a/1b
            values["Correction reason"] = "Split the shared repeat body at mid-bar."
            return SimpleNamespace(result=parse(values))

        with patch("scoreedition.ui.Fields", side_effect=split_dialog):
            self.work.split_measure()
        self.root.update()

        route_labels = [o.measure.label for o in self.work.route]
        self.assertEqual(route_labels,
                         ["1a", "1b", "2", "3", "1a", "1b", "2", "4",
                          "5", "6", "5", "6", "7", "8"])
        self.assertEqual(self.work.cursor, 4)
        self.assertEqual(self.work.route[self.work.cursor].measure.label, "1a")
        self.assertEqual(self.work.route[self.work.cursor].pass_no, 2)
        self.assertTrue(self.work.canvas.find_all())

    def test_rejected_cut_keeps_original_workbench(self):
        self.work.move(absolute=0)  # bar "1" (4/4)
        original_id = self.work.project.current.id

        def bad_dialog(parent, title, fields, parse):
            values = dict(fields)
            values["Split at beat (quarter beats)"] = "1/2"
            values["Correction reason"] = "An impossible eighth-point cut."
            return SimpleNamespace(result=parse(values))

        with patch("scoreedition.ui.Fields", side_effect=bad_dialog):
            with self.assertRaises(ValueError):
                self.work.split_measure()
        self.root.update()
        self.assertEqual(self.work.project.current.id, original_id)
        self.assertEqual([m.label for m in self.work.project.current.score.measures][:2],
                         ["1", "2"])
        # The selector still offers the bundled signed edition and it opens.
        self.work.release_list.current(1)
        self.work.release_list.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(self.work.revision.id, "reed-source-01")


if __name__ == "__main__":
    unittest.main()
