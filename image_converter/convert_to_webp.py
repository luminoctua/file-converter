import os
from tkinter import Tk, filedialog, simpledialog
from PIL import Image


def select_files():
    Tk().withdraw()
    return filedialog.askopenfilenames(
        title="Select Images",
        filetypes=[
            ("Image Files", "*.png *.jpg *.jpeg *.bmp *.tiff *.webp")
        ]
    )


def select_output_dir(default_dir):
    Tk().withdraw()
    return filedialog.askdirectory(
        title="Select Output Directory",
        initialdir=default_dir
    )


def ask_output_format():
    root = Tk()
    root.withdraw()

    fmt = simpledialog.askstring(
        "Output Format",
        "Convert WEBP to which format?\n(png, jpg, bmp, tiff)",
    )

    root.destroy()

    if fmt is None:
        return None

    fmt = fmt.lower()
    if fmt == "jpeg":
        fmt = "jpg"

    valid = {"png", "jpg", "bmp", "tiff"}
    return fmt if fmt in valid else None


def convert_image(input_path, output_path, output_format, quality=85):
    img = Image.open(input_path)

    # JPEG doesn't support alpha
    if output_format.lower() in ("jpg", "jpeg"):
        img = img.convert("RGB")
        img.save(output_path, "JPEG", quality=quality)
    elif output_format.lower() == "png":
        img.save(output_path, "PNG")
    elif output_format.lower() == "bmp":
        img.save(output_path, "BMP")
    elif output_format.lower() == "tiff":
        img.save(output_path, "TIFF")
    elif output_format.lower() == "webp":
        img = img.convert("RGBA")
        img.save(output_path, "WEBP", quality=quality)
    else:
        raise ValueError(f"Unsupported output format: {output_format}")


def main():
    print("Select images...")
    files = select_files()
    if not files:
        print("No files selected.")
        return

    default_dir = os.path.dirname(files[0])

    print("Select output directory...")
    out_dir = select_output_dir(default_dir)
    if not out_dir:
        out_dir = default_dir
        print(f"No folder selected. Using: {out_dir}")

    # If any selected file is WEBP, ask for the output format
    if any(file.lower().endswith(".webp") for file in files):
        output_format = ask_output_format()
        if output_format is None:
            print("Invalid or no output format selected.")
            return
    else:
        output_format = "webp"

    for file in files:
        name = os.path.splitext(os.path.basename(file))[0]

        # Decide output format for each file
        if file.lower().endswith(".webp"):
            ext = output_format
        else:
            ext = "webp"

        output_file = os.path.join(out_dir, f"{name}.{ext}")

        print(f"Converting: {file} → {output_file}")
        convert_image(file, output_file, ext)

    print("Done!")


if __name__ == "__main__":
    main()