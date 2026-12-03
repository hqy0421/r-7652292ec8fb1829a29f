"""Preview rehearsal clocks and write a portable listening guide."""

from pathlib import Path
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, ttk
import wave

from ..edition import project_part
from ..outputs.audio import frame_at, write_guide
from ..outputs.tables import cues_table
from ..outputs.midi import write_midi
from ..playback.guide import prepare_guide
from ..playback.selection import format_clock, rehearsal_sections
from .part_reports import parameter
from .report_widgets import Grid, ReportWindow, combo, detail_text, show_detail, subsection


class RehearsalGuide(ReportWindow):
    def __init__(self, work):
        current = work.active_part()
        self.part = project_part(work.project, current.revision.id, current.voice, current.semitones, True)
        super().__init__(work.root, "Rehearsal guide", "840x620")
        self.work = work
        self.callback = None
        self.thread_result = Queue()
        self.exporting = False
        self.guide = None
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        for child in self.controls.winfo_children():
            if child.winfo_class() == "TButton":
                child.configure(command=self.close)
        line = subsection(self.filters)
        self.balance = combo(line, "Sound", ["sine", "reed", "triangle"], lambda: None, 10)
        self.tempo = parameter(line, "BPM", str(self.part.revision.score.tempo), 5)
        self.first = parameter(line, "From occurrence", str(work.cursor + 1), 6)
        self.through = parameter(line, "Through", str(len(self.part.occurrences)), 6)
        ttk.Button(line, text="Update passage", command=self.update_view).pack(side="left")
        flags = subsection(self.filters)
        self.count_in = tk.BooleanVar(self.window, value=True)
        self.clicks = tk.BooleanVar(self.window, value=True)
        ttk.Checkbutton(flags, text="One measure count-in", variable=self.count_in,
                        command=self.update_view).pack(side="left")
        ttk.Checkbutton(flags, text="Click under score", variable=self.clicks).pack(side="left", padx=14)
        passages = subsection(self.filters)
        self.sections = rehearsal_sections(self.part.revision.score)
        choices = ["Custom passage", *[
            f"{item.start}–{item.stop} · {item.label}" for item in self.sections
        ]]
        self.passage = combo(passages, "Quick passage", choices, self.select_passage, 28)
        self.program = parameter(passages, "MIDI instrument", "0", 4)
        self.velocity = parameter(passages, "MIDI intensity", "80", 4)
        self.table = Grid(self.body, [
            ("Occurrence", 105), ("Written label", 115), ("Pass", 75), ("Start", 115), ("Duration", 115),
        ], on_pick=self.details)
        self.detail = detail_text(self.body, 4)
        self.audio = self.action("Render WAV…", self.export_audio)
        self.cues = self.action("Save cue CSV…", self.export_cues)
        self.midi = self.action("Save MIDI…", self.export_midi)
        self.jump = self.action("Locate in active score", self.jump_to)
        self.update_view()

    def select_passage(self):
        index = self.passage.current()
        if index <= 0:
            return
        passage = self.sections[index - 1]
        self.first.set(str(passage.start))
        self.through.set(str(passage.stop))
        self.update_view()

    def update_view(self):
        try:
            guide = prepare_guide(
                self.part, int(self.first.get()), int(self.through.get()),
                int(self.tempo.get()), self.count_in.get(),
            )
        except ValueError as error:
            self.guide = None
            self.table.refresh((), lambda _: ())
            self.details(None)
            self.headline.set("No valid passage selected")
            self.cues.configure(state="disabled")
            self.midi.configure(state="disabled")
            self.audio.configure(state="disabled")
            self.notice.set(str(error))
            return
        self.notice.set("")
        self.guide = guide
        self.cues.configure(state="normal")
        self.midi.configure(state="normal")
        self.audio.configure(state="disabled" if self.exporting else "normal")
        self.table.refresh(guide.ticks, lambda cue: (
            cue.ordinal, cue.label, cue.pass_no or "—", format_clock(cue.seconds),
            format_clock(cue.duration_seconds),
        ))
        self.headline.set(f"{self.part.voice} · {self.part.revision.id} · {guide.tempo} BPM · "
                          f"{len(guide.ticks)} bars · {format_clock(guide.duration)} total")
        self.details(None)

    def details(self, row):
        active = row and self.work.revision.id == self.part.revision.id
        self.jump.configure(state="normal" if active else "disabled")
        if row:
            duration = format_clock(row.duration_seconds)
            detail = f"Bar {row.label}, occurrence {row.ordinal}\nStarts at {format_clock(row.seconds)} for {duration}"
            if self.guide.lead_seconds:
                detail += f"\nCount-in at the start: {format_clock(self.guide.lead_seconds)}"
        else:
            detail = ""
        show_detail(self.detail, detail)

    def jump_to(self):
        cue = self.table.picked()
        if cue and self.work.revision.id == self.part.revision.id:
            self.work.move(absolute=cue.ordinal - 1)

    def export_cues(self):
        if self.guide:
            self.save("rehearsal-cues.csv", cues_table(self.guide))

    def export_midi(self):
        if not self.guide:
            return
        chosen = filedialog.asksaveasfilename(parent=self.window, initialfile="rehearsal.mid",
                                              defaultextension=".mid", filetypes=[("MIDI", "*.mid")])
        if not chosen:
            return
        try:
            write_midi(self.guide, chosen, int(self.program.get()), int(self.velocity.get()), self.clicks.get())
        except (ValueError, OSError) as error:
            self.report_error(error)
        else:
            self.notice.set("Rehearsal MIDI saved")

    def export_audio(self):
        if not self.guide or self.exporting:
            return
        chosen = filedialog.asksaveasfilename(parent=self.window, initialfile="rehearsal.wav",
                                              defaultextension=".wav", filetypes=[("WAV audio", "*.wav")])
        if not chosen:
            return
        self.exporting = True
        self.audio.configure(state="disabled")
        self.notice.set("Rendering WAV…")
        task = Thread(
            target=render_and_report,
            args=(self.guide, Path(chosen), self.clicks.get(), self.balance.get(), self.thread_result),
            name="rehearsal-audio",
        )
        task.start()
        self.callback = self.window.after(100, self.poll_audio)

    def poll_audio(self):
        self.callback = None
        try:
            message, error = self.thread_result.get_nowait()
        except Empty:
            self.callback = self.window.after(100, self.poll_audio)
            return
        self.exporting = False
        self.audio.configure(state="normal" if self.guide else "disabled")
        self.notice.set(message)
        if error:
            self.report_error(error)

    def close(self):
        if self.exporting:
            self.notice.set("Wait for the WAV to finish writing.")
            return
        if self.callback is not None:
            self.window.after_cancel(self.callback)
            self.callback = None
        self.window.destroy()


def render_and_report(guide, path, clicks, sound, results):
    try:
        write_guide(guide, path, clicks, timbre=sound)
        with wave.open(str(path), "rb") as audio:
            if audio.getnframes() != frame_at(guide.duration):
                raise ValueError("The saved WAV has an unexpected playback duration.")
        results.put(("Rehearsal WAV saved", None))
    except Exception as error:
        results.put(("WAV export failed", error))

