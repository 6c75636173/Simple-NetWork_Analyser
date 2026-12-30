from flask import Flask, render_template, jsonify, request
import concurrent.futures, html, ipaddress, json, os, platform, re, shutil, socket, ssl, struct
import subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request, uuid, webbrowser
from datetime import datetime
from pathlib import Path

VERSION = "1.0.0"
# Dépôt GitHub utilisé par « Rechercher une mise à jour » (format "pseudo/NetScope").
# À remplacer par le tien avant de publier.
GITHUB_REPO = "TON-PSEUDO/NetScope"

FROZEN = getattr(sys, "frozen", False)  # True dans l'exécutable PyInstaller
# RESOURCE_DIR: modèles, fichiers statiques et table des fabricants (embarqués dans l'exe)
# APP_DIR: dossier de l'exe ou du script; les données de l'utilisateur y sont écrites
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
APP_DIR = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent

app = Flask(__name__, template_folder=str(RESOURCE_DIR / "templates"), static_folder=str(RESOURCE_DIR / "static"))

DATA_DIR = Path(os.environ.get("NETSCOPE_DATA", APP_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
CUSTOM_FILE = DATA_DIR / "custom.json"     # noms / types / rattachements choisis par l'utilisateur
HISTORY_FILE = DATA_DIR / "history.json"   # historique des appareils vus
CONFIG_FILE = DATA_DIR / "config.json"     # réglages (réseaux supplémentaires à scanner)
OUI_FILE = DATA_DIR / "oui.json"           # table locale préfixe MAC -> fabricant
IPMAP_FILE = DATA_DIR / "ipmap.json"       # dernière MAC vue pour chaque IP (détection d'anomalies)
ALERTS_FILE = DATA_DIR / "alerts.json"     # alertes réseau
LAYOUT_FILE = DATA_DIR / "layout.json"     # plan 3D : positions et câbles

SCAN_LOCK = threading.Lock()
STORE_LOCK = threading.RLock()
CACHE = {"base": [], "scanned_at": None, "gateway": None}

IS_WINDOWS = platform.system().lower() == "windows"
IS_MAC = platform.system().lower() == "darwin"
# Sur Windows, ping/arp écrivent dans la page de code OEM de la console (cp850 en France).
# errors="replace" garantit qu'aucune erreur de décodage ne peut planter le thread de lecture.
ENC = "cp850" if IS_WINDOWS else "utf-8"

NAME_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=32)

KINDS = ["Routeur", "Ordinateur", "Téléphone", "Caméra", "Imprimante",
         "TV / Média", "NAS / Serveur", "Objet connecté", "Inconnu"]

MAC_RE = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$")


# ---------------------------------------------------------------------------
# Stockage local (JSON)
# ---------------------------------------------------------------------------

def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path, data):
    path = Path(path)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


_bundled_oui = RESOURCE_DIR / "data" / "oui.json"
if not OUI_FILE.exists() and _bundled_oui.exists():
    shutil.copyfile(_bundled_oui, OUI_FILE)

CUSTOM = load_json(CUSTOM_FILE, {})
HISTORY = load_json(HISTORY_FILE, {})
IPMAP = load_json(IPMAP_FILE, {})
ALERTS = load_json(ALERTS_FILE, [])
CONFIG = load_json(CONFIG_FILE, None)
if CONFIG is None:
    CONFIG = {"extra_networks": []}
    save_json(CONFIG_FILE, CONFIG)


def run_cmd(cmd, timeout):
    return subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout,
        encoding=ENC, errors="replace",
        creationflags=0x08000000 if IS_WINDOWS else 0,  # CREATE_NO_WINDOW
    )


# ---------------------------------------------------------------------------
# Réseau local
# ---------------------------------------------------------------------------

def get_local_network():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 80))  # adresse de documentation: aucun paquet envoyé
        local_ip = s.getsockname()[0]
    except Exception:
        local_ip = "127.0.0.1"
    finally:
        s.close()
    if local_ip.startswith("127."):
        return None, local_ip
    return ipaddress.ip_network(f"{local_ip}/24", strict=False), local_ip


def get_gateway():
    """Adresse IP de la passerelle par défaut (ta box en général)."""
    try:
        if IS_WINDOWS:
            out = run_cmd(["route", "print", "-4", "0.0.0.0"], timeout=4).stdout or ""
            best = None
            pat = r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)\s+\d+\.\d+\.\d+\.\d+\s+(\d+)"
            for m in re.finditer(pat, out, re.M):
                metric = int(m.group(2))
                if best is None or metric < best[0]:
                    best = (metric, m.group(1))
            return best[1] if best else None
        if IS_MAC:
            out = run_cmd(["route", "-n", "get", "default"], timeout=3).stdout or ""
            m = re.search(r"gateway:\s*(\S+)", out)
        else:
            out = run_cmd(["ip", "route", "show", "default"], timeout=3).stdout or ""
            m = re.search(r"default via (\S+)", out)
        return m.group(1) if m else None
    except Exception:
        return None


def local_mac():
    n = uuid.getnode()
    if (n >> 40) & 1:  # bit "multicast" = adresse inventée par Python
        return None
    s = f"{n:012X}"
    return ":".join(s[i:i + 2] for i in range(0, 12, 2))


def ping_ip(ip):
    if IS_WINDOWS:
        cmd = ["ping", "-n", "1", "-w", "700", str(ip)]
    else:
        cmd = ["ping", "-c", "1", "-W", "1", str(ip)]
    try:
        result = run_cmd(cmd, timeout=2.5)
        output = result.stdout or ""
        if result.returncode == 0:
            # Windows renvoie parfois 0 pour "Hôte de destination inaccessible":
            # une vraie réponse contient toujours "TTL=".
            if IS_WINDOWS and "ttl" not in output.lower():
                return None
            match = re.search(r"(?:time|temps)\s*[=<]\s*([\d.,]+)\s*ms", output, re.I)
            latency = float(match.group(1).replace(",", ".")) if match else None
            return {"ip": str(ip), "latency_ms": latency}
    except Exception:
        pass
    return None


def parse_arp(text):
    """Lit la sortie de `arp -a` (Windows FR/EN, Linux, macOS) -> {ip: MAC}."""
    table = {}
    for line in (text or "").splitlines():
        ipm = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", line)
        macm = re.search(r"((?:[0-9a-f]{1,2}[:-]){5}[0-9a-f]{1,2})", line, re.I)
        if not ipm or not macm:
            continue
        if IS_WINDOWS and re.search(r"statique|static", line, re.I):
            continue  # entrées statiques = broadcast / multicast
        mac = ":".join(p.zfill(2) for p in re.split(r"[:-]", macm.group(1))).upper()
        if mac == "FF:FF:FF:FF:FF:FF" or mac.startswith("01:00:5E"):
            continue
        table[ipm.group(1)] = mac
    return table


def arp_table():
    """Table ARP du système: sert aux adresses MAC et à repérer les appareils qui bloquent le ping."""
    try:
        cmd = ["arp", "-a"] if IS_WINDOWS else ["arp", "-an"]
        return parse_arp(run_cmd(cmd, timeout=4).stdout)
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# Fabricant d'après l'adresse MAC (table locale, aucune requête externe)
# ---------------------------------------------------------------------------

_OUI = None


def is_private_mac(mac):
    """Bit 'localement administré' = adresse aléatoire (iOS, Android, Windows 11...)."""
    try:
        return bool(int(mac[:2], 16) & 0x02)
    except Exception:
        return False


def vendor_for(mac):
    global _OUI
    if not mac or not MAC_RE.match(mac):
        return None
    if is_private_mac(mac):
        return "Adresse privée (aléatoire)"
    if _OUI is None:
        _OUI = load_json(OUI_FILE, {})
    return _OUI.get(mac[:8].replace(":", ""))


# ---------------------------------------------------------------------------
# Noms: DNS inverse, mDNS, NetBIOS (UDP 137), UPnP
# ---------------------------------------------------------------------------

def _clean_name(name, ip):
    if not name:
        return None
    name = name.strip().rstrip(".")
    for suffix in (".local", ".lan", ".home", ".box", ".localdomain"):
        if name.lower().endswith(suffix):
            name = name[: -len(suffix)]
    if not name or name == ip:
        return None
    return name


def name_from_dns(ip):
    try:
        return socket.gethostbyaddr(ip)[0]
    except Exception:
        return None


def _skip_name(data, off):
    while True:
        length = data[off]
        if length == 0:
            return off + 1
        if length & 0xC0 == 0xC0:
            return off + 2
        off += 1 + length


def _read_name(data, off):
    labels, hops = [], 0
    while hops < 20:
        length = data[off]
        if length == 0:
            break
        if length & 0xC0 == 0xC0:
            off = ((length & 0x3F) << 8) | data[off + 1]
            hops += 1
            continue
        labels.append(data[off + 1: off + 1 + length].decode("utf-8", "replace"))
        off += 1 + length
    return ".".join(labels)


def _mdns_query(ip, qname, qtype=12, timeout=1.0):
    """Question mDNS envoyée directement à l'appareil (port 5353)."""
    packet = struct.pack(">HHHHHH", 0x4E53, 0, 1, 0, 0, 0)
    packet += b"".join(bytes([len(p)]) + p.encode() for p in qname.split("."))
    packet += b"\x00" + struct.pack(">HH", qtype, 1)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(packet, (ip, 5353))
        data, _ = sock.recvfrom(4096)
        qd, an = struct.unpack(">HH", data[4:8])
        off = 12
        for _ in range(qd):
            off = _skip_name(data, off) + 4
        names = []
        for _ in range(an):
            off = _skip_name(data, off)
            rtype, _cls, _ttl, rdlen = struct.unpack(">HHIH", data[off:off + 10])
            off += 10
            if rtype == 12:
                names.append(_read_name(data, off))
            off += rdlen
        return names
    except Exception:
        return []
    finally:
        sock.close()


def name_from_mdns(ip):
    names = _mdns_query(ip, ".".join(reversed(ip.split("."))) + ".in-addr.arpa")
    return names[0] if names else None


FRIENDLY_SVC = {
    "_airplay": "AirPlay", "_raop": "AirPlay audio", "_googlecast": "Chromecast",
    "_ipp": "Impression IPP", "_ipps": "Impression IPP", "_printer": "Imprimante",
    "_pdl-datastream": "Imprimante", "_ssh": "SSH", "_sftp-ssh": "SFTP",
    "_smb": "Partage SMB", "_afpovertcp": "Partage AFP", "_hap": "HomeKit",
    "_homekit": "HomeKit", "_spotify-connect": "Spotify Connect",
    "_companion-link": "Apple Companion", "_workstation": "Poste Linux",
    "_airport": "AirPort", "_hue": "Philips Hue", "_matter": "Matter",
}
HIDDEN_SVC = {"_device-info", "_services", "_udp", "_tcp", "_sub"}


def services_from_mdns(ip):
    names = _mdns_query(ip, "_services._dns-sd._udp.local")
    out = []
    for n in names:
        svc = n.split(".")[0]
        if svc in HIDDEN_SVC:
            continue
        label = FRIENDLY_SVC.get(svc, svc.lstrip("_"))
        if label not in out:
            out.append(label)
    return out


def _parse_nbstat(data):
    """Réponse NetBIOS 'node status' -> nom de la machine (suffixe <00>, nom unique)."""
    qd, an = struct.unpack(">HH", data[4:8])
    off = 12
    for _ in range(qd):
        off = _skip_name(data, off) + 4
    if an < 1:
        return None
    off = _skip_name(data, off) + 10
    count = data[off]
    off += 1
    for _ in range(count):
        raw = data[off:off + 15].decode("ascii", "replace").strip()
        suffix = data[off + 15]
        flags = struct.unpack(">H", data[off + 16:off + 18])[0]
        off += 18
        if suffix == 0x00 and not flags & 0x8000 and raw:
            return raw
    return None


def name_from_netbios(ip):
    """Requête NetBIOS directe en UDP 137 (PC Windows, NAS, imprimantes). Sans dépendre de nbtstat."""
    encoded = b"CK" + b"A" * 30
    packet = struct.pack(">HHHHHH", 0x4E42, 0, 1, 0, 0, 0) + b"\x20" + encoded + b"\x00" + struct.pack(">HH", 0x21, 1)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(1.0)
    try:
        sock.sendto(packet, (ip, 137))
        data, _ = sock.recvfrom(2048)
        return _parse_nbstat(data)
    except Exception:
        return None
    finally:
        sock.close()


# --- HTTP local sûr (pas de proxy, pas de redirection, uniquement vers l'appareil) ---

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _http_get(url, host, timeout=1.5, limit=8192):
    if urllib.parse.urlparse(url).hostname != host:
        return None, None, ""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # certificats auto-signés des appareils locaux
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), _NoRedirect, urllib.request.HTTPSHandler(context=ctx))
    req = urllib.request.Request(url, headers={"User-Agent": "NetScope"})
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, r.headers, r.read(limit).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        try:
            body = e.read(limit).decode("utf-8", "replace")
        except Exception:
            body = ""
        return e.code, e.headers, body
    except Exception:
        return None, None, ""


def http_probe(ip, ports):
    """Titre de la page d'accueil et en-tête Server (ex. 'TP-Link Tapo', 'Synology DiskStation')."""
    for port, scheme in ((80, "http"), (8080, "http"), (443, "https"), (8443, "https")):
        if port not in ports:
            continue
        status, headers, body = _http_get(f"{scheme}://{ip}:{port}/", ip)
        if status is None:
            continue
        m = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
        title = html.unescape(re.sub(r"\s+", " ", m.group(1)).strip())[:80] if m else None
        server = headers.get("Server") if headers else None
        if title or server:
            return {"title": title or None, "server": server}
    return {}


# --- UPnP / SSDP ---

SSDP_INFO = {}  # ip -> {friendly, manufacturer, model, device_type, server}


def _tag(xml, tag):
    m = re.search(rf"<{tag}>(.*?)</{tag}>", xml, re.S | re.I)
    return html.unescape(m.group(1).strip()) if m else None


def parse_ssdp_response(text):
    lines = text.split("\r\n")[1:]
    return {k.strip().lower(): v.strip() for k, _, v in (l.partition(":") for l in lines) if k}


def ssdp_discover(local_ip=None, listen=2.5):
    """Un appel de découverte UPnP sur le réseau; chaque appareil répond avec la description de ce qu'il est."""
    msg = ('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\n'
           'MX: 1\r\nST: ssdp:all\r\n\r\n').encode()
    found = {}
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    try:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        if local_ip:
            try:
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(local_ip))
            except OSError:
                pass
        sock.settimeout(0.3)
        for _ in range(2):
            sock.sendto(msg, ("239.255.255.250", 1900))
        end = time.time() + listen
        while time.time() < end:
            try:
                data, addr = sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            hdr = parse_ssdp_response(data.decode("utf-8", "replace"))
            e = found.setdefault(addr[0], {"locations": set(), "server": hdr.get("server"), "st": set()})
            if hdr.get("location"):
                e["locations"].add(hdr["location"])
            if hdr.get("st"):
                e["st"].add(hdr["st"])
    except Exception:
        return {}
    finally:
        sock.close()

    def describe(item):
        ip, e = item
        info = {"friendly": None, "manufacturer": None, "model": None,
                "device_type": " ".join(sorted(e["st"])), "server": e["server"]}
        for loc in list(e["locations"])[:2]:
            status, _, body = _http_get(loc, ip, timeout=1.5, limit=65536)
            if body and "<device" in body.lower():
                info["friendly"] = _tag(body, "friendlyName")
                info["manufacturer"] = _tag(body, "manufacturer")
                info["model"] = _tag(body, "modelName")
                dt = _tag(body, "deviceType")
                if dt:
                    info["device_type"] = (dt + " " + info["device_type"]).strip()
                break
        return ip, info

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        return dict(pool.map(describe, list(found.items())))


def resolve_name(ip, ssdp=None):
    """Retourne (nom, source). Ordre: DNS de la box, mDNS, NetBIOS, UPnP."""
    for source, method in (("dns", name_from_dns), ("mdns", name_from_mdns), ("netbios", name_from_netbios)):
        fut = NAME_POOL.submit(method, ip)
        try:
            name = _clean_name(fut.result(timeout=3.5), ip)
        except Exception:
            name = None
        if name:
            return name, source
    if ssdp and ssdp.get("friendly"):
        name = _clean_name(ssdp["friendly"], ip)
        if name:
            return name[:60], "ssdp"
    return None, None


# ---------------------------------------------------------------------------
# Ports courants + devinette du type d'appareil
# ---------------------------------------------------------------------------

PORTS = {
    21: "FTP", 22: "SSH", 23: "Telnet", 80: "HTTP", 443: "HTTPS", 445: "SMB", 554: "RTSP", 631: "IPP",
    2020: "ONVIF", 3389: "RDP", 5000: "HTTP 5000", 7000: "AirPlay", 8008: "Cast",
    8009: "Cast", 8080: "HTTP 8080", 8443: "HTTPS 8443", 8554: "RTSP",
    5900: "VNC", 9100: "Impression", 62078: "iPhone sync",
}


def _check_port(ip, port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.5)
    try:
        return port if s.connect_ex((ip, port)) == 0 else None
    except Exception:
        return None
    finally:
        s.close()


def scan_ports(ip):
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(PORTS)) as pool:
        res = list(pool.map(lambda p: _check_port(ip, p), PORTS))
    return [p for p in res if p]


CAM_WORDS = ("tapo", "vigi", "camera", "caméra", "ipcam", "hikvision", "dahua", "reolink", "wyze",
             "eufy", "nvr", "dvr", "webcam", "foscam", "amcrest", "onvif")
CAM_VENDORS = ("hikvision", "dahua", "reolink", "axis", "wyze", "eufy", "amcrest", "foscam")
PRINTER_WORDS = ("printer", "imprimante", "laserjet", "officejet", "deskjet", "epson", "brother", "canon",
                 "pixma", "ecotank", "xerox", "ricoh", "lexmark", "kyocera")
ROUTER_WORDS = ("archer", "deco", "tl-wr", "router", "routeur", "livebox", "freebox", "bbox", "openwrt",
                "fritz", "mikrotik", "unifi", "access point", "gateway")
TV_WORDS = ("bravia", "roku", "chromecast", "firetv", "fire-tv", "fire tv", "webos", "tizen", "shield",
            "android tv", "smart tv", "apple tv", "vizio", "kodi", "playstation", "xbox", "nintendo")
NAS_WORDS = ("nas", "synology", "diskstation", "qnap", "truenas", "openmediavault", "unraid", "pi-hole",
             "pihole", "home assistant", "homeassistant", "proxmox", "plex", "jellyfin")
IOT_WORDS = ("echo", "alexa", "shelly", "sonos", "plug", "bulb", "hue", "tasmota", "esphome", "homekit",
             "thermostat", "nest", "tuya", "sonoff", "wled")
IOT_VENDORS = ("espressif", "tuya", "shelly", "sonoff", "signify", "philips lighting", "amazon", "sonos", "nest")
PHONE_WORDS = ("iphone", "ipad", "android", "galaxy", "pixel", "oneplus", "redmi", "xiaomi", "huawei",
               "oppo", "realme", "poco", "honor")
PC_NAME_WORDS = ("desktop-", "laptop-", "macbook", "imac", "mac-mini", "macmini", "mac-studio")
PC_VENDORS_RE = re.compile(r"\b(intel|dell|lenovo|asus|microsoft|hp|acer|gigabyte|msi|apple|realtek|liteon|azurewave|foxconn)\b")


def _kw(text, words):
    """Premier mot trouvé (début de mot; fin de mot aussi pour les mots courts)."""
    text = text.replace("canonical", "")  # évite que « canon » se déclenche sur Canonical (Ubuntu)
    for w in words:
        pat = r"(?<![a-z0-9])" + re.escape(w) + (r"(?![a-z])" if len(w) <= 4 else "")
        if re.search(pat, text):
            return w
    return None


def guess_kind(name, vendor, ports, services, is_gateway, is_local, mac, extra=None):
    """Retourne (type, raison)."""
    ex = extra or {}
    if is_gateway:
        return "Routeur", "passerelle par défaut du réseau"
    if is_local:
        return "Ordinateur", "cet ordinateur"
    n = (name or "").lower()
    v = (vendor or "").lower()
    svc = " ".join(services).lower()
    p = set(ports)
    dev = (ex.get("device_type") or "").lower()
    hay = " ".join(x for x in (n, ex.get("model"), ex.get("title"), ex.get("server")) if x).lower()

    w = _kw(hay, CAM_WORDS)
    if w:
        return "Caméra", f"nom, modèle ou page web contenant « {w} »"
    if _kw(v, CAM_VENDORS):
        return "Caméra", f"fabricant {vendor}"
    if p & {554, 8554}:
        return "Caméra", "port vidéo RTSP ouvert"
    if 2020 in p and "tp-link" in v:
        return "Caméra", "port ONVIF ouvert sur un appareil TP-Link"
    if p & {9100, 631}:
        return "Imprimante", "port d'impression ouvert"
    if "printer" in dev or _kw(svc, ("ipp", "imprimante", "printer")):
        return "Imprimante", "service d'impression annoncé"
    w = _kw(hay, PRINTER_WORDS)
    if w:
        return "Imprimante", f"nom, modèle ou page web contenant « {w} »"
    if "internetgatewaydevice" in dev or "wandevice" in dev:
        return "Routeur", "annonce une passerelle Internet (UPnP)"
    w = _kw(hay, ROUTER_WORDS)
    if w:
        return "Routeur", f"nom, modèle ou page web contenant « {w} »"
    if v == "apple":
        if 62078 in p or _kw(n, ("iphone", "ipad")):
            return "Téléphone", "appareil Apple avec synchronisation iPhone"
        if _kw(n, ("apple-tv", "appletv", "homepod")):
            return "TV / Média", "nom Apple TV / HomePod"
        if _kw(n, PC_NAME_WORDS):
            return "Ordinateur", "nom de Mac"
    if p & {8008, 8009}:
        return "TV / Média", "port Chromecast ouvert"
    if "mediarenderer" in dev:
        return "TV / Média", "annonce un lecteur multimédia (UPnP)"
    if "chromecast" in svc or "airplay" in svc and v != "apple":
        return "TV / Média", "service multimédia annoncé"
    w = _kw(hay, TV_WORDS) or ("tv" if re.search(r"(^|[^a-z])tv([^a-z]|$)", hay) else None)
    if w or _kw(v, ("roku", "vizio")):
        return "TV / Média", f"nom, modèle ou page web contenant « {w or v} »"
    if _kw(v, ("synology", "qnap", "western digital", "buffalo")):
        return "NAS / Serveur", f"fabricant {vendor}"
    w = _kw(hay, NAS_WORDS)
    if w:
        return "NAS / Serveur", f"nom, modèle ou page web contenant « {w} »"
    if {5000, 445} <= p:
        return "NAS / Serveur", "ports de stockage réseau ouverts"
    if _kw(v, IOT_VENDORS):
        return "Objet connecté", f"fabricant {vendor}"
    w = _kw(hay, IOT_WORDS)
    if w or n.startswith(("esp_", "esp-", "esp32", "esp8266")):
        return "Objet connecté", f"nom, modèle ou page web contenant « {w or 'esp'} »"
    w = _kw(n + " " + (ex.get("model") or "").lower(), PHONE_WORDS)
    if w:
        return "Téléphone", f"nom ou modèle contenant « {w} »"
    if 62078 in p:
        return "Téléphone", "port de synchronisation iPhone ouvert"
    if mac and is_private_mac(mac) and not p:
        return "Téléphone", "adresse MAC aléatoire et aucun port ouvert (typique d'un mobile)"
    if p & {445, 3389}:
        return "Ordinateur", "partage Windows ou bureau à distance ouvert"
    w = _kw(n, PC_NAME_WORDS)
    if w:
        return "Ordinateur", f"nom contenant « {w} »"
    if PC_VENDORS_RE.search(v):
        return "Ordinateur", f"fabricant {vendor}"
    return "Inconnu", "pas assez d'indices"


# Informations "lentes" (nom, ports, services, web) mises en cache pour les scans rapides.
INFO_CACHE = {}
INFO_TTL = 900  # secondes


def gather_info(ip, is_local, force):
    cached = INFO_CACHE.get(ip)
    if cached and not force and time.time() - cached[0] < INFO_TTL:
        return cached[1]
    if is_local:
        info = {"auto_name": socket.gethostname(), "name_source": "local", "ports": [], "services": [],
                "model": None, "web_title": None, "web_server": None, "device_type": None}
    else:
        ss = SSDP_INFO.get(ip, {})
        name, source = resolve_name(ip, ss)
        ports = scan_ports(ip)
        web = http_probe(ip, ports) if ports else {}
        info = {
            "auto_name": name, "name_source": source, "ports": ports,
            "services": services_from_mdns(ip),
            "model": " ".join(x for x in (ss.get("manufacturer"), ss.get("model")) if x) or None,
            "web_title": web.get("title"), "web_server": web.get("server"),
            "device_type": ss.get("device_type"),
        }
    INFO_CACHE[ip] = (time.time(), info)
    return info


# ---------------------------------------------------------------------------
# Ports à risque
# ---------------------------------------------------------------------------

RISKS = {
    "telnet": ("high", "Telnet ouvert (port 23)",
               "Telnet envoie tout en clair, mots de passe compris. Désactive-le dans les réglages de l'appareil et utilise SSH."),
    "ftp": ("high", "FTP ouvert (port 21)",
            "FTP n'est pas chiffré. Préfère SFTP, ou désactive le service s'il ne sert pas."),
    "rdp": ("medium", "Bureau à distance ouvert (RDP, port 3389)",
            "RDP est une cible fréquente d'attaques. Ne l'expose jamais sur Internet et vérifie qu'un mot de passe solide est défini, ou désactive-le."),
    "vnc": ("medium", "VNC ouvert (port 5900)",
            "VNC est peu sécurisé par défaut. Protège-le par un mot de passe fort, ou passe par SSH ou un VPN."),
    "cam_http": ("medium", "Page web de la caméra non chiffrée (HTTP)",
                 "L'identifiant et le mot de passe de la caméra circulent en clair sur ton réseau. Active HTTPS dans ses réglages si c'est possible."),
}


def compute_risks(kind, ports, ignored):
    p = {x["port"] for x in ports}
    found = []
    if 23 in p:
        found.append("telnet")
    if 21 in p:
        found.append("ftp")
    if 3389 in p:
        found.append("rdp")
    if 5900 in p:
        found.append("vnc")
    if kind == "Caméra" and p & {80, 8080} and not p & {443, 8443}:
        found.append("cam_http")
    return [{"id": r, "level": RISKS[r][0], "text": RISKS[r][1], "advice": RISKS[r][2],
             "ignored": r in ignored} for r in found]


# ---------------------------------------------------------------------------
# Anomalies IP / MAC
# ---------------------------------------------------------------------------

def _add_alert(type_, level, ip, title, text, now_iso, alert_id=None):
    aid = alert_id or f"{type_}:{ip}:{now_iso}"
    if any(a["id"] == aid for a in ALERTS):
        return
    ALERTS.append({"id": aid, "type": type_, "level": level, "ip": ip, "title": title,
                   "text": text, "time": now_iso, "acked": False, "active": True})


def detect_anomalies(base, mac_ips, gateway, now):
    """Compare avec le scan précédent: MAC qui change pour une même IP, IP instable, même MAC sur plusieurs IP."""
    now_iso = now.isoformat(timespec="seconds")
    for d in base:
        ip, mac = d["ip"], d["mac"]
        if not mac or not d["in_primary"] or d["is_local"]:
            continue
        rec = IPMAP.get(ip)
        if rec is None:
            IPMAP[ip] = {"mac": mac, "since": now_iso, "changes": []}
            continue
        if rec["mac"] == mac:
            continue
        prev = rec["mac"]
        changes = rec.setdefault("changes", [])
        changes.append(now_iso)
        del changes[:-6]
        recent = [t for t in changes if (now - datetime.fromisoformat(t)).total_seconds() <= 1800]
        prev_h = HISTORY.get(prev, {})
        prev_name = CUSTOM.get(prev, {}).get("name") or (prev_h.get("last") or {}).get("auto_name") or prev
        moved = prev in mac_ips and ip not in mac_ips[prev]  # l'ancien appareil est ailleurs: simple changement d'IP
        vendor = d["vendor"] or "fabricant inconnu"
        if ip == gateway:
            _add_alert("mac_changed", "high", ip, "L'adresse MAC de la box a changé",
                       f"La box ({ip}) répondait avec {prev} et répond maintenant avec {mac} ({vendor}). "
                       "C'est normal si tu as changé de box ou de routeur. Sinon, un appareil peut se faire passer "
                       "pour elle (usurpation ARP) : vérifie.", now_iso)
        elif len(recent) >= 3:
            _add_alert("ip_flapping", "high", ip, "Adresse IP instable",
                       f"L'adresse {ip} a changé de propriétaire {len(recent)} fois en moins de 30 minutes "
                       f"(dernier : {mac}, {vendor}). Deux appareils utilisent peut-être la même adresse.", now_iso)
        elif not moved:
            last = prev_h.get("last_seen")
            try:
                mins = (now - datetime.fromisoformat(last)).total_seconds() / 60 if last else None
            except ValueError:
                mins = None
            if mins is not None and mins <= 15:
                _add_alert("mac_changed", "medium", ip, "Adresse IP réattribuée rapidement",
                           f"{ip} était utilisée par {prev_name} ({prev}), vu il y a {int(mins)} min. "
                           f"Elle répond maintenant avec {mac} ({vendor}). Souvent normal (la box a réattribué "
                           "l'adresse), mais à vérifier si tu ne reconnais pas l'appareil.", now_iso)
        rec["mac"] = mac
        rec["since"] = now_iso

    # Même MAC sur plusieurs IP: condition réévaluée à chaque scan
    for a in ALERTS:
        if a["type"] == "mac_multi_ip":
            a["active"] = False
    for mac, ips in mac_ips.items():
        if len(ips) < 2:
            continue
        level = "high" if gateway in ips else "medium"
        text = (f"La même adresse MAC ({mac}) répond pour {', '.join(ips)}. C'est normal avec un répéteur Wi-Fi "
                "ou un routeur qui relaie les adresses (proxy ARP), mais cela peut aussi signaler une usurpation ARP.")
        aid = f"mac_multi_ip:{mac}"
        existing = next((a for a in ALERTS if a["id"] == aid), None)
        if existing:
            existing.update(active=True, text=text, level=level, ip=", ".join(ips))
        else:
            ALERTS.append({"id": aid, "type": "mac_multi_ip", "level": level, "ip": ", ".join(ips),
                           "title": "Même MAC sur plusieurs adresses IP", "text": text,
                           "time": now_iso, "acked": False, "active": True})

    # Nettoyage: alertes ignorées depuis plus de 7 jours, 100 alertes maximum
    keep = [a for a in ALERTS
            if not a["acked"] or (now - datetime.fromisoformat(a["time"])).days < 7]
    ALERTS[:] = keep[-100:]


# ---------------------------------------------------------------------------
# Scan
# ---------------------------------------------------------------------------

SNAPSHOT_KEYS = ("ip", "mac", "vendor", "auto_name", "name_source", "kind_auto", "kind_reason", "model",
                 "web_title", "ports", "services", "in_primary", "is_local", "seen_via")


def scan_network(deep=True):
    with SCAN_LOCK:
        network, local_ip = get_local_network()
        gateway = get_gateway()
        if gateway and network and ipaddress.ip_address(gateway) not in network:
            gateway = None

        nets = [network] if network else []
        for cidr in CONFIG.get("extra_networks", []):
            try:
                n = ipaddress.ip_network(cidr, strict=False)
                if n.num_addresses <= 1024 and n != network:
                    nets.append(n)
            except ValueError:
                pass

        # Découverte UPnP en parallèle du ping
        ssdp_future = NAME_POOL.submit(ssdp_discover, local_ip) if (deep or not SSDP_INFO) else None

        arp = {}
        if not network:
            found = [{"ip": local_ip, "latency_ms": 0}]
        else:
            hosts = [str(h) for n in nets for h in n.hosts()]
            with concurrent.futures.ThreadPoolExecutor(max_workers=64) as pool:
                found = [r for r in pool.map(ping_ip, hosts) if r]
            arp = arp_table()
            # Appareils qui bloquent le ping mais ont répondu en ARP
            responded = {d["ip"] for d in found}
            host_set = set(hosts)
            for ip in sorted(arp):
                if ip in host_set and ip not in responded and ip != local_ip:
                    found.append({"ip": ip, "latency_ms": None, "via": "arp"})
            if not any(d["ip"] == local_ip for d in found):
                found.append({"ip": local_ip, "latency_ms": 0})
            else:
                for d in found:
                    if d["ip"] == local_ip:
                        d["latency_ms"] = 0
            if gateway and not any(d["ip"] == gateway for d in found):
                found.append({"ip": gateway, "latency_ms": None})

        if ssdp_future is not None:
            try:
                SSDP_INFO.update(ssdp_future.result(timeout=10))
            except Exception:
                pass

        def enrich(item):
            ip = item["ip"]
            is_local = ip == local_ip
            in_primary = bool(network) and ipaddress.ip_address(ip) in network
            mac = local_mac() if is_local else (arp.get(ip) if in_primary else None)
            info = gather_info(ip, is_local, deep)
            vendor = vendor_for(mac)
            is_gateway = ip == gateway
            kind, reason = guess_kind(
                info["auto_name"], vendor, info["ports"], info["services"], is_gateway, is_local, mac,
                {"model": info["model"], "title": info["web_title"], "server": info["web_server"],
                 "device_type": info["device_type"]})
            return {
                "key": mac if mac and MAC_RE.match(mac) else "ip:" + ip,
                "ip": ip, "mac": mac, "vendor": vendor,
                "auto_name": info["auto_name"], "name_source": info["name_source"],
                "kind_auto": kind, "kind_reason": reason,
                "model": info["model"], "web_title": info["web_title"],
                "latency_ms": item.get("latency_ms"),
                "ports": [{"port": p, "label": PORTS[p]} for p in info["ports"]],
                "services": info["services"],
                "is_local": is_local, "is_gateway": is_gateway, "in_primary": in_primary,
                "seen_via": item.get("via", "ping"),
            }

        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            enriched = list(pool.map(enrich, found))

        with STORE_LOCK:
            first_run = not HISTORY
            seen, base, mac_ips = set(), [], {}
            for d in enriched:
                if d["mac"] and d["in_primary"]:
                    mac_ips.setdefault(d["mac"], []).append(d["ip"])
                if d["key"] in seen:
                    d["key"] = "ip:" + d["ip"]
                seen.add(d["key"])
                base.append(d)
            now_dt = datetime.now()
            now = now_dt.isoformat(timespec="seconds")
            detect_anomalies(base, mac_ips, gateway, now_dt)  # avant la mise à jour de l'historique
            for d in base:
                h = HISTORY.setdefault(d["key"], {"first_seen": now, "known": first_run, "latencies": []})
                h["last_seen"] = now
                lat = h.setdefault("latencies", [])
                lat.append(d["latency_ms"])
                del lat[:-40]
                h["last"] = {k: d.get(k) for k in SNAPSHOT_KEYS}
            save_json(HISTORY_FILE, HISTORY)
            save_json(IPMAP_FILE, IPMAP)
            save_json(ALERTS_FILE, ALERTS)
            CACHE["base"] = base
            CACHE["gateway"] = gateway
            CACHE["scanned_at"] = datetime.now().strftime("%d/%m/%Y %H:%M:%S")


# ---------------------------------------------------------------------------
# Vue finale: scan + noms personnalisés + historique
# ---------------------------------------------------------------------------

def _compose(b, online):
    key = b["key"]
    h = HISTORY.get(key, {})
    c = CUSTOM.get(key, {})
    custom_kind = c.get("kind") in KINDS
    kind = c["kind"] if custom_kind else b.get("kind_auto", "Inconnu")
    risks = compute_risks(kind, b.get("ports", []), set(c.get("ignored_risks", []))) if online else []
    return {
        "key": key, "ip": b.get("ip"), "mac": b.get("mac"), "vendor": b.get("vendor"),
        "name": c.get("name") or b.get("auto_name") or "Appareil inconnu",
        "auto_name": b.get("auto_name"), "custom_name": bool(c.get("name")),
        "name_source": b.get("name_source"),
        "kind": kind,
        "kind_auto": b.get("kind_auto", "Inconnu"), "kind_custom": custom_kind,
        "kind_reason": "choisi manuellement" if custom_kind else b.get("kind_reason"),
        "model": b.get("model"), "web_title": b.get("web_title"),
        "risks": risks, "risk_count": sum(1 for r in risks if not r["ignored"]),
        "latency_ms": b.get("latency_ms") if online else None,
        "latencies": h.get("latencies", []),
        "ports": b.get("ports", []), "services": b.get("services", []),
        "is_local": b.get("is_local", False), "is_gateway": b.get("is_gateway", False) and online,
        "in_primary": b.get("in_primary", True), "online": online,
        "seen_via": b.get("seen_via", "ping"),
        "new": not h.get("known", True),
        "first_seen": h.get("first_seen"), "last_seen": h.get("last_seen"),
        "parent": None, "parent_choice": c.get("parent", ""),
    }


def _ip_sort(d):
    try:
        return tuple(int(x) for x in d["ip"].split("."))
    except Exception:
        return (999, 999, 999, 999)


def build_view():
    with STORE_LOCK:
        base = CACHE["base"]
        online_keys = {b["key"] for b in base}
        devices = [_compose(b, True) for b in base]
        for key, h in HISTORY.items():
            if key not in online_keys and h.get("last"):
                devices.append(_compose({**h["last"], "key": key}, False))
        by_key = {d["key"]: d for d in devices}
        hubs = [d for d in devices if d["online"] and d["kind"] == "Routeur" and not d["is_gateway"]]

        for d in devices:
            choice = d["parent_choice"]
            parent = None
            if d["is_gateway"] or choice == "root":
                parent = None
            elif choice in by_key and choice != d["key"]:
                parent = None if by_key[choice]["is_gateway"] else choice
            elif not choice and not d["in_primary"] and hubs and hubs[0]["key"] != d["key"]:
                parent = hubs[0]["key"]
            d["parent"] = parent
        for d in devices:  # coupe les cycles éventuels
            cur, steps = d["parent"], 0
            while cur and steps < len(devices):
                if cur == d["key"]:
                    d["parent"] = None
                    break
                cur = by_key[cur]["parent"]
                steps += 1

        online = sorted([d for d in devices if d["online"]], key=_ip_sort)
        offline = sorted([d for d in devices if not d["online"]],
                         key=lambda d: d.get("last_seen") or "", reverse=True)
        return {
            "devices": online + offline,
            "scanned_at": CACHE["scanned_at"],
            "gateway": CACHE["gateway"],
            "kinds": KINDS,
            "alerts": sorted([a for a in ALERTS if not a["acked"] and a.get("active", True)],
                             key=lambda a: a["time"], reverse=True),
        }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

ALLOWED_HOSTS = {"127.0.0.1", "localhost"}


@app.before_request
def _guard():
    """Protège l'API locale: une page web quelconque ne peut ni la lire (DNS rebinding) ni l'appeler (CSRF)."""
    host = (request.host or "").split(":")[0].lower()
    if host not in ALLOWED_HOSTS:
        return jsonify({"error": "Hôte refusé"}), 403
    if request.method == "POST":
        origin = request.headers.get("Origin")
        if origin and (urllib.parse.urlparse(origin).hostname or "") not in ALLOWED_HOSTS:
            return jsonify({"error": "Origine refusée"}), 403
        if request.mimetype != "application/json":
            return jsonify({"error": "JSON attendu"}), 415


@app.after_request
def _headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("Content-Security-Policy",
                            "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; "
                            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    return resp


@app.route("/")
def index():
    return render_template("index.html", hostname=socket.gethostname(), version=VERSION)


@app.route("/api/devices")
def api_devices():
    if not CACHE["scanned_at"]:
        scan_network(deep=True)
    return jsonify(build_view())


@app.route("/api/scan", methods=["POST"])
def api_scan():
    payload = request.get_json(silent=True) or {}
    scan_network(deep=bool(payload.get("deep", True)))
    return jsonify(build_view())


def _version_tuple(v):
    nums = [int(x) for x in re.findall(r"\d+", str(v))[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


@app.route("/api/update")
def api_update():
    """Compare la version installée à la dernière release GitHub. Appelée uniquement sur clic de l'utilisateur."""
    out = {"current": VERSION, "status": "ok", "newer": False}
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", GITHUB_REPO) or GITHUB_REPO.startswith("TON-PSEUDO/"):
        out["status"] = "not_configured"
        return jsonify(out)
    req = urllib.request.Request(
        f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": f"NetScope/{VERSION}"})
    try:
        with urllib.request.urlopen(req, timeout=6) as r:
            rel = json.loads(r.read(300000).decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        out["status"] = "no_release" if e.code == 404 else "error"
        return jsonify(out)
    except Exception:
        out["status"] = "error"
        return jsonify(out)
    tag = str(rel.get("tag_name") or "")
    url = str(rel.get("html_url") or "")
    if not url.startswith(f"https://github.com/{GITHUB_REPO}/"):
        url = f"https://github.com/{GITHUB_REPO}/releases"
    out.update(latest=tag.lstrip("vV"), url=url, notes=str(rel.get("body") or "")[:600],
               newer=_version_tuple(tag) > _version_tuple(VERSION))
    return jsonify(out)


@app.route("/api/device/update", methods=["POST"])
def api_device_update():
    p = request.get_json(silent=True) or {}
    key = p.get("key")
    with STORE_LOCK:
        valid = {b["key"] for b in CACHE["base"]} | set(HISTORY)
        if key not in valid:
            return jsonify({"error": "Appareil inconnu"}), 404
        c = CUSTOM.setdefault(key, {})
        if "name" in p:
            name = str(p["name"] or "").strip()[:60]
            if name:
                c["name"] = name
            else:
                c.pop("name", None)
        if "kind" in p:
            if p["kind"] in KINDS:
                c["kind"] = p["kind"]
            else:
                c.pop("kind", None)
        if "parent" in p:
            par = p["parent"]
            if par == "root" or (par in valid and par != key):
                c["parent"] = par
            else:
                c.pop("parent", None)
        if "ignored_risks" in p:
            ids = [i for i in (p["ignored_risks"] or []) if i in RISKS]
            if ids:
                c["ignored_risks"] = ids
            else:
                c.pop("ignored_risks", None)
        if not c:
            CUSTOM.pop(key, None)
        save_json(CUSTOM_FILE, CUSTOM)
    return jsonify(build_view())


@app.route("/api/device/known", methods=["POST"])
def api_device_known():
    p = request.get_json(silent=True) or {}
    with STORE_LOCK:
        for key, h in HISTORY.items():
            if p.get("key") == "all" or p.get("key") == key:
                h["known"] = True
        save_json(HISTORY_FILE, HISTORY)
    return jsonify(build_view())


def clean_layout(p):
    """Ne garde que des positions et des câbles bien formés."""
    pos, cables = {}, []
    raw_pos, raw_cables = p.get("pos"), p.get("cables")
    for k, v in list(raw_pos.items() if isinstance(raw_pos, dict) else [])[:500]:
        if isinstance(v, list) and len(v) == 2 and all(isinstance(n, (int, float)) and -20 <= n <= 20 for n in v):
            pos[str(k)[:60]] = v
    for c in (raw_cables if isinstance(raw_cables, list) else [])[:500]:
        if (isinstance(c, dict) and isinstance(c.get("a"), str) and isinstance(c.get("b"), str)
                and c["a"] != c["b"] and re.fullmatch(r"#[0-9a-fA-F]{6}", str(c.get("color")))):
            cables.append({"a": c["a"][:60], "b": c["b"][:60], "color": c["color"]})
    return {"pos": pos, "cables": cables}


@app.route("/api/layout", methods=["GET", "POST"])
def api_layout():
    with STORE_LOCK:
        if request.method == "POST":
            p = request.get_json(silent=True)
            if not isinstance(p, dict):
                return jsonify({"error": "Plan invalide"}), 400
            save_json(LAYOUT_FILE, clean_layout(p))
        return jsonify(clean_layout(load_json(LAYOUT_FILE, {})))


@app.route("/api/alert/ack", methods=["POST"])
def api_alert_ack():
    p = request.get_json(silent=True) or {}
    with STORE_LOCK:
        for a in ALERTS:
            if p.get("id") == "all" or p.get("id") == a["id"]:
                a["acked"] = True
        save_json(ALERTS_FILE, ALERTS)
    return jsonify(build_view())


@app.route("/api/device/forget", methods=["POST"])
def api_device_forget():
    p = request.get_json(silent=True) or {}
    key = p.get("key")
    with STORE_LOCK:
        if key in {b["key"] for b in CACHE["base"]}:
            return jsonify({"error": "Cet appareil est en ligne"}), 400
        HISTORY.pop(key, None)
        CUSTOM.pop(key, None)
        for c in CUSTOM.values():
            if c.get("parent") == key:
                c.pop("parent", None)
        save_json(HISTORY_FILE, HISTORY)
        save_json(CUSTOM_FILE, CUSTOM)
    return jsonify(build_view())


if __name__ == "__main__":
    port = int(os.environ.get("NETSCOPE_PORT", "5050"))
    url = f"http://127.0.0.1:{port}"
    print(f"NetScope {VERSION} : {url}   (ferme cette fenêtre ou Ctrl+C pour quitter)")
    if not os.environ.get("NETSCOPE_NO_BROWSER"):
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    try:
        # Accessible uniquement depuis cet ordinateur.
        app.run(host="127.0.0.1", port=port, debug=False)
    except OSError as e:
        print(f"Impossible de démarrer : {e}\nLe port {port} est peut-être déjà utilisé (NetScope est déjà lancé ?).")
        if FROZEN:
            input("Appuie sur Entrée pour fermer.")
