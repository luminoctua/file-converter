import json
import os
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


def find_executable(name):
    path = shutil.which(name)
    if path:
        return path

    common_paths = [
        "/opt/homebrew/bin/" + name,
        "/usr/local/bin/" + name,
        "/usr/bin/" + name,
    ]
    return next((candidate for candidate in common_paths if os.path.isfile(candidate)), None)


FFMPEG = find_executable("ffmpeg")
FFPROBE = find_executable("ffprobe")


class VideoOptimizerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Video Size Optimizer")
        self.root.geometry("650x380")
        self.root.resizable(False, False)

        self.video_path = ""
        self.output_dir = ""

        self.video_var = tk.StringVar(value="No video selected")
        ttk.Label(root, textvariable=self.video_var, wraplength=610).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=12, pady=(12, 5)
        )
        ttk.Button(root, text="Select Video", command=self.select_video).grid(
            row=1, column=0, padx=12, pady=5, sticky="w"
        )

        ttk.Label(root, text="Maximum size (MB):").grid(
            row=2, column=0, padx=12, pady=12, sticky="w"
        )
        self.size_entry = ttk.Entry(root, width=16)
        self.size_entry.grid(row=2, column=1, sticky="w")

        ttk.Label(root, text="Destination folder:").grid(
            row=3, column=0, padx=12, pady=5, sticky="w"
        )
        self.destination_var = tk.StringVar()
        destination_entry = ttk.Entry(root, textvariable=self.destination_var, width=58)
        destination_entry.grid(row=3, column=1, columnspan=2, padx=5, pady=5)
        ttk.Button(root, text="Browse", command=self.select_destination).grid(
            row=3, column=2, padx=12, sticky="e"
        )

        self.process_button = ttk.Button(
            root, text="Optimize Video", command=self.start_processing
        )
        self.process_button.grid(row=4, column=0, columnspan=3, pady=18)

        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(root, textvariable=self.status_var, wraplength=610).grid(
            row=5, column=0, columnspan=3, padx=12, pady=5, sticky="w"
        )

        self.progress = ttk.Progressbar(root, length=610, mode="determinate")
        self.progress.grid(row=6, column=0, columnspan=3, padx=12, pady=5)

    def select_video(self):
        path = filedialog.askopenfilename(
            title="Select Video",
            filetypes=[
                ("Video Files", "*.mp4 *.mov *.m4v *.mkv *.avi *.webm *.wmv *.flv"),
                ("All Files", "*.*"),
            ],
        )
        if not path:
            return

        self.video_path = path
        self.video_var.set(path)
        self.output_dir = os.path.dirname(path)
        self.destination_var.set(self.output_dir)

    def select_destination(self):
        initial_dir = self.destination_var.get().strip() or self.output_dir
        directory = filedialog.askdirectory(
            title="Select Destination Folder", initialdir=initial_dir
        )
        if directory:
            self.destination_var.set(directory)

    def start_processing(self):
        if not self.video_path:
            messagebox.showerror("Error", "Please select a video.")
            return

        try:
            target_mb = float(self.size_entry.get().strip())
            if target_mb <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Enter a valid maximum size in MB.")
            return

        destination = self.destination_var.get().strip()
        if not destination:
            destination = os.path.dirname(self.video_path)
            self.destination_var.set(destination)

        if not os.path.isdir(destination):
            messagebox.showerror("Error", "The destination folder does not exist.")
            return

        if not FFMPEG or not FFPROBE:
            messagebox.showerror(
                "Error",
                "FFmpeg and FFprobe are required. Install FFmpeg and try again.",
            )
            return

        self.process_button.state(["disabled"])
        self.progress["value"] = 0
        threading.Thread(
            target=self.optimize,
            args=(target_mb, destination),
            daemon=True,
        ).start()

    def set_status(self, text, progress=None):
        self.root.after(0, lambda: self.status_var.set(text))
        if progress is not None:
            self.root.after(0, lambda: self.progress.configure(value=progress))

    def optimize(self, target_mb, destination):
        output_path = os.path.join(
            destination,
            os.path.splitext(os.path.basename(self.video_path))[0] + "_optimized.mp4",
        )

        try:
            self.set_status("Reading video information...")
            duration, video_stream, audio_stream = probe_video(self.video_path)
            target_bytes = target_mb * 1024 * 1024

            source_size = os.path.getsize(self.video_path)
            if source_size <= target_bytes:
                self.set_status("Copying source; it already fits...")
                shutil.copy2(self.video_path, output_path)
                self.set_status("Complete: video already fit the target size.", 100)
                self.root.after(
                    0,
                    lambda: messagebox.showinfo("Complete", f"Saved to:\n{output_path}"),
                )
                return

            if duration <= 0:
                raise RuntimeError("The video duration could not be determined.")

            self.set_status("Calculating optimal quality...")
            optimize_file(
                self.video_path,
                output_path,
                duration,
                video_stream,
                audio_stream,
                target_bytes,
                lambda text, progress: self.set_status(text, progress),
            )

            final_size = os.path.getsize(output_path)
            if final_size > target_bytes:
                raise RuntimeError(
                    "FFmpeg could not reach the target size. "
                    "The requested size is probably too small for this video."
                )

            self.set_status(
                f"Complete: {format_size(final_size)} of {target_mb:g} MB maximum.",
                100,
            )
            self.root.after(
                0,
                lambda: messagebox.showinfo("Complete", f"Saved to:\n{output_path}"),
            )

        except Exception as exc:
            self.set_status("Optimization failed.")
            self.root.after(
                0, lambda: messagebox.showerror("Error", f"Optimization failed:\n{exc}")
            )
        finally:
            self.root.after(0, lambda: self.process_button.state(["!disabled"]))


def run_command(command, capture_output=False):
    result = subprocess.run(
        command,
        stdout=subprocess.PIPE if capture_output else subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode != 0:
        detail = result.stderr.strip()[-3000:]
        raise RuntimeError(detail or "FFmpeg returned an error.")
    return result.stdout if capture_output else ""


def probe_video(path):
    command = [
        FFPROBE,
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        path,
    ]
    result = run_command(command, capture_output=True)
    data = json.loads(result)
    duration = float(data.get("format", {}).get("duration", 0))

    video_stream = next(
        (stream for stream in data.get("streams", []) if stream.get("codec_type") == "video"),
        None,
    )
    if not video_stream:
        raise RuntimeError("No video stream was found.")

    audio_stream = next(
        (stream for stream in data.get("streams", []) if stream.get("codec_type") == "audio"),
        None,
    )
    return duration, video_stream, audio_stream


def stream_bitrate(stream):
    if not stream:
        return None
    value = stream.get("bit_rate")
    try:
        return int(value) if value else None
    except (TypeError, ValueError):
        return None


def optimize_file(
    input_path,
    output_path,
    duration,
    video_stream,
    audio_stream,
    target_bytes,
    status_callback,
):
    target_bits = target_bytes * 8
    usable_bits = target_bits * 0.97

    original_audio_bitrate = stream_bitrate(audio_stream)
    audio_bitrate = min(192_000, max(96_000, original_audio_bitrate or 128_000))

    video_bitrate = max(
        16_000,
        int((usable_bits / duration) - audio_bitrate),
    )

    temporary_output = output_path + ".encoding.mp4"
    pass_log = os.path.join(
        os.path.dirname(output_path),
        ".video_optimizer_" + os.path.basename(output_path),
    )

    if os.path.exists(temporary_output):
        os.unlink(temporary_output)
    for path in (pass_log, pass_log + "-0.log", pass_log + "-0.log.mbtree"):
        if os.path.exists(path):
            os.unlink(path)

    command = [
        FFMPEG,
        "-y",
        "-i",
        input_path,
        "-map",
        "0:v:0",
    ]
    if audio_stream:
        command.extend(["-map", "0:a:0?"])
    command.extend([
        "-c:v",
        "libx264",
        "-preset",
        "slow",
        "-b:v",
        str(video_bitrate),
        "-maxrate",
        str(int(video_bitrate * 1.12)),
        "-bufsize",
        str(video_bitrate * 2),
    ])
    if audio_stream:
        command.extend(["-c:a", "aac", "-b:a", str(audio_bitrate)])
    command.extend([
        "-movflags",
        "+faststart",
        "-map_metadata",
        "0",
        "-pass",
        "1",
        "-passlogfile",
        pass_log,
        "-an",
        "-f",
        "null",
        os.devnull,
    ])

    status_callback("Encoding pass 1 of 2...", 25)
    run_command(command)

    command = [
        FFMPEG,
        "-y",
        "-i",
        input_path,
        "-map",
        "0:v:0",
    ]
    if audio_stream:
        command.extend(["-map", "0:a:0?"])
    command.extend([
        "-c:v",
        "libx264",
        "-preset",
        "slow",
        "-b:v",
        str(video_bitrate),
        "-maxrate",
        str(int(video_bitrate * 1.12)),
        "-bufsize",
        str(video_bitrate * 2),
    ])
    if audio_stream:
        command.extend(["-c:a", "aac", "-b:a", str(audio_bitrate)])
    command.extend([
        "-movflags",
        "+faststart",
        "-map_metadata",
        "0",
        "-pass",
        "2",
        "-passlogfile",
        pass_log,
        temporary_output,
    ])

    status_callback("Encoding pass 2 of 2...", 55)
    run_command(command)

    if os.path.exists(output_path):
        os.unlink(output_path)
    os.replace(temporary_output, output_path)

    status_callback("Encoding complete.", 90)
    for path in (pass_log, pass_log + "-0.log", pass_log + "-0.log.mbtree"):
        if os.path.exists(path):
            os.unlink(path)


def format_size(size_bytes):
    return f"{size_bytes / 1024 / 1024:.2f} MB"


def main():
    root = tk.Tk()
    VideoOptimizerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
