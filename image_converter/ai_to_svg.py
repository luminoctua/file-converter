
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path
import subprocess
import shutil
import threading
import queue
import sys


class AIToSVGConverter:
    def __init__(self, root):
        self.root = root
        self.root.title("AI to SVG Converter")
        self.root.geometry("680x520")
        self.root.minsize(560, 420)

        self.files = []
        self.output_folder = None
        self.messages = queue.Queue()
        self.converting = False

        self.inkscape_path = self.find_inkscape()

        self.create_gui()
        self.root.after(100, self.process_messages)

    def find_inkscape(self):
        # Check PATH first
        path = shutil.which("inkscape")
        if path:
            return path

        # Common macOS installation location
        mac_path = Path(
            "/Applications/Inkscape.app/Contents/MacOS/inkscape"
        )
        if mac_path.exists():
            return str(mac_path)

        return ""

    def create_gui(self):
        main = ttk.Frame(self.root, padding=15)
        main.pack(fill="both", expand=True)

        # Header
        ttk.Label(
            main,
            text="AI to SVG Converter",
            font=("Arial", 18, "bold")
        ).pack(anchor="w")

        ttk.Label(
            main,
            text="Convert Adobe Illustrator files into SVG format.",
        ).pack(anchor="w", pady=(2, 15))

        # File selection
        ttk.Label(
            main, text="Input Files", font=("Arial", 11, "bold")
        ).pack(anchor="w")

        file_frame = ttk.Frame(main)
        file_frame.pack(fill="x", pady=5)

        ttk.Button(
            file_frame,
            text="Select AI Files",
            command=self.select_files
        ).pack(side="left")

        ttk.Button(
            file_frame,
            text="Clear",
            command=self.clear_files
        ).pack(side="left", padx=5)

        # File list
        list_frame = ttk.Frame(main)
        list_frame.pack(fill="both", expand=True, pady=5)

        scrollbar = ttk.Scrollbar(list_frame)
        scrollbar.pack(side="right", fill="y")

        self.file_list = tk.Listbox(
            list_frame,
            height=8,
            selectmode="extended",
            yscrollcommand=scrollbar.set
        )
        self.file_list.pack(side="left", fill="both", expand=True)

        scrollbar.config(command=self.file_list.yview)

        # Output folder
        ttk.Label(
            main, text="Output Folder", font=("Arial", 11, "bold")
        ).pack(anchor="w", pady=(12, 3))

        output_frame = ttk.Frame(main)
        output_frame.pack(fill="x")

        self.output_label = ttk.Label(
            output_frame,
            text="Same as input file location (default)",
            foreground="gray"
        )
        self.output_label.pack(side="left", fill="x", expand=True)

        ttk.Button(
            output_frame,
            text="Browse",
            command=self.select_output_folder
        ).pack(side="right")

        ttk.Button(
            output_frame,
            text="Reset",
            command=self.reset_output_folder
        ).pack(side="right", padx=5)

        # Inkscape executable
        ttk.Label(
            main, text="Inkscape Executable", font=("Arial", 11, "bold")
        ).pack(anchor="w", pady=(12, 3))

        exe_frame = ttk.Frame(main)
        exe_frame.pack(fill="x")

        self.exe_var = tk.StringVar(value=self.inkscape_path)

        ttk.Entry(
            exe_frame,
            textvariable=self.exe_var
        ).pack(side="left", fill="x", expand=True)

        ttk.Button(
            exe_frame,
            text="Browse",
            command=self.select_inkscape
        ).pack(side="right", padx=(5, 0))

        # Status
        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(
            main,
            textvariable=self.status_var,
            foreground="gray"
        ).pack(anchor="w", pady=(12, 5))

        self.progress = ttk.Progressbar(
            main,
            mode="determinate"
        )
        self.progress.pack(fill="x", pady=5)

        # Convert button
        self.convert_button = ttk.Button(
            main,
            text="Convert File(s) to SVG",
            command=self.convert_files
        )
        self.convert_button.pack(fill="x", pady=(10, 0))

    def select_files(self):
        selected = filedialog.askopenfilenames(
            title="Select AI Files",
            filetypes=[
                ("Adobe Illustrator Files", "*.ai"),
                ("All Files", "*.*")
            ]
        )

        for file in selected:
            path = Path(file)
            if path not in self.files:
                self.files.append(path)
                self.file_list.insert("end", str(path))

        self.status_var.set(
            f"{len(self.files)} file(s) selected"
        )

    def clear_files(self):
        if self.converting:
            return

        self.files.clear()
        self.file_list.delete(0, "end")
        self.status_var.set("Ready")
        self.progress["value"] = 0

    def select_output_folder(self):
        folder = filedialog.askdirectory(
            title="Select Output Folder"
        )

        if folder:
            self.output_folder = Path(folder)
            self.output_label.config(
                text=str(self.output_folder),
                foreground="black"
            )

    def reset_output_folder(self):
        self.output_folder = None
        self.output_label.config(
            text="Same as input file location (default)",
            foreground="gray"
        )

    def select_inkscape(self):
        path = filedialog.askopenfilename(
            title="Locate Inkscape Executable"
        )

        if path:
            self.exe_var.set(path)

    def convert_files(self):
        if self.converting:
            return

        if not self.files:
            messagebox.showwarning(
                "No Files Selected",
                "Please select at least one AI file."
            )
            return

        exe = self.exe_var.get().strip()

        if not exe or not Path(exe).is_file():
            messagebox.showerror(
                "Inkscape Not Found",
                "Please install Inkscape or locate its executable."
            )
            return

        # Determine output paths
        output_paths = []

        for file in self.files:
            folder = self.output_folder or file.parent
            output_paths.append(folder / f"{file.stem}.svg")

        # Prevent accidental overwriting
        existing = [p for p in output_paths if p.exists()]

        if existing:
            names = "\n".join(str(p) for p in existing[:5])

            if len(existing) > 5:
                names += f"\n...and {len(existing) - 5} more"

            confirm = messagebox.askyesno(
                "Overwrite Existing Files?",
                f"{len(existing)} output file(s) already exist:\n\n"
                f"{names}\n\nOverwrite them?"
            )

            if not confirm:
                return

        self.converting = True
        self.convert_button.config(state="disabled")
        self.progress["value"] = 0
        self.progress["maximum"] = len(self.files)
        self.status_var.set("Converting...")

        threading.Thread(
            target=self.run_conversion,
            args=(exe, output_paths),
            daemon=True
        ).start()

    def run_conversion(self, exe, output_paths):
        successes = 0
        failures = []

        for index, (input_file, output_file) in enumerate(
            zip(self.files, output_paths), start=1
        ):
            try:
                output_file.parent.mkdir(
                    parents=True, exist_ok=True
                )

                command = [
                    exe,
                    str(input_file),
                    f"--export-filename={output_file}"
                ]

                result = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    timeout=300
                )

                if result.returncode != 0:
                    raise RuntimeError(
                        result.stderr.strip() or
                        "Inkscape returned an error."
                    )

                if not output_file.exists():
                    raise RuntimeError(
                        "Output SVG was not created."
                    )

                successes += 1

            except Exception as error:
                failures.append(
                    f"{input_file.name}: {error}"
                )

            self.messages.put(
                ("progress", index, successes, len(failures))
            )

        self.messages.put(
            ("finished", successes, failures)
        )

    def process_messages(self):
        try:
            while True:
                message = self.messages.get_nowait()

                if message[0] == "progress":
                    _, index, successes, failures = message
                    self.progress["value"] = index
                    self.status_var.set(
                        f"Processed {index}/{len(self.files)} "
                        f"| Success: {successes} "
                        f"| Failed: {failures}"
                    )

                elif message[0] == "finished":
                    _, successes, failures = message

                    self.converting = False
                    self.convert_button.config(state="normal")

                    summary = (
                        f"Successfully converted: {successes}\n"
                        f"Failed: {len(failures)}"
                    )

                    if failures:
                        summary += "\n\nErrors:\n" + "\n".join(
                            failures[:5]
                        )
                        messagebox.showwarning(
                            "Conversion Completed with Errors",
                            summary
                        )
                    else:
                        messagebox.showinfo(
                            "Conversion Complete",
                            summary
                        )

                    self.status_var.set("Conversion finished.")

        except queue.Empty:
            pass

        self.root.after(100, self.process_messages)


if __name__ == "__main__":
    root = tk.Tk()
    app = AIToSVGConverter(root)
    root.mainloop()
