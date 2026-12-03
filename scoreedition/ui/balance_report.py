"""Inspect how individual instruments share notes and rests."""

from tkinter import ttk

from ..edition.balance import measure_balance, score_sections
from ..notation.analysis import interval_description
from ..outputs.tables import csv_text
from .report_widgets import Grid, ReportWindow, combo, detail_text, show_detail, subsection


class VoiceBalance(ReportWindow):
    def __init__(self, work):
        super().__init__(work.root, "Ensemble coverage", "790x630")
        self.revision = work.revision
        self.score = self.revision.score
        line = subsection(self.filters)
        self.order = combo(line, "Order", ["Written", "Performed"], self.pick_order, 10)
        self.passage = combo(line, "Passage", ["All bars"], self.update_report, 22)
        self.view = combo(line, "Details", ["Voices", "Pairs"], self.update_table, 9)
        line = subsection(self.filters)
        self.selection = combo(line, "Voices", ["Entire ensemble", *self.score.voices], self.update_table, 20)
        self.pages = ttk.Notebook(self.body)
        self.pages.pack(fill="both", expand=True)
        self.voice_sheet = ttk.Frame(self.pages, padding=4)
        self.pair_sheet = ttk.Frame(self.pages, padding=4)
        self.pages.add(self.voice_sheet, text="Parts")
        self.pages.add(self.pair_sheet, text="Pairs")
        self.voice_grid = Grid(self.voice_sheet, [
            ("Instrument", 145), ("Sounding beats", 107), ("Silent beats", 95), ("Attacks", 72),
            ("Range", 112), ("Largest leap", 150),
        ], on_pick=self.describe_voice)
        self.pair_grid = Grid(self.pair_sheet, [
            ("Instrument A", 120), ("Instrument B", 120), ("Together", 80), ("B higher", 80),
            ("Only A", 75), ("Only B", 75), ("Both silent", 82),
        ], on_pick=self.describe_pair)
        self.pages.bind("<<NotebookTabChanged>>", self.on_tab)
        self.text = detail_text(self.body, 4)
        self.action("Save current table CSV…", self.export)
        self.pick_order()

    def pick_order(self):
        self.expanded = self.order.current() == 1
        self.sections = score_sections(self.score, self.expanded)
        self.passage.configure(values=["All bars", *self.sections])
        self.passage.current(0)
        self.update_report()

    def update_report(self):
        passage = self.sections.get(self.passage.get())
        self.report = measure_balance(self.score, self.expanded, passage)
        self.update_table()

    def filter_voices(self):
        name = self.selection.get() if self.selection.current() > 0 else None
        report = self.report
        voices = tuple(row for row in report.voices if not name or name == row.name)
        pairs = tuple(row for row in report.pairs if not name or name in (row.first, row.second))
        return voices, pairs

    def update_table(self):
        voices, pairs = self.filter_voices()
        self.voice_grid.refresh(voices, self.voice_cells)
        self.pair_grid.refresh(pairs, self.pair_cells)
        self.headline.set(f"{self.revision.id} · occurrences {self.report.first}–{self.report.last} · "
                          f"{self.report.totals} quarter beats")
        self.pages.select(self.view.current())
        show_detail(self.text, "")

    def on_tab(self, _):
        index = self.pages.index(self.pages.select())
        if self.view.current() != index:
            self.view.current(index)
        show_detail(self.text, "")

    @staticmethod
    def voice_cells(row):
        return (row.name, str(row.sounding), str(row.silent), row.attacks,
                "–".join(row.compass) if row.compass else "—", interval_description(row.largest_leap))

    @staticmethod
    def pair_cells(row):
        return (row.first, row.second, str(row.together), str(row.crossing),
                str(row.first_alone), str(row.second_alone), str(row.both_quiet))

    def describe_voice(self, row):
        if row:
            percent = float(row.sounding / self.report.totals * 100)
            message = f"{row.name} sounds for {percent:.1f}% of the selected passage."
            if not row.compass:
                message += "\nThere are no pitched notes in this passage."
        else:
            message = ""
        show_detail(self.text, message)

    def describe_pair(self, row):
        if row and row.together:
            percent = float(row.crossing / row.together * 100)
            message = f"{row.second} is above {row.first} for {percent:.1f}% of their simultaneous playing time."
        elif row:
            message = "These voices have no simultaneous pitched notes in the selected passage."
        else:
            message = ""
        show_detail(self.text, message)

    def export(self):
        voices, pairs = self.filter_voices()
        head = ("revision", "order", "first", "last")
        prefix = (self.revision.id, self.order.get(), self.report.first, self.report.last)
        if self.view.current() == 0:
            columns = (*head, "voice", "sounding_beats", "silent_beats", "attacks", "range", "largest_leap")
            records = [(*prefix, *self.voice_cells(row)) for row in voices]
            file = "voice-balance.csv"
        else:
            columns = (*head, "voice_a", "voice_b", "together_beats", "b_above_a_beats",
                       "only_a_beats", "only_b_beats", "both_quiet_beats")
            records = [(*prefix, *self.pair_cells(row)) for row in pairs]
            file = "voice-pairs.csv"
        self.save(file, csv_text(columns, records))
