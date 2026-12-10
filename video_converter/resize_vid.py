import tkinter as tk
from tkinter import filedialog, ttk, messagebox
import subprocess
import os

class VideoResizerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Video Resizer")

        self.files = []

        # File selection
        ttk.Button(root, text="Select Videos", command=self.select_files).grid(row=0, column=0, pady=5)
        self.file_label = ttk.Label(root, text="No files selected")
        self.file_label.grid(row=0, column=1, columnspan=3)

        # Resize mode
        ttk.Label(root, text="Resize Mode:").grid(row=1, column=0)
        self.mode = tk.StringVar(value="percent")
        ttk.Radiobutton(root, text="Percent", variable=self.mode, value="percent").grid(row=1, column=1)
        ttk.Radiobutton(root, text="Width", variable=self.mode, value="width").grid(row=1, column=2)
        ttk.Radiobutton(root, text="Height", variable=self.mode, value="height").grid(row=1, column=3)

        # Resize input
        ttk.Label(root, text="Value:").grid(row=2, column=0)
        self.value_entry = ttk.Entry(root)
        self.value_entry.grid(row=2, column=1)

        # FPS (optimization)
        ttk.Label(root, text="Target FPS (optional):").grid(row=3, column=0)
        self.fps_entry = ttk.Entry(root)
        self.fps_entry.grid(row=3, column=1)

        # Output directory
        ttk.Button(root, text="Select Output Folder", command=self.select_output).grid(row=4, column=0)
        self.output_dir = ""
        self.output_label = ttk.Label(root, text="Not selected")
        self.output_label.grid(row=4, column=1, columnspan=3)

        # Start button
        ttk.Button(root, text="Start Processing", command=self.process).grid(row=5, column=0, columnspan=4, pady=10)

    def select_files(self):
        self.files = filedialog.askopenfilenames(filetypes=[("Video Files", "*.mp4 *.mov *.avi *.mkv")])
        self.file_label.config(text=f"{len(self.files)} files selected")

    def select_output(self):
        self.output_dir = filedialog.askdirectory()
        self.output_label.config(text=self.output_dir)

    def build_scale_filter(self):
        mode = self.mode.get()
        value = self.value_entry.get()

        if not value:
            return None

        if mode == "percent":
            scale = float(value) / 100.0
            return f"scale=iw*{scale}:ih*{scale}"
        elif mode == "width":
            return f"scale={value}:-2"
        elif mode == "height":
            return f"scale=-2:{value}"

    def process(self):
        if not self.files:
            messagebox.showerror("Error", "No files selected")
            return

        if not self.output_dir:
            messagebox.showerror("Error", "No output folder selected")
            return

        scale_filter = self.build_scale_filter()
        fps = self.fps_entry.get()

        for file in self.files:
            filename = os.path.basename(file)
            name, ext = os.path.splitext(filename)
            output_path = os.path.join(self.output_dir, f"{name}_resized{ext}")

            filters = []
            if scale_filter:
                filters.append(scale_filter)
            if fps:
                filters.append(f"fps={fps}")

            filter_str = ",".join(filters) if filters else None

            cmd = ["ffmpeg", "-i", file]

            if filter_str:
                cmd += ["-vf", filter_str]

            # Reasonable compression defaults
            cmd += ["-c:v", "libx264", "-crf", "23", "-preset", "medium", "-c:a", "copy", output_path]

            try:
                subprocess.run(cmd, check=True)
            except subprocess.CalledProcessError:
                messagebox.showerror("Error", f"Failed processing {filename}")
                return

        messagebox.showinfo("Done", "Processing complete!")


if __name__ == "__main__":
    root = tk.Tk()
    app = VideoResizerApp(root)
    root.mainloop()