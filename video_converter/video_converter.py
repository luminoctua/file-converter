import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from moviepy import VideoFileClip

FPS = 24

def convert_videos(input_paths, output_dir, output_ext):
    for path in input_paths:
        # If path is a folder, find all video files
        if os.path.isdir(path):
            videos = [os.path.join(path, f) for f in os.listdir(path)
                      if f.lower().endswith(('.mp4', '.mov', '.avi', '.mkv', '.webm', '.gif'))]
        else:
            videos = [path]

        for video_path in videos:
            try:
                clip = VideoFileClip(video_path)
                base_name = os.path.splitext(os.path.basename(video_path))[0]
                out_path = os.path.join(output_dir, f"{base_name}.{output_ext}")

                if output_ext == "gif":
                    clip.write_gif(out_path, fps=FPS)
                else:
                    clip.write_videofile(out_path, codec="libx264")

                clip.close()
            except Exception as e:
                messagebox.showerror("Error", f"Failed to convert {video_path}:\n{e}")

    messagebox.showinfo("Done", "All conversions complete!")

def select_input(format_var):
    files = filedialog.askopenfilenames(
        title="Select Video Files or Folders",
        filetypes=[("Video Files", "*.mp4 *.mov *.avi *.mkv *.webm *.gif")]
    )
    if files:
        output_dir = filedialog.askdirectory(title="Select Output Folder")
        if output_dir:
            output_ext = format_var.get()
            convert_videos(files, output_dir, output_ext)

def main():
    # GUI setup
    root = tk.Tk()
    root.title("🎥 Batch Video Converter")
    root.geometry("420x250")

    label = tk.Label(root, text="Select videos to convert", pady=10)
    label.pack()

    # Dropdown for selecting output format
    format_var = tk.StringVar(value="gif")
    formats = ["gif", "mp4", "mov", "webm"]
    format_label = tk.Label(root, text="Output format:")
    format_label.pack()
    format_menu = ttk.Combobox(root, textvariable=format_var, values=formats, state="readonly")
    format_menu.pack(pady=5)

    select_button = tk.Button(root, text="Select Videos", width=20, height=2, command=lambda: select_input(format_var))
    select_button.pack(pady=20)

    root.mainloop()

if __name__ == "__main__":
    main()