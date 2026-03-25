from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ImportError as exc:  # pragma: no cover - Tkinter is part of most Python installs
    raise SystemExit("Tkinter is required to run this application.") from exc

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except ImportError:
    DND_FILES = None
    TkinterDnD = None

try:
    import fitz
except ImportError:
    fitz = None


APP_TITLE = "PDF Page Extractor"
DEFAULT_DPI = 200


class PDFPageExtractorApp:
    def __init__(self, root: tk.Misc) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("720x560")
        self.root.minsize(640, 480)

        self.pdf_path = tk.StringVar()
        self.output_dir = tk.StringVar()
        self.status_text = tk.StringVar(value="Drop a PDF here or choose one with the button below.")
        self.progress_text = tk.StringVar(value="Idle")
        self.dpi = tk.IntVar(value=DEFAULT_DPI)
        self.is_processing = False

        self._configure_styles()
        self._build_ui()
        self._refresh_drop_hint()

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        if "vista" in style.theme_names():
            style.theme_use("vista")

        style.configure("Root.TFrame", background="#f4f1ea")
        style.configure("Card.TFrame", background="#fffaf1")
        style.configure("Title.TLabel", background="#f4f1ea", font=("Segoe UI Semibold", 20))
        style.configure("Body.TLabel", background="#f4f1ea", font=("Segoe UI", 10))
        style.configure("CardBody.TLabel", background="#fffaf1", font=("Segoe UI", 10))
        style.configure("Accent.TButton", font=("Segoe UI Semibold", 10))

    def _build_ui(self) -> None:
        root_frame = ttk.Frame(self.root, padding=20, style="Root.TFrame")
        root_frame.pack(fill="both", expand=True)

        ttk.Label(root_frame, text=APP_TITLE, style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            root_frame,
            text="Drag a PDF into the drop zone, then export every page as its own PNG image.",
            style="Body.TLabel",
        ).pack(anchor="w", pady=(6, 18))

        self.drop_zone = tk.Label(
            root_frame,
            text="Drop PDF Here",
            bg="#fffaf1",
            fg="#3e3428",
            relief="solid",
            bd=2,
            font=("Segoe UI Semibold", 18),
            padx=20,
            pady=40,
        )
        self.drop_zone.pack(fill="x")

        controls = ttk.Frame(root_frame, style="Root.TFrame")
        controls.pack(fill="x", pady=(14, 0))
        controls.columnconfigure(1, weight=1)

        ttk.Label(controls, text="PDF file", style="Body.TLabel").grid(row=0, column=0, sticky="w", pady=6)
        ttk.Entry(controls, textvariable=self.pdf_path).grid(row=0, column=1, sticky="ew", padx=(10, 10), pady=6)
        ttk.Button(controls, text="Choose PDF", command=self.choose_pdf).grid(row=0, column=2, sticky="ew", pady=6)

        ttk.Label(controls, text="Output folder", style="Body.TLabel").grid(row=1, column=0, sticky="w", pady=6)
        ttk.Entry(controls, textvariable=self.output_dir).grid(row=1, column=1, sticky="ew", padx=(10, 10), pady=6)
        ttk.Button(controls, text="Choose Folder", command=self.choose_output_dir).grid(row=1, column=2, sticky="ew", pady=6)

        ttk.Label(controls, text="Resolution", style="Body.TLabel").grid(row=2, column=0, sticky="w", pady=6)
        dpi_box = ttk.Combobox(
            controls,
            textvariable=self.dpi,
            values=(120, 150, 200, 300, 400),
            state="readonly",
        )
        dpi_box.grid(row=2, column=1, sticky="w", padx=(10, 0), pady=6)
        dpi_box.current(2)

        info_card = ttk.Frame(root_frame, padding=16, style="Card.TFrame")
        info_card.pack(fill="x", pady=(18, 0))

        ttk.Label(info_card, textvariable=self.status_text, style="CardBody.TLabel", wraplength=620).pack(anchor="w")
        ttk.Label(info_card, textvariable=self.progress_text, style="CardBody.TLabel", wraplength=620).pack(
            anchor="w",
            pady=(10, 0),
        )

        self.progress_bar = ttk.Progressbar(root_frame, mode="determinate")
        self.progress_bar.pack(fill="x", pady=(16, 0))

        action_row = ttk.Frame(root_frame, style="Root.TFrame")
        action_row.pack(fill="x", pady=(16, 0))

        ttk.Button(action_row, text="Extract Pages", style="Accent.TButton", command=self.start_extraction).pack(
            side="left"
        )
        ttk.Button(action_row, text="Reset", command=self.reset_form).pack(side="left", padx=(10, 0))

        if TkinterDnD and DND_FILES:
            self.drop_zone.drop_target_register(DND_FILES)
            self.drop_zone.dnd_bind("<<Drop>>", self.on_drop)
            self.drop_zone.dnd_bind("<<DragEnter>>", lambda _event: self._set_drop_zone_active(True))
            self.drop_zone.dnd_bind("<<DragLeave>>", lambda _event: self._set_drop_zone_active(False))

    def _refresh_drop_hint(self) -> None:
        if TkinterDnD and DND_FILES:
            self.drop_zone.configure(text="Drop PDF Here")
        else:
            self.drop_zone.configure(text="Drag-and-drop unavailable\nInstall tkinterdnd2 to enable it")
            self.status_text.set(
                "Drag-and-drop support is unavailable right now. You can still choose a PDF with the button."
            )

    def _set_drop_zone_active(self, active: bool) -> None:
        self.drop_zone.configure(bg="#f7e1ad" if active else "#fffaf1")

    def _set_pdf_path(self, path_text: str) -> None:
        pdf_path = Path(path_text).expanduser()
        if pdf_path.suffix.lower() != ".pdf":
            messagebox.showerror("Invalid file", "Please choose a PDF file.")
            return

        self.pdf_path.set(str(pdf_path))
        if not self.output_dir.get().strip():
            self.output_dir.set(str(self._default_output_dir(pdf_path)))

        self.status_text.set(f"Ready to extract pages from: {pdf_path.name}")
        self.progress_text.set("Idle")
        self.progress_bar.configure(value=0, maximum=100)

    def _default_output_dir(self, pdf_path: Path) -> Path:
        return pdf_path.with_name(f"{pdf_path.stem}_pages")

    def _unique_output_dir(self, base_dir: Path) -> Path:
        if not base_dir.exists():
            return base_dir

        suffix = 1
        while True:
            candidate = base_dir.with_name(f"{base_dir.name}_{suffix}")
            if not candidate.exists():
                return candidate
            suffix += 1

    def choose_pdf(self) -> None:
        selected = filedialog.askopenfilename(
            title="Choose a PDF file",
            filetypes=[("PDF files", "*.pdf")],
        )
        if selected:
            self._set_pdf_path(selected)

    def choose_output_dir(self) -> None:
        selected = filedialog.askdirectory(title="Choose output folder")
        if selected:
            self.output_dir.set(selected)

    def on_drop(self, event: tk.Event) -> None:
        self._set_drop_zone_active(False)
        dropped_items = self.root.tk.splitlist(event.data)
        for item in dropped_items:
            if item.lower().endswith(".pdf"):
                self._set_pdf_path(item)
                return
        messagebox.showerror("Invalid file", "Only PDF files can be dropped here.")

    def reset_form(self) -> None:
        if self.is_processing:
            return

        self.pdf_path.set("")
        self.output_dir.set("")
        self.dpi.set(DEFAULT_DPI)
        self.status_text.set("Drop a PDF here or choose one with the button below.")
        self.progress_text.set("Idle")
        self.progress_bar.configure(value=0, maximum=100)

    def start_extraction(self) -> None:
        if self.is_processing:
            return
        if fitz is None:
            messagebox.showerror(
                "Missing dependency",
                "PyMuPDF is not installed.\n\nInstall it with:\n\npip install -r requirements.txt",
            )
            return

        pdf_value = self.pdf_path.get().strip()
        if not pdf_value:
            messagebox.showerror("Missing PDF", "Choose or drop a PDF file first.")
            return

        pdf_path = Path(pdf_value)
        if not pdf_path.is_file():
            messagebox.showerror("Missing PDF", "The selected PDF file does not exist.")
            return

        output_value = self.output_dir.get().strip()
        if output_value:
            output_dir = Path(output_value)
        else:
            output_dir = self._unique_output_dir(self._default_output_dir(pdf_path))
        self.output_dir.set(str(output_dir))

        self.is_processing = True
        self.progress_bar.configure(value=0)
        self.status_text.set(f"Extracting pages from {pdf_path.name}...")
        self.progress_text.set("Preparing document...")

        worker = threading.Thread(
            target=self._extract_pages_worker,
            args=(pdf_path, output_dir, self.dpi.get()),
            daemon=True,
        )
        worker.start()

    def _extract_pages_worker(self, pdf_path: Path, output_dir: Path, dpi: int) -> None:
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            with fitz.open(pdf_path) as document:
                total_pages = len(document)
                if total_pages == 0:
                    raise ValueError("The PDF does not contain any pages.")

                self._ui(lambda: self.progress_bar.configure(maximum=total_pages))
                scale = dpi / 72
                matrix = fitz.Matrix(scale, scale)

                for index, page in enumerate(document, start=1):
                    image_name = f"{pdf_path.stem}_page_{index:03d}.png"
                    image_path = output_dir / image_name
                    pixmap = page.get_pixmap(matrix=matrix, alpha=False)
                    pixmap.save(image_path)

                    self._ui(
                        lambda current=index, total=total_pages: self._update_progress(
                            current,
                            total,
                        )
                    )

            self._ui(lambda: self._finish_success(output_dir, total_pages))
        except Exception as exc:  # pragma: no cover - UI error surface
            self._ui(lambda: self._finish_error(str(exc)))

    def _update_progress(self, current_page: int, total_pages: int) -> None:
        self.progress_bar.configure(value=current_page)
        self.progress_text.set(f"Saved page {current_page} of {total_pages}.")

    def _finish_success(self, output_dir: Path, total_pages: int) -> None:
        self.is_processing = False
        self.status_text.set(f"Finished extracting {total_pages} page(s).")
        self.progress_text.set(f"Images saved to: {output_dir}")
        messagebox.showinfo("Extraction complete", f"Saved {total_pages} page(s) to:\n{output_dir}")

    def _finish_error(self, error_message: str) -> None:
        self.is_processing = False
        self.status_text.set("Extraction failed.")
        self.progress_text.set(error_message)
        messagebox.showerror("Extraction failed", error_message)

    def _ui(self, callback: Callable[[], None]) -> None:
        self.root.after(0, callback)


def create_root() -> tk.Misc:
    if TkinterDnD:
        return TkinterDnD.Tk()
    return tk.Tk()


def main() -> None:
    root = create_root()
    app = PDFPageExtractorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
