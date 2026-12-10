import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

from moviepy import VideoFileClip


class VideoSpeedupGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Video Speedup Tool")
        self.root.geometry("600x350")

        self.video_paths = []

        # Video Selection
        tk.Label(root, text="Selected Videos").pack(anchor="w", padx=10, pady=(10, 0))

        self.video_listbox = tk.Listbox(root, height=6)
        self.video_listbox.pack(fill="x", padx=10)

        tk.Button(
            root,
            text="Select Video(s)",
            command=self.select_videos
        ).pack(pady=5)

        # Speedup
        speed_frame = tk.Frame(root)
        speed_frame.pack(fill="x", padx=10, pady=5)

        tk.Label(speed_frame, text="Speedup Factor:").pack(side="left")
        self.speed_entry = tk.Entry(speed_frame, width=10)
        self.speed_entry.insert(0, "2")
        self.speed_entry.pack(side="left", padx=5)

        # FPS
        fps_frame = tk.Frame(root)
        fps_frame.pack(fill="x", padx=10, pady=5)

        tk.Label(fps_frame, text="Output FPS:").pack(side="left")
        self.fps_entry = tk.Entry(fps_frame, width=10)
        self.fps_entry.insert(0, "24")
        self.fps_entry.pack(side="left", padx=5)

        # Output Directory
        output_frame = tk.Frame(root)
        output_frame.pack(fill="x", padx=10, pady=10)

        tk.Label(output_frame, text="Output Directory:").pack(side="left")

        self.output_dir_var = tk.StringVar()
        self.output_entry = tk.Entry(
            output_frame,
            textvariable=self.output_dir_var
        )
        self.output_entry.pack(side="left", fill="x", expand=True, padx=5)

        tk.Button(
            output_frame,
            text="Browse",
            command=self.select_output_directory
        ).pack(side="left")

        # Process Button
        self.process_button = tk.Button(
            root,
            text="Process Videos",
            command=self.start_processing
        )
        self.process_button.pack(pady=10)

        # Status
        self.status_var = tk.StringVar(value="Ready")
        tk.Label(root, textvariable=self.status_var).pack(pady=10)

    def select_videos(self):
        paths = filedialog.askopenfilenames(
            title="Select Video Files",
            filetypes=[
                ("Video Files", "*.mp4 *.mov *.avi *.mkv *.wmv"),
                ("All Files", "*.*")
            ]
        )

        if not paths:
            return

        self.video_paths = list(paths)

        self.video_listbox.delete(0, tk.END)
        for path in self.video_paths:
            self.video_listbox.insert(tk.END, path)

        # Default output directory to first video's folder
        first_dir = os.path.dirname(self.video_paths[0])
        self.output_dir_var.set(first_dir)

    def select_output_directory(self):
        directory = filedialog.askdirectory()
        if directory:
            self.output_dir_var.set(directory)

    def start_processing(self):
        thread = threading.Thread(target=self.process_videos)
        thread.daemon = True
        thread.start()

    def process_videos(self):
        try:
            if not self.video_paths:
                messagebox.showerror("Error", "Please select at least one video.")
                return

            speed_factor = float(self.speed_entry.get())
            fps = int(self.fps_entry.get())

            if speed_factor <= 0:
                raise ValueError("Speed factor must be greater than zero.")

            output_dir = self.output_dir_var.get().strip()

            if not os.path.isdir(output_dir):
                raise ValueError("Output directory does not exist.")

            total = len(self.video_paths)

            for idx, video_path in enumerate(self.video_paths, start=1):
                filename = os.path.basename(video_path)
                name, ext = os.path.splitext(filename)

                output_path = os.path.join(
                    output_dir,
                    f"{name}_speedup{ext}"
                )

                self.status_var.set(
                    f"Processing {idx}/{total}: {filename}"
                )

                clip = VideoFileClip(video_path)

                # Speed up video and audio
                sped_up = clip.with_speed_scaled(speed_factor)

                sped_up.write_videofile(
                    output_path,
                    fps=fps,
                    codec="libx264",
                    audio_codec="aac"
                )

                clip.close()
                sped_up.close()

            self.status_var.set("Finished!")

            messagebox.showinfo(
                "Complete",
                f"Processed {total} video(s)."
            )

        except Exception as e:
            self.status_var.set("Error")
            messagebox.showerror("Error", str(e))


def main():
    root = tk.Tk()
    app = VideoSpeedupGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()