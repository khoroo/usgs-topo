#!/usr/bin/env python3
"""
Download and process USGS topographic maps from the Internet Archive.
"""

import argparse
import lzma
import os
import random
import shutil
import sqlite3
import tempfile

import internetarchive as ia

try:
    from wand.image import Image as WandImage
    WAND_AVAILABLE = True
except ImportError:
    WAND_AVAILABLE = False

DB_FILE = "topo_maps.db.xz"


def log(msg, verbose):
    if verbose:
        print(f"[ACTION] {msg}")


def parse_resolution(res_str):
    parts = res_str.lower().split("x")
    if len(parts) != 2:
        raise ValueError(f"Invalid resolution format: {res_str}. Use WxH format.")
    return int(parts[0]), int(parts[1])


def process_tiff(input_path, output_path, resolution, rotate, scale, random_crop, verbose):
    with WandImage(filename=input_path) as img:
        log("Applying deskew and trim", verbose)
        img.deskew(0.4 * img.quantum_range)
        img.trim(fuzz=0.2 * img.quantum_range)
        img.reset_coords()

        if rotate:
            log("Rotating 90 degrees clockwise", verbose)
            img.rotate(90)

        if scale and 0 < scale < 1:
            log(f"Scaling by {scale}", verbose)
            new_w = int(img.width * scale)
            new_h = int(img.height * scale)
            img.resize(new_w, new_h)

        log("Shaving edges (15%)", verbose)
        shave_x = int(img.width * 0.15)
        shave_y = int(img.height * 0.15)
        img.shave(shave_x, shave_y)

        res_w, res_h = resolution
        if random_crop:
            max_x = max(0, img.width - res_w)
            max_y = max(0, img.height - res_h)
            crop_x = random.randint(0, max_x)
            crop_y = random.randint(0, max_y)
            log(f"Random crop at ({crop_x}, {crop_y})", verbose)
            img.crop(left=crop_x, top=crop_y, width=res_w, height=res_h)
        else:
            log("Center crop", verbose)
            img.crop(width=res_w, height=res_h, gravity="center")

        img.save(filename=output_path)


def get_db_connection():
    script_dir = os.path.dirname(__file__)
    candidates = [
        os.path.join(script_dir, DB_FILE),
        os.path.join(script_dir, "..", "share", "usgs-topo", DB_FILE),
    ]
    
    db_path = None
    for candidate in candidates:
        if os.path.exists(candidate):
            db_path = candidate
            break
    
    if not db_path:
        raise FileNotFoundError(f"Database not found. Searched: {candidates}")
    
    with open(db_path, "rb") as f:
        compressed = f.read()
    db_bytes = lzma.decompress(compressed)
    
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp.write(db_bytes)
        tmp_path = tmp.name
    
    conn = sqlite3.connect(tmp_path)
    return conn, tmp_path


def select_identifier(state, identifier, verbose):
    if identifier:
        return identifier

    conn, tmp_path = get_db_connection()
    cursor = conn.cursor()

    if state:
        cursor.execute(
            "SELECT identifier FROM identifiers WHERE state = ?",
            (state.lower(),),
        )
    else:
        cursor.execute("SELECT identifier FROM identifiers")

    results = cursor.fetchall()
    conn.close()
    os.remove(tmp_path)

    if not results:
        print(f"No identifiers found" + (f" for state '{state}'" if state else ""))
        return None

    selected = random.choice(results)[0]
    log(f"Selected: {selected}", verbose)
    return selected


def download_tiff(identifier, verbose):
    log(f"Downloading {identifier}...", verbose)

    tmpdir = tempfile.mkdtemp()
    ia.download(identifier, glob_pattern="*.tif", destdir=tmpdir)

    item_dir = os.path.join(tmpdir, identifier)
    tiff_path = None
    for f in os.listdir(item_dir):
        if f.lower().endswith((".tif", ".tiff")):
            tiff_path = os.path.join(item_dir, f)
            break

    if not tiff_path:
        print("Error: No TIFF file found in download")
        shutil.rmtree(tmpdir)
        return None, None

    return tiff_path, tmpdir


def cmd_get(args):
    identifier = select_identifier(args.state, args.identifier, args.verbose)
    if not identifier:
        return 1

    if args.dry_run:
        return 0

    tiff_path, tmpdir = download_tiff(identifier, args.verbose)
    if not tiff_path or not tmpdir:
        return 1

    try:
        output = (
            os.path.abspath(args.output)
            if args.output
            else os.path.join(os.getcwd(), f"{identifier}.tif")
        )
        shutil.move(tiff_path, output)
        log(f"Saved to {output}", args.verbose)
    finally:
        shutil.rmtree(tmpdir)
    return 0


def cmd_wallpaper(args):
    identifier = select_identifier(args.state, args.identifier, args.verbose)
    if not identifier:
        return 1

    if args.dry_run:
        return 0

    tiff_path, tmpdir = download_tiff(identifier, args.verbose)
    if not tiff_path or not tmpdir:
        return 1

    try:
        resolution = parse_resolution(args.resolution)
        log(f"Processing with resolution {args.resolution}...", args.verbose)

        output_dir = os.path.abspath(args.output) if args.output else os.getcwd()
        os.makedirs(output_dir, exist_ok=True)
        output = os.path.join(output_dir, f"{identifier}.png")
        process_tiff(
            tiff_path,
            output,
            resolution,
            args.rotate,
            args.scale,
            args.random_crop,
            args.verbose,
        )
        log(f"Saved to {output}", args.verbose)
    finally:
        shutil.rmtree(tmpdir)
    return 0


def cmd_process(args):
    if not WAND_AVAILABLE:
        print("Error: Wand library required. Install with: pip install Wand")
        return 1

    if not os.path.exists(args.input):
        print(f"Error: Input file not found: {args.input}")
        return 1

    resolution = parse_resolution(args.resolution)
    log(f"Processing with resolution {args.resolution}...", args.verbose)

    output = os.path.abspath(args.output)
    process_tiff(
        args.input,
        output,
        resolution,
        args.rotate,
        args.scale,
        args.random_crop,
        args.verbose,
    )
    log(f"Saved to {output}", args.verbose)
    return 0


def cmd_fetch(args):
    print("Fetching identifiers from Internet Archive...", file=__import__("sys").stderr)
    
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        db_path = tmp.name
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS identifiers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            identifier TEXT NOT NULL,
            state TEXT NOT NULL
        )
    """)
    
    session = ia.session.ArchiveSession()
    search = ia.search.Search(
        session, "identifier:usgs_drg_* format:TIFF collection:maps_usgs"
    )
    
    count = 0
    for result in search:
        identifier = result["identifier"]
        parts = identifier.split("_")
        state = parts[2] if len(parts) >= 3 else ""
        cursor.execute(
            "INSERT INTO identifiers (identifier, state) VALUES (?, ?)",
            (identifier, state),
        )
        count += 1
        if count % 100 == 0:
            print(f"  Found {count} identifiers...", file=__import__("sys").stderr)
    
    conn.commit()
    conn.close()
    
    print(f"Total: {count} identifiers", file=__import__("sys").stderr)
    
    output_dir = os.path.dirname(__file__) or "."
    db_output = os.path.join(output_dir, "topo_maps.db")
    xz_output = os.path.join(output_dir, "topo_maps.db.xz")
    
    shutil.move(db_path, db_output)
    print(f"Database saved to {db_output}", file=__import__("sys").stderr)
    
    with open(db_output, "rb") as f:
        db_data = f.read()
    
    compressed = lzma.compress(db_data, preset=9)
    with open(xz_output, "wb") as f:
        f.write(compressed)
    
    os.remove(db_output)
    print(f"Compressed to {xz_output}", file=__import__("sys").stderr)
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Download and process USGS topo maps from Internet Archive"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    get_parser = subparsers.add_parser("get", help="Download raw TIFF")
    get_parser.add_argument(
        "output",
        nargs="?",
        default=None,
        help="Output file path (default: {identifier}.tif)",
    )
    get_parser.add_argument(
        "-s", "--state", help="Filter by state code (e.g., ca, ak, hi)"
    )
    get_parser.add_argument(
        "-i", "--identifier", help="Specific identifier to download"
    )
    get_parser.add_argument(
        "--dry-run", action="store_true", help="Print identifier without downloading"
    )
    get_parser.add_argument("-v", "--verbose", action="store_true", help="Show actions")
    get_parser.set_defaults(func=cmd_get)

    wallpaper_parser = subparsers.add_parser(
        "wallpaper", help="Download and process as wallpaper PNG"
    )
    wallpaper_parser.add_argument(
        "output",
        nargs="?",
        default=None,
        help="Output directory path (default: current directory)",
    )
    wallpaper_parser.add_argument(
        "-s", "--state", help="Filter by state code (e.g., ca, ak, hi)"
    )
    wallpaper_parser.add_argument(
        "-i", "--identifier", help="Specific identifier to download"
    )
    wallpaper_parser.add_argument(
        "--resolution",
        default="2560x1600",
        help="Target resolution (default: 2560x1600)",
    )
    wallpaper_parser.add_argument(
        "--rotate", action="store_true", help="Rotate 90 degrees clockwise"
    )
    wallpaper_parser.add_argument(
        "--scale", type=float, default=None, help="Scale factor (e.g., 0.5 for 50%%)"
    )
    wallpaper_parser.add_argument(
        "--random-crop", action="store_true", help="Use random crop position"
    )
    wallpaper_parser.add_argument(
        "--dry-run", action="store_true", help="Print identifier without downloading"
    )
    wallpaper_parser.add_argument(
        "-v", "--verbose", action="store_true", help="Show actions"
    )
    wallpaper_parser.set_defaults(func=cmd_wallpaper)

    fetch_parser = subparsers.add_parser("fetch", help="Regenerate identifier database")
    fetch_parser.set_defaults(func=cmd_fetch)

    process_parser = subparsers.add_parser("process", help="Process existing TIFF file")
    process_parser.add_argument("input", help="Input TIFF file")
    process_parser.add_argument("output", help="Output PNG file")
    process_parser.add_argument(
        "--resolution",
        default="2560x1600",
        help="Target resolution (default: 2560x1600)",
    )
    process_parser.add_argument(
        "--rotate", action="store_true", help="Rotate 90 degrees clockwise"
    )
    process_parser.add_argument(
        "--scale", type=float, default=None, help="Scale factor (e.g., 0.5 for 50%%)"
    )
    process_parser.add_argument(
        "--random-crop", action="store_true", help="Use random crop position"
    )
    process_parser.add_argument(
        "-v", "--verbose", action="store_true", help="Show actions"
    )
    process_parser.set_defaults(func=cmd_process)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    exit(main())
