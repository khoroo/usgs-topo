#!/usr/bin/env python3
import argparse
import contextlib
import lzma
import os
import random
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Generator, Tuple, Optional, Union

import internetarchive as ia
from wand.image import Image


DB_FILE = "topo_maps.db.xz"
DB_TABLE = "identifiers"
COL_IDENTIFIER = "identifier"
COL_STATE = "state"

DESKEW_THRESHOLD = 0.4
TRIM_FUZZ_FACTOR = 0.2
SHAVE_FACTOR = 0.15
DEFAULT_RESOLUTION = "2560x1600"

IA_SEARCH_QUERY = "identifier:usgs_drg_* format:TIFF collection:maps_usgs"
PROGRESS_INTERVAL = 100
XZ_COMPRESSION_PRESET = 9


@contextlib.contextmanager
def db_cursor() -> Generator[sqlite3.Cursor, None, None]:
    db_path = _find_db()
    with open(db_path, "rb") as f:
        db_bytes = lzma.decompress(f.read())
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp.write(db_bytes)
        tmp_path = tmp.name
    conn = sqlite3.connect(tmp_path)
    try:
        yield conn.cursor()
    finally:
        conn.close()
        os.remove(tmp_path)


def _find_db() -> Path:
    script_dir = Path(__file__).parent
    candidates = [
        script_dir / DB_FILE,
        script_dir / ".." / "share" / "usgs-topo" / DB_FILE,
    ]
    for c in candidates:
        if c.exists():
            return c
    raise FileNotFoundError(f"Database not found. Searched: {candidates}")


def parse_resolution(s: str) -> Tuple[int, int]:
    w, h = s.lower().split("x")
    return int(w), int(h)


def process_image(
    input_path: Union[str, Path],
    output_path: Union[str, Path],
    resolution: Tuple[int, int],
    rotate: bool = False,
    scale: Optional[float] = None,
    random_crop: bool = False,
) -> None:
    with Image(filename=str(input_path)) as img:
        img.deskew(DESKEW_THRESHOLD * img.quantum_range)
        img.trim(fuzz=TRIM_FUZZ_FACTOR * img.quantum_range)
        img.reset_coords()

        if rotate:
            img.rotate(90)

        if scale and 0 < scale < 1:
            img.resize(int(img.width * scale), int(img.height * scale))

        img.shave(int(img.width * SHAVE_FACTOR), int(img.height * SHAVE_FACTOR))

        res_w, res_h = resolution
        if random_crop:
            crop_x = random.randint(0, max(0, img.width - res_w))
            crop_y = random.randint(0, max(0, img.height - res_h))
            img.crop(left=crop_x, top=crop_y, width=res_w, height=res_h)
        else:
            img.crop(width=res_w, height=res_h, gravity="center")

        img.save(filename=str(output_path))


def select_identifier(
    state: Optional[str] = None,
    identifier: Optional[str] = None,
) -> Optional[str]:
    if identifier:
        return identifier
    with db_cursor() as cur:
        if state:
            cur.execute(
                f"SELECT {COL_IDENTIFIER} FROM {DB_TABLE} WHERE {COL_STATE} = ?",
                (state.lower(),),
            )
        else:
            cur.execute(f"SELECT {COL_IDENTIFIER} FROM {DB_TABLE}")
        results = [row[0] for row in cur.fetchall()]
    return random.choice(results) if results else None


MAX_RETRIES = 5
RETRY_DELAY = 2


def download_tiff(identifier: str) -> Tuple[Optional[str], Optional[str]]:
    for attempt in range(MAX_RETRIES):
        try:
            tmpdir = tempfile.mkdtemp()
            ia.download(
                identifier,
                glob_pattern="*.tif",
                destdir=tmpdir,
                retries=MAX_RETRIES,
            )
            item_dir = Path(tmpdir) / identifier
            for f in item_dir.iterdir():
                if f.suffix.lower() in (".tif", ".tiff"):
                    return str(f), tmpdir
            shutil.rmtree(tmpdir)
            return None, None
        except Exception:
            if attempt < MAX_RETRIES - 1:
                import time
                time.sleep(RETRY_DELAY ** attempt)
                continue
            raise
    return None, None


def cmd_get(args: argparse.Namespace) -> int:
    identifier = select_identifier(args.state, args.identifier)
    if not identifier:
        return 1
    if args.dry_run:
        print(identifier)
        return 0

    tiff_path, tmpdir = download_tiff(identifier)
    if not tiff_path:
        return 1

    output = Path(args.output).resolve() if args.output else Path.cwd() / f"{identifier}.tif"
    shutil.move(tiff_path, output)
    if args.verbose:
        print(f"[ACTION] Saved to {output}")
    shutil.rmtree(tmpdir)  # type: ignore[arg-type]
    return 0


def cmd_wallpaper(args: argparse.Namespace) -> int:
    identifier = select_identifier(args.state, args.identifier)
    if not identifier:
        return 1
    if args.dry_run:
        print(identifier)
        return 0

    tiff_path, tmpdir = download_tiff(identifier)
    if not tiff_path:
        return 1

    output_dir = Path(args.output).resolve() if args.output else Path.cwd()
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / f"{identifier}.png"

    process_image(
        tiff_path, str(output),
        parse_resolution(args.resolution),
        rotate=args.rotate,
        scale=args.scale,
        random_crop=args.random_crop,
    )

    if args.verbose:
        print(f"[ACTION] Saved to {output}")
    shutil.rmtree(tmpdir)  # type: ignore[arg-type]
    return 0


def cmd_process(args: argparse.Namespace) -> int:
    if not Path(args.input).exists():
        print(f"Error: Input file not found: {args.input}")
        return 1

    process_image(
        args.input, args.output,
        parse_resolution(args.resolution),
        rotate=args.rotate,
        scale=args.scale,
        random_crop=args.random_crop,
    )

    if args.verbose:
        print(f"[ACTION] Saved to {args.output}")
    return 0


def cmd_fetch(_args: argparse.Namespace) -> int:
    import sys
    print("Fetching identifiers from Internet Archive...", file=sys.stderr)

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        db_path = tmp.name

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        f"CREATE TABLE {DB_TABLE} (id INTEGER PRIMARY KEY, {COL_IDENTIFIER} TEXT, {COL_STATE} TEXT)"
    )

    session = ia.session.ArchiveSession()  # type: ignore[attr-defined]
    search = ia.search.Search(session, IA_SEARCH_QUERY)  # type: ignore[attr-defined]

    count = 0
    for result in search:
        parts = result[COL_IDENTIFIER].split("_")
        state = parts[2] if len(parts) >= 3 else ""
        cur.execute(
            f"INSERT INTO {DB_TABLE} ({COL_IDENTIFIER}, {COL_STATE}) VALUES (?, ?)",
            (result[COL_IDENTIFIER], state),
        )
        count += 1
        if count % PROGRESS_INTERVAL == 0:
            print(f"  Found {count} identifiers...", file=sys.stderr)

    conn.commit()
    conn.close()

    db_output = Path(__file__).parent / "topo_maps.db"
    xz_output = Path(__file__).parent / "topo_maps.db.xz"

    shutil.move(db_path, db_output)
    print(f"Database saved to {db_output}", file=sys.stderr)

    with open(db_output, "rb") as f:
        compressed = lzma.compress(f.read(), preset=XZ_COMPRESSION_PRESET)
    with open(xz_output, "wb") as f:
        f.write(compressed)

    os.remove(db_output)
    print(f"Compressed to {xz_output}", file=sys.stderr)
    return 0


def add_common_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("-s", "--state", help="Filter by state code")
    parser.add_argument("-i", "--identifier", help="Specific identifier")
    parser.add_argument("--dry-run", action="store_true", help="Print identifier only")
    parser.add_argument("-v", "--verbose", action="store_true", help="Show actions")


def add_process_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--resolution", default=DEFAULT_RESOLUTION, help="Target resolution")
    parser.add_argument("--rotate", action="store_true", help="Rotate 90 degrees clockwise")
    parser.add_argument("--scale", type=float, help="Scale factor")
    parser.add_argument("--random-crop", action="store_true", help="Random crop position")


def main() -> int:
    parser = argparse.ArgumentParser(description="Download USGS topo maps from Internet Archive")
    subs = parser.add_subparsers(dest="cmd", required=True)

    get = subs.add_parser("get", help="Download raw TIFF")
    get.add_argument("output", nargs="?", help="Output file path")
    add_common_flags(get)
    get.set_defaults(fn=cmd_get)

    wall = subs.add_parser("wallpaper", help="Download and process as wallpaper")
    wall.add_argument("output", nargs="?", help="Output directory")
    add_common_flags(wall)
    add_process_flags(wall)
    wall.set_defaults(fn=cmd_wallpaper)

    proc = subs.add_parser("process", help="Process existing TIFF")
    proc.add_argument("input", help="Input TIFF")
    proc.add_argument("output", help="Output PNG")
    add_process_flags(proc)
    proc.add_argument("-v", "--verbose", action="store_true", help="Show actions")
    proc.set_defaults(fn=cmd_process)

    fetch = subs.add_parser("fetch", help="Regenerate identifier database")
    fetch.set_defaults(fn=cmd_fetch)

    args = parser.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    exit(main())
