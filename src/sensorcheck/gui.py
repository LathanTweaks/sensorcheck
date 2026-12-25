"""Optional desktop interface for local HWiNFO log analysis."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from typing import TYPE_CHECKING

from . import checks, hwinfo
from .checks import Report
from .report import VERDICTS, json_report, markdown_report, text_report

if TYPE_CHECKING:
    import tkinter as tk


def analyze_log(path: str) -> Report:
    """Use the same read-only analysis as the CLI."""
    return checks.run(hwinfo.read(path))


def render(report: Report, fmt: str) -> str:
    if fmt == "Markdown":
        return markdown_report(report)
    if fmt == "JSON":
        return json_report(report)
    if fmt == "Text":
        return text_report(report)
    raise ValueError("Unknown export format")


def save_report(report: Report, destination: str, fmt: str) -> None:
    """Create a new report only; never replace a log or existing file."""
    path = Path(destination)
    if path.resolve() == Path(report.log.path).resolve():
        raise ValueError("The report cannot replace the sensor log.")
    with path.open("x", encoding="utf-8") as handle:
        handle.write(render(report, fmt))


class Desktop:
    def __init__(self, root: tk.Tk, initial_path: str = "") -> None:
        import tkinter as tk
        from tkinter import ttk

        self.root = root
        self.root.title("SensorCheck | HWiNFO diagnostics")
        self.root.geometry("850x660")
        self.root.minsize(620, 470)
        self.report: Report | None = None
        self.results: Queue[tuple[int, Report | Exception]] = Queue()
        self.generation = 0
        self.busy = False
        self.path = tk.StringVar(value=initial_path)
        self.status = tk.StringVar(value="Choose an HWiNFO CSV log to begin.")
        self.summary = tk.StringVar(value="No log analyzed")
        self.format = tk.StringVar(value="Text")
        frame = ttk.Frame(root, padding=22)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(6, weight=1)
        ttk.Label(frame, text="SensorCheck", font=("TkDefaultFont", 22, "bold")).grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(frame, text="Find throttling, overheating and clock drops in your HWiNFO log.").grid(
            row=1, column=0, sticky="w", pady=(0, 18)
        )
        ttk.Label(frame, text="Sensor log (.csv)").grid(row=2, column=0, sticky="w")
        inputs = ttk.Frame(frame)
        inputs.grid(row=3, column=0, sticky="ew", pady=(4, 12))
        inputs.columnconfigure(0, weight=1)
        self.entry = ttk.Entry(inputs, textvariable=self.path)
        self.entry.grid(row=0, column=0, sticky="ew")
        self.browse = ttk.Button(inputs, text="Browse…", command=self.choose)
        self.browse.grid(row=0, column=1, padx=6)
        self.analyze = ttk.Button(inputs, text="Analyze log", command=self.start)
        self.analyze.grid(row=0, column=2)
        self.heading = ttk.Label(frame, textvariable=self.summary, font=("TkDefaultFont", 15, "bold"))
        self.heading.grid(row=4, column=0, sticky="w")
        ttk.Label(frame, textvariable=self.status, wraplength=560).grid(
            row=5, column=0, sticky="w", pady=(4, 12)
        )
        content = ttk.Frame(frame)
        content.grid(row=6, column=0, sticky="nsew")
        content.rowconfigure(0, weight=1)
        content.columnconfigure(0, weight=1)
        self.output = tk.Text(
            content,
            wrap="word",
            padx=12,
            pady=12,
            relief="flat",
            font=("TkDefaultFont", 11),
            state="disabled",
        )
        self.output.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(content, orient="vertical", command=self.output.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.output.configure(yscrollcommand=scroll.set)
        self.output.tag_configure("fail", foreground="#b7232a", font=("TkDefaultFont", 11, "bold"))
        self.output.tag_configure("warn", foreground="#9d6100", font=("TkDefaultFont", 11, "bold"))
        self.output.tag_configure("pass", foreground="#137847", font=("TkDefaultFont", 11, "bold"))
        self.output.tag_configure("info", foreground="#426781", font=("TkDefaultFont", 11, "bold"))
        toolbar = ttk.Frame(frame)
        toolbar.grid(row=7, column=0, sticky="ew", pady=(12, 0))
        ttk.Label(toolbar, text="Export as").pack(side="left", padx=(0, 6))
        ttk.Combobox(
            toolbar, textvariable=self.format, state="readonly", width=12, values=("Text", "Markdown", "JSON")
        ).pack(side="left")
        self.copy = ttk.Button(toolbar, text="Copy report", command=self.copy_report, state="disabled")
        self.copy.pack(side="left", padx=6)
        self.save = ttk.Button(toolbar, text="Save report…", command=self.save_file, state="disabled")
        self.save.pack(side="left")
        ttk.Label(
            frame,
            text="Local analysis only. Reports may include hardware names and file paths.",
            wraplength=560,
        ).grid(row=8, column=0, sticky="w", pady=(8, 0))
        self.entry.focus_set()
        self.entry.bind("<Return>", lambda _event: self.start())
        self.path.trace_add("write", self.invalidate)

    def invalidate(self, *_: str) -> None:
        """A report is only valid for the inputs used to create it."""
        self.generation += 1
        self.report = None
        self.summary.set("No log analyzed")
        self.status.set("Log changed. Analyze the selected file to see results.")
        self._display("")
        self._controls(not self.busy)

    def choose(self) -> None:
        from tkinter import filedialog

        selected = filedialog.askopenfilename(
            parent=self.root, title="Open HWiNFO log", filetypes=[("CSV logs", "*.csv"), ("All files", "*")]
        )
        if selected:
            self.path.set(selected)
            self.start()

    def _controls(self, enabled: bool) -> None:
        self.busy = not enabled
        state = "normal" if enabled else "disabled"
        for widget in (self.entry, self.browse, self.analyze):
            widget.configure(state=state)
        for widget in (self.copy, self.save):
            widget.configure(state="normal" if enabled and self.report else "disabled")

    def _display(self, text: str) -> None:
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        for line in text.splitlines(keepends=True):
            tag = next((s for s in checks.STATUSES if line.startswith(f"[{s.upper()}]")), "")
            self.output.insert("end", line, tag)
        self.output.configure(state="disabled")

    def start(self) -> None:
        path = self.path.get().strip()
        if self.busy:
            return
        if not path:
            self.status.set("Choose a CSV log first.")
            return
        self.generation += 1
        generation = self.generation
        self.report = None
        self.summary.set("Analyzing…")
        self.status.set("Reading the log locally. Larger recordings may take a moment.")
        self._display("")
        self._controls(False)

        def worker() -> None:
            try:
                self.results.put((generation, analyze_log(path)))
            except Exception as exc:
                self.results.put((generation, exc))

        Thread(target=worker, daemon=True).start()
        self.root.after(75, self.poll)

    def poll(self) -> None:
        try:
            generation, result = self.results.get_nowait()
        except Empty:
            self.root.after(75, self.poll)
            return
        if generation != self.generation:
            self._controls(True)
            return
        if isinstance(result, Exception):
            self.summary.set("Could not read the log")
            self.status.set("Check the selected file and try again.")
            self._display(str(result))
        else:
            self.report = result
            self.summary.set(f"{VERDICTS[result.verdict]} · {result.verdict.upper()}")
            self.status.set(f"{result.log.samples:,} samples · {len(result.log.columns):,} sensors")
            self._display(text_report(result))
        self._controls(True)

    def copy_report(self) -> None:
        if self.report is not None:
            self.root.clipboard_clear()
            self.root.clipboard_append(render(self.report, self.format.get()))
            self.status.set("Report copied. Review it for hardware names and paths before sharing.")

    def save_file(self) -> None:
        from tkinter import filedialog, messagebox

        if self.report is None:
            return
        generation = self.generation
        fmt = self.format.get()
        ext = {"Text": ".txt", "Markdown": ".md", "JSON": ".json"}[fmt]
        target = filedialog.asksaveasfilename(
            parent=self.root, title="Save a new report", defaultextension=ext, initialfile="sensorcheck" + ext
        )
        if target and generation == self.generation and self.report is not None:
            try:
                save_report(self.report, target, fmt)
                self.status.set("Report saved.")
            except (OSError, ValueError) as exc:
                messagebox.showerror("Report not saved", str(exc), parent=self.root)


def main(argv: Sequence[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Open SensorCheck's desktop interface.")
    parser.add_argument("log", nargs="?", default="")
    args = parser.parse_args(argv)
    try:
        import tkinter as tk
    except ImportError:
        print("SensorCheck GUI needs Tkinter. Install it or use the CLI.", file=sys.stderr)
        return 2
    try:
        root = tk.Tk()
    except tk.TclError:
        print("SensorCheck GUI needs an available desktop display. Use the CLI instead.", file=sys.stderr)
        return 2
    app = Desktop(root, args.log)
    if args.log:
        root.after(0, app.start)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
