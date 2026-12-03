import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree as ET

try:
    import tkinter as tk
except ImportError:
    tk = None

from scoreedition import model


SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "reed-study.score.json"


@unittest.skipIf(tk is None, "Tkinter is unavailable")
class DesktopWorkflow(unittest.TestCase):
    def setUp(self):
        from scoreedition.ui import Workbench

        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Desktop display unavailable: {exc}")
        self.addCleanup(self.root.destroy)
        self.work = Workbench(self.root, model.load_project(SAMPLE))
        self.root.update()

    def test_correct_publish_and_export_from_desktop(self):
        self.work.move(absolute=5)
        self.assertIn("B′", self.work.status.get())

        def edit_dialog(parent, title, fields, parse):
            values = dict(fields)
            values["Rehearsal mark"] = "Second entry"
            values["Notes · Clarinet"] = "G4:3"
            values["Correction reason"] = "Correct against the synthetic conductor proof."
            return SimpleNamespace(result=parse(values))

        with patch("scoreedition.ui.Fields", side_effect=edit_dialog):
            self.work.edit_measure()
        self.assertIn("Second entry", self.work.status.get())
        self.work.voice.set("Clarinet")
        self.work.shift.set("2")
        self.work.expanded.set(True)

        def publish_dialog(parent, title, fields, parse):
            return SimpleNamespace(result=parse({"Release name": "Clarinet corrected"}))

        with patch("scoreedition.ui.Fields", side_effect=publish_dialog):
            self.work.publish()
        new_revision = self.work.revision.id
        self.assertEqual(self.work.active_release.name, "Clarinet corrected")
        with tempfile.TemporaryDirectory() as directory:
            xml_path = Path(directory) / "part.musicxml"
            html_path = Path(directory) / "part.html"
            with patch("scoreedition.ui.filedialog.asksaveasfilename", side_effect=(xml_path, html_path)):
                self.work.export(False)
                self.work.export(True)
            bar = ET.parse(xml_path).find("./part/measure[6]")
            self.assertEqual(bar.findtext("./direction/direction-type/rehearsal"), "Second entry")
            self.assertEqual(bar.findtext("./note/pitch/step"), "A")
            self.assertIn(new_revision, html_path.read_text(encoding="utf-8"))
        self.work.release_list.current(1)
        self.work.release_list.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.work.move(absolute=5)
        self.assertIn("· B · pass 2", self.work.status.get())
        self.assertEqual(self.work.revision.id, "reed-source-01")

    def test_new_report_windows_render_sample_data(self):
        from scoreedition.ui.audit_report import ProjectAuditWindow
        from scoreedition.ui.balance_report import VoiceBalance
        from scoreedition.ui.editorial_reports import RevisionComparison, SourceConcordance
        from scoreedition.ui.guide_report import RehearsalGuide
        from scoreedition.ui.part_reports import PartProofing, ReleaseLibrary
        from scoreedition.ui.production import DeliveryWindow, SourceCorrectionWindow
        from scoreedition.ui.route_report import RouteInspector

        for report in (
            ProjectAuditWindow, VoiceBalance, RevisionComparison, SourceConcordance,
            RehearsalGuide, PartProofing, ReleaseLibrary, DeliveryWindow,
            SourceCorrectionWindow, RouteInspector,
        ):
            with self.subTest(report=report.__name__):
                window = report(self.work)
                self.root.update()
                self.assertTrue(window.headline.get())
                window.window.destroy()
