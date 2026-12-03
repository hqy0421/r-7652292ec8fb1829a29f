"""Reusable desktop controls for searchable report windows."""

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ..outputs.tables import save_table


class ReportWindow:
    def __init__(self, parent, title, size="850x575"):
        self.window = tk.Toplevel(parent)
        self.window.title(title)
        self.window.geometry(size)
        self.window.minsize(560, 360)
        self.window.transient(parent)
        self.parent = parent
        self.filters = ttk.Frame(self.window, padding=(12, 10))
        self.filters.pack(fill="x")
        self.headline = tk.StringVar(self.window)
        ttk.Label(self.window, textvariable=self.headline, padding=(12, 0, 12, 8)).pack(fill="x")
        self.body = ttk.Frame(self.window, padding=(12, 0, 12, 0))
        self.body.pack(fill="both", expand=True)
        self.controls = ttk.Frame(self.window, padding=12)
        self.controls.pack(fill="x")
        self.notice = tk.StringVar(self.window)
        ttk.Label(self.controls, textvariable=self.notice).pack(side="left")
        ttk.Button(self.controls, text="Close", command=self.window.destroy).pack(side="right")

    def action(self, text, run):
        button = ttk.Button(self.controls, text=text, command=run)
        button.pack(side="right", padx=(5, 0))
        return button

    def report_error(self, error):
        messagebox.showerror("Cannot complete report", str(error), parent=self.window)

    def save(self, name, content):
        path = filedialog.asksaveasfilename(parent=self.window, initialfile=name,
                                            defaultextension=".csv", filetypes=[("CSV tables", "*.csv")])
        if not path:
            return
        try:
            save_table(path, content)
        except OSError as error:
            self.report_error(error)
        else:
            self.notice.set("Table saved")


class Grid:
    def __init__(self, parent, columns, on_pick=None):
        shell = ttk.Frame(parent)
        shell.pack(fill="both", expand=True)
        ids = [str(index) for index in range(len(columns))]
        self.tree = ttk.Treeview(shell, columns=ids, show="headings", selectmode="browse")
        vertical = ttk.Scrollbar(shell, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(shell, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.tree.grid(column=0, row=0, sticky="nsew")
        vertical.grid(column=1, row=0, sticky="ns")
        horizontal.grid(column=0, row=1, sticky="ew")
        shell.columnconfigure(0, weight=1)
        shell.rowconfigure(0, weight=1)
        for key, (title, width) in zip(ids, columns, strict=True):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, minwidth=max(50, width // 2))
        self.rows = ()
        if on_pick:
            self.tree.bind("<<TreeviewSelect>>", lambda _: on_pick(self.picked()))

    def refresh(self, rows, display):
        self.tree.delete(*self.tree.get_children())
        self.rows = tuple(rows)
        for number, row in enumerate(self.rows):
            self.tree.insert("", "end", iid=str(number), values=display(row))

    def picked(self):
        selected = self.tree.selection()
        if not selected:
            return None
        index = int(selected[0])
        return self.rows[index] if index < len(self.rows) else None


def combo(parent, text, values, on_change, width=18):
    ttk.Label(parent, text=text).pack(side="left", padx=(0, 4))
    field = ttk.Combobox(parent, values=values, state="readonly", width=width)
    if values:
        field.current(0)
    field.pack(side="left", padx=(0, 10))
    field.bind("<<ComboboxSelected>>", lambda _: on_change())
    return field


def search(parent, on_change, label="Search"):
    ttk.Label(parent, text=label).pack(side="left", padx=(0, 4))
    value = tk.StringVar(parent)
    field = ttk.Entry(parent, textvariable=value, width=29)
    field.pack(side="left", fill="x", expand=True)
    value.trace_add("write", lambda *_: on_change())
    return value


def subsection(parent):
    frame = ttk.Frame(parent)
    frame.pack(fill="x", pady=(0, 6))
    return frame


def detail_text(parent, height=6):
    text = tk.Text(parent, height=height, wrap="word", padx=8, pady=5, state="disabled")
    text.pack(fill="x", pady=(8, 0))
    return text


def show_detail(text, value):
    text.configure(state="normal")
    text.delete("1.0", "end")
    text.insert("1.0", value)
    text.configure(state="disabled")
