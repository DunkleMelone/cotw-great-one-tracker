"""
Liest die Reservatskarte (textures/ui/map_reserve_N/world_map.ddsc) direkt aus den
lokal installierten Spielarchiven und speichert sie als PNG im Datenordner.
Es werden keine Spieldateien verändert oder weitergegeben.
"""
import os, struct, zlib
from pathlib import Path


# Werden von tracker.py gesetzt (vermeidet einen zweiten Import von tracker als Modul)
hashlittle = None
read_adf = None


def _hashlittle(data):
    return hashlittle(data)


def find_game_archives():
    """Sucht archives_win64 der Steam-Installation."""
    cands = []
    try:
        import winreg
        for hive, key in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam")):
            try:
                with winreg.OpenKey(hive, key) as k:
                    for name in ("SteamPath", "InstallPath"):
                        try:
                            cands.append(Path(winreg.QueryValueEx(k, name)[0]))
                        except OSError:
                            pass
            except OSError:
                pass
    except ImportError:
        pass
    cands.append(Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam")
    libs = []
    for steam in cands:
        libs.append(steam)
        vdf = steam / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            for line in vdf.read_text(encoding="utf-8", errors="ignore").splitlines():
                if '"path"' in line:
                    libs.append(Path(line.split('"')[3].replace("\\\\", "\\")))
    for lib in libs:
        d = lib / "steamapps" / "common" / "theHunterCotW" / "archives_win64"
        if d.is_dir():
            return d
    return None


_INDEX = {}


def _archive_index(arch_dir: Path):
    """Hash des Dateipfads -> (arc-Datei, Offset, Größe). Wird einmal aufgebaut."""
    if not _INDEX:
        for tab_name in os.listdir(arch_dir):
            if not tab_name.endswith(".tab"):
                continue
            tab = (arch_dir / tab_name).read_bytes()
            arc = arch_dir / (tab_name[:-4] + ".arc")
            for i in range((len(tab) - 12) // 12):
                eh, off, size = struct.unpack_from("<III", tab, 12 + i * 12)
                _INDEX.setdefault(eh, (arc, off, size))
    return _INDEX


def read_archive_file(arch_dir: Path, path: str):
    hit = _archive_index(arch_dir).get(_hashlittle(path.encode()))
    if not hit:
        return None
    arc, off, size = hit
    with open(arc, "rb") as fh:
        fh.seek(off)
        return fh.read(size)


QUAD = 16384   # Kantenlänge des Weltquadranten, den world_map.ddsc abbildet (16 m pro Pixel)
CELL = 32      # Meter pro Pixel der Lebensraum-Bitmaps
LAYER_NAMES = {"spawn": "spawn", "feeding": "feed", "drinking": "drink", "resting": "rest"}


def read_habitat(path: str, arch_dir: Path = None):
    """Liest eine Lebensraum-Karte (spawn_maps/*.bmp_datac).
    -> {"x0", "z0", "w", "h", "cell", "layers": {typ: [Bit-Wörter]}}"""
    arch_dir = arch_dir or find_game_archives()
    raw = read_archive_file(arch_dir, path) if arch_dir else None
    if not raw:
        return None
    bmp = read_adf(raw)
    w, h = bmp["Width"], bmp["Height"]
    names = {hashlittle(k.encode()): v for k, v in LAYER_NAMES.items()}
    layers, origin = {}, None
    for layer in bmp.get("Layers") or []:
        typ = names.get(layer["TypeHash"], str(layer["TypeHash"]))
        layers[typ] = layer["Bitfield"]
        if origin is None:
            for area in layer.get("Areas") or []:
                tiles = area.get("Tiles") or []
                if tiles:
                    # Weltursprung aus Kachelindex und Bounding-Box ableiten
                    xs = [t % w for t in tiles]; ys = [t // w for t in tiles]
                    origin = (area["AabbMin"][0] - min(xs) * CELL, area["AabbMin"][2] - min(ys) * CELL)
                    break
    if origin is None:
        return None
    return {"x0": origin[0], "z0": origin[1], "w": w, "h": h, "cell": CELL, "layers": layers}


def _rgb565(c):
    return (((c >> 11) & 31) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31)


def decode_bc3(data: bytes, w: int, h: int, offset: int) -> bytearray:
    """BC3/DXT5 -> RGB (Alpha wird verworfen, die Karte ist deckend)."""
    out = bytearray(w * h * 3)
    p = offset
    bw = w // 4
    for by in range(h // 4):
        for bx in range(bw):
            c0, c1, bits = struct.unpack_from("<HHI", data, p + 8)
            p += 16
            a, b = _rgb565(c0), _rgb565(c1)
            if c0 > c1:
                pal = (a, b, tuple((2 * x + y) // 3 for x, y in zip(a, b)), tuple((x + 2 * y) // 3 for x, y in zip(a, b)))
            else:
                pal = (a, b, tuple((x + y) // 2 for x, y in zip(a, b)), (0, 0, 0))
            for py in range(4):
                row = ((by * 4 + py) * w + bx * 4) * 3
                for px in range(4):
                    col = pal[(bits >> (2 * (py * 4 + px))) & 3]
                    i = row + px * 3
                    out[i] = col[0]; out[i + 1] = col[1]; out[i + 2] = col[2]
    return out


def write_png(path: Path, w: int, h: int, rgb: bytes):
    raw = b"".join(b"\0" + rgb[y * w * 3:(y + 1) * w * 3] for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def extract_map(reserve_idx: int, out_dir: Path, arch_dir: Path = None):
    """-> Pfad zum PNG oder None."""
    out = out_dir / f"map_{reserve_idx}.png"
    if out.is_file():
        return out
    arch_dir = arch_dir or find_game_archives()
    if not arch_dir:
        return None
    d = read_archive_file(arch_dir, f"textures/ui/map_reserve_{reserve_idx}/world_map.ddsc")
    if not d or d[:4] != b"AVTX":
        return None
    fmt, w, h = struct.unpack_from("<IHH", d, 8)
    data_off = struct.unpack_from("<I", d, 0x20)[0]
    if fmt not in (77, 78) or w % 4 or h % 4:  # BC3_UNORM / BC3_UNORM_SRGB
        return None
    rgb = decode_bc3(d, w, h, data_off)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    write_png(tmp, w, h, rgb)
    os.replace(tmp, out)
    return out
