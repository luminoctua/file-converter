"""
Video to Audio Converter
Requires:
  - Python 3.9+
  - FFmpeg installed and available on PATH

Run:
  python video_to_audio.py
"""

import os
import shutil
import subprocess
import threading
import queue
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path

FORMATS = {
    "MP3": ("mp3", ["-vn", "-codec:a", "libmp3lame", "-q:a", "2"]),
    "WAV": ("wav", ["-vn", "-codec:a", "pcm_s16le"]),
    "FLAC": ("flac", ["-vn", "-codec:a", "flac"]),
    "AAC": ("aac", ["-vn", "-codec:a", "aac", "-b:a", "192k"]),
    "M4A": ("m4a", ["-vn", "-codec:a", "aac", "-b:a", "192k"]),
    "OGG": ("ogg", ["-vn", "-codec:a", "libvorbis", "-q:a", "5"]),
    "Opus": ("opus", ["-vn", "-codec:a", "libopus", "-b:a", "128k"]),
}


class VideoToAudioApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Video to Audio Converter")
        self.root.geometry("760x600")
        self.root.minsize(620, 440)

        self.video_paths = []
        self.events = queue.Queue()
        self.is_converting = False

        self.output_format = tk.StringVar(value="MP3")
        self.use_custom_folder = tk.BooleanVar(value=False)
        self.output_folder = tk.StringVar(value="")

        self._build_ui()
        self._check_ffmpeg()
        self.root.after(100, self._process_events)

    def _build_ui(self):
        outer = ttk.Frame(self.root, padding=14)
        outer.pack(fill="both", expand=True)

        ttk.Label(
            outer,
            text="Video to Audio Converter",
            font=("TkDefaultFont", 16, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            outer,
            text="Select videos, choose an audio format, and convert them in a batch.",
        ).pack(anchor="w", pady=(3, 12))

        file_frame = ttk.LabelFrame(outer, text="Videos", padding=10)
        file_frame.pack(fill="both", expand=True)

        list_area = ttk.Frame(file_frame)
        list_area.pack(fill="both", expand=True)

        self.file_list = tk.Listbox(
            list_area, selectmode=tk.EXTENDED, height=10, activestyle="dotbox"
        )
        scrollbar = ttk.Scrollbar(list_area, orient="vertical", command=self.file_list.yview)
        self.file_list.configure(yscrollcommand=scrollbar.set)
        self.file_list.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        file_buttons = ttk.Frame(file_frame)
        file_buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(file_buttons, text="Add videos…", command=self.add_videos).pack(side="left")
        ttk.Button(file_buttons, text="Remove selected", command=self.remove_selected).pack(
            side="left", padx=(8, 0)
        )
        ttk.Button(file_buttons, text="Clear list", command=self.clear_list).pack(
            side="left", padx=(8, 0)
        )
        self.count_label = ttk.Label(file_buttons, text="0 videos selected")
        self.count_label.pack(side="right")

        settings = ttk.LabelFrame(outer, text="Output settings", padding=10)
        settings.pack(fill="x", pady=(12, 0))

        format_row = ttk.Frame(settings)
        format_row.pack(fill="x")
        ttk.Label(format_row, text="Audio format:").pack(side="left")
        self.format_combo = ttk.Combobox(
            format_row,
            textvariable=self.output_format,
            values=list(FORMATS.keys()),
            state="readonly",
            width=12,
        )
        self.format_combo.pack(side="left", padx=(8, 0))
        ttk.Label(
            format_row,
            text="Files use the same base name as the original video.",
        ).pack(side="left", padx=(12, 0))

        ttk.Checkbutton(
            settings,
            text="Save all converted files to a custom folder (otherwise, save beside each video)",
            variable=self.use_custom_folder,
            command=self._toggle_folder,
        ).pack(anchor="w", pady=(10, 4))

        folder_row = ttk.Frame(settings)
        folder_row.pack(fill="x")
        self.folder_entry = ttk.Entry(
            folder_row, textvariable=self.output_folder, state="disabled"
        )
        self.folder_entry.pack(side="left", fill="x", expand=True)
        self.browse_button = ttk.Button(
            folder_row, text="Choose folder…", command=self.choose_folder, state="disabled"
        )
        self.browse_button.pack(side="left", padx=(8, 0))

        progress_frame = ttk.Frame(outer)
        progress_frame.pack(fill="x", pady=(12, 0))
        self.status_label = ttk.Label(progress_frame, text="Ready.")
        self.status_label.pack(anchor="w")
        self.progress = ttk.Progressbar(progress_frame, mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=(5, 0))

        # Keep the action buttons in a dedicated, non-shrinking footer so the
        # Convert button remains visible even on shorter windows.
        bottom = ttk.Frame(outer)
        bottom.pack(fill="x", side="bottom", pady=(12, 0))
        self.convert_button = ttk.Button(
            bottom, text="Convert videos", command=self.start_conversion
        )
        self.convert_button.pack(side="right", ipadx=10, ipady=4)
        ttk.Button(bottom, text="Close", command=self.root.destroy).pack(
            side="right", padx=(0, 8), ipadx=6, ipady=4
        )

    def _check_ffmpeg(self):
        if not shutil.which("ffmpeg"):
            self.status_label.configure(
                text="FFmpeg not found. Install FFmpeg and add it to PATH, then restart this app."
            )
            messagebox.showwarning(
                "FFmpeg is required",
                "FFmpeg was not found on your PATH.\n\n"
                "Install FFmpeg, then restart this application.\n"
                "Download: https://ffmpeg.org/download.html",
            )

    def add_videos(self):
        paths = filedialog.askopenfilenames(
            title="Select videos",
            filetypes=[
                ("Video and media files", "*.mp4 *.mkv *.mov *.avi *.webm *.flv *.wmv *.m4v *.mpeg *.mpg *.3gp *.ts *.mts *.m2ts"),
                ("All files", "*.*"),
            ],
        )
        existing = {str(Path(p).resolve()) for p in self.video_paths}
        for path in paths:
            normalized = str(Path(path).resolve())
            if normalized not in existing:
                self.video_paths.append(path)
                existing.add(normalized)
        self._refresh_list()

    def remove_selected(self):
        indices = list(self.file_list.curselection())
        for index in reversed(indices):
            del self.video_paths[index]
        self._refresh_list()

    def clear_list(self):
        if self.is_converting:
            return
        self.video_paths.clear()
        self._refresh_list()

    def _refresh_list(self):
        self.file_list.delete(0, tk.END)
        for path in self.video_paths:
            self.file_list.insert(tk.END, path)
        count = len(self.video_paths)
        self.count_label.configure(text=f"{count} video{'s' if count != 1 else ''} selected")

    def _toggle_folder(self):
        enabled = self.use_custom_folder.get()
        self.folder_entry.configure(state="normal" if enabled else "disabled")
        self.browse_button.configure(state="normal" if enabled else "disabled")
        if not enabled:
            self.output_folder.set("")

    def choose_folder(self):
        folder = filedialog.askdirectory(title="Choose output folder")
        if folder:
            self.output_folder.set(folder)

    def start_conversion(self):
        if self.is_converting:
            return
        if not self.video_paths:
            messagebox.showinfo("No videos selected", "Please add at least one video.")
            return
        if not shutil.which("ffmpeg"):
            messagebox.showerror(
                "FFmpeg not found",
                "Install FFmpeg and make sure the ffmpeg command is available on PATH.",
            )
            return
        if self.use_custom_folder.get():
            folder = self.output_folder.get().strip()
            if not folder or not Path(folder).is_dir():
                messagebox.showerror("Invalid folder", "Please choose an existing output folder.")
                return

        fmt = self.output_format.get()
        # Snapshot selections so the worker uses a stable list.
        paths = list(self.video_paths)
        custom_folder = self.output_folder.get().strip() if self.use_custom_folder.get() else None
        self.is_converting = True
        self.convert_button.configure(state="disabled")
        self.progress.configure(value=0, maximum=len(paths))
        self.status_label.configure(text="Starting conversion…")
        threading.Thread(
            target=self._convert_worker,
            args=(paths, fmt, custom_folder),
            daemon=True,
        ).start()

    def _convert_worker(self, paths, fmt, custom_folder):
        extension, codec_args = FORMATS[fmt]
        successes = []
        failures = []

        for index, source in enumerate(paths, start=1):
            source_path = Path(source)
            target_dir = Path(custom_folder) if custom_folder else source_path.parent
            target = target_dir / f"{source_path.stem}.{extension}"

            # Avoid overwriting a file (including a same-name source in an unusual case).
            if target.resolve() == source_path.resolve():
                target = target_dir / f"{source_path.stem}_audio.{extension}"
            if target.exists():
                target = target_dir / f"{source_path.stem}_audio.{extension}"
                suffix = 2
                while target.exists():
                    target = target_dir / f"{source_path.stem}_audio_{suffix}.{extension}"
                    suffix += 1

            self.events.put(("status", f"Converting {index}/{len(paths)}: {source_path.name}"))
            command = [
                "ffmpeg", "-hide_banner", "-nostdin", "-y",
                "-i", str(source_path),
                *codec_args,
                str(target),
            ]
            try:
                result = subprocess.run(
                    command,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                if result.returncode == 0 and target.exists():
                    successes.append(str(target))
                else:
                    message = result.stderr.strip().splitlines()
                    reason = message[-1] if message else f"FFmpeg exited with code {result.returncode}"
                    failures.append((str(source_path), reason))
            except Exception as exc:
                failures.append((str(source_path), str(exc)))
            self.events.put(("progress", index))

        self.events.put(("done", successes, failures))

    def _process_events(self):
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "status":
                    self.status_label.configure(text=event[1])
                elif kind == "progress":
                    self.progress.configure(value=event[1])
                elif kind == "done":
                    successes, failures = event[1], event[2]
                    self.is_converting = False
                    self.convert_button.configure(state="normal")
                    if failures:
                        self.status_label.configure(
                            text=f"Finished: {len(successes)} succeeded, {len(failures)} failed."
                        )
                        details = "\n".join(
                            f"• {Path(path).name}: {reason}"
                            for path, reason in failures[:8]
                        )
                        if len(failures) > 8:
                            details += f"\n… and {len(failures) - 8} more."
                        messagebox.showwarning(
                            "Conversion finished with errors",
                            f"Converted {len(successes)} of {len(successes) + len(failures)} video(s).\n\n"
                            f"Errors:\n{details}",
                        )
                    else:
                        self.status_label.configure(
                            text=f"Done. Converted {len(successes)} video(s)."
                        )
                        messagebox.showinfo(
                            "Conversion complete",
                            f"Successfully converted {len(successes)} video(s).",
                        )
        except queue.Empty:
            pass
        self.root.after(100, self._process_events)


def main():
    root = tk.Tk()
    try:
        ttk.Style(root).theme_use("clam")
    except tk.TclError:
        pass
    VideoToAudioApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
