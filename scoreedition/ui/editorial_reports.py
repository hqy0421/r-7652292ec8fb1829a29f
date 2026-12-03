"""Editorial review tools for revisions and source concordance."""

import tkinter as tk
from tkinter import ttk

from ..model.comparison import compare_revisions, filter_rows, measure_lines
from ..model.concordance import find_locators, group_locators, make_concordance, meter_inventory
from ..outputs.tables import changes_table, source_table
from .report_widgets import Grid, ReportWindow, combo, detail_text, search, show_detail, subsection


def revision_caption(revision):
    return f"{revision.id}  ·  {revision.note}"


class RevisionComparison(ReportWindow):
    def __init__(self, work):
        super().__init__(work.root, "Compare score revisions")
        self.work = work
        self.project = work.project
        self.revisions = self.project.revisions
        names = [revision_caption(item) for item in self.revisions]
        line = subsection(self.filters)
        self.before = combo(line, "Before", names, self.change_revisions, 31)
        self.after = combo(line, "After", names, self.change_revisions, 31)
        self.before.current(max(0, len(names) - 2))
        self.after.current(len(names) - 1)
        opts = subsection(self.filters)
        self.kind = combo(opts, "Change", ["Any", "added", "removed", "changed"], self.refresh, 11)
        self.voice = combo(opts, "Voice", ["All voices"], self.refresh, 15)
        self.query = search(opts, self.refresh)
        self.table = Grid(self.body, [
            ("Change", 90), ("Before", 80), ("After", 80), ("Fields", 180),
            ("Voices", 180), ("Old performance", 125), ("New performance", 125),
        ], on_pick=self.details)
        self.detail = detail_text(self.body)
        self.action("Save changes CSV…", self.export)
        self.jump = self.action("Locate in active score", self.jump_to)
        self.change_revisions()

    def change_revisions(self):
        self.left = self.revisions[self.before.current()]
        self.right = self.revisions[self.after.current()]
        previous = self.voice.get()
        voices = ["All voices", *dict.fromkeys((*self.left.score.voices, *self.right.score.voices))]
        self.voice.configure(values=voices)
        self.voice.current(voices.index(previous) if previous in voices else 0)
        self.diff = compare_revisions(self.left, self.right)
        self.refresh()

    def refresh(self):
        chosen = self.kind.get() if self.kind.current() > 0 else None
        voice = self.voice.get() if self.voice.current() > 0 else None
        rows = filter_rows(self.diff, kind=chosen, query=self.query.get(), voice=voice)
        self.table.refresh(rows, lambda row: (
            row.kind, row.before_label or "—", row.after_label or "—", ", ".join(row.fields),
            ", ".join(row.voices), compact(row.old_occurrences), compact(row.new_occurrences),
        ))
        diff = self.diff
        summary = f"{len(rows)} shown · {diff.new_measures} added · {diff.removed_measures} removed · {diff.altered} changed"
        self.headline.set(" · ".join((summary, *diff.header)))
        self.details(None)

    def details(self, change):
        self.jump.configure(state="normal" if change and self.available_passes(change) else "disabled")
        if not change:
            show_detail(self.detail, "")
            return
        first = measure_lines(self.left, change.measure_id)
        second = measure_lines(self.right, change.measure_id)
        lines = [f"Measure {change.before_label or '—'} → {change.after_label or '—'}"]
        for voice in dict.fromkeys((*first, *second)):
            if first.get(voice) != second.get(voice):
                lines.extend((voice, f"  Before: {first.get(voice, '—')}", f"  After:  {second.get(voice, '—')}"))
        if change.old_occurrences != change.new_occurrences:
            lines.append(f"Performed positions: {compact(change.old_occurrences)} → {compact(change.new_occurrences)}")
        show_detail(self.detail, "\n".join(lines))

    def available_passes(self, row):
        if self.work.revision.id == self.right.id:
            return row.new_occurrences
        if self.work.revision.id == self.left.id:
            return row.old_occurrences
        return ()

    def jump_to(self):
        choice = self.table.picked()
        passes = self.available_passes(choice) if choice else ()
        if passes:
            self.work.move(absolute=passes[0] - 1)

    def export(self):
        self.save("revision-changes.csv", changes_table(self.diff, self.table.rows))


class SourceConcordance(ReportWindow):
    def __init__(self, work):
        super().__init__(work.root, "Manuscript concordance")
        self.work = work
        self.revision = work.revision
        self.locators = make_concordance(self.revision.score)
        line = subsection(self.filters)
        self.source_values = ["All sources", *[group.source for group in group_locators(self.locators)]]
        self.source = combo(line, "Source", self.source_values, self.refresh, 28)
        self.voice = combo(line, "Sounding voice", ["All voices", *self.revision.score.voices], self.refresh, 12)
        self.repeated = tk.BooleanVar(self.window)
        ttk.Checkbutton(line, text="Repeats only", variable=self.repeated, command=self.refresh).pack(side="left")
        self.query = search(subsection(self.filters), self.refresh, "Find measure, reference or mark")
        self.table = Grid(self.body, [
            ("Written bar", 92), ("Source", 180), ("Mark", 95), ("Meter", 70),
            ("Written order", 94), ("Performed occurrences", 130), ("Sounding voices", 150),
        ], on_pick=self.details)
        self.detail = detail_text(self.body, 4)
        occurrence_row = subsection(self.controls)
        self.occurrence = combo(occurrence_row, "Jump to occurrence", [], lambda: None, 12)
        self.action("Save source CSV…", self.export)
        self.jump = self.action("Locate in active score", self.jump_to)
        self.refresh()

    def refresh(self):
        index = self.source.current()
        source = self.source_values[index] if index > 0 else None
        voice = self.voice.get() if self.voice.current() > 0 else None
        rows = tuple(find_locators(self.locators, self.query.get(), voice, self.repeated.get(), source))
        self.table.refresh(rows, lambda row: (
            row.label, row.source, row.mark, f"{row.meter[0]}/{row.meter[1]}", row.written,
            compact(row.played), ", ".join(row.voices_with_notes),
        ))
        counts = meter_inventory(rows)
        meters = ", ".join(f"{n}/{d} × {n_bars}" for (n, d), n_bars in counts.items())
        self.headline.set(f"{len(rows)} of {len(self.locators)} bars · {len(group_locators(rows))} references"
                          + (f" · {meters}" if meters else ""))
        self.details(None)

    def details(self, row):
        available = row.played if row and self.work.revision.id == self.revision.id else ()
        self.occurrence.configure(values=available)
        if available:
            self.occurrence.current(0)
        else:
            self.occurrence.set("")
        self.jump.configure(state="normal" if available else "disabled")
        if row:
            description = (f"{row.source}\n{row.label} · {row.duration} written quarter beats · "
                           f"{row.duration * len(row.played)} performed quarter beats")
        else:
            description = ""
        show_detail(self.detail, description)

    def jump_to(self):
        row = self.table.picked()
        index = self.occurrence.current()
        if row and index >= 0 and self.work.revision.id == self.revision.id:
            self.work.move(absolute=row.played[index] - 1)

    def export(self):
        self.save("source-concordance.csv", source_table(self.revision.id, self.table.rows))


def compact(values):
    return ", ".join(map(str, values)) if values else "—"
