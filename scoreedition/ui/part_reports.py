"""Tools for inspecting the selected part and browsing signed releases."""

import tkinter as tk
from tkinter import messagebox, ttk

from ..edition.library import browse_releases, released_inventory
from ..edition.proofing import issue_counts, pick_findings, review_part
from ..notation.analysis import Range
from ..outputs.tables import proof_table, releases_table
from .report_widgets import Grid, ReportWindow, combo, detail_text, search, show_detail, subsection


class PartProofing(ReportWindow):
    def __init__(self, work):
        part = work.active_part()
        super().__init__(work.root, "Part proofing", "890x605")
        self.work = work
        self.part = part
        line = subsection(self.filters)
        self.low = parameter(line, "Lowest note", "", 8)
        self.high = parameter(line, "Highest note", "", 8)
        self.leap = parameter(line, "Leap limit", "12", 5)
        self.phrase = parameter(line, "No-rest beats", "16", 5)
        ttk.Button(line, text="Apply limits", command=self.analyze).pack(side="left")
        line = subsection(self.filters)
        self.kind = combo(line, "Finding", ["All findings"], self.refresh, 19)
        self.query = search(line, self.refresh)
        self.table = Grid(self.body, [
            ("Finding", 130), ("Bar", 65), ("Occurrence", 92), ("Pass", 58),
            ("Quarter beat", 100), ("Pitch", 75), ("Explanation", 285),
        ], on_pick=self.details)
        self.detail = detail_text(self.body, 4)
        self.action("Save selected findings CSV…", self.export)
        self.jump = self.action("Locate in active score", self.jump_to)
        self.analyze()

    def analyze(self):
        try:
            low, high = self.low.get().strip(), self.high.get().strip()
            if bool(low) != bool(high):
                raise ValueError("Enter both pitches for a written register.")
            register = Range(low, high) if low else None
            self.proof = review_part(self.part, register, int(self.leap.get()), int(self.phrase.get()))
        except ValueError as error:
            self.report_error(error)
            return
        counts = issue_counts(self.proof)
        self.kind.configure(values=["All findings", *counts])
        self.kind.current(0)
        self.refresh()

    def refresh(self):
        rows = pick_findings(self.proof, self.kind.get() if self.kind.current() > 0 else None, self.query.get())
        self.table.refresh(rows, lambda finding: (
            finding.code, finding.label, finding.occurrence, finding.pass_no,
            str(finding.beat), finding.pitch, finding.detail,
        ))
        score = self.proof
        central = "–".join(score.central_range) if score.central_range else "no pitched events"
        self.headline.set(f"{score.voice} · {score.revision} · {'performed' if score.expanded else 'written'} order"
                          f" · {score.measures} bars · {central} central range · {len(rows)} findings shown")
        self.details(None)

    def details(self, finding):
        can_locate = finding is not None and self.work.revision.id == self.part.revision.id
        self.jump.configure(state="normal" if can_locate else "disabled")
        if finding:
            details = f"{finding.detail}\nQuarter beats from bar start: {finding.beat}\nMeasure ID: {finding.measure_id}"
        else:
            details = ""
        show_detail(self.detail, details)

    def jump_to(self):
        choice = self.table.picked()
        if not choice or self.work.revision.id != self.part.revision.id:
            return
        if self.part.expanded and self.work.route[choice.occurrence - 1].measure.id == choice.measure_id:
            self.work.move(absolute=choice.occurrence - 1)
            return
        matches = [i for i, item in enumerate(self.work.route) if item.measure.id == choice.measure_id]
        if matches:
            self.work.move(absolute=matches[0])

    def export(self):
        self.save("part-proof.csv", proof_table(self.proof, self.table.rows))


class ReleaseLibrary(ReportWindow):
    def __init__(self, work):
        rows = released_inventory(work.project)
        super().__init__(work.root, "Signed edition library")
        self.work = work
        self.all_rows = rows
        line = subsection(self.filters)
        names = sorted({row.voice for row in rows})
        self.voice = combo(line, "Voice", ["All voices", *names], self.refresh, 17)
        self.previous = tk.BooleanVar(self.window)
        ttk.Checkbutton(line, text="Previous revisions", variable=self.previous, command=self.refresh).pack(side="left")
        self.latest = tk.BooleanVar(self.window)
        ttk.Checkbutton(line, text="Newest per voice", variable=self.latest, command=self.refresh).pack(side="left")
        self.query = search(subsection(self.filters), self.refresh, "Search releases")
        self.table = Grid(self.body, [
            ("Edition", 145), ("Voice", 110), ("Revision", 140), ("Order", 105), ("Shift", 65),
            ("Bars", 65), ("Printed range", 102), ("Changed bars", 100),
        ], on_pick=self.details)
        self.detail = detail_text(self.body, 4)
        self.action("Save inventory CSV…", self.export)
        self.open = self.action("Open selected edition", self.activate)
        self.refresh()

    def refresh(self):
        chosen = self.voice.get() if self.voice.current() > 0 else None
        rows = browse_releases(self.all_rows, self.query.get(), chosen, previous_only=self.previous.get(),
                               latest_by_voice=self.latest.get())
        self.table.refresh(rows, lambda row: (
            row.release.name, row.voice, row.revision, "performed" if row.performed else "written",
            f"{row.shift:+d}", row.measure_count, "–".join(row.print_range or ("—",)),
            row.changed_measures if row.behind_working else 0,
        ))
        self.headline.set(f"{len(rows)} of {len(self.all_rows)} signed editions")
        self.details(None)

    def details(self, row):
        self.open.configure(state="normal" if row else "disabled")
        if row:
            summary = f"{row.title} · {row.sounding_beats} sounding quarter beats\nEditorial note: {row.note}"
        else:
            summary = ""
        show_detail(self.detail, summary)

    def activate(self):
        choice = self.table.picked()
        if not choice:
            return
        for index, release in enumerate(self.work.project.releases, 1):
            if release == choice.release:
                self.work.refresh(reset=True, keep=index)
                return
        messagebox.showinfo("Edition unavailable", "That release is not in the open project.", parent=self.window)

    def export(self):
        self.save("release-inventory.csv", releases_table(self.table.rows))


def parameter(parent, caption, initial, width):
    ttk.Label(parent, text=caption).pack(side="left", padx=(0, 4))
    value = tk.StringVar(parent, value=initial)
    ttk.Entry(parent, textvariable=value, width=width).pack(side="left", padx=(0, 10))
    return value
