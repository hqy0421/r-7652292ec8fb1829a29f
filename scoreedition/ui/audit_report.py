"""Show integrity findings for the open score before sharing releases."""

import tkinter as tk
from tkinter import ttk

from ..model.audit import audit_project, audit_summary
from ..outputs.audit_table import audit_summary_table, audit_table
from .report_widgets import Grid, ReportWindow, detail_text, show_detail, subsection


class ProjectAuditWindow(ReportWindow):
    def __init__(self, work):
        super().__init__(work.root, "Project audit", "790x545")
        self.audit = audit_project(work.project)
        self.summary = audit_summary(self.audit)
        line = subsection(self.filters)
        self.errors_only = tk.BooleanVar(self.window)
        ttk.Checkbutton(line, text="Errors only", variable=self.errors_only, command=self.refresh).pack(side="left")
        self.table = Grid(self.body, [
            ("Severity", 80), ("Check", 125), ("Message", 410), ("References", 180),
        ], on_pick=self.details)
        self.text = detail_text(self.body, 4)
        self.action("Save all findings CSV…", self.export)
        self.action("Save audit summary CSV…", self.export_summary)
        self.refresh()

    def refresh(self):
        info = self.summary
        self.headline.set(
            f"{info['revisions']} revisions · {info['releases']} signed editions · "
            f"{info['errors']} errors · {info['warnings']} warnings"
        )
        rows = tuple(finding for finding in self.audit.findings
                     if not self.errors_only.get() or finding.severity == "error")
        self.table.refresh(rows, lambda row: (
            row.severity, row.code, row.message, ", ".join(row.references),
        ))
        self.details(None)

    def details(self, selected):
        if selected:
            display = selected.message
        else:
            info = self.summary
            display = (f"Current revision {info['current_revision']}\n"
                       f"Signed editions using earlier revisions: {info['signed_behind_working']}\n"
                       f"Total sounding duration in signed editions: {info['sounding_beats']} quarter beats")
        show_detail(self.text, display)

    def export(self):
        self.save("score-audit.csv", audit_table(self.audit))

    def export_summary(self):
        self.save("score-audit-summary.csv", audit_summary_table(self.audit))
