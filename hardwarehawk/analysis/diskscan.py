"""Read-only disk space analysis.

Walks a volume with `os.scandir` (sizes come from the directory listing, files are never
opened), aggregates usage by file category and by folder, keeps the largest files and sums a
few well-known places that are often worth cleaning. Nothing is ever modified or deleted.
Junctions / symbolic links are not followed, so a folder is never counted twice.
"""

from __future__ import annotations

import heapq
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

CATEGORIES = {
    "video": {"mp4", "mkv", "avi", "mov", "wmv", "flv", "webm", "m4v", "ts", "mts", "m2ts", "mpg", "mpeg"},
    "images": {"jpg", "jpeg", "png", "gif", "bmp", "tif", "tiff", "webp", "heic", "raw", "cr2", "cr3", "nef", "arw", "dng", "psd"},
    "audio": {"mp3", "flac", "wav", "aac", "ogg", "m4a", "wma", "opus"},
    "archives": {"zip", "rar", "7z", "tar", "gz", "bz2", "xz", "zst", "cab"},
    "disk_images": {"iso", "img", "vhd", "vhdx", "vmdk", "vdi", "qcow2", "wim", "esd"},
    "installers": {"msi", "msix", "msixbundle", "appx", "appxbundle", "msp"},
    "programs": {"exe", "dll", "sys", "so", "pyd", "lib", "ocx", "node"},
    "games": {"pak", "vpk", "bundle", "assets", "upk", "uasset", "ubulk", "forge", "arc", "wad", "big", "rpf", "bsa", "ba2", "cpk", "pck", "sga", "ucas", "utoc", "gcf", "dat"},
    "documents": {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "odt", "ods", "txt", "rtf", "epub"},
    "databases": {"db", "sqlite", "mdf", "ldf", "log", "etl", "dmp", "cache", "tmp"},
    "ai_models": {"safetensors", "ckpt", "gguf", "pth", "pt", "onnx", "ggml"},
}
# Folders of game launchers: everything inside counts as games, whatever the file type.
GAME_LIBRARY_NAMES = {
    "steamapps", "steamlibrary", "epic games", "battle.net", "gog galaxy", "gog games", "xboxgames",
    "riot games", "ea games", "ubisoft game launcher", "rockstar games", "origin games", "wargaming.net",
}
_EXTENSION_CATEGORY = {ext: name for name, exts in CATEGORIES.items() for ext in exts}
SYSTEM_FILES = {"pagefile.sys", "hiberfil.sys", "swapfile.sys"}

# Places worth checking: matched against lower-case paths relative to the drive root.
HOTSPOTS = [
    ("recycle_bin", lambda parts: parts[:1] == ["$recycle.bin"]),
    ("downloads", lambda parts: len(parts) >= 3 and parts[0] == "users" and parts[2] == "downloads"),
    ("temp", lambda parts: len(parts) >= 5 and parts[0] == "users" and parts[2:5] == ["appdata", "local", "temp"]),
    ("windows_temp", lambda parts: parts[:2] == ["windows", "temp"]),
    ("windows_update", lambda parts: parts[:3] == ["windows", "softwaredistribution", "download"]),
    ("installer_cache", lambda parts: parts[:2] == ["windows", "installer"]),
    ("shader_cache", lambda parts: len(parts) >= 5 and parts[0] == "users" and parts[2:4] == ["appdata", "local"]
     and parts[4] in ("nvidia", "d3dscache", "amd")),
]


@dataclass
class ScanResult:
    root: str
    files: int = 0
    folders: int = 0
    bytes: int = 0
    skipped: int = 0  # folders that could not be read (permissions)
    seconds: float = 0.0
    cancelled: bool = False
    categories: dict[str, int] = field(default_factory=dict)
    top_folders: dict[str, int] = field(default_factory=dict)  # first level below the root
    sub_folders: dict[str, int] = field(default_factory=dict)  # second level
    hotspots: dict[str, int] = field(default_factory=dict)
    largest: list[tuple[int, str, float]] = field(default_factory=list)  # (size, path, mtime), biggest first


def category_of(name: str) -> str:
    lowered = name.lower()
    if lowered in SYSTEM_FILES:
        return "system"
    ext = lowered.rsplit(".", 1)[-1] if "." in lowered else ""
    return _EXTENSION_CATEGORY.get(ext, "other")


def scan(root: str, cancel: threading.Event | None = None, progress: Callable[[int, int, str], None] | None = None,
         keep_largest: int = 60) -> ScanResult:
    """Scan `root` (e.g. "D:\\\\"). `progress(files, bytes, current_folder)` is called every ~0.25 s."""
    started = time.monotonic()
    result = ScanResult(root=root)
    heap: list[tuple[int, str, float]] = []
    # Stack entries: (path, parts relative to root (lower-case), first-level name, second-level key, hotspot, in game library)
    stack: list[tuple[str, list[str], str, str, str, bool]] = [(root, [], "", "", "", False)]
    last_report = 0.0
    categories, top, sub, hot = result.categories, result.top_folders, result.sub_folders, result.hotspots

    while stack:
        if cancel is not None and cancel.is_set():
            result.cancelled = True
            break
        path, parts, first, second, hotspot, games = stack.pop()
        try:
            with os.scandir(path) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if entry.is_symlink() or entry.is_junction():
                                continue
                            name = entry.name
                            child_parts = parts + [name.lower()]
                            child_first = first or name
                            child_second = second or (f"{first}\\{name}" if first else "")
                            child_hot = hotspot
                            if not child_hot:
                                child_hot = next((key for key, match in HOTSPOTS if match(child_parts)), "")
                            child_games = games or child_parts[-1] in GAME_LIBRARY_NAMES
                            stack.append((entry.path, child_parts, child_first, child_second, child_hot, child_games))
                            result.folders += 1
                            continue
                        if entry.is_symlink():
                            continue
                        stat = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    size = stat.st_size
                    result.files += 1
                    result.bytes += size
                    name = entry.name
                    kind = category_of(name)
                    if games and kind not in ("video", "system"):
                        kind = "games"
                    categories[kind] = categories.get(kind, 0) + size
                    top_key = first or "(root files)"
                    top[top_key] = top.get(top_key, 0) + size
                    if second:
                        sub[second] = sub.get(second, 0) + size
                    if hotspot:
                        hot[hotspot] = hot.get(hotspot, 0) + size
                    elif kind == "system":
                        hot[name.lower()] = hot.get(name.lower(), 0) + size
                    if len(heap) < keep_largest:
                        heapq.heappush(heap, (size, entry.path, stat.st_mtime))
                    elif size > heap[0][0]:
                        heapq.heapreplace(heap, (size, entry.path, stat.st_mtime))
        except OSError:
            result.skipped += 1
            continue
        if progress is not None:
            now = time.monotonic()
            if now - last_report > 0.25:
                last_report = now
                progress(result.files, result.bytes, path)

    result.largest = sorted(heap, reverse=True)
    result.seconds = time.monotonic() - started
    return result
