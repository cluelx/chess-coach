"""Serve web assets independently of Windows registry MIME associations."""
from pathlib import Path

from fastapi.staticfiles import StaticFiles


class WebStaticFiles(StaticFiles):
    # Explicit types take precedence over host-specific mimetypes/registry data.
    MEDIA_TYPES = {
        ".js": "text/javascript",
        ".mjs": "text/javascript",
        ".css": "text/css",
        ".html": "text/html",
        ".json": "application/json",
        ".svg": "image/svg+xml",
        ".wasm": "application/wasm",
    }

    def file_response(self, full_path, stat_result, scope, status_code=200):
        response = super().file_response(full_path, stat_result, scope, status_code)
        media_type = self.MEDIA_TYPES.get(Path(full_path).suffix.lower())
        if media_type and response.status_code != 304:
            response.headers["content-type"] = (
                media_type + "; charset=utf-8" if media_type.startswith("text/") else media_type
            )
        return response
