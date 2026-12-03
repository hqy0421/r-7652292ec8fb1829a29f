"""Inspect the performed route without leaving the score editor."""

import tkinter as tk
from tkinter import ttk

from ..edition.routing import describe_route, filter_route, group_passes
from ..outputs.tables import csv_text
from ..playback.selection import format_clock
from .report_widgets import Grid, ReportWindow, detail_text, search, show_detail, subsection


class RouteInspector(ReportWindow):
    def __init__(self, work):
        super().__init__(work.root, "Performed route")
        self.work = work
        self.revision = work.revision
        self.route = describe_route(self.revision.score)
        self.groups = group_passes(self.route)
        line = subsection(self.filters)
        self.only_jumps = tk.BooleanVar(self.window)
        self.only_marks = tk.BooleanVar(self.window)
        ttk.Checkbutton(line, text="Only jumps and repeat backs", variable=self.only_jumps,
                        command=self.refresh).pack(side="left", padx=7)
        ttk.Checkbutton(line, text="Only rehearsal marks", variable=self.only_marks,
                        command=self.refresh).pack(side="left")
        self.query = search(subsection(self.filters), self.refresh, "Find label, mark or source")
        self.table = Grid(self.body, [
            ("Occurrence", 82), ("Bar", 58), ("Mark", 90), ("Pass", 50), ("Quarter beat", 95),
            ("Time", 95), ("Previous transition", 126), ("Source", 160),
        ], on_pick=self.selected)
        self.text = detail_text(self.body, 4)
        self.action("Save route CSV…", self.export)
        self.jump = self.action("Locate in active score", self.locate)
        self.refresh()

    def refresh(self):
        rows = filter_route(self.route, self.query.get(), self.only_jumps.get(), self.only_marks.get())
        self.table.refresh(rows, lambda row: (
            row.ordinal, row.label, row.mark, row.pass_no, str(row.beat),
            format_clock(row.elapsed), row.transition, row.source,
        ))
        beat_count = sum(row.duration for row in self.route)
        self.headline.set(f"{len(rows)} of {len(self.route)} occurrences · {beat_count} quarter beats · "
                          f"{len(self.groups)} continuous sections")
        self.selected(None)

    def selected(self, row):
        allow = bool(row and self.work.revision.id == self.revision.id)
        self.jump.configure(state="normal" if allow else "disabled")
        if not row:
            show_detail(self.text, "")
            return
        group = next(group for group in self.groups if row in group.rows)
        block = f"Repeat {row.repeat}, pass {row.pass_no}" if row.repeat else "Outside written repeats"
        details = (f"{row.description} · {row.transition}\n{block}\nSection quarter beats "
                   f"{group.first_beat} through {group.through_beat} · Source {row.source}")
        show_detail(self.text, details)

    def locate(self):
        row = self.table.picked()
        if row and self.work.revision.id == self.revision.id:
            self.work.move(absolute=row.ordinal - 1)

    def export(self):
        columns = ("revision", "occurrence", "label", "mark", "repeat", "pass", "quarter_beat",
                   "bar_beats", "start_seconds", "transition", "source")
        rows = ((self.revision.id, row.ordinal, row.label, row.mark, row.repeat, row.pass_no, row.beat,
                 row.duration, f"{float(row.elapsed):.9f}", row.transition, row.source)
                for row in self.table.rows)
        self.save("performed-route.csv", csv_text(columns, rows))
