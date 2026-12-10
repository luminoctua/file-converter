import os
from pathlib import Path
from moviepy import VideoFileClip

def convert_videos_to_gifs(input_dir, output_dir):
    # Configure your input and output directories
    INPUT_DIR = input_dir   # folder containing your videos
    OUTPUT_DIR = output_dir    # folder to save gifs
    FPS = 12                 # frames per second (adjust for quality vs. size)

    if not os.path.exists(input_dir):
        while True:
            INPUT_DIR = input("Enter input directory (or 'q' to quit): ").strip()
            if INPUT_DIR.lower() == 'q':
                print("Exiting program.")
                exit(0)
            path = Path(INPUT_DIR)
            if path.is_dir():
                print(f"Using directory: {path}")
                break
            else:
                print("That path doesn't exist or is not a directory.\n")

    # Create output directory if it doesn't exist
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # Supported video extensions
    VIDEO_EXTENSIONS = (".mp4", ".mov", ".avi", ".mkv", ".webm")

    for filename in os.listdir(INPUT_DIR):
        if filename.lower().endswith(VIDEO_EXTENSIONS):
            video_path = os.path.join(INPUT_DIR, filename)
            gif_name = os.path.splitext(filename)[0] + ".gif"
            gif_path = os.path.join(OUTPUT_DIR, gif_name)

            print(f"🎬 Converting {filename} → {gif_name}...")

            # Load video and write as gif
            clip = VideoFileClip(video_path)
            clip.write_gif(gif_path, fps=FPS)

            print(f"Saved to {gif_path}\n")

    print("All videos converted!")

def main():
    import argparse

    parser = argparse.ArgumentParser(description="File input arguments")

    parser.add_argument("--input_dir", "-idir", type=str, required=True)
    parser.add_argument("--output_dir", "-odir", type=str, required=True)

    args = parser.parse_args()

    input_dir = args.input_dir
    output_dir = args.output_dir

    convert_videos_to_gifs(input_dir, output_dir)


if __name__ == "__main__":
    main()