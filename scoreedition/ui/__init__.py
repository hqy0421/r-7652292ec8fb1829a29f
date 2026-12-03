"""Tkinter desktop entry points for editing, rehearsal and publishing."""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from uuid import uuid4

from .. import edition, model, notation, outputs, playback
from .editorial_reports import RevisionComparison, SourceConcordance
from .guide_report import RehearsalGuide
from .part_reports import PartProofing, ReleaseLibrary
from .route_report import RouteInspector
from .balance_report import VoiceBalance
from .audit_report import ProjectAuditWindow
from .bundle_report import pick_bundle
from .production import DeliveryWindow, SourceCorrectionWindow, edit_header


NATIVE = [("ScoreEdition project", "*.score.json"), ("JSON", "*.json")]


class Fields(simpledialog.Dialog):
    def __init__(self, parent, title, fields, parse):
        self.fields = fields
        self.parse = parse
        self.entries = {}
        self.result = None
        super().__init__(parent, title)

    def body(self, master):
        for row, (label, value) in enumerate(self.fields):
            ttk.Label(master, text=label).grid(row=row, column=0, sticky="w", padx=6, pady=4)
            entry = ttk.Entry(master, width=56)
            entry.insert(0, value)
            entry.grid(row=row, column=1, sticky="ew", padx=6, pady=4)
            self.entries[label] = entry
        return next(iter(self.entries.values()))

    def validate(self):
        try:
            self.result = self.parse({label: entry.get().strip() for label, entry in self.entries.items()})
        except (ValueError, KeyError) as exc:
            messagebox.showerror("Check the entry", str(exc), parent=self)
            return False
        return True


class Workbench:
    def __init__(self, root, project):
        self.root = root
        self.project = project
        self.path = None
        self.dirty = False
        self.voice = tk.StringVar()
        self.shift = tk.StringVar(value="0")
        self.expanded = tk.BooleanVar()
        self.view = tk.StringVar(value="Working revision")
        self.status = tk.StringVar()
        self.revision_text = tk.StringVar()
        self.cursor = 0
        root.title("ScoreEdition")
        root.geometry("1120x730")
        root.minsize(850, 550)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.build_menu()
        self.build_workspace()
        self.refresh(reset=True)

    @property
    def active_release(self):
        index = self.release_list.current()
        return self.project.releases[index - 1] if index > 0 else None

    @property
    def revision(self):
        release = self.active_release
        return self.project.revision(release.revision) if release else self.project.current

    def build_menu(self):
        menu = tk.Menu(self.root)
        project = tk.Menu(menu, tearoff=False)
        for title, command in (("New score…", self.new), ("Open project…", self.open),
                               ("Save project", self.save), ("Save project as…", self.save_as)):
            project.add_command(label=title, command=command)
        menu.add_cascade(label="Project", menu=project)
        edit = tk.Menu(menu, tearoff=False)
        for title, command in (("Edit selected measure…", self.edit_measure),
                               ("Split measure at beat…", self.split_measure),
                               ("Insert measure after selection…", lambda: self.edit_measure(insert=True)),
                               ("Set repeat from selection…", self.edit_repeat),
                               ("Remove repeat at selection…", self.remove_repeat)):
            edit.add_command(label=title, command=command)
        edit.add_command(label="Correct title or tempo…", command=lambda: edit_header(self, Fields))
        edit.add_command(label="Correct manuscript references…", command=self.correct_sources)
        menu.add_cascade(label="Score", menu=edit)
        reviews = tk.Menu(menu, tearoff=False)
        for title, window in (
            ("Compare revisions…", RevisionComparison),
            ("Manuscript concordance…", SourceConcordance),
            ("Inspect performed route…", RouteInspector),
            ("Ensemble coverage…", VoiceBalance),
            ("Audit project…", ProjectAuditWindow),
            ("Proof selected part…", PartProofing),
            ("Signed edition library…", ReleaseLibrary),
            ("Rehearsal guide…", RehearsalGuide),
            ("Bundle signed editions…", DeliveryWindow),
            ("Inspect rehearsal ZIP…", pick_bundle),
        ):
            reviews.add_command(label=title, command=lambda selected=window: self.open_report(selected))
        menu.add_cascade(label="Review", menu=reviews)
        self.root.config(menu=menu)

    def correct_sources(self):
        if self.require_working():
            self.open_report(SourceCorrectionWindow)

    def open_report(self, report):
        try:
            return report(self)
        except (ValueError, OSError) as error:
            messagebox.showerror("Report unavailable", str(error), parent=self.root)
            return None

    def build_workspace(self):
        top = ttk.Frame(self.root, padding=(14, 12))
        top.pack(fill="x")
        ttk.Label(top, text="Edition").pack(side="left")
        self.release_list = ttk.Combobox(top, textvariable=self.view, width=23, state="readonly")
        self.release_list.pack(side="left", padx=(6, 14))
        self.release_list.bind("<<ComboboxSelected>>", lambda _: self.refresh(reset=True))
        ttk.Label(top, text="Voice").pack(side="left")
        self.voice_list = ttk.Combobox(top, textvariable=self.voice, state="readonly", width=13)
        self.voice_list.pack(side="left", padx=(6, 14))
        self.voice_list.bind("<<ComboboxSelected>>", lambda _: self.redraw())
        ttk.Label(top, text="Semitones").pack(side="left")
        self.spin = ttk.Spinbox(top, from_=-24, to=24, textvariable=self.shift, width=4, command=self.redraw)
        self.spin.pack(side="left", padx=6)
        self.spin.bind("<Return>", lambda _: self.redraw())
        self.expand_toggle = ttk.Checkbutton(top, text="Performed order", variable=self.expanded, command=self.redraw)
        self.expand_toggle.pack(side="left", padx=8)
        ttk.Button(top, text="Publish…", command=self.publish).pack(side="right")

        work = ttk.Panedwindow(self.root, orient="horizontal")
        work.pack(fill="both", expand=True, padx=14)
        panel = ttk.Frame(work)
        preview = ttk.Frame(work)
        work.add(panel, weight=1)
        work.add(preview, weight=4)

        ttk.Label(panel, text="Performance route").pack(anchor="w")
        list_area = ttk.Frame(panel)
        list_area.pack(fill="both", expand=True, pady=6)
        self.timeline = tk.Listbox(list_area, exportselection=False, width=28, activestyle="none")
        scroller = ttk.Scrollbar(list_area, orient="vertical", command=self.timeline.yview)
        self.timeline.configure(yscrollcommand=scroller.set)
        self.timeline.pack(side="left", fill="both", expand=True)
        scroller.pack(side="right", fill="y")
        self.timeline.bind("<<ListboxSelect>>", self.select_occurrence)
        nav = ttk.Frame(panel)
        nav.pack(fill="x")
        ttk.Button(nav, text="Previous", command=lambda: self.move(-1)).pack(side="left")
        ttk.Button(nav, text="Next", command=lambda: self.move(1)).pack(side="left", padx=5)
        ttk.Button(panel, text="Edit measure…", command=self.edit_measure).pack(anchor="w", pady=5)
        ttk.Button(panel, text="Split measure at beat…", command=self.split_measure).pack(anchor="w")
        ttk.Button(panel, text="Editorial history…", command=self.history).pack(anchor="w", pady=5)

        ttk.Label(preview, textvariable=self.revision_text).pack(fill="x", padx=8)
        canvas_area = ttk.Frame(preview)
        canvas_area.pack(fill="both", expand=True, padx=8, pady=6)
        self.canvas = tk.Canvas(canvas_area, bg="#faf9f5", highlightthickness=0)
        scrollbar = ttk.Scrollbar(canvas_area, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.canvas.bind("<Configure>", lambda _: self.redraw())
        self.canvas.bind("<MouseWheel>", self.scroll)
        self.canvas.bind("<Button-4>", self.scroll)
        self.canvas.bind("<Button-5>", self.scroll)
        exports = ttk.Frame(preview)
        exports.pack(fill="x", padx=8)
        ttk.Button(exports, text="Export MusicXML…", command=lambda: self.export(False)).pack(side="left")
        ttk.Button(exports, text="Save print score…", command=lambda: self.export(True)).pack(side="left", padx=6)
        ttk.Label(self.root, textvariable=self.status, padding=(14, 8)).pack(fill="x")

    def scroll(self, event):
        units = -1 if event.num == 4 or event.delta > 0 else 1
        self.canvas.yview_scroll(units, "units")

    def active_part(self):
        release = self.active_release
        if release:
            return edition.released_part(self.project, release)
        try:
            shift = int(self.shift.get())
        except ValueError as exc:
            raise ValueError("Enter a whole number of semitones.") from exc
        return edition.project_part(self.project, self.revision.id, self.voice.get(), shift,
                                    self.expanded.get())

    def refresh(self, reset=False, keep=None):
        if keep is None:
            keep = max(0, self.release_list.current())
        names = ["Working revision"] + [f"Release: {release.name}" for release in self.project.releases]
        self.release_list.configure(values=names)
        self.release_list.current(min(keep, len(names) - 1))
        revision = self.revision
        release = self.active_release
        self.voice_list.configure(values=revision.score.voices)
        if release:
            self.voice.set(release.voice)
            self.shift.set(str(release.semitones))
            self.expanded.set(release.expanded)
        elif self.voice.get() not in revision.score.voices:
            self.voice.set(revision.score.voices[0])
        self.voice_list.configure(state="disabled" if release else "readonly")
        self.spin.configure(state="disabled" if release else "normal")
        self.expand_toggle.configure(state="disabled" if release else "normal")
        self.revision_text.set(f"{revision.score.title}   ·   Revision {revision.id}")
        self.route = playback.performed(revision.score)
        self.route_beats = playback.beat_starts(self.route)
        self.timeline.delete(0, "end")
        for occurrence in self.route:
            self.timeline.insert("end", playback.describe(occurrence))
        self.move(absolute=0 if reset else min(self.cursor, len(self.route) - 1))

    def move(self, step=0, absolute=None):
        self.cursor = max(0, min(len(self.route) - 1, self.cursor + step if absolute is None else absolute))
        self.timeline.selection_clear(0, "end")
        self.timeline.selection_set(self.cursor)
        self.timeline.activate(self.cursor)
        self.timeline.see(self.cursor)
        self.redraw(reveal=True)

    def select_occurrence(self, _):
        selected = self.timeline.curselection()
        if selected:
            self.cursor = selected[0]
            self.redraw(reveal=True)

    def redraw(self, reveal=False):
        self.canvas.delete("all")
        try:
            part = self.active_part()
        except ValueError as exc:
            self.status.set(str(exc))
            return
        selected = self.route[self.cursor]
        limit = max(300, self.canvas.winfo_width() - 12)
        x, y, row_height = 6, 8, 0
        focus_y = 0
        for occurrence, bar in zip(part.occurrences, outputs.layout_bars(part)):
            extent = bar.shapes[-1][1]
            scale = min(1, (limit - 6) / bar.width)
            width = bar.width * scale
            if x + width > limit and x > 6:
                x, y, row_height = 6, y + row_height + 7, 0
            is_selected = (selected.ordinal == occurrence.ordinal if part.expanded
                           else selected.measure.id == occurrence.measure.id)
            if is_selected:
                focus_y = y
                self.canvas.create_rectangle(x, y, x + width, y + extent * scale,
                                             fill="#e6f0ee", outline="#577b72")
            for kind, *values in bar.shapes[:-1]:
                px, py, *extra = values
                sx, sy = x + px * scale, y + py * scale
                if kind == "text":
                    self.canvas.create_text(sx, sy, text=extra[0], anchor="sw", fill="#263c46",
                                            font=("TkDefaultFont", max(6, round(9 * scale))))
                elif kind == "line":
                    self.canvas.create_line(sx, sy, x + extra[0] * scale, y + extra[1] * scale,
                                            fill="#465159")
                elif kind == "tie":
                    ex, ey = x + extra[0] * scale, y + extra[1] * scale
                    mx, my = (sx + ex) / 2, (sy + ey) / 2 - 8 * scale
                    self.canvas.create_line(sx, sy, mx, my, ex, ey, smooth=True,
                                             fill="#465159", width=max(1, round(1.3 * scale)))
                else:
                    self.canvas.create_oval(sx - 5 * scale, sy - 3.5 * scale, sx + 5 * scale,
                                            sy + 3.5 * scale, outline="#202a30",
                                            fill="" if extra[0] else "#202a30")
            x += width + 6
            row_height = max(row_height, extent * scale)
        bottom = y + row_height + 10
        self.canvas.configure(scrollregion=(0, 0, limit, bottom))
        if reveal:
            self.canvas.yview_moveto(focus_y / bottom)
        seconds = float(self.route_beats[self.cursor] * 60 / self.revision.score.tempo)
        self.status.set(f"{playback.describe(selected)}   ·   {seconds:.2f} s   ·   "
                        f"{part.voice}   ·   {selected.measure.source}")

    def require_working(self):
        if self.active_release:
            messagebox.showinfo("Signed edition", "Switch the edition selector to Working revision to edit.",
                                parent=self.root)
            return False
        return True

    def replace_project(self, project, keep=0):
        self.project = project
        self.dirty = True
        self.refresh(keep=keep)

    def edit_measure(self, insert=False):
        if not self.require_working():
            return
        measure = self.route[self.cursor].measure
        voices = self.revision.score.voices
        fields = [("Label", "" if insert else measure.label),
                  ("Meter", "/".join(map(str, measure.meter))), ("Rehearsal mark", "" if insert else measure.mark),
                  ("Source reference", "" if insert else measure.source)]
        fields.extend((f"Notes · {voice}", notation.format_line(line)) for voice, line in zip(voices, measure.lines))
        fields.append(("Correction reason", ""))

        def apply(values):
            meter = tuple(map(int, values["Meter"].split("/")))
            if len(meter) != 2:
                raise ValueError("Enter a meter such as 4/4.")
            edited = model.Measure(uuid4().hex[:12] if insert else measure.id, values["Label"],
                                   meter, values["Rehearsal mark"], values["Source reference"],
                                   tuple(notation.parse_line(values[f"Notes · {voice}"]) for voice in voices))
            return model.edit_measure(self.project, edited, values["Correction reason"], after=measure.id)

        dialog = Fields(self.root, "Insert measure" if insert else "Edit measure", fields, apply)
        if dialog.result:
            self.replace_project(dialog.result)

    def split_measure(self):
        if not self.require_working():
            return
        selected_occurrence = self.route[self.cursor]
        measure = selected_occurrence.measure
        length = notation.bar_beats(measure.meter)
        default_cut = str(length / 2)
        fields = [("Split at beat (quarter beats)", default_cut),
                  ("Left label", f"{measure.label}a"),
                  ("Right label", f"{measure.label}b"),
                  ("Correction reason", "")]
        chosen = {}

        def apply(values):
            left_label = values["Left label"].strip() or f"{measure.label}a"
            right_label = values["Right label"].strip() or f"{measure.label}b"
            request = model.SplitRequest(
                measure.id,
                values["Split at beat (quarter beats)"],
                left_label,
                right_label,
            )
            # Build the plan first so an impossible cut is reported by the
            # dialog's validation before any revision is attempted.
            plan = model.plan_split(self.revision.score, measure.id, request.cut,
                                   left_label, right_label)
            chosen["left_label"] = plan.left.label
            chosen["pass_no"] = selected_occurrence.pass_no
            return model.split_measures(self.project, [request], values["Correction reason"])

        dialog = Fields(self.root, f"Split measure {measure.label} at beat", fields, apply)
        if dialog.result:
            self.replace_project(dialog.result)
            left_label = chosen.get("left_label")
            if not left_label:
                return
            left_id = next((item.id for item in self.revision.score.measures
                            if item.label == left_label), None)
            candidates = [index for index, occurrence in enumerate(self.route)
                          if occurrence.measure.id == left_id]
            if not candidates:
                return
            # Reopen the same performed passage the user was on: prefer the
            # half occurrence with the same repeat pass (a split repeat body
            # now appears once per pass), then the first half occurrence.
            target = candidates[0]
            for index in candidates:
                if self.route[index].pass_no == chosen.get("pass_no"):
                    target = index
                    break
            self.move(absolute=target)

    def edit_repeat(self):
        if not self.require_working():
            return
        score = self.revision.score
        measure = self.route[self.cursor].measure
        labels = {m.id: m.label for m in score.measures}
        ids = {m.label: m.id for m in score.measures}
        previous = next((repeat for repeat in score.repeats if repeat.first == measure.id), None)
        fields = [("Last measure label", labels[previous.last] if previous else measure.label),
                  ("Passes", str(previous.passes) if previous else "2"),
                  ("Endings (A:B, C:D)", ", ".join(f"{labels[e.first]}:{labels[e.last]}"
                                                  for e in previous.endings) if previous else ""),
                  ("Correction reason", "")]

        def apply(values):
            endings = []
            for raw in filter(None, (entry.strip() for entry in values["Endings (A:B, C:D)"].split(","))):
                start, stop = (label.strip() for label in raw.split(":", 1))
                endings.append(model.Ending(ids[start], ids[stop]))
            repeat = model.Repeat(measure.id, ids[values["Last measure label"]], int(values["Passes"]),
                                  tuple(endings))
            return model.set_repeat(self.project, repeat, values["Correction reason"])

        dialog = Fields(self.root, f"Repeat from {measure.label}", fields, apply)
        if dialog.result:
            self.replace_project(dialog.result)

    def remove_repeat(self):
        if not self.require_working():
            return
        measure = self.route[self.cursor].measure
        reason = simpledialog.askstring("Remove repeat", "Correction reason", parent=self.root)
        if reason:
            try:
                self.replace_project(model.remove_repeat(self.project, measure.id, reason))
            except ValueError as exc:
                messagebox.showerror("Cannot remove repeat", str(exc), parent=self.root)

    def history(self):
        window = tk.Toplevel(self.root)
        window.title("Editorial history")
        history = tk.Text(window, width=76, height=18, padx=12, pady=10)
        history.pack(fill="both", expand=True)
        for revision in reversed(self.project.revisions):
            history.insert("end", f"{revision.id}\n{revision.note}\n\n")
        history.configure(state="disabled")

    def publish(self):
        def apply(values):
            part = self.active_part()
            return edition.publish(self.project, part.revision.id, values["Release name"], part.voice,
                                   part.semitones, part.expanded)

        dialog = Fields(self.root, "Publish selected part", [("Release name", "")], apply)
        if dialog.result:
            self.replace_project(dialog.result, keep=len(dialog.result.releases))

    def export(self, printable):
        try:
            part = self.active_part()
            ext = ".html" if printable else ".musicxml"
            path = filedialog.asksaveasfilename(parent=self.root, defaultextension=ext,
                                                filetypes=[("Print score" if printable else "MusicXML", "*" + ext)])
            if path:
                writer = outputs.save_print if printable else outputs.save_musicxml
                writer(part, path)
                self.status.set(f"Saved {Path(path).name} · revision {part.revision.id}")
        except (OSError, ValueError) as exc:
            messagebox.showerror("Export failed", str(exc), parent=self.root)

    def save_as(self):
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".score.json", filetypes=NATIVE)
        return self.write_project(path) if path else False

    def save(self):
        return self.write_project(self.path) if self.path else self.save_as()

    def write_project(self, path):
        try:
            model.save_project(self.project, path)
        except OSError as exc:
            messagebox.showerror("Save failed", str(exc), parent=self.root)
            return False
        self.path = path
        self.dirty = False
        self.status.set(f"Saved {Path(path).name}")
        return True

    def can_leave(self):
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel("Unsaved changes", "Save the current project?", parent=self.root)
        return answer is False or (answer is True and self.save())

    def close(self):
        if self.can_leave():
            self.root.destroy()

    def new(self):
        if not self.can_leave():
            return

        def create(values):
            voices = tuple(voice.strip() for voice in values["Voices, comma separated"].split(","))
            line = notation.parse_line("R:4")
            measure = model.Measure("m1", "1", (4, 4), "", "Working manuscript", (line,) * len(voices))
            score = model.Score(values["Score title"], voices, 100, (measure,), ())
            model.validate_score(score)
            return model.Project((model.Revision(uuid4().hex, None, "Working manuscript", score),))

        dialog = Fields(self.root, "New score", [("Score title", ""), ("Voices, comma separated", "")], create)
        if dialog.result:
            self.project, self.path, self.dirty = dialog.result, None, True
            self.refresh(reset=True, keep=0)

    def open(self):
        if not self.can_leave():
            return
        path = filedialog.askopenfilename(parent=self.root, filetypes=NATIVE)
        if not path:
            return
        try:
            project = model.load_project(path)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            messagebox.showerror("Cannot open project", str(exc), parent=self.root)
            return
        self.project, self.path, self.dirty = project, path, False
        self.refresh(reset=True, keep=0)


def launch(path):
    project = model.load_project(path)
    root = tk.Tk()
    Workbench(root, project)
    root.mainloop()
