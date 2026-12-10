
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import cairosvg
import subprocess
import tempfile
import shutil
import threading
import copy
import xml.etree.ElementTree as ET
from dataclasses import dataclass


SVG_NAMESPACE = "http://www.w3.org/2000/svg"
INKSCAPE_NAMESPACE = "http://www.inkscape.org/namespaces/inkscape"
NON_RENDERING_ELEMENTS = {
    "defs", "metadata", "title", "desc", "style", "script", "namedview"
}


@dataclass(frozen=True)
class SvgLayer:
    name: str
    svg_data: bytes


def _element_name(element):
    return element.tag.rsplit("}", 1)[-1]


def _set_hidden(element):
    style = element.get("style", "")
    declarations = [
        declaration for declaration in style.split(";")
        if declaration.strip()
        and declaration.split(":", 1)[0].strip().lower() != "display"
    ]
    declarations.append("display:none")
    element.set("style", ";".join(declarations))


def _svg_layers(svg_file):
    ET.register_namespace("", SVG_NAMESPACE)
    ET.register_namespace("inkscape", INKSCAPE_NAMESPACE)

    root = ET.fromstring(svg_file.read_bytes())
    renderable = [
        (index, child) for index, child in enumerate(root)
        if _element_name(child) not in NON_RENDERING_ELEMENTS
    ]

    if not renderable:
        return [SvgLayer("Artwork", ET.tostring(root, encoding="utf-8"))]

    layers = []
    for index, child in renderable:
        layer_root = copy.deepcopy(root)
        children = list(layer_root)
        for other_index, other in enumerate(children):
            if other_index != index and _element_name(other) not in NON_RENDERING_ELEMENTS:
                _set_hidden(other)

        name = (
            child.get(f"{{{INKSCAPE_NAMESPACE}}}label")
            or child.get("id")
            or f"Artwork {len(layers) + 1}"
        )
        layers.append(SvgLayer(
            name,
            ET.tostring(layer_root, encoding="utf-8")
        ))

    return layers


class SVGConverter:
    def __init__(self, root):
        self.root = root
        self.root.title("SVG Batch Converter")
        self.root.geometry("620x500")
        self.root.minsize(520, 420)

        self.files = []
        self.destination = tk.StringVar(value="")
        self.output_format = tk.StringVar(value="PDF")
        self.dpi = tk.IntVar(value=300)

        self.create_gui()

    def create_gui(self):
        main = ttk.Frame(self.root, padding=15)
        main.pack(fill="both", expand=True)

        # File selection
        ttk.Label(
            main, text="SVG Files",
            font=("Arial", 12, "bold")
        ).pack(anchor="w")

        file_frame = ttk.Frame(main)
        file_frame.pack(fill="x", pady=5)

        self.file_label = ttk.Label(
            file_frame, text="No files selected"
        )
        self.file_label.pack(side="left", expand=True, fill="x")

        ttk.Button(
            file_frame,
            text="Select Files",
            command=self.select_files
        ).pack(side="right")

        # File list
        self.file_list = tk.Listbox(main, height=8)
        self.file_list.pack(fill="both", expand=True, pady=5)

        ttk.Button(
            main,
            text="Clear Selection",
            command=self.clear_files
        ).pack(anchor="e")

        ttk.Separator(main).pack(fill="x", pady=12)

        # Output format
        ttk.Label(
            main, text="Output Format",
            font=("Arial", 12, "bold")
        ).pack(anchor="w")

        formats = ttk.Frame(main)
        formats.pack(fill="x", pady=8)

        for fmt in ["PDF", "AI-compatible", "PSD"]:
            ttk.Radiobutton(
                formats,
                text=fmt,
                variable=self.output_format,
                value=fmt,
                command=self.update_options
            ).pack(side="left", padx=12)

        # DPI
        dpi_frame = ttk.Frame(main)
        dpi_frame.pack(fill="x", pady=5)

        ttk.Label(
            dpi_frame, text="Rasterization DPI:"
        ).pack(side="left")

        self.dpi_spin = ttk.Spinbox(
            dpi_frame,
            from_=72,
            to=1200,
            increment=50,
            textvariable=self.dpi,
            width=8
        )
        self.dpi_spin.pack(side="left", padx=8)

        ttk.Label(
            dpi_frame,
            text="(PSD output)"
        ).pack(side="left")

        ttk.Separator(main).pack(fill="x", pady=12)

        # Destination
        ttk.Label(
            main, text="Destination Folder",
            font=("Arial", 12, "bold")
        ).pack(anchor="w")

        dest_frame = ttk.Frame(main)
        dest_frame.pack(fill="x", pady=5)

        self.dest_label = ttk.Label(
            dest_frame,
            text="Original file locations",
            foreground="gray"
        )
        self.dest_label.pack(
            side="left", fill="x", expand=True
        )

        ttk.Button(
            dest_frame,
            text="Browse",
            command=self.select_destination
        ).pack(side="right")

        ttk.Button(
            main,
            text="Reset Destination",
            command=self.reset_destination
        ).pack(anchor="e")

        # Progress
        self.progress = ttk.Progressbar(
            main, mode="determinate"
        )
        self.progress.pack(fill="x", pady=(15, 5))

        self.status = ttk.Label(main, text="Ready")
        self.status.pack(anchor="w")

        # Convert
        self.convert_button = ttk.Button(
            main,
            text="Convert Files",
            command=self.start_conversion
        )
        self.convert_button.pack(fill="x", pady=12)

    def select_files(self):
        selected = filedialog.askopenfilenames(
            title="Select SVG Files",
            filetypes=[("SVG Files", "*.svg")]
        )

        for file in selected:
            path = Path(file)

            if path not in self.files:
                self.files.append(path)
                self.file_list.insert("end", path.name)

    def clear_files(self):
        self.files.clear()
        self.file_list.delete(0, "end")

    def select_destination(self):
        folder = filedialog.askdirectory(
            title="Choose Destination Folder"
        )

        if folder:
            self.destination.set(folder)
            self.dest_label.config(
                text=folder,
                foreground="black"
            )

    def reset_destination(self):
        self.destination.set("")
        self.dest_label.config(
            text="Original file locations",
            foreground="gray"
        )

    def update_options(self):
        is_psd = self.output_format.get() == "PSD"

        self.dpi_spin.config(
            state="normal" if is_psd else "disabled"
        )

    def convert_one(self, svg_file):
        fmt = self.output_format.get()

        extensions = {
            "PDF": ".pdf",
            "AI-compatible": ".ai",
            "PSD": ".psd"
        }

        extension = extensions[fmt]

        output_dir = (
            Path(self.destination.get())
            if self.destination.get()
            else svg_file.parent
        )

        output_dir.mkdir(parents=True, exist_ok=True)

        output_file = output_dir / (
            svg_file.stem + extension
        )

        if fmt == "PDF":
            # Preserve vector paths in PDF.
            cairosvg.svg2pdf(
                url=str(svg_file),
                write_to=str(output_file)
            )

        elif fmt == "AI-compatible":
            # PDF-compatible content, not native AI.
            # Illustrator compatibility should be tested.
            pdf_data = cairosvg.svg2pdf(
                url=str(svg_file)
            )

            output_file.write_bytes(pdf_data)

        elif fmt == "PSD":
            layers = _svg_layers(svg_file)
            with tempfile.TemporaryDirectory() as temp:
                composite_png = Path(temp) / "composite.png"
                cairosvg.svg2png(
                    url=str(svg_file),
                    write_to=str(composite_png),
                    dpi=self.dpi.get()
                )
                command = ["magick", str(composite_png)]
                for index, layer in enumerate(layers):
                    png_file = Path(temp) / f"layer_{index}.png"
                    cairosvg.svg2png(
                        bytestring=layer.svg_data,
                        url=str(svg_file),
                        write_to=str(png_file),
                        dpi=self.dpi.get()
                    )
                    command.extend([
                        "-label", layer.name, str(png_file)
                    ])

                command.extend([
                    "-units", "PixelsPerInch",
                    "-density", str(self.dpi.get()),
                    str(output_file)
                ])
                subprocess.run(
                    command,
                    check=True,
                    capture_output=True,
                    text=True
                )

        return output_file

    def start_conversion(self):
        if not self.files:
            messagebox.showwarning(
                "No Files",
                "Please select at least one SVG file."
            )
            return

        if self.output_format.get() == "PSD":
            if shutil.which("magick") is None:
                messagebox.showerror(
                    "Missing Dependency",
                    "ImageMagick was not found.\n"
                    "Install it with:\n"
                    "conda install -c conda-forge imagemagick"
                )
                return

        self.convert_button.config(state="disabled")
        self.progress["value"] = 0
        self.progress["maximum"] = len(self.files)

        threading.Thread(
            target=self.run_conversion,
            daemon=True
        ).start()

    def run_conversion(self):
        total = len(self.files)
        successful = 0
        errors = []

        for index, svg_file in enumerate(self.files):
            self.root.after(
                0,
                lambda i=index, name=svg_file.name:
                self.status.config(
                    text=f"Converting {i + 1}/{total}: {name}"
                )
            )

            try:
                self.convert_one(svg_file)
                successful += 1

            except Exception as error:
                errors.append(
                    f"{svg_file.name}: {error}"
                )

            self.root.after(
                0,
                lambda value=index + 1:
                self.progress.config(value=value)
            )

        self.root.after(
            0,
            lambda: self.finish_conversion(
                successful, total, errors
            )
        )

    def finish_conversion(self, successful, total, errors):
        self.convert_button.config(state="normal")

        self.status.config(
            text=f"Finished: {successful}/{total} converted"
        )

        summary = (
            f"Conversion complete!\n\n"
            f"Successful: {successful}\n"
            f"Failed: {len(errors)}"
        )

        if errors:
            summary += "\n\nErrors:\n" + "\n".join(errors)

            messagebox.showwarning(
                "Conversion Finished", summary
            )
        else:
            messagebox.showinfo(
                "Conversion Finished", summary
            )


if __name__ == "__main__":
    root = tk.Tk()
    app = SVGConverter(root)
    root.mainloop()
