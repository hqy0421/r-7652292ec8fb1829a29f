"""Apply grouped corrections and build signed rehearsal bundles."""

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ..edition.delivery import PackagePart, write_package
from ..model.concordance import find_locators, make_concordance
from ..model.corrections import HeaderCorrection, apply_header, apply_sources, source_proposal
from .report_widgets import Grid, ReportWindow, detail_text, search, show_detail, subsection


class SourceCorrectionWindow(ReportWindow):
    def __init__(self, work):
        super().__init__(work.root, "Correct manuscript references")
        self.work = work
        self.project = work.project
        self.revision = work.project.current
        self.locators = make_concordance(self.revision.score)
        self.selection = set()
        line = subsection(self.filters)
        self.query = search(line, self.refresh, "Search labels or sources")
        line = subsection(self.filters)
        self.reference = value_entry(line, "New source reference")
        line = subsection(self.filters)
        self.reason = value_entry(line, "Editorial reason")
        self.table = Grid(self.body, [
            ("Selected", 82), ("Label", 80), ("Old reference", 235),
            ("Mark", 120), ("Performed positions", 130),
        ])
        self.table.tree.configure(selectmode="extended", height=10)
        self.preview = detail_text(self.body, 5)
        self.action("Apply to working score", self.apply)
        self.action("Preview", self.show_changes)
        self.action("Remove highlighted", lambda: self.select_rows(False))
        self.action("Add highlighted", lambda: self.select_rows(True))
        self.refresh()

    def refresh(self):
        rows = tuple(find_locators(self.locators, self.query.get()))
        self.table.refresh(rows, lambda row: (
            "Yes" if row.measure_id in self.selection else "No",
            row.label, row.source, row.mark, ", ".join(map(str, row.played)),
        ))
        self.headline.set(f"{len(self.selection)} bars selected across all filters")
        show_detail(self.preview, "")

    def select_rows(self, include):
        values = [self.table.rows[int(index)].measure_id for index in self.table.tree.selection()]
        if include:
            self.selection.update(values)
        else:
            self.selection.difference_update(values)
        self.refresh()

    def proposal(self):
        return source_proposal(self.revision.score, self.selection, self.reference.get())

    def show_changes(self):
        try:
            proposal = self.proposal()
        except ValueError as error:
            self.report_error(error)
            return
        labels = {row.measure_id: row.label for row in self.locators}
        lines = [f"{labels[row.measure_id]} · {row.original} → {row.replacement}" for row in proposal]
        show_detail(self.preview, "\n".join(lines) if lines else "The selected references would stay the same.")

    def apply(self):
        if self.work.project is not self.project or self.work.active_release:
            self.report_error(ValueError("The working score is no longer active. Reopen this window."))
            return
        try:
            next_project = apply_sources(self.project, self.revision.id, self.proposal(), self.reason.get())
        except ValueError as error:
            self.report_error(error)
            return
        self.work.replace_project(next_project)
        self.window.destroy()


class DeliveryWindow(ReportWindow):
    def __init__(self, work):
        super().__init__(work.root, "Bundle signed editions")
        self.project = work.project
        self.rows = tuple(reversed(self.project.releases))
        options = subsection(self.filters)
        self.xml = option(options, "MusicXML", True)
        self.printable = option(options, "Printable HTML", True)
        self.cues = option(options, "Time cues", False)
        self.midi = option(options, "MIDI", False)
        self.table = Grid(self.body, [
            ("Edition", 210), ("Voice", 130), ("Signed revision", 205), ("Order", 90), ("Shift", 70),
        ], on_pick=lambda _: self.update_summary())
        self.table.tree.configure(selectmode="extended")
        self.table.refresh(self.rows, lambda release: (
            release.name, release.voice, release.revision, "Performed" if release.expanded else "Written",
            f"{release.semitones:+d}",
        ))
        self.button = self.action("Save rehearsal ZIP…", self.save_package)
        self.action("Select all", self.select_all)
        self.update_summary()

    def selected(self):
        return tuple(self.rows[index] for index in sorted(map(int, self.table.tree.selection())))

    def select_all(self):
        self.table.tree.selection_set(self.table.tree.get_children())
        self.update_summary()

    def update_summary(self):
        selected = self.selected()
        self.headline.set(f"{len(selected)} of {len(self.rows)} signed editions selected")
        if hasattr(self, "button"):
            self.button.configure(state="normal" if selected else "disabled")

    def save_package(self):
        formats = [self.xml.get(), self.printable.get(), self.cues.get(), self.midi.get()]
        if not any(formats):
            self.report_error(ValueError("Choose one or more file types."))
            return
        selection = [PackagePart(release, *formats) for release in self.selected()]
        if not selection:
            return
        name = filedialog.asksaveasfilename(parent=self.window, initialfile="rehearsal-parts.zip",
                                              defaultextension=".zip", filetypes=[("ZIP bundles", "*.zip")])
        if not name:
            return
        try:
            details = write_package(self.project, selection, name)
        except (ValueError, OSError) as error:
            self.report_error(error)
            return
        files = sum(len(row["files"]) for row in details["releases"])
        self.notice.set(f"Saved {files} files for {len(selection)} editions")


def option(parent, title, initial):
    selected = tk.BooleanVar(parent, value=initial)
    ttk.Checkbutton(parent, text=title, variable=selected).pack(side="left", padx=(0, 12))
    return selected


def value_entry(parent, title):
    ttk.Label(parent, text=title).pack(side="left", padx=(0, 8))
    value = tk.StringVar(parent)
    ttk.Entry(parent, textvariable=value).pack(side="left", fill="x", expand=True)
    return value


def edit_header(work, dialog):
    if not work.require_working():
        return
    revision = work.project.current

    def parse(values):
        return apply_header(work.project, revision.id,
                            HeaderCorrection(values["Title"], int(values["Tempo"])), values["Reason"])

    result = dialog(work.root, "Correct score settings", [
        ("Title", revision.score.title), ("Tempo", str(revision.score.tempo)), ("Reason", ""),
    ], parse)
    if result.result is not None:
        work.replace_project(result.result)
