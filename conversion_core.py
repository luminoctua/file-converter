"""Conversion functions used by the local web application."""

from __future__ import annotations

from io import BytesIO
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps


IMAGE_EXTENSIONS = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}
VIDEO_EXTENSIONS = {
    ".3gp", ".avi", ".flv", ".gif", ".m2ts", ".m4v", ".mkv", ".mov",
    ".mp4", ".mpeg", ".mpg", ".mts", ".ts", ".webm", ".wmv",
}
AUDIO_EXTENSIONS = {".aac", ".flac", ".m4a", ".mp3", ".ogg", ".opus", ".wav", ".wma"}
VECTOR_EXTENSIONS = {
    ".afdesign", ".afphoto", ".ai", ".clip", ".csp", ".eps", ".pdf",
    ".psd", ".sketch", ".svg", ".xcf",
}

IMAGE_FORMATS = {
    "bmp": "BMP",
    "jpg": "JPEG",
    "png": "PNG",
    "tiff": "TIFF",
    "webp": "WebP",
}
VIDEO_FORMATS = {"gif", "mkv", "mov", "mp4", "webm"}
AUDIO_FORMATS = {"aac", "flac", "m4a", "mp3", "ogg", "opus", "wav"}
VECTOR_FORMATS = {"ai", "jpg", "pdf", "png", "psd", "svg", "tiff"}


def _find_executable(name: str) -> str | None:
    executable = shutil.which(name)
    if executable:
        return executable
    environment_executable = Path(sys.prefix) / "bin" / name
    if environment_executable.is_file():
        return str(environment_executable)
    if name == "inkscape":
        macos_executable = Path("/Applications/Inkscape.app/Contents/MacOS/inkscape")
        if macos_executable.is_file():
            return str(macos_executable)
    return None


def category_for_name(name: str) -> str | None:
    """Return a media category based on a file's suffix."""
    suffix = Path(name).suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        return "image"
    if suffix in VIDEO_EXTENSIONS:
        return "video"
    if suffix in AUDIO_EXTENSIONS:
        return "audio"
    if suffix in VECTOR_EXTENSIONS:
        return "vector"
    return None


def formats_for(category: str, filename: str) -> list[str]:
    """Return formats this app has a conversion path for."""
    suffix = Path(filename).suffix.lower()
    if category == "image":
        return sorted(IMAGE_FORMATS)
    if category == "video":
        formats = set(VIDEO_FORMATS)
        if suffix == ".gif":
            return sorted(formats)
        return sorted(formats | AUDIO_FORMATS)
    if category == "audio":
        return sorted(AUDIO_FORMATS)
    if category == "vector":
        if suffix in {".ai", ".eps", ".pdf", ".svg"}:
            return sorted(
                output for output in VECTOR_FORMATS
                if output != "psd" or suffix == ".svg"
            )
        if suffix == ".psd":
            return ["ai", "jpg", "png", "tiff"]
    return []


def _dimensions(image: Image.Image, options: dict[str, Any]) -> Image.Image:
    width = _positive_int(options.get("width"), "Image width")
    height = _positive_int(options.get("height"), "Image height")
    if width is None and height is None:
        return image
    if width is None:
        width = max(1, round(image.width * height / image.height))
    if height is None:
        height = max(1, round(image.height * width / image.width))
    return ImageOps.contain(image, (width, height), method=Image.Resampling.LANCZOS)


def _positive_int(value: Any, label: str) -> int | None:
    if value in (None, ""):
        return None
    try:
        result = int(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} must be a whole number.") from error
    if result < 1:
        raise ValueError(f"{label} must be greater than zero.")
    return result


def _encode_image(image: Image.Image, image_format: str, quality: int) -> bytes:
    buffer = BytesIO()
    options: dict[str, Any] = {}
    if image_format == "JPEG":
        options.update(quality=quality, optimize=True, progressive=True)
    elif image_format == "WEBP":
        options.update(quality=quality, method=6)
    elif image_format == "TIFF":
        options["compression"] = "tiff_adobe_deflate"
    image.save(buffer, format=image_format, **options)
    return buffer.getvalue()


def convert_image(
    source: Path,
    destination: Path,
    target: str,
    options: dict[str, Any],
) -> None:
    image_format = IMAGE_FORMATS.get(target)
    if image_format is None:
        raise ValueError(f"Unsupported image output format: {target}")

    max_bytes = _positive_int(options.get("maxBytes"), "Maximum file size")
    with Image.open(source) as opened:
        if getattr(opened, "is_animated", False) and getattr(opened, "n_frames", 1) > 1:
            raise ValueError("Animated images are handled as video files.")
        image = ImageOps.exif_transpose(opened)
        image.load()
        has_alpha = "A" in image.getbands() or "transparency" in image.info
        image = image.convert("RGBA" if has_alpha else "RGB")

    image = _dimensions(image, options)
    if image_format == "JPEG" and image.mode == "RGBA":
        background = Image.new("RGB", image.size, (255, 255, 255))
        background.paste(image, mask=image.getchannel("A"))
        image = background

    if max_bytes is None:
        data = _encode_image(image, image_format, 85)
    elif image_format in {"JPEG", "WEBP"}:
        best: bytes | None = None
        low, high = 1, 95
        while low <= high:
            quality = (low + high) // 2
            encoded = _encode_image(image, image_format, quality)
            if len(encoded) <= max_bytes:
                best = encoded
                low = quality + 1
            else:
                high = quality - 1
        data = best
    elif image_format == "PNG":
        buffer = BytesIO()
        image.save(buffer, format="PNG", optimize=True)
        data = buffer.getvalue()
        if len(data) > max_bytes:
            low, high = 2, 256
            best = None
            while low <= high:
                colors = (low + high) // 2
                reduced = image.quantize(colors=colors, method=Image.Quantize.FASTOCTREE)
                buffer = BytesIO()
                reduced.save(buffer, format="PNG", optimize=True)
                encoded = buffer.getvalue()
                if len(encoded) <= max_bytes:
                    best = encoded
                    low = colors + 1
                else:
                    high = colors - 1
            data = best
    else:
        data = _encode_image(image, image_format, 85)

    if data is None or (max_bytes is not None and len(data) > max_bytes):
        raise ValueError(
            f"Could not fit the image under {max_bytes:,} bytes at these dimensions."
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)


def _run(command: list[str]) -> None:
    try:
        result = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=900,
        )
    except FileNotFoundError as error:
        raise RuntimeError(f"Required converter was not found: {command[0]}") from error
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("Conversion took too long and was stopped.") from error
    if result.returncode:
        detail = result.stderr.strip().splitlines()
        raise RuntimeError(detail[-1] if detail else f"{command[0]} failed.")


def _convert_vector(
    source: Path,
    destination: Path,
    target: str,
    dpi: int,
) -> None:
    suffix = source.suffix.lower()
    inkscape = _find_executable("inkscape")
    magick = _find_executable("magick")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if suffix == ".psd":
        if target == "ai":
            with Image.open(source) as opened:
                image = ImageOps.exif_transpose(opened)
                image.load()
                image.convert("RGB").save(destination, format="PDF", resolution=dpi)
            return
        if target not in {"jpg", "png", "tiff"}:
            raise ValueError("PSD files can be exported here as AI-compatible PDF, PNG, JPEG, or TIFF.")
        if not magick:
            raise RuntimeError("ImageMagick is required to convert PSD files.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        _run([magick, str(source), "-flatten", str(destination)])
        return
    if suffix not in {".ai", ".eps", ".pdf", ".svg"}:
        raise ValueError(
            f"Conversion from {suffix or 'this file'} is not supported by the installed converters."
        )
    if target == "ai" and suffix in {".ai", ".pdf"} and not inkscape:
        shutil.copy2(source, destination)
        return
    if target == "psd":
        if suffix != ".svg":
            raise ValueError("Layered PSD output is available only when converting SVG files.")
        if not magick:
            raise RuntimeError("ImageMagick is required to create layered PSD output.")
        from image_converter.svg_converter import _svg_layers
        import cairosvg

        layers = _svg_layers(source)
        with tempfile.TemporaryDirectory() as temporary:
            temp_dir = Path(temporary)
            composite = temp_dir / "composite.png"
            cairosvg.svg2png(url=str(source), write_to=str(composite), dpi=dpi)
            command = [magick, str(composite)]
            for index, layer in enumerate(layers):
                layer_path = temp_dir / f"layer_{index}.png"
                cairosvg.svg2png(
                    bytestring=layer.svg_data,
                    write_to=str(layer_path),
                    dpi=dpi,
                )
                command.extend(["-label", layer.name, str(layer_path)])
            destination.parent.mkdir(parents=True, exist_ok=True)
            command.extend([
                "-units", "PixelsPerInch", "-density", str(dpi), str(destination),
            ])
            _run(command)
        return
    if target in {"ai", "pdf"}:
        if suffix == ".pdf" and target == "pdf":
            shutil.copy2(source, destination)
            return
        if target == "ai" and suffix == ".svg" and not inkscape:
            import cairosvg

            cairosvg.svg2pdf(url=str(source), write_to=str(destination))
            return
        if inkscape:
            if target == "ai":
                with tempfile.TemporaryDirectory() as temporary:
                    pdf_path = Path(temporary) / "illustrator-compatible.pdf"
                    _run([
                        inkscape, str(source), f"--export-filename={pdf_path}",
                        f"--export-dpi={dpi}",
                    ])
                    shutil.copy2(pdf_path, destination)
            else:
                _run([
                    inkscape, str(source), f"--export-filename={destination}",
                    f"--export-dpi={dpi}",
                ])
            return
        if suffix == ".svg":
            import cairosvg

            cairosvg.svg2pdf(url=str(source), write_to=str(destination))
            return
        requirement = "AI-compatible output" if target == "ai" else "PDF output"
        raise RuntimeError(f"Inkscape is required for {requirement} from this source.")
    if target == "svg" and suffix == ".svg":
        shutil.copy2(source, destination)
        return
    if target == "svg":
        if not inkscape:
            raise RuntimeError("Inkscape is required to export this file as SVG.")
        _run([inkscape, str(source), f"--export-filename={destination}"])
        return
    with tempfile.TemporaryDirectory() as temporary:
        png_path = Path(temporary) / "render.png"
        if inkscape:
            _run([
                inkscape, str(source), f"--export-filename={png_path}",
                f"--export-dpi={dpi}",
            ])
        elif suffix == ".svg":
            import cairosvg

            cairosvg.svg2png(url=str(source), write_to=str(png_path), dpi=dpi)
        else:
            raise RuntimeError("Inkscape is required to rasterize this vector file.")
        image_target = {"jpg": "JPEG", "png": "PNG", "tiff": "TIFF"}.get(target)
        if image_target is None:
            raise ValueError(f"Unsupported vector output format: {target}")
        with Image.open(png_path) as rendered:
            image = rendered.convert("RGB" if target == "jpg" else "RGBA")
            if target == "jpg":
                image.save(destination, format=image_target, quality=90)
            else:
                image.save(destination, format=image_target)


def _atempo_filters(speed: float) -> str:
    filters = []
    while speed > 2:
        filters.append("atempo=2")
        speed /= 2
    while speed < 0.5:
        filters.append("atempo=0.5")
        speed /= 0.5
    filters.append(f"atempo={speed:.6g}")
    return ",".join(filters)


def _convert_av(
    source: Path,
    destination: Path,
    category: str,
    target: str,
    options: dict[str, Any],
) -> None:
    ffmpeg = _find_executable("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found. Install it and restart this app.")

    is_gif = source.suffix.lower() == ".gif"
    if category == "video" and target in AUDIO_FORMATS and is_gif:
        raise ValueError("GIF files do not contain audio and cannot be exported as audio.")
    audio_codecs = {
        "aac": ["-c:a", "aac", "-b:a", "192k"],
        "flac": ["-c:a", "flac"],
        "m4a": ["-c:a", "aac", "-b:a", "192k"],
        "mp3": ["-c:a", "libmp3lame", "-q:a", "2"],
        "ogg": ["-c:a", "libvorbis", "-q:a", "5"],
        "opus": ["-c:a", "libopus", "-b:a", "128k"],
        "wav": ["-c:a", "pcm_s16le"],
    }
    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(source)]
    destination.parent.mkdir(parents=True, exist_ok=True)

    if category == "audio" or target in AUDIO_FORMATS:
        command.extend(["-vn", *audio_codecs[target]])
        sample_rate = _positive_int(options.get("sampleRate"), "Audio sample rate")
        if sample_rate is not None:
            if not 8000 <= sample_rate <= 192000:
                raise ValueError("Audio sample rate must be between 8,000 and 192,000 Hz.")
            command.extend(["-ar", str(sample_rate)])
        command.append(str(destination))
        _run(command)
        return

    filters = []
    fps = options.get("fps")
    if fps not in (None, ""):
        try:
            fps_value = float(fps)
        except (TypeError, ValueError) as error:
            raise ValueError("Frame rate must be a positive number.") from error
        if not math.isfinite(fps_value) or not 0 < fps_value <= 240:
            raise ValueError("Frame rate must be between 0 and 240.")
        filters.append(f"fps={fps_value:g}")
    width = _positive_int(options.get("width"), "Video width")
    height = _positive_int(options.get("height"), "Video height")
    if width or height:
        if width and height:
            filters.extend([
                f"scale={width}:{height}:force_original_aspect_ratio=decrease",
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2",
            ])
        else:
            filters.append(f"scale={width or -2}:{height or -2}")
    try:
        speed = float(options.get("speed") or 1)
    except (TypeError, ValueError) as error:
        raise ValueError("Video speed must be a positive number.") from error
    if not math.isfinite(speed) or not 0.05 <= speed <= 100:
        raise ValueError("Video speed must be between 0.05 and 100.")
    if speed != 1:
        filters.append(f"setpts=PTS/{speed:g}")

    if target == "gif":
        command.extend(["-an", "-loop", "0"])
        if filters:
            command.extend(["-vf", ",".join(filters)])
        command.append(str(destination))
        _run(command)
        return

    if filters:
        command.extend(["-vf", ",".join(filters)])
    if is_gif:
        command.append("-an")
    elif speed != 1:
        command.extend(["-filter:a", _atempo_filters(speed)])
    if target in {"mp4", "mov", "mkv"}:
        command.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p"])
        if not is_gif:
            command.extend(["-c:a", "aac"])
        if target == "mp4":
            command.extend(["-movflags", "+faststart"])
    elif target == "webm":
        command.extend(["-c:v", "libvpx-vp9"])
        if not is_gif:
            command.extend(["-c:a", "libopus"])
    command.append(str(destination))
    _run(command)


def convert_file(
    source: Path,
    destination: Path,
    category: str,
    target: str,
    options: dict[str, Any],
) -> None:
    if target not in formats_for(category, source.name):
        raise ValueError(f"{target.upper()} is not a supported output for {source.suffix}.")
    if category == "image":
        convert_image(source, destination, target, options)
    elif category in {"video", "audio"}:
        _convert_av(source, destination, category, target, options)
    elif category == "vector":
        dpi = _positive_int(options.get("dpi", 300), "DPI") or 300
        if dpi > 2400:
            raise ValueError("DPI cannot exceed 2400.")
        _convert_vector(source, destination, target, dpi)
    else:
        raise ValueError(f"Unknown media category: {category}")
