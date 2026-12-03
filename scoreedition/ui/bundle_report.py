"""Inspect a rehearsal delivery bundle using the desktop workspace."""

from tkinter import filedialog

from ..edition.bundle_inspection import inspect_bundle
from ..outputs.tables import csv_text
from .report_widgets import Grid, ReportWindow


class BundleReport(ReportWindow):
    def __init__(self, work, path):
        self.rows = inspect_bundle(path)
        super().__init__(work.root, "Inspect rehearsal ZIP")
        self.table = Grid(self.body, [
            ("Edition", 155), ("Revision", 145), ("Member", 245), ("Bytes", 80), ("Result", 140),
        ])
        self.table.refresh(self.rows, lambda row: (
            row.release, row.revision, row.name, row.size, row.status,
        ))
        valid = sum(row.status == "Valid" for row in self.rows)
        self.headline.set(f"{len(self.rows)} bundle files · {valid} checked successfully")
        self.action("Save inspection CSV…", self.export)

    def export(self):
        columns = ("release", "revision", "member", "size_bytes", "status")
        records = ((row.release, row.revision, row.name, row.size, row.status) for row in self.rows)
        self.save("bundle-inspection.csv", csv_text(columns, records))


def pick_bundle(work):
    path = filedialog.askopenfilename(parent=work.root, title="Open rehearsal bundle",
                                      filetypes=[("Rehearsal ZIP", "*.zip")])
    if path:
        return BundleReport(work, path)
