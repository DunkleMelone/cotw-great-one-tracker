"""
Baut "Great One Tracker.exe" (eine einzelne Datei, ohne Konsolenfenster).

    python tools/build_exe.py

Legt dafür eine eigene Build-Umgebung (.build-venv) mit PyInstaller an.
Die fertige exe landet im Projektordner, neben dem Ordner "daten".
"""
import struct, subprocess, sys, zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
BUILD = ROOT / "build"
VENV = ROOT / ".build-venv"
NAME = "Great One Tracker"


def png_rgba(w, h, px):
    raw = b"".join(b"\0" + bytes(px[y * w * 4:(y + 1) * w * 4]) for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def inside(poly, x, y):
    c = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def crown_png(size):
    """Goldene Krone auf dunklem, abgerundetem Quadrat (Koordinaten 0..1)."""
    crown = [(.18, .74), (.14, .34), (.34, .52), (.5, .24), (.66, .52), (.86, .34), (.82, .74)]
    band = [(.18, .74), (.82, .74), (.82, .82), (.18, .82)]
    jewels = [(.14, .30, .055), (.5, .20, .06), (.86, .30, .055)]
    ss, px = 4, []
    for y in range(size):
        for x in range(size):
            acc = [0, 0, 0, 0]
            for sy in range(ss):
                for sx in range(ss):
                    u, v = (x + (sx + .5) / ss) / size, (y + (sy + .5) / ss) / size
                    r = .18  # Eckradius
                    cu, cv = min(max(u, r), 1 - r), min(max(v, r), 1 - r)
                    if (u - cu) ** 2 + (v - cv) ** 2 > r * r:
                        continue
                    col = (24, 30, 26)
                    if inside(crown, u, v) or inside(band, u, v) or any((u - a) ** 2 + (v - b) ** 2 < c * c for a, b, c in jewels):
                        col = (255, 196, 40) if v < .74 else (226, 160, 20)
                    acc[0] += col[0]; acc[1] += col[1]; acc[2] += col[2]; acc[3] += 255
            n = ss * ss
            px += [acc[0] // max(1, acc[3] // 255), acc[1] // max(1, acc[3] // 255), acc[2] // max(1, acc[3] // 255), acc[3] // n]
    return png_rgba(size, size, px)


def make_ico(path):
    sizes = [16, 32, 48, 256]
    imgs = [crown_png(s) for s in sizes]
    head = struct.pack("<HHH", 0, 1, len(sizes))
    off = 6 + 16 * len(sizes)
    entries, data = b"", b""
    for s, img in zip(sizes, imgs):
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(img), off + len(data))
        data += img
    path.write_bytes(head + entries + data)


def main():
    BUILD.mkdir(exist_ok=True)
    ico = BUILD / "crown.ico"
    make_ico(ico)
    py = VENV / "Scripts" / "python.exe"
    if not py.is_file():
        subprocess.check_call([sys.executable, "-m", "venv", str(VENV)])
    if subprocess.call([str(py), "-c", "import PyInstaller, webview"], stderr=subprocess.DEVNULL):
        # pywebview: eigenes App-Fenster (WebView2)
        subprocess.check_call([str(py), "-m", "pip", "install", "-q", "pyinstaller", "pywebview"])
    # Zielordner: Projektordner, oder „--dist <ordner>“ (z. B. wenn die exe gerade läuft und gesperrt ist)
    dist = Path(sys.argv[sys.argv.index("--dist") + 1]).resolve() if "--dist" in sys.argv else ROOT
    data = [f"{APP / f}{';'}." for f in ("ui.html", "species.json", "furs.json", "reserves.json", "spawnmaps.json")]
    cmd = [str(py), "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
           "--name", NAME, "--icon", str(ico),
           "--distpath", str(dist), "--workpath", str(BUILD / "work"), "--specpath", str(BUILD),
           "--paths", str(APP), "--hidden-import", "mapimg", "--hidden-import", "overlay", "--hidden-import", "window"]
    for d in data:
        cmd += ["--add-data", d]
    cmd.append(str(APP / "tracker.py"))
    subprocess.check_call(cmd)
    print(f"\nFertig: {dist / (NAME + '.exe')}")


if __name__ == "__main__":
    main()
