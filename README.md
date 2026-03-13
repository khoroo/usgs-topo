# USGS Topo Wallpaper

Download USGS topographic maps from Internet Archive and process them into wallpapers.

Caches all USGS map collection IDs in a sqlite db. Uses Wand (ImageMagick) and internetarchive libraries to straighten, crop, rotate, and scale images.

## Install

```
pip install internetarchive Wand
```

Requires ImageMagick.

## Usage

```bash
usgs-topo wallpaper --state ca --random-crop
usgs-topo get wyoming.tif --state wy
usgs-topo process input.tif output.png --rotate --scale 0.8
usgs-topo fetch  # regenerate identifier database
```

## Options

- `-s, --state` - Filter by state code (e.g., ca, ak, hi)
- `-i, --identifier` - Specific identifier to download
- `--resolution` - Target resolution (default: 2560x1600)
- `--rotate` - Rotate 90 degrees clockwise
- `--scale` - Scale factor (e.g., 0.5 for 50%)
- `--random-crop` - Random crop position instead of center
- `--dry-run` - Print identifier without downloading
- `-v, --verbose` - Show actions
