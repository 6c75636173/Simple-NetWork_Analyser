import ipaddress, json, struct
import pytest
import app as A


# ---------- Fixture: faux réseau, aucune requête réelle ----------
@pytest.fixture
def net(monkeypatch):
    dev = {
        "192.168.1.1":  dict(mac="A0:F3:C1:11:22:01", name="livebox",   ports=[80, 443]),
        "192.168.1.55": dict(mac="B0:BE:76:AA:00:55", name="Tapo_C200", ports=[80, 554, 23]),
        "192.168.1.60": dict(mac="3C:5D:C1:00:00:60", name="DESKTOP-ABC", ports=[3389, 445]),
        "192.168.1.30": dict(mac="DE:AD:BE:EF:00:30", name="phone",     ports=[]),
    }
    for store in (A.HISTORY, A.CUSTOM, A.IPMAP, A.INFO_CACHE, A.SSDP_INFO):
        store.clear()
    A.ALERTS.clear()
    A.CACHE.update(base=[], scanned_at=None, gateway=None)
    monkeypatch.setattr(A, "get_local_network", lambda: (ipaddress.ip_network("192.168.1.0/24"), "192.168.1.10"))
    monkeypatch.setattr(A, "get_gateway", lambda: "192.168.1.1")
    monkeypatch.setattr(A, "ping_ip", lambda ip: {"ip": ip, "latency_ms": 2.0} if ip in dev else None)
    monkeypatch.setattr(A, "arp_table", lambda: {ip: d["mac"] for ip, d in dev.items()})
    monkeypatch.setattr(A, "ssdp_discover", lambda *a, **k: {})
    monkeypatch.setattr(A, "resolve_name", lambda ip, ssdp=None: (dev[ip]["name"], "dns"))
    monkeypatch.setattr(A, "scan_ports", lambda ip: dev[ip]["ports"])
    monkeypatch.setattr(A, "services_from_mdns", lambda ip: [])
    monkeypatch.setattr(A, "http_probe", lambda ip, ports: {})
    monkeypatch.setattr(A, "local_mac", lambda: "00:11:22:33:44:55")
    monkeypatch.setattr(A.socket, "gethostname", lambda: "PC-TEST")
    client = A.app.test_client()
    client.dev = dev
    client.scan = lambda: client.post("/api/scan", json={"deep": True}).get_json()
    return client


# ---------- Analyseurs ----------
def test_parse_arp_windows(monkeypatch):
    monkeypatch.setattr(A, "IS_WINDOWS", True)
    txt = ("  192.168.1.1  a0-f3-c1-11-22-33  dynamique\n"
           "  192.168.1.255  ff-ff-ff-ff-ff-ff  statique\n"
           "  224.0.0.22  01-00-5e-00-00-16  statique\n")
    assert A.parse_arp(txt) == {"192.168.1.1": "A0:F3:C1:11:22:33"}


def test_parse_arp_linux_et_mac(monkeypatch):
    monkeypatch.setattr(A, "IS_WINDOWS", False)
    txt = ("? (192.168.1.5) at aa:bb:cc:dd:ee:01 [ether] on wlan0\n"
           "? (192.168.1.6) at <incomplete> on wlan0\n"
           "? (192.168.1.9) at a:b:c:d:e:f on en0 ifscope [ethernet]\n")
    assert A.parse_arp(txt) == {"192.168.1.5": "AA:BB:CC:DD:EE:01", "192.168.1.9": "0A:0B:0C:0D:0E:0F"}


def test_netbios():
    def entry(n, suf, flags):
        return n.ljust(15).encode() + bytes([suf]) + struct.pack(">H", flags)
    rdata = bytes([2]) + entry("WORKGROUP", 0, 0x8000) + entry("PC-SALON", 0, 0x0400)
    resp = (struct.pack(">HHHHHH", 1, 0x8400, 0, 1, 0, 0) + b"\x20" + b"CK" + b"A" * 30 + b"\x00"
            + struct.pack(">HHIH", 0x21, 1, 0, len(rdata)) + rdata)
    assert A._parse_nbstat(resp) == "PC-SALON"


def test_http_refuse_autre_hote():
    assert A._http_get("http://evil.example/x", "192.168.1.20") == (None, None, "")


@pytest.mark.parametrize("name,vendor,ports,mac,extra,expected", [
    ("Tapo_C200", "TP-Link", [554, 2020], "B0:BE:76:00:00:01", {}, "Caméra"),
    (None, "TP-Link", [80], "B0:BE:76:00:00:02", {"device_type": "InternetGatewayDevice"}, "Routeur"),
    ("android-9f3a", "Adresse privée (aléatoire)", [], "DE:AD:BE:EF:00:01", {}, "Téléphone"),
    ("DESKTOP-ABC123", "Intel", [445], "3C:5D:C1:00:00:09", {}, "Ordinateur"),
    (None, "Samsung", [8008, 8009], "A0:00:00:00:00:01", {}, "TV / Média"),
    ("EPSON-XP", "Seiko Epson", [9100], "00:26:AB:00:00:01", {}, "Imprimante"),
    ("canonical-box", None, [], None, {}, "Inconnu"),
])
def test_guess_kind(name, vendor, ports, mac, extra, expected):
    assert A.guess_kind(name, vendor, ports, [], False, False, mac, extra)[0] == expected


def test_risques():
    ports = lambda *p: [{"port": x, "label": ""} for x in p]
    ids = lambda kind, *p: [r["id"] for r in A.compute_risks(kind, ports(*p), set())]
    assert ids("Caméra", 80, 554, 23) == ["telnet", "cam_http"]
    assert ids("Caméra", 443, 554) == []                    # HTTPS: pas de risque
    assert ids("Ordinateur", 3389) == ["rdp"]
    assert ids("NAS / Serveur", 21) == ["ftp"]
    assert A.compute_risks("Ordinateur", ports(3389), {"rdp"})[0]["ignored"] is True


# ---------- Scénarios complets ----------
def test_scan_nouveaux_et_renommage(net):
    d = net.scan()
    assert not any(x["new"] for x in d["devices"])          # 1er scan = référence
    net.dev["192.168.1.77"] = dict(mac="AC:CF:23:00:00:77", name="esp", ports=[])
    d = net.scan()
    assert [x["name"] for x in d["devices"] if x["new"]] == ["esp"]
    key = "AC:CF:23:00:00:77"
    d = net.post("/api/device/update", json={"key": key, "name": "Prise salon"}).get_json()
    assert next(x for x in d["devices"] if x["key"] == key)["name"] == "Prise salon"
    d = net.post("/api/device/known", json={"key": "all"}).get_json()
    assert not any(x["new"] for x in d["devices"])


def test_hors_ligne_et_oubli(net):
    net.scan()
    del net.dev["192.168.1.30"]
    d = net.scan()
    off = [x for x in d["devices"] if not x["online"]]
    assert [x["name"] for x in off] == ["phone"]
    d = net.post("/api/device/forget", json={"key": off[0]["key"]}).get_json()
    assert all(x["online"] for x in d["devices"])


def test_alertes_mac_box_et_flapping(net):
    assert net.scan()["alerts"] == []
    net.dev["192.168.1.1"]["mac"] = "66:77:88:99:AA:BB"
    d = net.scan()
    assert any(a["level"] == "high" and "box" in a["title"] for a in d["alerts"])
    for m in ("AC:CF:23:00:00:B1", "AC:CF:23:00:00:A1", "AC:CF:23:00:00:B1"):
        net.dev["192.168.1.30"]["mac"] = m
        d = net.scan()
    assert any(a["type"] == "ip_flapping" for a in d["alerts"])
    d = net.post("/api/alert/ack", json={"id": "all"}).get_json()
    assert d["alerts"] == []


def test_meme_mac_sur_deux_ip(net):
    net.scan()
    net.dev["192.168.1.60"]["mac"] = net.dev["192.168.1.55"]["mac"]
    d = net.scan()
    assert any(a["type"] == "mac_multi_ip" for a in d["alerts"])
    net.dev["192.168.1.60"]["mac"] = "3C:5D:C1:00:00:60"
    assert not any(a["type"] == "mac_multi_ip" for a in net.scan()["alerts"])


# ---------- Sécurité de l'API locale ----------
def test_garde_hote_origine_type(net):
    c = A.app.test_client()
    assert c.get("/api/update", headers={"Host": "evil.example"}).status_code == 403
    assert c.post("/api/scan", json={}, headers={"Origin": "http://evil.example"}).status_code == 403
    assert c.post("/api/scan", data="x", content_type="text/plain").status_code == 415


def test_en_tetes_securite():
    r = A.app.test_client().get("/api/update")
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in r.headers["Content-Security-Policy"]


# ---------- Mise à jour ----------
class _Resp:
    def __init__(self, payload): self.payload = payload
    def read(self, n=-1): return json.dumps(self.payload).encode()
    def __enter__(self): return self
    def __exit__(self, *a): return False


def test_update_non_configure(monkeypatch):
    monkeypatch.setattr(A, "GITHUB_REPO", "")
    assert A.app.test_client().get("/api/update").get_json()["status"] == "not_configured"


def test_depot_renseigne():
    assert A.GITHUB_REPO == "6c75636173/Simple-NetWork_Analyser"


def test_update_nouvelle_version(monkeypatch):
    monkeypatch.setattr(A, "GITHUB_REPO", "moi/NetScope")
    rel = {"tag_name": "v9.0.0", "html_url": "https://github.com/moi/NetScope/releases/tag/v9.0.0", "body": "notes"}
    monkeypatch.setattr(A.urllib.request, "urlopen", lambda req, timeout=0: _Resp(rel))
    u = A.app.test_client().get("/api/update").get_json()
    assert u["newer"] is True and u["latest"] == "9.0.0" and u["url"].startswith("https://github.com/moi/")


def test_update_url_suspecte_remplacee(monkeypatch):
    monkeypatch.setattr(A, "GITHUB_REPO", "moi/NetScope")
    rel = {"tag_name": "v1.0.0", "html_url": "https://evil.example/x"}
    monkeypatch.setattr(A.urllib.request, "urlopen", lambda req, timeout=0: _Resp(rel))
    u = A.app.test_client().get("/api/update").get_json()
    assert u["newer"] is False and u["url"] == "https://github.com/moi/NetScope/releases"


def test_comparaison_versions():
    assert A._version_tuple("v1.10.0") > A._version_tuple("1.9.9")
    assert A._version_tuple("2") == (2, 0, 0)
