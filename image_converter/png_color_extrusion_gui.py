#!/usr/bin/env python3
"""
PNG color extrusion for acrylic-print bleed.

Requirements:
    python -m pip install Pillow numpy scipy

What it does:
- Select one or more transparent PNG files.
- Convert the requested bleed distance in millimeters to pixels using the
  user-specified DPI.
- For transparent pixels within that distance, copy RGB from the nearest
  non-transparent source pixel.
- Make the newly extruded pixels fully opaque so the artwork visibly extends
  beyond its original silhouette.
- Leave all original pixels unchanged.
- Save files as "<original_name>_extruded.png".

Transparent holes enclosed inside the artwork are left untouched. Extrusion is
applied only to transparent regions connected to the outside of the canvas.
"""

from pathlib import Path
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np
from PIL import Image
from scipy import ndimage


def extrude_png(input_path: Path, output_path: Path, bleed_mm: float, dpi: float):
    """Create a color-extruded underlay, then composite the untouched original over it."""
    with Image.open(input_path) as im:
        original = im.convert("RGBA")
        rgba = np.array(original, dtype=np.uint8)

    alpha = rgba[:, :, 3]
    source_mask = alpha > 0

    if not np.any(source_mask):
        raise ValueError("The PNG is completely transparent.")
    if np.all(source_mask):
        raise ValueError("The PNG has no transparent pixels to expand into.")

    radius_px = int(round(bleed_mm * dpi / 25.4))
    if radius_px < 1:
        raise ValueError(
            f"{bleed_mm:g} mm at {dpi:g} DPI rounds to 0 pixels. "
            "Increase the bleed distance or DPI."
        )

    # Only expand into transparent pixels connected to the canvas exterior;
    # enclosed transparent holes are deliberately left alone.
    transparent = ~source_mask
    seeds = np.zeros_like(transparent, dtype=bool)
    seeds[0, :] = transparent[0, :]
    seeds[-1, :] = transparent[-1, :]
    seeds[:, 0] |= transparent[:, 0]
    seeds[:, -1] |= transparent[:, -1]
    exterior_transparent = ndimage.binary_propagation(seeds, mask=transparent)

    # Distance and nearest-source coordinates for every pixel. Pixels inside
    # the artwork map to themselves (distance zero), so the underlay also
    # reaches slightly beneath the original anti-aliased edge pixels.
    distances, nearest_indices = ndimage.distance_transform_edt(
        ~source_mask, return_indices=True
    )
    outer_bleed = exterior_transparent & (distances <= radius_px)

    # Build a fully opaque underlay over the original footprint plus the
    # outward bleed. The original RGBA artwork is then composited above it.
    # This overlap prevents hairline gaps while retaining the original artwork
    # as the top layer in the compositing operation.
    underlay_mask = source_mask | outer_bleed
    underlay = np.zeros_like(rgba)
    underlay_y = nearest_indices[0][underlay_mask]
    underlay_x = nearest_indices[1][underlay_mask]
    underlay[underlay_mask, :3] = rgba[underlay_y, underlay_x, :3]
    underlay[underlay_mask, 3] = 255

    underlay_image = Image.fromarray(underlay, mode="RGBA")
    result_image = Image.alpha_composite(underlay_image, original)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    result_image.save(output_path, format="PNG", dpi=(dpi, dpi))

    return radius_px, int(np.count_nonzero(outer_bleed))


class ExtrusionApp:
    def __init__(self, root):
        self.root = root
        self.root.title("PNG Color Extrusion for Acrylic Bleed")
        self.root.geometry("700x520")
        self.root.minsize(620, 460)

        self.files = []
        self.output_dir = tk.StringVar(value="")
        self.bleed_mm = tk.StringVar(value="2.0")
        self.dpi = tk.StringVar(value="300")
        self.status = tk.StringVar(value="Select one or more transparent PNG files.")
        self.busy = False

        self._build_ui()

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=16)
        main.pack(fill="both", expand=True)

        ttk.Label(
            main, text="PNG Color Extrusion", font=("TkDefaultFont", 16, "bold")
        ).pack(anchor="w")
        ttk.Label(
            main,
            text=(
                "Extends each outer edge pixel's color into transparency. "
                "New bleed pixels are made opaque."
            ),
            wraplength=650,
        ).pack(anchor="w", pady=(4, 14))

        file_row = ttk.Frame(main)
        file_row.pack(fill="x")
        ttk.Button(file_row, text="Select PNGs…", command=self.select_files).pack(side="left")
        self.file_count_label = ttk.Label(file_row, text="No files selected")
        self.file_count_label.pack(side="left", padx=10)

        list_frame = ttk.Frame(main)
        list_frame.pack(fill="both", expand=True, pady=(8, 12))
        self.file_list = tk.Listbox(list_frame, height=8, selectmode="extended")
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.file_list.yview)
        self.file_list.configure(yscrollcommand=scrollbar.set)
        self.file_list.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        settings = ttk.LabelFrame(main, text="Extrusion settings", padding=10)
        settings.pack(fill="x", pady=(0, 10))

        row1 = ttk.Frame(settings)
        row1.pack(fill="x")
        ttk.Label(row1, text="Bleed distance (mm):").pack(side="left")
        ttk.Entry(row1, textvariable=self.bleed_mm, width=10).pack(side="left", padx=(6, 22))
        ttk.Label(row1, text="Resolution (DPI):").pack(side="left")
        ttk.Entry(row1, textvariable=self.dpi, width=10).pack(side="left", padx=6)

        ttk.Label(
            settings,
            text="Pixel expansion = mm × DPI ÷ 25.4. Default resolution is 300 DPI.",
            foreground="#555555",
        ).pack(anchor="w", pady=(7, 0))

        output = ttk.LabelFrame(main, text="Output folder", padding=10)
        output.pack(fill="x", pady=(0, 12))
        output_row = ttk.Frame(output)
        output_row.pack(fill="x")
        self.output_label = ttk.Label(
            output_row, text="Same folder as the first selected PNG", wraplength=500
        )
        self.output_label.pack(side="left", fill="x", expand=True)
        ttk.Button(output_row, text="Browse…", command=self.choose_output_dir).pack(side="right")
        ttk.Button(output, text="Use source file folder(s)", command=self.reset_output_dir).pack(
            anchor="w", pady=(6, 0)
        )

        action_row = ttk.Frame(main)
        action_row.pack(fill="x")
        self.progress = ttk.Progressbar(action_row, mode="indeterminate")
        self.progress.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.run_button = ttk.Button(action_row, text="Convert Image(s)", command=self.start)
        self.run_button.pack(side="right")

        ttk.Label(main, textvariable=self.status, wraplength=650).pack(anchor="w", pady=(10, 0))

    def select_files(self):
        chosen = filedialog.askopenfilenames(
            title="Select transparent PNG files",
            filetypes=[("PNG images", "*.png"), ("All files", "*.*")],
        )
        if not chosen:
            return
        self.files = [Path(p) for p in chosen]
        self.file_list.delete(0, tk.END)
        for path in self.files:
            self.file_list.insert(tk.END, str(path))
        self.file_count_label.config(text=f"{len(self.files)} file(s) selected")

        # Default to the folder containing the first selected image.
        self.output_dir.set("")
        self.output_label.config(text=f"Same folder as each source PNG (first: {self.files[0].parent})")
        self.status.set("Ready. Set the bleed distance and DPI, then click Convert Image(s).")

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
        if self.files:
            self.output_label.config(
                text=f"Same folder as each source PNG (first: {self.files[0].parent})"
            )
        else:
            self.output_label.config(text="Same folder as each source PNG")

    def start(self):
        if self.busy:
            return
        if not self.files:
            messagebox.showwarning("No files selected", "Please select at least one PNG.")
            return
        try:
            bleed = float(self.bleed_mm.get())
            dpi = float(self.dpi.get())
            if bleed <= 0 or dpi <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror(
                "Invalid settings",
                "Bleed distance and DPI must both be positive numbers.",
            )
            return

        self.busy = True
        self.run_button.config(state="disabled")
        self.progress.start(10)
        self.status.set("Converting image(s)…")
        worker = threading.Thread(target=self._process_files, args=(bleed, dpi), daemon=True)
        worker.start()

    def _process_files(self, bleed, dpi):
        successes = []
        failures = []
        selected_output = self.output_dir.get().strip()

        for source in self.files:
            try:
                destination_dir = Path(selected_output) if selected_output else source.parent
                if source.stem.lower().endswith("_extruded"):
                    output_name = f"{source.stem}_again.png"
                else:
                    output_name = f"{source.stem}_extruded.png"
                destination = destination_dir / output_name

                radius_px, count = extrude_png(source, destination, bleed, dpi)
                successes.append(
                    f"{source.name} → {destination.name} ({radius_px} px, {count:,} pixels)"
                )
            except Exception as exc:
                failures.append(f"{source.name}: {exc}")

        self.root.after(0, lambda: self._finish(successes, failures))

    def _finish(self, successes, failures):
        self.progress.stop()
        self.busy = False
        self.run_button.config(state="normal")

        lines = []
        if successes:
            lines.append(f"Successfully processed {len(successes)} file(s):")
            lines.extend(successes)
        if failures:
            lines.append("")
            lines.append(f"Failed: {len(failures)} file(s)")
            lines.extend(failures)

        self.status.set(
            f"Finished: {len(successes)} succeeded, {len(failures)} failed. "
            "See the results window for details."
        )
        messagebox.showinfo("Extrusion complete", "\n".join(lines) if lines else "No files processed.")


def main():
    root = tk.Tk()
    try:
        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")
    except Exception:
        pass
    ExtrusionApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
