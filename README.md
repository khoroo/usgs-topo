# USGS Topo Wallpaper

Download and process USGS topographic maps from the Internet Archive for use as wallpapers.

## Installation

### Nix (recommended)

Run directly without installing:
```bash
nix run . -- wallpaper --random-crop
nix run . -- get --state hi
```

Add to your system configuration:
```nix
# In your flake.nix inputs
inputs.usgs-topo.url = "github:anomaly/artisan-topo-paper";

# In your NixOS configuration
environment.systemPackages = [
  inputs.usgs-topo.packages.${pkgs.system}.default
];
```

### Manual

```bash
pip install internetarchive Wand
```

Requires [ImageMagick](https://imagemagick.org/) library to be installed on your system.

## Usage

### Download a raw TIFF

```bash
usgs-topo get
usgs-topo get wyoming.tif --state wy
usgs-topo get output.tif --identifier usgs_drg_wy_42107_f5
```

### Download and process as wallpaper

```bash
usgs-topo wallpaper
usgs-topo wallpaper output.png --state ca --rotate
usgs-topo wallpaper output.png --resolution 1920x1080 --random-crop
```

### Process an existing TIFF

```bash
usgs-topo process input.tif output.png
usgs-topo process map.tif wallpaper.png --rotate --scale 0.75
```

### Regenerate identifier database

```bash
usgs-topo fetch
```

This creates `topo_maps.db.xz` in the same directory as the script.

## Options

### `get`

| Option | Description |
|--------|-------------|
| `output` | Output file path (default: `{identifier}.tif`) |
| `-s, --state` | Filter by state code (e.g., ca, ak, hi) |
| `-i, --identifier` | Specific identifier to download |
| `--dry-run` | Print identifier without downloading |
| `-v, --verbose` | Show actions |

### `wallpaper`

| Option | Description |
|--------|-------------|
| `output` | Output directory path (default: current directory) |
| `-s, --state` | Filter by state code (e.g., ca, ak, hi) |
| `-i, --identifier` | Specific identifier to download |
| `--resolution` | Target resolution (default: 2560x1600) |
| `--rotate` | Rotate 90 degrees clockwise |
| `--scale` | Scale factor (e.g., 0.5 for 50%) |
| `--random-crop` | Use random crop position instead of center |
| `--dry-run` | Print identifier without downloading |
| `-v, --verbose` | Show actions |

### `process`

| Option | Description |
|--------|-------------|
| `input` | Input TIFF file (required) |
| `output` | Output PNG file (required) |
| `--resolution` | Target resolution (default: 2560x1600) |
| `--rotate` | Rotate 90 degrees clockwise |
| `--scale` | Scale factor (e.g., 0.5 for 50%) |
| `--random-crop` | Use random crop position instead of center |
| `-v, --verbose` | Show actions |

### `fetch`

| Option | Description |
|--------|-------------|
| (none) | Fetches identifiers from Internet Archive and saves to `topo_maps.db.xz` |

## Examples

```bash
# Get a random map (outputs to {identifier}.tif)
usgs-topo get

# Get a random California topo map
usgs-topo get ca_map.tif --state ca

# Get a random wallpaper (outputs to {identifier}.png)
usgs-topo wallpaper -v

# Get a wallpaper for a 4K monitor
usgs-topo wallpaper wallpaper.png --resolution 3840x2160

# Rotate a portrait map to landscape
usgs-topo wallpaper output.png --rotate

# Process with scaling and random crop for variety
usgs-topo process downloaded.tif output.png --scale 0.8 --random-crop -v
```
