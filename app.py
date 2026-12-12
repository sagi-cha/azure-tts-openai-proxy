from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import urllib.error
import urllib.request
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

REGION = os.environ.get("AZURE_SPEECH_REGION", "").strip()
VOICE = os.environ.get("AZURE_SPEECH_VOICE", "").strip()
MAX_CHARS = 5000
SUPPORTED_FORMATS = {"mp3", "opus", "wav", "pcm"}
CACHE_MAX_BYTES = int(os.environ.get("CACHE_MAX_BYTES", str(50 * 1024 * 1024)))
CACHE_MAX_ITEMS = int(os.environ.get("CACHE_MAX_ITEMS", "500"))

_cache: OrderedDict[str, tuple[bytes, str]] = OrderedDict()
_cache_bytes = 0
_cache_lock = threading.Lock()


def output_format(requested: str | None) -> str:
    fmt = (requested or "mp3").lower()
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError("unsupported response_format")
    if fmt == "mp3":
        return "audio-24khz-48kbitrate-mono-mp3"
    if fmt == "opus":
        return "ogg-24khz-16bit-mono-opus"
    if fmt == "pcm":
        return "raw-24khz-16bit-mono-pcm"
    return "riff-24khz-16bit-mono-pcm"


def ssml(text: str, voice: str) -> str:
    lang = "-".join(voice.split("-")[:2]) if "-" in voice else "en-US"
    escaped = (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )
    return (
        f"<speak version='1.0' xml:lang='{lang}'>"
        f"<voice xml:lang='{lang}' name='{voice}'>{escaped}</voice></speak>"
    )


def bearer_key(headers: Any) -> str:
    value = headers.get("Authorization", "")
    return value[7:].strip() if value.lower().startswith("bearer ") else ""


def cache_key(text: str, voice: str, fmt: str) -> str:
    raw = json.dumps({"region": REGION, "voice": voice, "format": fmt, "text": text}, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def cache_get(key: str) -> tuple[bytes, str] | None:
    with _cache_lock:
        item = _cache.get(key)
        if item is not None:
            _cache.move_to_end(key)
        return item


def cache_put(key: str, data: bytes, content_type: str) -> None:
    global _cache_bytes
    if len(data) > CACHE_MAX_BYTES or CACHE_MAX_ITEMS <= 0:
        return
    with _cache_lock:
        old = _cache.pop(key, None)
        if old is not None:
            _cache_bytes -= len(old[0])
        _cache[key] = (data, content_type)
        _cache_bytes += len(data)
        while len(_cache) > CACHE_MAX_ITEMS or _cache_bytes > CACHE_MAX_BYTES:
            _, evicted = _cache.popitem(last=False)
            _cache_bytes -= len(evicted[0])


class Handler(BaseHTTPRequestHandler):
    server_version = "AzureTTSProxy/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_audio(self, data: bytes, content_type: str, cache_status: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, max-age=31536000, immutable")
        self.send_header("X-Cache", cache_status)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path in {"/healthz", "/health"}:
            self.send_json(200, {"ok": True})
            return
        self.send_json(404, {"error": {"message": "not found", "type": "invalid_request_error"}})

    def do_POST(self) -> None:
        if self.path.rstrip("/") != "/v1/audio/speech":
            self.send_json(404, {"error": {"message": "not found", "type": "invalid_request_error"}})
            return
        if not REGION:
            self.send_json(500, {"error": {"message": "AZURE_SPEECH_REGION is not configured", "type": "server_error"}})
            return
        api_key = bearer_key(self.headers)
        if not api_key:
            self.send_json(401, {"error": {"message": "missing Authorization bearer key", "type": "authentication_error"}})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            self.send_json(400, {"error": {"message": "invalid JSON body", "type": "invalid_request_error"}})
            return
        text = payload.get("input") or payload.get("text") or ""
        if not isinstance(text, str) or not text.strip():
            self.send_json(400, {"error": {"message": "input is required", "type": "invalid_request_error"}})
            return
        if len(text) > MAX_CHARS:
            self.send_json(400, {"error": {"message": "input exceeds 5000 characters", "type": "invalid_request_error"}})
            return
        voice = payload.get("voice") or VOICE
        if not isinstance(voice, str) or not re.fullmatch(r"[A-Za-z0-9:._-]+", voice or ""):
            self.send_json(400, {"error": {"message": "voice is required and must be a valid Azure voice name", "type": "invalid_request_error"}})
            return
        try:
            fmt = output_format(payload.get("response_format"))
        except ValueError as exc:
            self.send_json(400, {"error": {"message": str(exc), "type": "invalid_request_error"}})
            return
        key = cache_key(text, voice, fmt)
        cached = cache_get(key)
        if cached is not None:
            self.send_audio(cached[0], cached[1], "HIT")
            return
        body = ssml(text, voice).encode("utf-8")
        url = f"https://{REGION}.tts.speech.microsoft.com/cognitiveservices/v1"
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "Content-Type": "application/ssml+xml",
            "Ocp-Apim-Subscription-Key": api_key,
            "X-Microsoft-OutputFormat": fmt,
            "User-Agent": "azure-tts-openai-proxy",
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                data = response.read()
                content_type = response.headers.get_content_type() or "audio/mpeg"
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "ignore").strip()
            message = detail or exc.reason or "upstream Azure error"
            self.send_json(exc.code, {"error": {"message": message, "type": "upstream_error"}})
            return
        except Exception as exc:
            self.send_json(502, {"error": {"message": f"could not reach Azure Speech: {exc}", "type": "upstream_error"}})
            return
        cache_put(key, data, content_type)
        self.send_audio(data, content_type, "MISS")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5933"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
