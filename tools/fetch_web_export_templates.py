#!/usr/bin/env python3
"""Fetch only the Godot 4.7.2 Web (no-threads) export templates via HTTP Range requests."""

from __future__ import annotations

import argparse
import io
import os
import platform
import shutil
import sys
import urllib.request
import zipfile

DEFAULT_TPZ_URL = (
    "https://github.com/godotengine/godot-builds/releases/download/"
    "4.7.2-stable/Godot_v4.7.2-stable_export_templates.tpz"
)

REQUIRED_ENTRIES = {
    "templates/version.txt": "version.txt",
    "templates/web_nothreads_release.zip": "web_nothreads_release.zip",
    "templates/web_nothreads_debug.zip": "web_nothreads_debug.zip",
}


class HTTPRangeFile(io.RawIOBase):
    """Seekable read-only binary stream backed by buffered HTTP byte-range requests."""

    def __init__(self, url: str, chunk_size: int = 1024 * 1024) -> None:
        self._chunk_size = chunk_size
        self._pos = 0
        self._tail_start = 0
        self._tail_buf = b""
        self._win_start = 0
        self._win_buf = b""

        head_req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "MidnightRelay/1.0"})
        with urllib.request.urlopen(head_req, timeout=30) as resp:
            self._url = resp.geturl()
            length_hdr = resp.headers.get("Content-Length")
            if not length_hdr:
                raise RuntimeError(f"Missing Content-Length for {self._url}")
            self._size = int(length_hdr)

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence == io.SEEK_SET:
            target = offset
        elif whence == io.SEEK_CUR:
            target = self._pos + offset
        elif whence == io.SEEK_END:
            target = self._size + offset
        else:
            raise ValueError(f"Unsupported whence: {whence}")
        if target < 0:
            raise ValueError("Negative seek position")
        self._pos = min(target, self._size)
        return self._pos

    def _fetch_range(self, start: int, end_inclusive: int) -> bytes:
        req = urllib.request.Request(
            self._url,
            headers={
                "Range": f"bytes={start}-{end_inclusive}",
                "User-Agent": "MidnightRelay/1.0",
            },
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            if resp.status not in (200, 206):
                raise RuntimeError(f"Unexpected HTTP {resp.status} for byte range {start}-{end_inclusive}")
            return resp.read()

    def _ensure_tail(self, tail_bytes: int = 256 * 1024) -> None:
        if self._tail_buf:
            return
        start = max(0, self._size - tail_bytes)
        self._tail_buf = self._fetch_range(start, self._size - 1)
        self._tail_start = start

    def read(self, size: int = -1) -> bytes:
        if self._pos >= self._size:
            return b""
        if size is None or size < 0:
            size = self._size - self._pos
        end = min(self._size, self._pos + size)

        # Serve reads within tail cache (ZIP EOCD & Central Directory lookups) in a single request
        if self._pos >= max(0, self._size - 256 * 1024):
            self._ensure_tail()
            if self._pos >= self._tail_start and end <= self._tail_start + len(self._tail_buf):
                s = self._pos - self._tail_start
                out = self._tail_buf[s : s + (end - self._pos)]
                self._pos = end
                return out

        out_parts: list[bytes] = []
        while self._pos < end:
            if not (self._win_start <= self._pos < self._win_start + len(self._win_buf)):
                req_len = max(self._chunk_size, end - self._pos)
                win_end = min(self._size - 1, self._pos + req_len - 1)
                self._win_buf = self._fetch_range(self._pos, win_end)
                self._win_start = self._pos
                if not self._win_buf:
                    break
            off = self._pos - self._win_start
            take = min(end - self._pos, len(self._win_buf) - off)
            out_parts.append(self._win_buf[off : off + take])
            self._pos += take
        return b"".join(out_parts)

    def readinto(self, b: bytearray | memoryview) -> int:
        data = self.read(len(b))
        n = len(data)
        b[:n] = data
        return n


def default_dest_dir() -> str:
    sys_name = platform.system()
    if sys_name == "Darwin":
        return os.path.expanduser("~/Library/Application Support/Godot/export_templates/4.7.2.stable")
    if sys_name == "Windows":
        appdata = os.environ.get("APPDATA", os.path.expanduser("~"))
        return os.path.join(appdata, "Godot", "export_templates", "4.7.2.stable")
    return os.path.expanduser("~/.local/share/godot/export_templates/4.7.2.stable")


def main() -> int:
    parser = argparse.ArgumentParser(description="Download only Godot 4.7.2 Web export templates.")
    parser.add_argument("--url", default=DEFAULT_TPZ_URL, help="Godot export templates .tpz URL")
    parser.add_argument("--dest", default=default_dest_dir(), help="Target export_templates/4.7.2.stable directory")
    parser.add_argument("--force", action="store_true", help="Overwrite existing template files")
    args = parser.parse_args()

    dest_dir = os.path.abspath(os.path.expanduser(args.dest))
    os.makedirs(dest_dir, exist_ok=True)

    missing = {
        src: dst
        for src, dst in REQUIRED_ENTRIES.items()
        if args.force or not os.path.isfile(os.path.join(dest_dir, dst)) or os.path.getsize(os.path.join(dest_dir, dst)) == 0
    }

    if not missing:
        print(f"All Web export templates already present in {dest_dir}")
    else:
        print(f"Streaming {len(missing)} entries via HTTP Range from {args.url} -> {dest_dir}")
        with HTTPRangeFile(args.url) as rf, zipfile.ZipFile(rf, "r") as tpz:
            for src_entry, out_name in missing.items():
                out_path = os.path.join(dest_dir, out_name)
                tmp_path = out_path + ".part"
                with tpz.open(src_entry, "r") as zsrc, open(tmp_path, "wb") as fdst:
                    shutil.copyfileobj(zsrc, fdst, length=512 * 1024)
                os.replace(tmp_path, out_path)
                print(f"Extracted {out_name}: {os.path.getsize(out_path)} bytes")

    for name in REQUIRED_ENTRIES.values():
        path = os.path.join(dest_dir, name)
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            raise RuntimeError(f"Missing or empty file: {path}")
        if name.endswith(".zip"):
            with zipfile.ZipFile(path, "r") as zf:
                bad = zf.testzip()
                if bad is not None:
                    raise RuntimeError(f"Corrupt ZIP entry {bad} in {path}")
        else:
            with open(path, "r", encoding="utf-8") as vf:
                print(f"{name}: {vf.read().strip()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
