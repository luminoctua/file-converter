#!/usr/bin/env python3
"""Optimize selected images into a chosen format under a per-image size limit."""

from io import BytesIO
from pathlib import Path
import math
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import List, Optional, Tuple

from PIL import Image, ImageOps


IMAGE_FILE_TYPES = [
    ("Image files", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp"),
    ("All files", "*.*"),
]
WEBP_QUALITY_MIN = 1
WEBP_QUALITY_MAX = 95
OUTPUT_FORMATS = {
    "WebP": ("WEBP", ".webp"),
    "JPEG": ("JPEG", ".jpg"),
    "PNG": ("PNG", ".png"),
    "TIFF": ("TIFF", ".tif"),
    "BMP": ("BMP", ".bmp"),
}


def optimize_image(
    source_path: Path, output_path: Path, max_bytes: int, output_format: str
) -> int:
    """Write an optimized image in output_format that fits max_bytes."""
    if max_bytes < 1:
        raise ValueError("The maximum file size must be at least one byte.")
    if output_format not in {value[0] for value in OUTPUT_FORMATS.values()}:
        raise ValueError(f"Unsupported output format: {output_format}")

    with Image.open(source_path) as source:
        if getattr(source, "is_animated", False) and getattr(source, "n_frames", 1) > 1:
            raise ValueError("Animated images are not supported.")

        image = ImageOps.exif_transpose(source)
        image.load()
        has_alpha = "A" in image.getbands() or "transparency" in image.info
        image = image.convert("RGBA" if has_alpha else "RGB")
        icc_profile = source.info.get("icc_profile")

    if output_format == "JPEG" and image.mode == "RGBA":
        background = Image.new("RGB", image.size, (255, 255, 255))
        background.paste(image, mask=image.getchannel("A"))
        image = background

    def encode(quality: int, format_name: str) -> bytes:
        buffer = BytesIO()
        save_options = {}
        if format_name == "WEBP":
            save_options.update(quality=quality, method=6)
        elif format_name == "JPEG":
            save_options.update(quality=quality, optimize=True, progressive=True)
        if icc_profile and format_name != "BMP":
            save_options["icc_profile"] = icc_profile
        image.save(buffer, format=format_name, **save_options)
        return buffer.getvalue()

    best_data = None
    if output_format in ("WEBP", "JPEG"):
        low, high = WEBP_QUALITY_MIN, WEBP_QUALITY_MAX
        while low <= high:
            quality = (low + high) // 2
            data = encode(quality, output_format)
            if len(data) <= max_bytes:
                best_data = data
                low = quality + 1
            else:
                high = quality - 1
    elif output_format == "PNG":
        best_data = encode(0, output_format)
        if len(best_data) > max_bytes:
            best_data = None
            low, high = 2, 256
            while low <= high:
                colors = (low + high) // 2
                quantized = image.quantize(
                    colors=colors,
                    method=Image.Quantize.FASTOCTREE,
                )
                buffer = BytesIO()
                png_options = {"format": "PNG", "optimize": True}
                if icc_profile:
                    png_options["icc_profile"] = icc_profile
                quantized.save(buffer, **png_options)
                data = buffer.getvalue()
                if len(data) <= max_bytes:
                    best_data = data
                    low = colors + 1
                else:
                    high = colors - 1
    else:
        buffer = BytesIO()
        save_options = {}
        if output_format == "TIFF":
            save_options["compression"] = "tiff_adobe_deflate"
        if icc_profile and output_format != "BMP":
            save_options["icc_profile"] = icc_profile
        image.save(buffer, format=output_format, **save_options)
        best_data = buffer.getvalue()
        if len(best_data) > max_bytes:
            best_data = None

    if best_data is None:
        raise ValueError(f"Could not fit the image under {max_bytes:,} bytes as {output_format}.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(best_data)
    return len(best_data)


def available_output_path(source_path: Path, output_dir: Path, extension: str) -> Path:
    """Choose a new output name without overwriting an existing file."""
    base_name = f"{source_path.stem}_optimized"
    candidate = output_dir / f"{base_name}{extension}"
    index = 2
    while candidate.exists():
        candidate = output_dir / f"{base_name}_{index}{extension}"
        index += 1
    return candidate


class ImageOptimizerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Image Size Optimizer")
        self.root.geometry("700x500")
        self.root.minsize(600, 430)

        self.files: List[Path] = []
        self.output_dir = tk.StringVar(value="")
        self.size_limit = tk.StringVar(value="500")
        self.size_unit = tk.StringVar(value="KB")
        self.output_format = tk.StringVar(value="WebP")
        self.status = tk.StringVar(value="Select one or more images to begin.")
        self.busy = False

        self._build_ui()

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=16)
        main.pack(fill="both", expand=True)

        ttk.Label(main, text="Image Size Optimizer", font=("TkDefaultFont", 16, "bold")).pack(
            anchor="w"
        )
        ttk.Label(
            main,
            text=(
                "Choose an output format and per-image size limit. JPEG and WebP "
                "quality, or PNG color count, is reduced as needed. JPEG uses a "
                "white background for transparent areas."
            ),
            wraplength=650,
        ).pack(anchor="w", pady=(4, 14))

        file_row = ttk.Frame(main)
        file_row.pack(fill="x")
        ttk.Button(file_row, text="Select Images…", command=self.select_files).pack(side="left")
        self.file_count_label = ttk.Label(file_row, text="No images selected")
        self.file_count_label.pack(side="left", padx=10)

        list_frame = ttk.Frame(main)
        list_frame.pack(fill="both", expand=True, pady=(8, 12))
        self.file_list = tk.Listbox(list_frame, height=8, selectmode="extended")
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.file_list.yview)
        self.file_list.configure(yscrollcommand=scrollbar.set)
        self.file_list.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        format_row = ttk.Frame(main)
        format_row.pack(fill="x", pady=(0, 10))
        ttk.Label(format_row, text="Output format:").pack(side="left")
        ttk.Combobox(
            format_row,
            textvariable=self.output_format,
            values=tuple(OUTPUT_FORMATS),
            state="readonly",
            width=10,
        ).pack(side="left", padx=(8, 0))

        settings = ttk.LabelFrame(main, text="Size limit", padding=10)
        settings.pack(fill="x", pady=(0, 10))
        ttk.Label(settings, text="Maximum size per image:").pack(side="left")
        ttk.Entry(settings, textvariable=self.size_limit, width=12).pack(
            side="left", padx=(8, 4)
        )
        ttk.Combobox(
            settings,
            textvariable=self.size_unit,
            values=("KB", "MB"),
            state="readonly",
            width=5,
        ).pack(side="left")

        output = ttk.LabelFrame(main, text="Output folder", padding=10)
        output.pack(fill="x", pady=(0, 12))
        output_row = ttk.Frame(output)
        output_row.pack(fill="x")
        self.output_label = ttk.Label(
            output_row, text="Same folder as each source image", wraplength=500
        )
        self.output_label.pack(side="left", fill="x", expand=True)
        ttk.Button(output_row, text="Browse…", command=self.choose_output_dir).pack(side="right")
        ttk.Button(output, text="Use source folders", command=self.reset_output_dir).pack(
            anchor="w", pady=(6, 0)
        )

        action_row = ttk.Frame(main)
        action_row.pack(fill="x")
        self.progress = ttk.Progressbar(action_row, mode="indeterminate")
        self.progress.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.run_button = ttk.Button(action_row, text="Convert Image", command=self.start)
        self.run_button.pack(side="right")

        ttk.Label(main, textvariable=self.status, wraplength=650).pack(anchor="w", pady=(10, 0))

    def select_files(self):
        chosen = filedialog.askopenfilenames(
            title="Select images",
            filetypes=IMAGE_FILE_TYPES,
        )
        if not chosen:
            return

        self.files = [Path(path) for path in chosen]
        self.file_list.delete(0, tk.END)
        for path in self.files:
            self.file_list.insert(tk.END, str(path))
        self.file_count_label.config(text=f"{len(self.files)} image(s) selected")

        self.output_dir.set("")
        self.output_label.config(text="Same folder as each source image")
        self.status.set("Ready. Set the size limit, then click Convert Image.")

    def choose_output_dir(self):
        initial = self.files[0].parent if self.files else Path.home()
        chosen = filedialog.askdirectory(
            title="Choose output folder",
            initialdir=str(initial),
        )
        if chosen:
            self.output_dir.set(chosen)
            self.output_label.config(text=chosen)

    def reset_output_dir(self):
        self.output_dir.set("")
        self.output_label.config(text="Same folder as each source image")

    def start(self):
        if self.busy:
            return
        if not self.files:
            messagebox.showwarning("No images selected", "Please select at least one image.")
            return

        try:
            limit = float(self.size_limit.get())
            if not math.isfinite(limit) or limit <= 0:
                raise ValueError
            multiplier = 1024 if self.size_unit.get() == "KB" else 1024 * 1024
            max_bytes = int(limit * multiplier)
            if max_bytes < 1:
                raise ValueError
        except ValueError:
            messagebox.showerror(
                "Invalid size limit",
                "Enter a positive size limit of at least one byte.",
            )
            return

        output_format = OUTPUT_FORMATS[self.output_format.get()][0]
        extension = OUTPUT_FORMATS[self.output_format.get()][1]
        selected_output = self.output_dir.get().strip()
        output_dir = Path(selected_output) if selected_output else None
        files = tuple(self.files)

        self.busy = True
        self.run_button.config(state="disabled")
        self.progress.start(10)
        self.status.set("Optimizing image(s)…")
        worker = threading.Thread(
            target=self._process_files,
            args=(files, output_dir, max_bytes, output_format, extension),
            daemon=True,
        )
        worker.start()

    def _process_files(
        self,
        files: Tuple[Path, ...],
        output_dir: Optional[Path],
        max_bytes: int,
        output_format: str,
        extension: str,
    ):
        successes = []
        failures = []

        for source in files:
            try:
                destination_dir = output_dir if output_dir is not None else source.parent
                destination = available_output_path(source, destination_dir, extension)
                size = optimize_image(source, destination, max_bytes, output_format)
                successes.append(f"{source.name} → {destination.name} ({size:,} bytes)")
            except (OSError, ValueError, Image.DecompressionBombError) as exc:
                failures.append(f"{source.name}: {exc}")

        self.root.after(0, lambda: self._finish(successes, failures))

    def _finish(self, successes: List[str], failures: List[str]):
        self.progress.stop()
        self.busy = False
        self.run_button.config(state="normal")

        self.status.set(
            f"Finished: {len(successes)} succeeded, {len(failures)} failed. "
            "See the results window for details."
        )
        lines = []
        if successes:
            lines.append(f"Successfully optimized {len(successes)} image(s):")
            lines.extend(successes)
        if failures:
            lines.extend(("", f"Failed: {len(failures)} image(s)", *failures))

        if failures:
            messagebox.showwarning("Optimization finished", "\n".join(lines))
        else:
            messagebox.showinfo("Optimization complete", "\n".join(lines))


def main():
    root = tk.Tk()
    ImageOptimizerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
