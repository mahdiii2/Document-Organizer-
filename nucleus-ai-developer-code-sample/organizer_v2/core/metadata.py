import hashlib
import mimetypes
import os
from datetime import datetime


def file_hash(file_path):
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def get_mime_type(file_path):
    mime_type, _ = mimetypes.guess_type(file_path)
    return mime_type or "application/octet-stream"


def get_file_metadata(file_path):
    stat = os.stat(file_path)
    return {
        "file_name": os.path.basename(file_path),
        "file_extension": os.path.splitext(file_path)[1].lower(),
        "original_path": file_path,
        "folder_path": os.path.dirname(file_path),
        "location": file_path,
        "folder": os.path.dirname(file_path),
        "file_created_at": datetime.fromtimestamp(stat.st_ctime).strftime("%Y-%m-%d %H:%M:%S"),
        "file_modified_at": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        "last_modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        "size_kb": round(stat.st_size / 1024, 2),
        "file_hash": file_hash(file_path),
        "mime_type": get_mime_type(file_path),
    }
