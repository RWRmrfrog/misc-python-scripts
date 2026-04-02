#!/usr/bin/env python3
"""
M3U Playlist FLAC Copier
Copies FLAC files from an M3U playlist to a destination directory in playlist
order. Files are copied sequentially so FAT32 devices (like the Snowsky Mini)
that sort by write order will play them in the correct order.
"""

import argparse
import shutil
from pathlib import Path, PureWindowsPath


def parse_m3u(playlist_path: Path) -> list[str]:
    """Parse an M3U or M3U8 playlist and return file paths in order."""
    tracks = []
    with open(playlist_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            # Skip blank lines and M3U directives
            if not line or line.startswith("#"):
                continue
            tracks.append(line)
    return tracks


def resolve_path(raw_path: str, music_root: Path | None, playlist_dir: Path) -> Path:
    """
    Resolve a raw path from the playlist to an actual filesystem path.
    Handles absolute Windows paths, relative paths, and forward/back slashes.
    """
    # Normalise backslashes
    normalised = raw_path.replace("\\", "/")
    p = Path(normalised)

    # 1. Try as-is
    if p.exists():
        return p

    # 2. Try relative to the playlist's own directory
    candidate = playlist_dir / p
    if candidate.exists():
        return candidate

    # 3. Strip Windows drive letter (e.g. C:/) and try again
    try:
        win_parts = PureWindowsPath(raw_path).parts
        if win_parts and len(win_parts[0]) == 3 and win_parts[0][1] == ":":
            stripped = Path(*win_parts[1:])

            if music_root:
                candidate = music_root / stripped
                if candidate.exists():
                    return candidate

            if stripped.exists():
                return stripped

            # Also try relative to playlist dir without drive
            candidate = playlist_dir / stripped
            if candidate.exists():
                return candidate
    except Exception:
        pass

    # 4. Just the filename — search music_root recursively as a last resort
    filename = Path(normalised).name
    if music_root:
        matches = list(music_root.rglob(filename))
        if len(matches) == 1:
            return matches[0]
        elif len(matches) > 1:
            print(f"  WARNING: Multiple matches for '{filename}', using first: {matches[0]}")
            return matches[0]

    raise FileNotFoundError(f"Could not locate file: {raw_path}")


def copy_playlist(
    playlist_path: Path,
    dest_dir: Path,
    music_root: Path | None = None,
    dry_run: bool = False,
    flac_only: bool = False,
) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    playlist_dir = playlist_path.parent

    print(f"Parsing playlist: {playlist_path}")
    raw_tracks = parse_m3u(playlist_path)

    if not raw_tracks:
        print("No tracks found in playlist. Check that the file is a valid .m3u file.")
        return

    if flac_only:
        raw_tracks = [t for t in raw_tracks if t.lower().endswith(".flac")]

    total = len(raw_tracks)
    print(f"Found {total} track(s). Copying to: {dest_dir}\n")

    errors = []
    copied = 0
    for i, raw in enumerate(raw_tracks, start=1):
        try:
            src = resolve_path(raw, music_root, playlist_dir)
            dest_file = dest_dir / src.name

            if dest_file.exists():
                print(f"[{i}/{total}] SKIPPED (already exists): {src.name}")
                continue

            if dry_run:
                print(f"[{i}/{total}] DRY RUN: {src.name}")
            else:
                print(f"[{i}/{total}] Copying: {src.name}")
                shutil.copy2(src, dest_file)
                copied += 1

        except FileNotFoundError as e:
            print(f"[{i}/{total}] WARNING: {e}")
            errors.append(raw)

    if not dry_run:
        print(f"\nDone. {copied} file(s) copied.")
    else:
        print(f"\nDry run complete. {total - len(errors)} file(s) would be copied.")

    if errors:
        print(f"\n{len(errors)} file(s) could not be found:")
        for e in errors:
            print(f"  {e}")


def main():
    parser = argparse.ArgumentParser(
        description="Copy FLAC files from an M3U playlist in order onto a FAT32 device. "
                    "Files are written sequentially so write-order devices play them correctly."
    )
    parser.add_argument("playlist", help="Path to the .m3u or .m3u8 playlist file")
    parser.add_argument("destination", help="Destination directory on your SD card / device")
    parser.add_argument(
        "--music-root",
        help="Root of your music library, used to resolve paths if they can't be found automatically",
        default=None,
    )
    parser.add_argument(
        "--all-files",
        action="store_true",
        help="Copy all audio files in the playlist, not just FLAC",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview what would be copied without actually copying anything",
    )

    args = parser.parse_args()

    copy_playlist(
        playlist_path=Path(args.playlist),
        dest_dir=Path(args.destination),
        music_root=Path(args.music_root) if args.music_root else None,
        dry_run=args.dry_run,
        flac_only=not args.all_files,
    )


if __name__ == "__main__":
    main()
