#!/usr/bin/env python3
"""Build manifest.json for the recitation player.

Layout (next to this script):
  audio/    *.opus files (named surah-fromAyah-toAyah[-variant].opus)
  covers/   generated: embedded cover art extracted from each file
  manifest.json   generated

Install the one dependency on CachyOS:  sudo pacman -S python-mutagen
Run:  python build_manifest.py
"""
import base64
import hashlib
import json
import re
from pathlib import Path

from mutagen.flac import Picture
from mutagen.oggopus import OggOpus

ROOT = Path(__file__).resolve().parent
AUDIO = ROOT / "mojwad"
COVERS = ROOT / "covers"
MANIFEST = ROOT / "manifest.json"

NAME_RE = re.compile(r"^(\d{1,3})-(\d{1,3})-(\d{1,3})(?:-(\d+))?$")
ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
EXT = {"image/jpeg": "jpg", "image/jpg": "jpg", "image/png": "png",
       "image/webp": "webp", "image/gif": "gif"}


def first(tags, key):
    """First value of a Vorbis comment (keys are case-insensitive)."""
    vals = tags.get(key) if tags else None
    return vals[0].strip() if vals and vals[0].strip() else None


def extract_cover(audio):
    """Save the embedded cover (if any) to covers/<hash>.<ext>; return its URL path."""
    if not audio.tags:
        return None
    pictures = []
    for b64 in audio.tags.get("metadata_block_picture", []):
        try:
            pictures.append(Picture(base64.b64decode(b64)))
        except Exception:
            continue
    if not pictures:
        return None
    pic = next((p for p in pictures if p.type == 3), pictures[0])  # prefer "front cover"
    ext = EXT.get(pic.mime.lower(), "jpg")
    digest = hashlib.sha1(pic.data).hexdigest()[:12]
    out = COVERS / f"{digest}.{ext}"
    if not out.exists():  # identical covers are stored once
        COVERS.mkdir(exist_ok=True)
        out.write_bytes(pic.data)
    return f"covers/{out.name}"


def main():
    if not AUDIO.is_dir():
        raise SystemExit(f"Missing folder: {AUDIO}")

    tracks, warnings = [], []
    for f in sorted(AUDIO.glob("*.opus"), key=lambda p: p.name.lower()):
        try:
            audio = OggOpus(f)
        except Exception as e:
            warnings.append(f"UNREADABLE {f.name}: {e}")
            continue

        m = NAME_RE.match(f.stem)
        surah = ayah_from = ayah_to = None
        variant = 0
        if m:
            surah, ayah_from, ayah_to = (int(m.group(i)) for i in (1, 2, 3))
            variant = int(m.group(4)) if m.group(4) else 0
        else:
            warnings.append(f"filename not in surah-from-to form: {f.name}")

        title = first(audio.tags, "title")
        reciter = first(audio.tags, "artist")
        album = first(audio.tags, "album")
        alb_artist = first(audio.tags, "album_artist")
        cover = extract_cover(audio)
        duration = round(audio.info.length, 3)

        if not title:
            warnings.append(f"no title tag: {f.name} (using filename)")
        if not reciter:
            warnings.append(f"no artist tag: {f.name}")
        if not cover:
            warnings.append(f"no embedded cover: {f.name}")
        if duration <= 0:
            warnings.append(f"zero duration: {f.name}")

        track = {
            "id": f.stem,
            "file": f"audio/{f.name}",
            "title": title or f.stem,
            "reciter": reciter,
            "album": album,
            "surah": surah,
            "from": ayah_from,
            "to": ayah_to,
            "variant": variant,
            "duration": duration,
            "cover": cover,  # null -> the player falls back to a default cover
        }
        if alb_artist and ARABIC_RE.search(alb_artist):
            track["reciter_ar"] = alb_artist
        tracks.append(track)

    # Only rewrite when something changed, so the git watcher doesn't make empty commits.
    new_text = json.dumps({"tracks": tracks}, ensure_ascii=False, indent=1) + "\n"
    old_text = MANIFEST.read_text(encoding="utf-8") if MANIFEST.exists() else ""
    if new_text != old_text:
        MANIFEST.write_text(new_text, encoding="utf-8")

    total = sum(t["duration"] for t in tracks)
    covers = len({t["cover"] for t in tracks if t["cover"]})
    print(f"{len(tracks)} tracks, {total / 60:.1f} min total, {covers} unique covers")
    print("manifest.json " + ("updated" if new_text != old_text else "unchanged"))
    for w in warnings:
        print("WARN:", w)


if __name__ == "__main__":
    main()