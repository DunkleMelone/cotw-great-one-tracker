"""
Great One Tracker – theHunter: Call of the Wild
------------------------------------------------
Überwacht den Spielstand (hunting_log_adf) und trägt jeden aufgebrochenen
Abschuss automatisch in den passenden Grind ein. Nur Python-Standardbibliothek.

Start:  "Great One Tracker.exe" oder  python app/tracker.py
UI:     http://127.0.0.1:8765
"""
import base64, json, math, os, struct, sys, threading, time, uuid, zlib, shutil, subprocess, webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs

PORT = int(os.environ.get("COTW_TRACKER_PORT", 8765))
FROZEN = getattr(sys, "frozen", False)   # als .exe (PyInstaller) gestartet
# Programmdateien: in der exe entpackt (sys._MEIPASS) bzw. neben tracker.py
APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
# Daten: Ordner "daten" neben der exe bzw. im Projektordner
DATA_DIR = Path(os.environ.get("COTW_TRACKER_DATA") or
                ((Path(sys.executable).resolve().parent if FROZEN else APP_DIR.parent) / "daten"))
if sys.stdout is None or sys.stderr is None:   # exe ohne Konsole: Ausgaben in eine Logdatei
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = open(DATA_DIR / "tracker.log", "a", encoding="utf-8", buffering=1)
IDLE_EXIT_SECONDS = int(os.environ.get("COTW_TRACKER_IDLE", 240))  # exe: beenden, wenn so lange kein Fenster mehr nachgefragt hat
last_client = [0.0]
VERSION = "1.3.0"
GITHUB_REPO = "DunkleMelone/cotw-great-one-tracker"
UPDATE_API = os.environ.get("COTW_TRACKER_UPDATE_API") or f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
DATA_FILE = DATA_DIR / "tracker_data.json"
UI_FILE = APP_DIR / "ui.html"
SPECIES = json.loads((APP_DIR / "species.json").read_text(encoding="utf-8"))
POLL_SECONDS = 2.0

# Reservat-Index (Dateien *_N im Spielstand) -> Name und Reihenfolge der Arten in animal_population_N
RESERVE_DATA = {int(k): v for k, v in json.loads((APP_DIR / "reserves.json").read_text(encoding="utf-8")).items()}
RESERVES = {k: v["name"] for k, v in RESERVE_DATA.items()}
NEED_TYPES = {1: "feed", 2: "drink", 3: "rest"}
MEDALS = {0: "diamond", 1: "gold", 2: "silver", 3: "bronze", 4: "none"}


# ---------------------------------------------------------------- Jenkins lookup3
def _rot(x, k):
    return ((x << k) | (x >> (32 - k))) & 0xFFFFFFFF


def hashlittle(data: bytes, initval: int = 0) -> int:
    M = 0xFFFFFFFF
    length = len(data)
    a = b = c = (0xDEADBEEF + length + initval) & M
    i = 0
    while length > 12:
        a = (a + int.from_bytes(data[i:i + 4], "little")) & M
        b = (b + int.from_bytes(data[i + 4:i + 8], "little")) & M
        c = (c + int.from_bytes(data[i + 8:i + 12], "little")) & M
        a = (a - c) & M; a ^= _rot(c, 4); c = (c + b) & M
        b = (b - a) & M; b ^= _rot(a, 6); a = (a + c) & M
        c = (c - b) & M; c ^= _rot(b, 8); b = (b + a) & M
        a = (a - c) & M; a ^= _rot(c, 16); c = (c + b) & M
        b = (b - a) & M; b ^= _rot(a, 19); a = (a + c) & M
        c = (c - b) & M; c ^= _rot(b, 4); b = (b + a) & M
        i += 12; length -= 12
    if length == 0:
        return c
    t = data[i:] + b"\0" * 12
    a = (a + int.from_bytes(t[0:4], "little")) & M
    b = (b + int.from_bytes(t[4:8], "little")) & M
    c = (c + int.from_bytes(t[8:12], "little")) & M
    c ^= b; c = (c - _rot(b, 14)) & M
    a ^= c; a = (a - _rot(c, 11)) & M
    b ^= a; b = (b - _rot(a, 25)) & M
    c ^= b; c = (c - _rot(b, 16)) & M
    a ^= c; a = (a - _rot(c, 4)) & M
    b ^= a; b = (b - _rot(a, 14)) & M
    c ^= b; c = (c - _rot(b, 24)) & M
    return c


# Hash -> Art-Schlüssel. Die HarvestHistory nutzt "animal_<name ohne _>_name",
# die Top-Liste den reinen Schlüssel.
SPECIES_BY_HASH = {}
# Alle Schreibweisen je Art: Schlüssel plus "aliases" (mögliche interne Namen neuer DLC-Arten)
SPECIES_NAMES = {_k: [_k] + list(_v.get("aliases") or []) for _k, _v in SPECIES.items()}
for _k, _names in SPECIES_NAMES.items():
    for _n in _names:
        SPECIES_BY_HASH.setdefault(hashlittle(f"animal_{_n.replace('_', '')}_name".encode()), _k)
        SPECIES_BY_HASH.setdefault(hashlittle(_n.encode()), _k)
# Spielinterne Langnamen, die von den Kurz-Schlüsseln abweichen
for _long, _k in {"european_bison": "eu_bison", "european_rabbit": "eu_rabbit", "european_hare": "eu_hare",
                  "pronghorn": "prong_horn"}.items():
    if _k in SPECIES:
        SPECIES_BY_HASH[hashlittle(f"animal_{_long.replace('_', '')}_name".encode())] = _k

# Felle: VariationName = Hash von "animal_visual_variation_<fell>"
FURS = json.loads((APP_DIR / "furs.json").read_text(encoding="utf-8"))
FUR_BY_HASH = {hashlittle(f"animal_visual_variation_{k}".encode()): v for k, v in FURS.items()}


def fur_info(var_hash):
    """-> {"name", "rare", "go"} oder None. Eigene Benennung hat Vorrang."""
    label = store.db["labels"]["fur"].get(str(var_hash))
    base = FUR_BY_HASH.get(var_hash)
    if label:
        return {"name": label.get("name") or (base or {}).get("name", ""), "rare": bool(label.get("rare")),
                "go": bool((base or {}).get("go"))}
    return base


# ---------------------------------------------------------------- ADF-Parser
PRIM = {0x0CA2821D: ("B", 1), 0x580D0A62: ("b", 1), 0x86D152BD: ("H", 2), 0xD13FCF93: ("h", 2),
        0x075E4E4F: ("I", 4), 0x192FE633: ("i", 4), 0xA139E01F: ("Q", 8), 0xAF41354F: ("q", 8),
        0x7515A207: ("f", 4), 0xC609F663: ("d", 8)}


def read_adf(path):
    raw = path if isinstance(path, (bytes, bytearray)) else path.read_bytes()
    d = zlib.decompress(raw[32:]) if raw[:4] == b"SAVE" else raw
    a = d[d.find(b" FDA"):]
    (_m, _v, inst_n, inst_off, td_n, td_off, _shn, _sho, nt_n, nt_off, _tot) = struct.unpack_from("<11I", a, 0)
    lens = a[nt_off:nt_off + nt_n]
    names, p = [], nt_off + nt_n
    for L in lens:
        names.append(a[p:p + L].decode("latin1")); p += L + 1
    types, p = {}, td_off
    for _ in range(td_n):
        meta, size, _al, th, nidx, _fl, eth, elen = struct.unpack_from("<IIIIQIII", a, p); p += 36
        cnt = struct.unpack_from("<I", a, p)[0]; p += 4
        t = {"meta": meta, "size": size, "eth": eth, "elen": elen, "members": []}
        if meta == 1:
            for _ in range(cnt):
                mn, mth, _mal, moff, _mfl, _md = struct.unpack_from("<QIIIIQ", a, p); p += 32
                t["members"].append((names[mn], mth, moff & 0xFFFFFF))
        elif meta == 8:
            p += cnt * 12
        types[th] = t

    def esize(th):
        return PRIM[th][1] if th in PRIM else types[th]["size"]

    def rd(base, th, off):
        if th in PRIM:
            return struct.unpack_from("<" + PRIM[th][0], a, base + off)[0]
        t = types.get(th)
        if t is None:
            return None
        if t["meta"] == 1:
            return {n: rd(base, mth, off + mo) for n, mth, mo in t["members"]}
        if t["meta"] == 3:
            ao, _f, cnt = struct.unpack_from("<IIQ", a, base + off)
            return [rd(base, t["eth"], ao + i * esize(t["eth"])) for i in range(cnt)]
        if t["meta"] == 4:
            return [rd(base, t["eth"], off + i * esize(t["eth"])) for i in range(t["elen"])]
        if t["meta"] == 9:
            return struct.unpack_from("<I", a, base + off)[0]
        return None

    nh, th, off, size, nidx = struct.unpack_from("<IIIIQ", a, inst_off)
    return rd(off, th, 0)


# ---------------------------------------------------------------- Spielstand finden
def candidate_save_roots():
    home = Path(os.environ.get("USERPROFILE", Path.home()))
    roots = [home / "Documents", home / "OneDrive" / "Documents", home / "OneDrive" / "Dokumente", home / "Dokumente"]
    return [r / "Avalanche Studios" / "COTW" / "Saves" for r in roots]


def find_save_dir():
    best, best_t = None, 0
    for root in candidate_save_roots():
        if not root.is_dir():
            continue
        for d in root.iterdir():
            f = d / "hunting_log_adf"
            if f.is_file() and f.stat().st_mtime > best_t:
                best, best_t = d, f.stat().st_mtime
    return best


def guess_reserve(save_dir: Path):
    best, best_t = None, 0
    for f in save_dir.iterdir():
        for prefix in ("adf_fog_of_war_data_faster_", "found_icons_", "animal_population_"):
            if f.name.startswith(prefix):
                try:
                    idx = int(f.name[len(prefix):])
                except ValueError:
                    continue
                t = f.stat().st_mtime
                if t > best_t:
                    best, best_t = idx, t
    return best


def played_reserves():
    """Reservate, in denen schon gespielt wurde: Das Spiel legt animal_population_N bzw.
    found_icons_N erst beim ersten Besuch an (die Fog-of-War-Dateien gibt es für alle)."""
    out = set(pop_cache) | {k for k, v in zone_cache.items() if v}
    save_dir = status.get("saveDir")
    if save_dir:
        try:
            for f in Path(save_dir).iterdir():
                for prefix in ("found_icons_", "animal_population_"):
                    if f.name.startswith(prefix) and f.name[len(prefix):].isdigit():
                        out.add(int(f.name[len(prefix):]))
        except OSError:
            pass
    return sorted(out)


# ---------------------------------------------------------------- Datenhaltung
def blank_db():
    return {"version": 2, "grinds": [], "unassigned": [], "customSpecies": {}, "selected": None,
            "labels": {"species": {}, "fur": {}, "reserve": {}},
            "seen": [], "events": [], "speciesOverrides": {}, "knownGOs": [],
            "settings": {"saveDir": "", "autoStart": False, "background": False, "notifySpawn": True, "notifyKill": True, "sound": True,
                         "overlay": False, "overlayPos": "tr", "overlayScale": 1.0, "overlayOpacity": 0.9,
                         "overlayMargin": 24, "overlayOnlyGame": True}}


class Store:
    def __init__(self):
        self.lock = threading.RLock()
        self.rev = int(time.time())   # je Start anders, damit offene Fenster einen Neustart bemerken
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if DATA_FILE.exists():
            try:
                self.db = json.loads(DATA_FILE.read_text(encoding="utf-8"))
                shutil.copy2(DATA_FILE, DATA_DIR / "tracker_data.backup.json")
            except Exception:
                broken = DATA_DIR / f"tracker_data.defekt-{int(time.time())}.json"
                shutil.copy2(DATA_FILE, broken)
                print(f"!! Datendatei defekt, gesichert als {broken.name}")
                self.db = blank_db()
        else:
            self.db = blank_db()
        base = blank_db()
        for k, v in base.items():
            self.db.setdefault(k, v)
        for k, v in base["labels"].items():
            self.db["labels"].setdefault(k, v)
        for k, v in base["settings"].items():
            self.db["settings"].setdefault(k, v)

    def save(self):
        self.rev += 1
        tmp = DATA_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.db, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, DATA_FILE)


store = Store()
sys.path.insert(0, str(APP_DIR))
import mapimg  # noqa: E402
mapimg.hashlittle, mapimg.read_adf = hashlittle, read_adf
status = {"saveDir": None, "lastRead": None, "lastError": None, "reserveIdx": None, "watching": False}


# ---------------------------------------------------------------- Arten-Helfer
def species_key_for_hash(h: int) -> str:
    alias = store.db["labels"]["species"].get(str(h))
    if alias:
        return alias
    return SPECIES_BY_HASH.get(h, f"h:{h}")


def species_info(key: str):
    info = SPECIES.get(key) or store.db["customSpecies"].get(key)
    if info is None:
        return None
    ov = store.db.get("speciesOverrides", {}).get(key)
    if ov:
        info = {**info, **{k: v for k, v in ov.items() if v is not None}}
    return info


def classify(key: str, score: float, medal: int):
    """-> (diamond, great_one)"""
    info = species_info(key) or {}
    dlow, dhigh = info.get("dlow"), info.get("dhigh")
    diamond = medal == 0 or (dlow is not None and score >= dlow)
    great_one = bool(info.get("go")) and dhigh is not None and score > dhigh + 0.01
    return diamond or great_one, great_one


def add_event(kind, text, grind_id=None):
    db = store.db
    eid = (db["events"][-1]["id"] + 1) if db["events"] else 1
    db["events"].append({"id": eid, "t": int(time.time() * 1000), "type": kind, "text": text, "grind": grind_id})
    db["events"] = db["events"][-50:]


def species_name(key):
    info = species_info(key)
    return info["name"] if info else f"Unbekannte Art #{key[2:]}" if key.startswith("h:") else key


# ---------------------------------------------------------------- Watcher
POP_SPECIES_BY_HASH = {hashlittle(f"{n}_population".encode()): k for k, names in SPECIES_NAMES.items() for n in names}
POP_SPECIES_BY_HASH.update({hashlittle(f"{k}_population".encode()): k
                            for r in RESERVE_DATA.values() for k in r["species"]})
pop_cache = {}      # Reservat-Index -> Zusammenfassung
zone_cache = {}     # Reservat-Index -> Liste entdeckter Bedürfniszonen


def read_population(path: Path, idx: int):
    """Fasst animal_population_N zusammen: pro Art Anzahl, Diamanten, Great Ones (+ Zonen ihrer Herde)."""
    data = read_adf(path)
    rd = RESERVE_DATA.get(idx, {})
    # Reihenfolge nur nutzen, wenn sie aus den Spieldaten stammt (neue Reservate: Reihenfolge unbekannt)
    order = rd.get("species", []) if rd.get("ordered", True) else []
    result, n = [], 0
    for p in data.get("Populations") or []:
        animals = [(g, a) for g in p.get("Groups") or [] for a in g.get("Animals") or []]
        if not animals:
            continue
        key = POP_SPECIES_BY_HASH.get(p["NameHashId"]) or (order[n] if n < len(order) else f"p:{p['NameHashId']}")
        n += 1
        info = species_info(key) or {}
        dlow, dhigh = info.get("dlow"), info.get("dhigh")
        males = [(g, a) for g, a in animals if a.get("Gender") == 1]
        scores = sorted((a["Score"] for _, a in males), reverse=True)
        gos = []
        for g, a in males:
            flag = a.get("IsGreatOne") == 1
            by_score = info.get("go") and dhigh is not None and a["Score"] > dhigh + 0.01
            if flag or by_score:
                gos.append({"id": a.get("Id"), "score": round(a["Score"], 3), "weight": round(a["Weight"], 2),
                            "zones": [z & 0xFFFFFFFF for z in g.get("NeedZonePathGuids") or []]})
        result.append({
            "key": key, "count": len(animals), "males": len(males),
            "diamonds": sum(1 for s in scores if dlow is not None and s >= dlow) if dlow is not None else None,
            "top": [round(s, 2) for s in scores[:3]], "gos": gos, "go": bool(info.get("go")),
        })
    adopt_reserve(idx, {r["key"] for r in result})
    return {"idx": idx, "name": RESERVES.get(idx, f"Reservat {idx}"), "mtime": int(path.stat().st_mtime * 1000),
            "species": result}


def adopt_reserve(idx, keys):
    """Neues Reservat unter unerwartetem Index: an seinen typischen Arten erkennen und benennen."""
    if idx in RESERVES or not keys:
        return
    for r_idx, r in list(RESERVE_DATA.items()):
        if set(r.get("signature") or []) & set(keys):
            RESERVE_DATA[idx] = r
            RESERVES[idx] = r["name"]
            if r_idx not in pop_cache and r_idx not in zone_cache:   # vermuteter Index war falsch
                RESERVES.pop(r_idx, None)
                RESERVE_DATA.pop(r_idx, None)
            return


def read_need_zones(path: Path):
    data = read_adf(path)
    out = {}
    for r in data.get("NZData") or []:
        zs = []
        for z in r.get("NeedZoneData") or []:
            p = z["Position"]
            zs.append({"id": z["NeedZoneId"] & 0xFFFFFFFF, "x": round(p["X"], 1), "z": round(p["Z"], 1),
                       "type": NEED_TYPES.get(z["NeedType"], "other"),
                       "from": z["NeedZoneStartTimeHours"], "to": z["NeedZoneEndTimeHours"],
                       "species": species_key_for_hash(z["AnimalTypeLocalizationName"])})
        out[int(r["ReserveId"])] = zs
        adopt_reserve(int(r["ReserveId"]), {z["species"] for z in zs})
    return out


def _merge_windows(wins):
    """Fasst aneinandergrenzende Zeitfenster zusammen, z. B. 21–0 + 0–3 + 3–6 -> 21–6."""
    wins = sorted({(f % 24, t % 24) for f, t in wins})
    changed = True
    while changed and len(wins) > 1:
        changed = False
        for i, (f1, t1) in enumerate(wins):
            j = next((j for j, (f2, _) in enumerate(wins) if j != i and f2 == t1), None)
            if j is not None:
                t2 = wins[j][1]
                if t2 == f1:          # ganzer Tag
                    return [[0, 24]]
                wins = [w for k, w in enumerate(wins) if k not in (i, j)] + [(f1, t2)]
                changed = True
                break
    return sorted([list(w) for w in wins], key=lambda w: w[0])


def need_times():
    """Zeitfenster je Art und Bedürfnis aus allen entdeckten Zonen (die Zeiten sind pro Art im ganzen Spiel gleich)."""
    acc = {}
    for zones in zone_cache.values():
        for z in zones:
            if z["species"] and z["type"] != "other":
                acc.setdefault(z["species"], {}).setdefault(z["type"], set()).add((z["from"], z["to"]))
    out = {sp: {t: _merge_windows(w) for t, w in types.items()} for sp, types in acc.items()}
    # Für Arten ohne entdeckte Zonen: bekannte Zeiten aus species.json (Community-Angaben)
    for sp, info in SPECIES.items():
        for t, wins in (info.get("needs") or {}).items():
            out.setdefault(sp, {}).setdefault(t, [list(w) for w in wins])
    return out


def check_great_one_spawns(summary):
    """Meldet Great Ones, die neu in einer Population auftauchen."""
    db = store.db
    known = set(db.setdefault("knownGOs", []))
    current = set()
    for sp in summary["species"]:
        for go in sp["gos"]:
            gid = f"{summary['idx']}:{sp['key']}:{go['id']}:{go['score']}"
            current.add(gid)
            if gid not in known:
                add_event("go_spawn", f"👑 Great One {species_name(sp['key'])} in {summary['name']} gesichtet! "
                                      f"({go['score']} Punkte)", None)
    prefix = f"{summary['idx']}:"
    db["knownGOs"] = [k for k in known if not k.startswith(prefix)] + sorted(current)
    store.save()


def watch_world_files(save_dir: Path, sigs: dict):
    for f in save_dir.iterdir():
        name = f.name
        if not (name.startswith("animal_population_") or name == "found_need_zones_adf"):
            continue
        st = f.stat()
        sig = (st.st_mtime_ns, st.st_size)
        if sigs.get(name) == sig:
            continue
        try:
            if name == "found_need_zones_adf":
                zones = read_need_zones(f)
                with store.lock:
                    zone_cache.clear()
                    zone_cache.update(zones)
            else:
                idx = int(name.rsplit("_", 1)[1])
                summary = read_population(f, idx)
                with store.lock:
                    pop_cache[idx] = summary
                    init = store.db.setdefault("popInitialized", [])
                    if idx in init:
                        check_great_one_spawns(summary)
                    else:
                        # Reservat zum ersten Mal gesehen: vorhandene Great Ones nur merken, nicht melden
                        init.append(idx)
                        store.db["knownGOs"] = store.db.get("knownGOs", []) + [
                            f"{idx}:{s['key']}:{g['id']}:{g['score']}" for s in summary["species"] for g in s["gos"]]
                        store.save()
            sigs[name] = sig
            store.rev += 1
        except Exception as ex:
            status["lastError"] = f"{name}: {type(ex).__name__}: {ex}"


SPAWN_MAPS = json.loads((APP_DIR / "spawnmaps.json").read_text(encoding="utf-8"))
_habitat_cache = {}
SPAWN_MAP_PATH = "settings/hp_settings/hp_ai_textures/spawn_maps/reserve_{idx}_{animal}.bmp_datac"


def probe_spawn_maps(max_idx=40):
    """Sucht in den Spielarchiven nach Lebensraum-Karten, die spawnmaps.json noch nicht kennt
    (z. B. nach einem DLC). Prüft nur Hashes möglicher Dateipfade, liest keine Dateien."""
    try:
        arch = mapimg.find_game_archives()
        if not arch:
            return 0
        index = mapimg._archive_index(arch)
    except Exception as ex:
        print("Spawn-Map-Suche fehlgeschlagen:", ex)
        return 0
    found = 0
    for idx in range(max_idx):
        known = SPAWN_MAPS.get(str(idx), {})
        for key, names in SPECIES_NAMES.items():
            if key in known:
                continue
            for n in names:
                path = SPAWN_MAP_PATH.format(idx=idx, animal=n)
                if hashlittle(path.encode()) in index:
                    SPAWN_MAPS.setdefault(str(idx), {})[key] = path
                    found += 1
                    break
    if found:
        print(f"{found} neue Lebensraum-Karten in den Spieldaten gefunden.")
        with store.lock:
            store.rev += 1   # Oberfläche neu laden lassen
    return found


def species_reserves():
    """Art -> Reservate, in denen sie vorkommt.
    Quelle pro Reservat, in dieser Reihenfolge: Population aus dem Spielstand,
    bekannte Artenliste (reserves.json), Spawn-Maps des Spiels (enthalten teils ungenutzte Altdateien)."""
    out = {}
    for idx in set(RESERVES) | {int(k) for k in SPAWN_MAPS}:
        if idx in pop_cache and pop_cache[idx]["species"]:
            animals = [s["key"] for s in pop_cache[idx]["species"]]
        elif RESERVE_DATA.get(idx, {}).get("species"):
            animals = RESERVE_DATA[idx]["species"]
        else:
            animals = list(SPAWN_MAPS.get(str(idx), {}))
        for a in animals:
            out.setdefault(a, set()).add(idx)
    return {k: sorted(v, key=lambda i: RESERVES.get(i, "")) for k, v in out.items()}


def habitat(idx, animal):
    path = SPAWN_MAPS.get(str(idx), {}).get(animal)
    if not path:
        return None
    if path not in _habitat_cache:
        try:
            _habitat_cache[path] = mapimg.read_habitat(path)
        except Exception as ex:
            status["lastError"] = f"Lebensraum: {ex}"
            _habitat_cache[path] = None
    return _habitat_cache[path]


def reserve_quad(idx, zones):
    """Ursprung des 16-km-Quadranten, den die Reservatskarte zeigt."""
    if zones:
        return [math.floor(min(z["x"] for z in zones) / 16384) * 16384,
                math.floor(min(z["z"] for z in zones) / 16384) * 16384]
    for animal in SPAWN_MAPS.get(str(idx), {}):
        hb = habitat(idx, animal)
        if hb:
            return [math.floor(hb["x0"] / 16384) * 16384, math.floor(hb["z0"] / 16384) * 16384]
    return None


def entry_key(e):
    return f"{e['Timestamp']}:{e['SpeciesName']}:{e['Score']:.4f}"


def process_harvests(entries, first_run):
    db = store.db
    seen = set(db["seen"])
    new = [e for e in entries if entry_key(e) not in seen]
    if not new:
        return
    db["seen"] = (db["seen"] + [entry_key(e) for e in new])[-500:]
    if first_run and not db.get("initialized"):
        # Beim allerersten Start alte Abschüsse nicht importieren.
        db["initialized"] = True
        store.save()
        return
    db["initialized"] = True
    new.sort(key=lambda e: e["Timestamp"])
    for e in new:
        key = species_key_for_hash(e["SpeciesName"])
        score = round(float(e["Score"]), 3)
        medal = e["TrophyScore"]
        diamond, great_one = classify(key, score, medal)
        fur = fur_info(e["VariationName"]) or {}
        if fur.get("go"):  # Fabelfell = Great One
            diamond = great_one = True
        kill = {"t": e["Timestamp"] * 1000, "g": "?", "d": diamond, "r": bool(fur.get("rare")), "go": great_one,
                "fur": fur.get("name", ""),
                "s": score, "n": "", "auto": True, "medal": MEDALS.get(medal, "none"),
                "sp": e["SpeciesName"], "var": e["VariationName"], "reg": e["RegionName"],
                "res": status["reserveIdx"]}
        background = db["settings"].get("background")
        grind = pick_grind(key, status["reserveIdx"] if background else None)
        if grind is None and db["settings"].get("autoStart"):
            grind = new_grind(key, RESERVES.get(status["reserveIdx"], ""), reserve_idx=status["reserveIdx"])
            if background:
                take_background(grind)
        if grind is not None:
            grind["kills"].append(kill)
            if great_one:
                add_event("go", f"👑 GREAT ONE! {species_name(key)} mit {score} Punkten", grind["id"])
            elif diamond:
                add_event("diamond", f"💎 Diamant: {species_name(key)} ({score})", grind["id"])
            else:
                add_event("kill", f"+1 {species_name(key)} ({score})", grind["id"])
        else:
            kill["species"] = key
            db["unassigned"].append(kill)
            if background:
                # Hintergrundzählung: alles behalten, wird beim Anlegen eines Grinds übernommen
                db["unassigned"] = db["unassigned"][-200000:]
            else:
                db["unassigned"] = db["unassigned"][-300:]
                add_event("unassigned", f"{species_name(key)} erlegt – kein aktiver Grind", None)
    store.save()


def pick_grind(key, reserve_idx=None):
    """Aktiver Grind für die Art. Mit reserve_idx (Hintergrundzählung) nur Grinds in diesem Reservat
    oder ohne bekanntes Reservat – Kills aus anderen Reservaten zählen dann im Hintergrund."""
    db = store.db
    act = [g for g in db["grinds"] if not g.get("end") and g["species"] == key]
    if reserve_idx is not None:
        act = [g for g in act if g.get("reserveIdx") is None or g.get("reserveIdx") == reserve_idx]
    if not act:
        return None
    for g in act:
        if g["id"] == db["selected"]:
            return g
    return max(act, key=lambda g: g["start"])


def watcher():
    last_sig = None
    first = True
    world_sigs = {}
    while True:
        try:
            custom = store.db["settings"].get("saveDir")
            save_dir = Path(custom) if custom else find_save_dir()
            status["saveDir"] = str(save_dir) if save_dir else None
            if not save_dir or not (save_dir / "hunting_log_adf").is_file():
                status["watching"] = False
                status["lastError"] = "Spielstand nicht gefunden"
            else:
                status["watching"] = True
                f = save_dir / "hunting_log_adf"
                st = f.stat()
                sig = (st.st_mtime_ns, st.st_size)
                if sig != last_sig:
                    time.sleep(0.4)  # Spiel fertig schreiben lassen
                    log = read_adf(f)
                    with store.lock:
                        idx = guess_reserve(save_dir)
                        if idx != status["reserveIdx"]:
                            status["reserveIdx"] = idx
                            store.rev += 1
                        process_harvests(log.get("HarvestHistory") or [], first)
                    last_sig = sig
                    first = False
                    status["lastRead"] = int(time.time() * 1000)
                    status["lastError"] = None
                watch_world_files(save_dir, world_sigs)
        except Exception as ex:  # z. B. Datei wird gerade geschrieben
            status["lastError"] = f"{type(ex).__name__}: {ex}"
        time.sleep(POLL_SECONDS)


# ---------------------------------------------------------------- Aktionen
# ---------------------------------------------------------------- Overlay
APP_START_MS = int(time.time() * 1000)   # Beginn der Session
overlay_preview_until = [0.0]


def overlay_data():
    """Zahlen für das Overlay: ausgewählter Grind (sonst alle aktiven Grinds), dazu die Session seit App-Start."""
    with store.lock:
        db = store.db
        g = find_grind(db.get("selected")) if db.get("selected") else None
        if g and g.get("end"):
            g = None
        active = [x for x in db["grinds"] if not x.get("end")]
        if g is None and len(active) == 1:
            g = active[0]
        kills = g["kills"] if g else [k for x in active for k in x["kills"]]
        sess = [k for k in kills if k.get("t", 0) >= APP_START_MS]
        if g:
            title = "👑 " + species_name(g["species"]) + (f" · {g['reserve']}" if g.get("reserve") else "")
            last_go = max((i for i, k in enumerate(kills) if k.get("go")), default=-1)
            sub = f"{len(kills) - last_go - 1:,} Kills seit dem letzten Great One".replace(",", ".") if last_go >= 0                 else "Noch kein Great One in diesem Grind"
        else:
            title = "👑 Alle aktiven Grinds" if active else "👑 Kein aktiver Grind"
            sub = f"{len(active)} aktive Grinds"
        session_min = (int(time.time() * 1000) - APP_START_MS) // 60000
        sub += f"  ·  Session {session_min // 60} h {session_min % 60:02d} min"
        return {"title": title, "sub": sub, "total": len(kills), "session": len(sess),
                "dia": sum(1 for k in kills if k.get("d")), "rare": sum(1 for k in kills if k.get("r")),
                "diaS": sum(1 for k in sess if k.get("d")), "rareS": sum(1 for k in sess if k.get("r")),
                "settings": dict(db["settings"]), "preview": time.time() < overlay_preview_until[0]}


def find_grind(gid):
    return next((g for g in store.db["grinds"] if g["id"] == gid), None)


def new_grind(species, reserve, start_kills=0, reserve_idx=None):
    if reserve_idx is None:  # Nummer aus dem Namen ableiten, falls möglich
        reserve_idx = next((i for i, n in RESERVES.items() if n == reserve), None)
    g = {"id": uuid.uuid4().hex[:10], "species": species, "reserve": reserve, "reserveIdx": reserve_idx,
         "start": int(time.time() * 1000), "end": None, "kills": []}
    for _ in range(min(int(start_kills or 0), 100000)):
        g["kills"].append({"t": g["start"], "g": "?", "d": False, "r": False, "go": False, "bulk": True})
    store.db["grinds"].append(g)
    store.db["selected"] = g["id"]
    return g


def background_match(g, k):
    """Gehört ein im Hintergrund gezählter Kill zu diesem Grind? Gleiche Art und gleiches Reservat
    (Kills ohne bekanntes Reservat und Grinds ohne Reservatsnummer passen immer)."""
    return k.get("species") == g["species"] and (
        g.get("reserveIdx") is None or k.get("res") is None or k.get("res") == g.get("reserveIdx"))


def take_background(g):
    db = store.db
    moved = [k for k in db["unassigned"] if background_match(g, k)]
    db["unassigned"] = [k for k in db["unassigned"] if not background_match(g, k)]
    add_kills(g, moved)


def add_kills(g, kills):
    for k in kills:
        k.pop("species", None)
    g["kills"].extend(kills)
    g["kills"].sort(key=lambda k: k["t"])
    if kills:   # Grind beginnt mit dem ersten übernommenen Kill
        g["start"] = min([g["start"]] + [k["t"] for k in kills if k.get("t")])


def do_action(p):
    db = store.db
    a = p.get("action")
    g = find_grind(p.get("id")) if p.get("id") else None
    now = int(time.time() * 1000)
    if a == "new_grind":
        g = new_grind(p["species"], p.get("reserve", ""), p.get("startKills", 0), p.get("reserveIdx"))
        if p.get("takeBackground"):
            take_background(g)
    elif a == "edit_grind" and g:
        g["species"], g["reserve"] = p["species"], p.get("reserve", "")
        g["reserveIdx"] = p.get("reserveIdx") if p.get("reserveIdx") is not None else \
            next((i for i, n in RESERVES.items() if n == g["reserve"]), None)
    elif a == "end_grind" and g:
        g["end"] = now
        if db["selected"] == g["id"]:
            db["selected"] = None
    elif a == "reopen_grind" and g:
        g["end"] = None; db["selected"] = g["id"]
    elif a == "delete_grind" and g:
        db["grinds"].remove(g)
    elif a == "select":
        db["selected"] = p.get("id")
    elif a == "add_kill" and g:
        t = p["type"]
        k = {"t": now, "g": "?", "d": False, "r": False, "go": False}
        if t == "m": k["g"] = "m"
        if t == "f": k["g"] = "f"
        if t == "d": k.update(g="m", d=True)
        if t == "r": k["r"] = True
        if t == "go":
            k.update(g="m", d=True, go=True, s=p.get("score"), n=p.get("note", ""))
            if p.get("end"):
                g["end"] = now; db["selected"] = None
        g["kills"].append(k)
    elif a == "undo" and g and g["kills"]:
        g["kills"].pop()
    elif a == "bulk" and g:
        n = max(0, min(int(p.get("n", 0)), 100000))
        g["kills"].extend({"t": now, "g": p.get("g", "?"), "d": False, "r": False, "go": False, "bulk": True} for _ in range(n))
    elif a == "edit_kill" and g:
        k = g["kills"][int(p["index"])]
        for f in ("g", "d", "r", "go", "s", "n"):
            if f in p["patch"]:
                k[f] = p["patch"][f]
    elif a == "delete_kill" and g:
        del g["kills"][int(p["index"])]
    elif a == "label_species":
        h, target = str(p["hash"]), p["species"]
        if p.get("newName"):
            target = "c:" + p["newName"].strip()
            db["customSpecies"].setdefault(target, {"name": p["newName"].strip(), "dlow": None, "dhigh": None,
                                                    "go": bool(p.get("go"))})
        db["labels"]["species"][h] = target
        old = f"h:{h}"
        for gg in db["grinds"]:
            if gg["species"] == old:
                gg["species"] = target
        for k in db["unassigned"]:
            if k.get("species") == old:
                k["species"] = target
    elif a == "label_fur":
        h = str(p["hash"])
        db["labels"]["fur"][h] = {"name": p.get("name", ""), "rare": bool(p.get("rare"))}
        for gg in db["grinds"]:
            for k in gg["kills"]:
                if str(k.get("var")) == h:
                    k["r"] = bool(p.get("rare"))
    elif a == "species_thresholds":
        num = lambda v: None if v in (None, "") else float(v)
        ov = db.setdefault("speciesOverrides", {})
        ov[p["key"]] = {"dlow": num(p.get("dlow")), "dhigh": num(p.get("dhigh"))}
        if ov[p["key"]] == {"dlow": None, "dhigh": None}:
            del ov[p["key"]]
    elif a == "add_custom_species":
        name = p["name"].strip()
        if name:
            db["customSpecies"]["c:" + name] = {"name": name, "dlow": None, "dhigh": None, "go": True}
    elif a == "remove_custom_species":
        db["customSpecies"].pop(p["key"], None)
    elif a == "unassigned_to_grind":
        sp = p["species"]
        moved = [k for k in db["unassigned"] if k.get("species") == sp]
        db["unassigned"] = [k for k in db["unassigned"] if k.get("species") != sp]
        tgt = find_grind(p.get("target")) if p.get("target") else new_grind(sp, RESERVES.get(status["reserveIdx"], ""))
        add_kills(tgt, moved)
        db["selected"] = tgt["id"]
    elif a == "clear_unassigned":
        db["unassigned"] = []
    elif a == "settings":
        db["settings"].update({k: v for k, v in p.get("settings", {}).items()
                               if k in ("saveDir", "autoStart", "background", "notifySpawn", "notifyKill", "sound",
                                        "mapColors", "mapOpacity", "overlay", "overlayPos", "overlayScale",
                                        "overlayOpacity", "overlayMargin", "overlayOnlyGame")})
        if any(k.startswith("overlay") for k in p.get("settings", {})):
            overlay_preview_until[0] = time.time() + 6   # Overlay kurz zeigen, damit man die Position sieht
    elif a == "import":
        data = p["data"]
        if not isinstance(data.get("grinds"), list):
            raise ValueError("Ungültige Datei")
        if data.get("version", 1) < 2:
            data = migrate_v1(data)
        fresh = blank_db()
        fresh.update(data)
        fresh["seen"] = db["seen"]; fresh["initialized"] = True
        store.db = fresh
    elif a == "install_update":
        if update_state["phase"] not in ("downloading", "installing"):
            threading.Thread(target=install_update, daemon=True).start()
        return
    elif a == "reset":
        seen = db["seen"]
        store.db = blank_db(); store.db["seen"] = seen; store.db["initialized"] = True
    else:
        raise ValueError(f"Unbekannte Aktion: {a}")
    store.save()


V1_NAMES = {"Weißwedelhirsch": "whitetail_deer", "Rothirsch": "red_deer", "Elch": "moose", "Damhirsch": "fallow_deer",
            "Schwarzbär": "black_bear", "Maultierhirsch": "mule_deer", "Rotfuchs": "red_fox", "Jagdfasan": "pheasant",
            "Tahr": "tahr", "Grauwolf": "gray_wolf", "Reh": "roe_deer", "Wildschwein": "wild_boar", "Jaguar": "jaguar"}


def migrate_v1(old):
    """Import aus der ersten (reinen Browser-)Version."""
    new = blank_db()
    for g in old.get("grinds", []):
        name = g.get("species", "").split(" (")[0]
        key = V1_NAMES.get(name)
        if not key:
            key = "c:" + name
            new["customSpecies"][key] = {"name": name, "dlow": None, "dhigh": None, "go": True}
        g["species"] = key
        new["grinds"].append(g)
    for name in old.get("customSpecies", []):
        new["customSpecies"].setdefault("c:" + name, {"name": name, "dlow": None, "dhigh": None, "go": True})
    return new


# ---------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if urlparse(self.path).path in ("/", "/index.html"):
            return self._send(200, UI_FILE.read_bytes(), "text/html; charset=utf-8")
        if self.path.startswith("/api/state"):
            last_client[0] = time.time()
            since =self.path.partition("since=")[2]
            with store.lock:
                if since and since == str(store.rev):
                    return self._send(200, json.dumps({"rev": store.rev, "unchanged": True}))
                st = dict(status)
                st["reserve"] = RESERVES.get(st["reserveIdx"]) if st["reserveIdx"] is not None else None
                body = json.dumps({"rev": store.rev, "version": VERSION, "db": store.db, "status": st, "species": SPECIES,
                                   "furs": {str(h): v["name"] for h, v in FUR_BY_HASH.items()},
                                   "populations": sorted(pop_cache.values(), key=lambda s: s["name"]),
                                   "mapReserves": {k: RESERVES.get(int(k), f"Reservat {k}") for k in SPAWN_MAPS},
                                   "reserveNames": {str(k): v for k, v in RESERVES.items()},
                                   "speciesReserves": species_reserves(),
                                   "playedReserves": played_reserves(),
                                   "needTimes": need_times(),
                                   "zoneReserves": {str(k): {"name": RESERVES.get(k, f"Reservat {k}"), "count": len(v)}
                                                    for k, v in zone_cache.items() if v}},
                                  ensure_ascii=False)
            return self._send(200, body)
        q = parse_qs(urlparse(self.path).query)
        try:
            idx = int((q.get("reserve") or ["-1"])[0])
        except ValueError:
            idx = -1
        if self.path.startswith("/api/zones"):
            with store.lock:
                zones = zone_cache.get(idx, [])
                body = {"reserve": idx, "zones": zones, "population": pop_cache.get(idx),
                        "habitatSpecies": sorted(SPAWN_MAPS.get(str(idx), {})), "quad": reserve_quad(idx, zones)}
            return self._send(200, json.dumps(body, ensure_ascii=False))
        if self.path.startswith("/api/map.png"):
            try:
                png = mapimg.extract_map(idx, DATA_DIR / "maps")
            except Exception as ex:
                png = None
                status["lastError"] = f"Karte: {ex}"
            if png:
                return self._send(200, png.read_bytes(), "image/png")
            return self._send(404, '{"error":"keine Karte"}')
        if self.path.startswith("/api/habitat"):
            animal = (q.get("animal") or [""])[0]
            hb = habitat(idx, animal)
            if not hb:
                return self._send(404, '{"error":"kein Lebensraum"}')
            out = {k: v for k, v in hb.items() if k != "layers"}
            out["layers"] = {k: base64.b64encode(struct.pack(f"<{len(v)}I", *v)).decode() for k, v in hb["layers"].items()}
            return self._send(200, json.dumps(out))
        if self.path.startswith("/api/update"):
            check_update(force="force=1" in self.path)
            return self._send(200, json.dumps(update_info(), ensure_ascii=False))
        if self.path == "/api/status":
            return self._send(200, json.dumps(status))
        self._send(404, '{"error":"not found"}')

    def do_POST(self):
        # Schutz gegen Anfragen fremder Webseiten: eigener Header erzwingt CORS-Preflight
        if self.path not in ("/api/action", "/api/notify") or self.headers.get("X-Tracker") != "1":
            return self._send(403, '{"error":"forbidden"}')
        if self.path == "/api/notify":
            # Windows-Benachrichtigung für das App-Fenster (dort gibt es keine Browser-Benachrichtigungen)
            try:
                n = int(self.headers.get("Content-Length", 0))
                p = json.loads(self.rfile.read(n) or b"{}")
                import window
                window.toast(str(p.get("title", ""))[:200], str(p.get("body", ""))[:500])
                return self._send(200, '{"ok":true}')
            except Exception as ex:
                return self._send(400, json.dumps({"ok": False, "error": str(ex)}))
        try:
            n = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(n) or b"{}")
            with store.lock:
                do_action(payload)
                rev = store.rev
            self._send(200, json.dumps({"ok": True, "rev": rev}))
        except Exception as ex:
            self._send(400, json.dumps({"ok": False, "error": str(ex)}))


# ---------------------------------------------------------------- Updates (GitHub-Releases)
def _ver(tag):
    """'v1.2.3' -> (1, 2, 3)"""
    parts = []
    for x in str(tag).lstrip("vV").split("."):
        num = "".join(ch for ch in x if ch.isdigit())
        parts.append(int(num) if num else 0)
    return tuple(parts + [0] * (3 - len(parts)))


update_state = {"checked": 0, "latest": None, "notes": "", "url": "", "asset": None, "error": None,
                "phase": "idle", "progress": 0}   # phase: idle | downloading | installing | failed


def check_update(force=False):
    """Fragt das neueste Release auf GitHub ab (höchstens einmal pro Stunde, außer force)."""
    import urllib.request
    if not force and time.time() - update_state["checked"] < 3600:
        return update_state
    try:
        req = urllib.request.Request(UPDATE_API, headers={"User-Agent": "great-one-tracker-updater",
                                                          "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            rel = json.loads(r.read())
        exe = next((a for a in rel.get("assets") or [] if a.get("name", "").lower().endswith(".exe")), None)
        update_state.update(checked=time.time(), latest=rel.get("tag_name"), notes=rel.get("body") or "",
                            url=rel.get("html_url") or "", error=None,
                            asset={"url": exe["browser_download_url"], "size": exe.get("size"),
                                   "digest": exe.get("digest")} if exe else None)
    except Exception as ex:
        update_state.update(checked=time.time(), error=f"Update-Prüfung fehlgeschlagen: {ex}")
    return update_state


def update_info():
    st = update_state
    return {"current": VERSION, "latest": st["latest"], "notes": st["notes"], "url": st["url"],
            "available": bool(st["latest"]) and _ver(st["latest"]) > _ver(VERSION),
            "canInstall": FROZEN and bool(st["asset"]), "error": st["error"],
            "phase": st["phase"], "progress": st["progress"]}


def install_update():
    """Lädt die neue exe, prüft sie und ersetzt die laufende exe über ein kleines Hilfsskript.
    Danach startet der Tracker neu; das offene Fenster verbindet sich von selbst wieder."""
    import hashlib, tempfile, urllib.request
    st = update_state
    try:
        if not FROZEN:
            raise RuntimeError("Automatische Updates gehen nur mit der exe. Bitte den Code mit git pull aktualisieren.")
        asset = st["asset"]
        if not asset:
            raise RuntimeError("Im Release ist keine exe enthalten.")
        st.update(phase="downloading", progress=0, error=None)
        target = Path(sys.executable).resolve()
        new = target.with_name(target.stem + ".update.exe")
        sha = hashlib.sha256()
        req = urllib.request.Request(asset["url"], headers={"User-Agent": "great-one-tracker-updater"})
        with urllib.request.urlopen(req, timeout=30) as r, open(new, "wb") as out:
            total = asset.get("size") or int(r.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk); sha.update(chunk); done += len(chunk)
                st["progress"] = int(done * 100 / total) if total else 0
        if total and done != total:
            raise RuntimeError(f"Download unvollständig ({done} von {total} Bytes).")
        if new.read_bytes()[:2] != b"MZ":
            raise RuntimeError("Die heruntergeladene Datei ist keine Windows-Programmdatei.")
        digest = asset.get("digest") or ""
        if digest.startswith("sha256:") and digest[7:].lower() != sha.hexdigest():
            raise RuntimeError("Prüfsumme stimmt nicht, Update abgebrochen.")
        st["phase"] = "installing"
        # Hilfsskript: wartet, bis dieser Prozess beendet ist, tauscht die exe und startet sie neu
        bat = Path(tempfile.gettempdir()) / f"great_one_tracker_update_{os.getpid()}.cmd"
        bat.write_text(f"""@echo off
set n=0
:wait
tasklist /FI "PID eq {os.getpid()}" 2>nul | find "{os.getpid()}" >nul && (ping -n 2 127.0.0.1 >nul & goto wait)
:move
move /Y "{new}" "{target}" >nul 2>nul && goto start
set /a n+=1
if %n% lss 30 (ping -n 2 127.0.0.1 >nul & goto move)
:start
start "" "{target}"
del "%~f0"
""", encoding="oem" if sys.platform == "win32" else "utf-8")
        flags = 0x08000000 | 0x00000200   # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
        # Neue exe als eigenständigen Prozess starten, nicht als Teil der alten (PyInstaller-Umgebung zurücksetzen)
        env = {k: v for k, v in os.environ.items() if not k.startswith("_PYI") and k != "_MEIPASS2"}
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        subprocess.Popen(["cmd", "/c", str(bat)], creationflags=flags, close_fds=True, env=env)
        print(time.strftime("%Y-%m-%d %H:%M:%S"), f"Update auf {st['latest']} wird installiert, Neustart …")
        threading.Timer(1.0, lambda: os._exit(0)).start()
    except Exception as ex:
        st.update(phase="failed", error=str(ex))
        print("Update fehlgeschlagen:", ex)


def open_app_window(url):
    """Öffnet die UI als eigenes App-Fenster (Chromium-Browser mit --app), sonst im Standardbrowser."""
    cands = []
    try:
        import winreg
        for exe_name in ("msedge.exe", "chrome.exe", "brave.exe"):
            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                try:
                    with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe_name}") as k:
                        cands.append(Path(winreg.QueryValue(k, None).strip('"')))
                except OSError:
                    pass
    except ImportError:
        pass
    cands += [
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("ProgramFiles", "")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("ProgramFiles", "")) / "BraveSoftware/Brave-Browser/Application/brave.exe",
    ]
    for exe in cands:
        if exe.is_file():
            try:
                subprocess.Popen([str(exe), f"--app={url}", "--window-size=1200,900"])
                return
            except OSError:
                pass
    webbrowser.open(url)


class Server(ThreadingHTTPServer):
    # Port exklusiv belegen: Unter Windows erlaubt SO_REUSEADDR sonst einen zweiten Tracker auf demselben Port
    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        import socket
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def main():
    url = f"http://127.0.0.1:{PORT}"
    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        print("Tracker läuft bereits – hole Fenster nach vorne.")
        import window
        if not window.focus_existing():
            open_app_window(url)
        return
    threading.Thread(target=watcher, daemon=True).start()
    threading.Thread(target=probe_spawn_maps, daemon=True).start()
    if "--no-overlay" not in sys.argv:
        import overlay
        overlay.start(overlay_data)
    print("=" * 56)
    print("  Great One Tracker läuft:", url)
    print("  Daten:", DATA_FILE)
    print("  Dieses Fenster offen lassen. Beenden mit Strg+C." if not FROZEN else "  Beendet sich, wenn das Tracker-Fenster geschlossen ist.")
    print("=" * 56)
    import window
    if "--no-window" not in sys.argv and "--browser" not in sys.argv and window.available():
        # Eigenes App-Fenster: Dienst im Hintergrund-Thread, Fenster im Hauptthread; Fenster zu = App beendet
        threading.Thread(target=server.serve_forever, daemon=True).start()

        def save_geometry(geom):
            with store.lock:
                store.db.setdefault("settings", {})["window"] = [int(v) for v in geom]
                store.save()
        try:
            window.run(url + "/?app=1", (store.db.get("settings") or {}).get("window"), save_geometry)
        except Exception as ex:
            print("App-Fenster fehlgeschlagen, öffne Browser:", ex)
            open_app_window(url)
            server_only(server, serving=True)
        print(time.strftime("%Y-%m-%d %H:%M:%S"), "Fenster geschlossen, Tracker beendet sich.")
        sys.stdout.flush()
        os._exit(0)   # beendet auch Overlay und Hintergrund-Threads
    if "--no-window" not in sys.argv:
        open_app_window(url)
    server_only(server)


def server_only(server, serving=False):
    """Ohne App-Fenster (Browser oder --no-window): Dienst laufen lassen, bis kein Fenster mehr abfragt.
    serving: Der Dienst läuft schon in einem Thread, hier nur noch warten."""
    if FROZEN and "--keep-running" not in sys.argv:
        # Ohne Konsole gibt es kein Strg+C: Dienst beenden, sobald kein Fenster mehr abfragt
        def idle_guard():
            started = time.time()
            while True:
                time.sleep(min(15, IDLE_EXIT_SECONDS))
                ref = last_client[0] or started
                if time.time() - ref > IDLE_EXIT_SECONDS:
                    print(time.strftime("%Y-%m-%d %H:%M:%S"), "Kein Fenster mehr offen, Tracker beendet sich.")
                    server.shutdown()
                    return
        threading.Thread(target=idle_guard, daemon=True).start()
    try:
        if serving:
            while server.socket.fileno() != -1 and not getattr(server, "_BaseServer__shutdown_request", False):
                time.sleep(1)
        else:
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
