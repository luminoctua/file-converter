"""Local HTTP server and background conversion job manager."""

from __future__ import annotations

import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse
import uuid
import webbrowser
import zipfile

from conversion_core import convert_file, formats_for


APP_ROOT = Path(__file__).resolve().parent
MAX_METADATA_BYTES = 1024 * 1024
MAX_FILE_BYTES = 16 * 1024 * 1024 * 1024
JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()


def _clean_filename(value: str) -> str:
    name = Path(value.replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f/\\]", "_", name).strip(" .")
    return name or "uploaded-file"


def _job_status(job_id: str) -> dict | None:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return None
        return {
            "id": job_id,
            "state": job["state"],
            "completed": job["completed"],
            "total": job["total"],
            "uploaded": sum(job["uploaded"]),
            "current": job["current"],
            "files": job["files"],
        }


def _run_job(job_id: str) -> None:
    with JOBS_LOCK:
        job = JOBS[job_id]
        items = job["items"]
        upload_paths = job["upload_paths"]
        output_dir = job["directory"] / "output"
        job["state"] = "running"

    for index, (item, source) in enumerate(zip(items, upload_paths)):
        with JOBS_LOCK:
            job["current"] = source.name
        try:
            target = str(item["target"]).lower().lstrip(".")
            if target not in formats_for(item["category"], source.name):
                raise ValueError(f"{target.upper()} is not supported for {source.suffix}.")
            output_path = output_dir / f"{source.stem}_converted.{target}"
            suffix = 2
            while output_path.exists():
                output_path = output_dir / f"{source.stem}_converted_{suffix}.{target}"
                suffix += 1
            convert_file(source, output_path, item["category"], target, item.get("options", {}))
            file_result = {"name": output_path.name, "ok": True, "index": len(job["files"])}
        except Exception as error:
            file_result = {"name": source.name, "ok": False, "error": str(error)}
        with JOBS_LOCK:
            job["files"].append(file_result)
            job["completed"] = index + 1

    successful_files = [item for item in job["files"] if item["ok"]]
    archive_path = None
    if len(successful_files) > 1:
        archive_path = job["directory"] / "converted-files.zip"
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for item in successful_files:
                archive.write(output_dir / item["name"], arcname=item["name"])
    with JOBS_LOCK:
        job["archive"] = archive_path
        job["state"] = "complete"
        job["current"] = ""


class ConversionHandler(BaseHTTPRequestHandler):
    server_version = "FileEditor/1.0"

    def log_message(self, fmt: str, *args) -> None:
        print(f"[file-editor] {self.address_string()} {fmt % args}")

    def _send_json(self, status: int, data: dict) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path, content_type: str, filename: str | None = None) -> None:
        try:
            file_size = path.stat().st_size
            file_stream = path.open("rb")
        except OSError:
            self._send_json(404, {"error": "The requested download is not available."})
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(file_size))
        self.send_header("X-Content-Type-Options", "nosniff")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        with file_stream:
            shutil.copyfileobj(file_stream, self.wfile, length=1024 * 1024)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            self._send_json(200, {"ok": True})
            return
        status_match = re.fullmatch(r"/api/jobs/([a-f0-9]+)/?", parsed.path)
        if status_match:
            status = _job_status(status_match.group(1))
            self._send_json(200, status) if status else self._send_json(404, {"error": "Job not found."})
            return
        download_match = re.fullmatch(r"/api/jobs/([a-f0-9]+)/download", parsed.path)
        if download_match:
            with JOBS_LOCK:
                job = JOBS.get(download_match.group(1))
                archive = job.get("archive") if job else None
            if archive:
                self._send_file(archive, "application/zip", "converted-files.zip")
            elif job and job["state"] == "complete":
                self._send_json(409, {"error": "A ZIP archive is only created when multiple files succeed."})
            else:
                self._send_json(404, {"error": "The conversion archive is not ready."})
            return
        file_match = re.fullmatch(r"/api/jobs/([a-f0-9]+)/files/(\d+)", parsed.path)
        if file_match:
            with JOBS_LOCK:
                job = JOBS.get(file_match.group(1))
                index = int(file_match.group(2))
                entry = job["files"][index] if job and index < len(job["files"]) else None
                path = job["directory"] / "output" / entry["name"] if entry and entry["ok"] else None
            if path:
                self._send_file(path, mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            else:
                self._send_json(404, {"error": "Converted file not found."})
            return

        relative = unquote(parsed.path).lstrip("/") or "index.html"
        requested = (APP_ROOT / relative).resolve()
        try:
            requested.relative_to(APP_ROOT)
        except ValueError:
            self._send_json(404, {"error": "Not found."})
            return
        if not requested.is_file():
            self._send_json(404, {"error": "Not found."})
            return
        content_type = mimetypes.guess_type(requested.name)[0] or "application/octet-stream"
        self._send_file(requested, content_type)

    def do_POST(self) -> None:
        start_match = re.fullmatch(r"/api/jobs/([a-f0-9]+)/start", self.path)
        if start_match:
            job_id = start_match.group(1)
            with JOBS_LOCK:
                job = JOBS.get(job_id)
                if job is None:
                    self._send_json(404, {"error": "Job not found."})
                    return
                if job["state"] != "uploading":
                    self._send_json(409, {"error": "This job is not waiting for uploads."})
                    return
                if not all(job["uploaded"]):
                    self._send_json(409, {"error": "Upload every selected file before converting."})
                    return
                job["state"] = "queued"
            threading.Thread(target=_run_job, args=(job_id,), daemon=True).start()
            self._send_json(202, {"id": job_id})
            return

        if self.path != "/api/convert":
            self._send_json(404, {"error": "Not found."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "Invalid request length."})
            return
        if length < 1 or length > MAX_METADATA_BYTES:
            self._send_json(413, {"error": "Conversion settings are empty or too large."})
            return
        try:
            manifest = json.loads(self.rfile.read(length))
            items = manifest["items"]
            if not isinstance(items, list) or not items:
                raise ValueError("Select at least one file to convert.")
            if any(not isinstance(item, dict) for item in items):
                raise ValueError("Invalid conversion settings.")
            normalized_items = []
            for item in items:
                raw_name = item.get("name")
                category = item.get("category")
                if not isinstance(raw_name, str) or not raw_name.strip():
                    raise ValueError("Each conversion needs a file name.")
                if not isinstance(category, str):
                    raise ValueError(f"Invalid media category for {raw_name}.")
                filename = _clean_filename(raw_name)
                target = str(item.get("target", "")).lower().lstrip(".")
                options = item.get("options", {})
                if category not in {"image", "video", "audio", "vector"}:
                    raise ValueError(f"Unknown media category for {filename}.")
                if not isinstance(options, dict):
                    raise ValueError(f"Invalid options for {filename}.")
                if target not in formats_for(category, filename):
                    raise ValueError(f"{target.upper()} is not supported for {filename}.")
                normalized_items.append({
                    "name": filename,
                    "category": category,
                    "target": target,
                    "options": options,
                })
        except (KeyError, TypeError, json.JSONDecodeError, UnicodeDecodeError, ValueError) as error:
            self._send_json(400, {"error": str(error)})
            return

        job_id = uuid.uuid4().hex
        directory = Path(tempfile.mkdtemp(prefix=f"file-editor-{job_id}-"))
        upload_dir = directory / "input"
        output_dir = directory / "output"
        upload_dir.mkdir()
        output_dir.mkdir()
        upload_paths = [
            upload_dir / f"{index}_{item['name']}"
            for index, item in enumerate(normalized_items)
        ]

        job = {
            "state": "uploading",
            "completed": 0,
            "total": len(normalized_items),
            "uploaded": [False] * len(normalized_items),
            "current": "",
            "files": [],
            "items": normalized_items,
            "upload_paths": upload_paths,
            "directory": directory,
            "archive": None,
        }
        with JOBS_LOCK:
            JOBS[job_id] = job
        self._send_json(202, {"id": job_id})

    def do_PUT(self) -> None:
        file_match = re.fullmatch(r"/api/jobs/([a-f0-9]+)/files/(\d+)", self.path)
        if not file_match:
            self._send_json(404, {"error": "Not found."})
            return
        job_id = file_match.group(1)
        index = int(file_match.group(2))
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            self._send_json(400, {"error": "Invalid upload length."})
            return
        if length < 0:
            self._send_json(411, {"error": "The upload length is required."})
            return
        if length > MAX_FILE_BYTES:
            self._send_json(413, {"error": "This file exceeds the 16 GB upload limit."})
            return
        with JOBS_LOCK:
            job = JOBS.get(job_id)
            if job is None or index >= len(job["upload_paths"]):
                self._send_json(404, {"error": "Upload not found."})
                return
            if job["state"] != "uploading" or job["uploaded"][index]:
                self._send_json(409, {"error": "This upload is not expected."})
                return
            path = job["upload_paths"][index]

        try:
            remaining = length
            with path.open("wb") as upload:
                while remaining:
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise OSError("The upload ended before all bytes arrived.")
                    upload.write(chunk)
                    remaining -= len(chunk)
        except OSError as error:
            path.unlink(missing_ok=True)
            self._send_json(400, {"error": str(error)})
            return
        with JOBS_LOCK:
            job["uploaded"][index] = True
        self._send_json(201, {"uploaded": True})


def main() -> None:
    port = int(os.environ.get("FILE_EDITOR_PORT", "8765"))
    server = ThreadingHTTPServer(("127.0.0.1", port), ConversionHandler)
    address, actual_port = server.server_address
    url = f"http://{address}:{actual_port}/"
    print(f"File Editor is running at {url}")
    print("Press Ctrl+C to stop the server.")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping File Editor.")
    finally:
        server.server_close()
        temporary_root = Path(tempfile.gettempdir()).resolve()
        with JOBS_LOCK:
            completed_directories = [
                job["directory"] for job in JOBS.values()
                if job["state"] == "complete"
            ]
        for directory in completed_directories:
            if directory.parent.resolve() == temporary_root and directory.name.startswith("file-editor-"):
                shutil.rmtree(directory)


if __name__ == "__main__":
    main()
