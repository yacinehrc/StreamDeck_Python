#!/usr/bin/env python3
"""Y-LAB Monitor : supervision du homelab. Python 3.9+, aucune dépendance.

  python3 server.py setup   configure le mot de passe du dashboard et le switch
  python3 server.py         lance le dashboard
"""
import base64, getpass, hashlib, hmac, http.server, ipaddress, json, os, queue, re, secrets
import socket, sqlite3, subprocess, sys, threading, time, urllib.error, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("YLAB_DATA", HERE / "data"))
CONFIG = DATA / "config.json"
WINDOWS = os.name == "nt"
HISTORY_DAYS = 14
# Tarif Bleu EDF, option Base 3/6 kVA, TTC, grille du 1er août 2026 (prix national, valable partout en France)
PRICE, SWITCH_WATTS = 0.2001, 3.0
LIVE, IDLE = 3, 15          # secondes entre deux mesures : dashboard ouvert / fermé


# ------------------------------------------------------------------ config
def load_config():
    cfg = json.loads(CONFIG.read_text("utf-8")) if CONFIG.exists() else {}
    cfg.setdefault("port", 8099)
    cfg.setdefault("switch", {"ip": "192.168.0.1", "password": ""})
    if not (cfg.get("token") and cfg.get("deck_token")):
        for k in ("token", "deck_token"):
            cfg[k] = cfg.get(k) or secrets.token_hex(16)
        save_config(cfg)
    return cfg


def save_config(cfg):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, CONFIG)


def hash_password(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    return salt.hex() + ":" + hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200_000).hex()


def check_password(pw, stored):
    return hmac.compare_digest(hash_password(pw, bytes.fromhex(stored.split(":")[0])), stored)


def setup():
    cfg = load_config()
    print("\nConfiguration de Y-LAB Monitor (les mots de passe ne s'affichent pas)\n")
    while True:
        pw = getpass.getpass("Mot de passe du dashboard"
                             + (" (Entrée = garder l'actuel) : " if cfg.get("ui_password") else " : "))
        if pw and pw != getpass.getpass("Encore une fois : "):
            print("Les deux ne correspondent pas.")
            continue
        if pw:
            cfg["ui_password"] = hash_password(pw)
        if cfg.get("ui_password"):
            break
    sw = cfg["switch"]
    sw["ip"] = input(f"Adresse IP du switch Tenda [{sw['ip']}] : ").strip() or sw["ip"]
    pw = getpass.getpass("Mot de passe du switch (Entrée = "
                         + ("garder l'actuel" if sw["password"] else "sans le switch") + ") : ")
    sw["password"] = pw or sw["password"]
    save_config(cfg)
    if sw["password"]:
        print("Test du switch… ", end="", flush=True)
        try:
            n = len(TendaSwitch(sw["ip"], sw["password"]).read()["macs"])
            print(f"OK, {n} adresse(s) MAC vue(s).")
        except Exception as e:
            print(f"échec : {e}\nRelance « setup » pour corriger.")


# ------------------------------------------------------------------ switch
class BadPassword(Exception):
    pass


class TendaSwitch:
    """Interface web interne des switchs Tenda TEG2 (vérifiée : TEG2205D V64.47.11.70).
    Lecture seule : uniquement la connexion et des requêtes « get »."""

    def __init__(self, ip, password):
        self.base, self.password, self.cookies = f"http://{ip}/goform/", password, {}
        # Pas de proxy, et pas de redirection suivie.
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _call(self, name, body=None):
        req = urllib.request.Request(self.base + name, method="POST" if body else "GET",
                                     data=json.dumps(body).encode() if body else None,
                                     headers={"Content-Type": "application/json; charset=UTF-8"})
        if self.cookies:
            req.add_header("Cookie", "; ".join(f"{k}={v}" for k, v in self.cookies.items()))
        try:
            with self.opener.open(req, timeout=10) as r:
                for c in r.headers.get_all("Set-Cookie") or []:
                    k, _, v = c.split(";")[0].partition("=")
                    self.cookies[k.strip()] = v.strip()
                raw = r.read().decode("utf-8", "replace")
        except (urllib.error.URLError, OSError) as e:
            raise ConnectionError(f"switch injoignable ({getattr(e, 'reason', e)})")
        try:
            return json.loads(raw)
        except ValueError:
            return {"errCode": "timeout"}      # page de connexion renvoyée : session finie

    def login(self):
        user = self._call("getUser").get("username") or "admin"
        b64 = base64.b64encode(self.password.encode()).decode()
        # Même masquage que la page Tenda : un caractère sur deux est décalé de -1.
        masked = "".join(chr(ord(c) - 1) if i % 2 else c for i, c in enumerate(b64))
        self.cookies = {}
        code = str(self._call("userLogin", {"username": user, "password": masked}).get("errCode"))
        if code in ("101", "149", "152"):
            raise BadPassword("mot de passe du switch refusé")
        if code != "0":
            raise ConnectionError(f"connexion au switch refusée (code {code})")

    def get(self, name):
        for attempt in (0, 1):
            d = self._call(f"{name}?rand={secrets.randbelow(10**9)}")
            if "errCode" not in d or str(d["errCode"]) == "0":
                return d
            if attempt == 0:
                self.login()
        raise ConnectionError("le switch a fermé la session")

    def read(self):
        info, stat, macs = self.get("getDevInfo"), self.get("getStatis"), self.get("getMacAddr")
        dev, uplink = info.get("devInfo", {}), {}
        for p in info.get("portInfo", []):
            uplink[p["port"]] = p.get("up_link") == "1"
        ports = []
        for p in stat.get("list", []):
            m = re.match(r"(\d+)M", p.get("conSt", ""))
            ports.append({
                "port": p["port"], "enabled": p.get("portSt") == "1", "up": bool(m),
                "mbps": int(m[1]) if m else 0, "uplink": uplink.get(p["port"], False),
                # « send » = envoyé par le switch vers l'appareil. Débits en kbit/s.
                "to_kbps": num(p.get("sendRa")), "from_kbps": num(p.get("recvRa")),
                "to_bytes": num(p.get("sendBy")), "from_bytes": num(p.get("recvBy")),
                "errors": num(p.get("sendEr")) + num(p.get("recvEr"))})
        return {"model": dev.get("model", "Switch"), "firmware": dev.get("softV", ""),
                "mac": norm_mac(dev.get("mac", "")), "uptime": num(dev.get("runTime")),
                "ip": dev.get("networkIp", ""), "ports": ports,
                "macs": [{"mac": norm_mac(e["mac"]), "port": e["port"], "vlan": e.get("vlan")}
                         for e in macs.get("list", []) if e.get("mac")]}


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def bounded(v, top):
    if v is None or v == "":
        return None
    try:
        v = float(str(v).replace(",", "."))
    except ValueError:
        raise ValueError("nombre attendu, par exemple 6,5") from None
    if not 0 <= v <= top:
        raise ValueError(f"valeur attendue entre 0 et {top}")
    return v


def estimate_watts(r):
    """(puissance estimée à la prise, partie mesurée ou None). Mesuré : puce et carte graphique.
    Estimé : carte mère, disques et pertes d'alimentation (12 %). Un wattmètre reste la référence."""
    gpu, chip = [g for g in r.get("gpu", []) if g.get("watts")], r.get("watts")
    model, pct = r.get("cpu", {}).get("model", ""), (r.get("cpu", {}).get("pct") or 0) / 100
    tower = r.get("agent") == "windows" or bool(r.get("gpu"))
    atom = "atom" in model.lower() and chip is None
    cpu = chip if chip is not None else 0.5 + 2 * pct if atom else (20 + 60 * pct if tower else 2 + 28 * pct)
    board = 20 if tower else 2 if atom else 3.5
    disks = sum((0.8 if d.get("sleep") else 5) if d.get("kind") == "HDD" else 0.1 if d.get("kind") == "eMMC" else 0.6
                for d in r.get("disks", []))
    measured = (chip or 0) + sum(g["watts"] for g in gpu)
    total = cpu + sum(g["watts"] for g in gpu) + board + disks
    return round(total / 0.88, 1), round(measured, 1) if chip is not None or gpu else None


def icon(d):
    v = str(d.get("icon") or "")
    return v if re.fullmatch(r"[a-z]{2,10}", v) else None


def norm_mac(m):
    h = re.sub(r"[^0-9a-f]", "", str(m).lower())
    return ":".join(h[i:i + 2] for i in range(0, 12, 2)) if len(h) == 12 else ""


# ------------------------------------------------------------------ réseau local
def run(cmd, timeout=10):
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return ""


def arp_table():
    """{mac: ip}, d'après la table de voisinage du système."""
    out = {}
    if WINDOWS:
        rows = re.findall(r"(\d+\.\d+\.\d+\.\d+)\s+((?:[0-9a-f]{2}-){5}[0-9a-f]{2})", run(["arp", "-a"]))
    else:
        rows = re.findall(r"^(\d+\.\d+\.\d+\.\d+) .*?lladdr ([0-9a-f:]{17})(?! .*FAILED)",
                          run(["ip", "-4", "neigh"]), re.M)
    for ip, mac in rows:
        mac = norm_mac(mac)
        if mac and not int(mac[:2], 16) & 1:       # ignore multicast / broadcast
            out[mac] = ip
    return out


def lan_ip(target):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((target, 9))
        return s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()


def sweep(my_ip, skip):
    """Fait remplir la table ARP. Les machines éteintes connues sont ignorées pour ne pas les réveiller."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setblocking(False)
    for host in ipaddress.ip_network(my_ip + "/24", strict=False).hosts():
        if str(host) not in skip:
            try:
                s.sendto(b"", (str(host), 9))
            except OSError:
                pass
            time.sleep(0.004)
    s.close()


def load_vendors():
    out = {}
    for p in ("/usr/share/ieee-data/oui.txt", "/var/lib/ieee-data/oui.txt"):
        if os.path.exists(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                for line in f:
                    m = re.match(r"([0-9A-F]{6})\s+\(base 16\)\s+(.+)", line)
                    if m:
                        out[m[1].lower()] = m[2].strip()
            break
    return out


# ------------------------------------------------------------------ état
class Monitor:
    def __init__(self, cfg):
        self.cfg, self.lock = cfg, threading.RLock()
        self.db = sqlite3.connect(DATA / "ylab.db", check_same_thread=False)
        self.db.executescript("""
            PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;
            CREATE TABLE IF NOT EXISTS devices(mac TEXT PRIMARY KEY, name TEXT, ip TEXT, host TEXT, port TEXT,
              wired INT DEFAULT 0, first REAL, last REAL, acked INT DEFAULT 0);
            CREATE TABLE IF NOT EXISTS machines(id TEXT PRIMARY KEY, last REAL, report TEXT);
            CREATE TABLE IF NOT EXISTS samples(id TEXT, ts REAL, cpu REAL, mem REAL, temp REAL, watts REAL);
            CREATE INDEX IF NOT EXISTS samples_i ON samples(id, ts);
            CREATE TABLE IF NOT EXISTS events(ts REAL, kind TEXT, mac TEXT, text TEXT);
            CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, expires REAL);
            CREATE TABLE IF NOT EXISTS energy(day TEXT, id TEXT, wh REAL, PRIMARY KEY(day, id));
            CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);""")
        self.db.row_factory = sqlite3.Row
        have = [r["name"] for r in self.db.execute("PRAGMA table_info(devices)")]
        for col, typ in (("icon", "TEXT"), ("watts", "REAL")):
            if col not in have:
                self.db.execute(f"ALTER TABLE devices ADD COLUMN {col} {typ}")
        self.price = float(self.kv("price") or PRICE)
        self.switch_watts = float(self.kv("switch_watts") or SWITCH_WATTS)
        self.wh, self.energy_at, self.energy_saved = {}, time.time(), time.time()     # énergie pas encore écrite
        self.devices = {r["mac"]: dict(r) for r in self.db.execute("SELECT * FROM devices")}
        self.machines = {r["id"]: {"last": r["last"], "report": json.loads(r["report"]), "online": False}
                         for r in self.db.execute("SELECT * FROM machines")}
        self.port_meta = json.loads(self.kv("ports") or "{}")     # nom donné à un port sans appareil identifié
        self.notify_uplink = self.kv("notify_uplink") == "1"
        self.switch, self.switch_error, self.switch_seen = None, "", 0
        self.has_switch = bool(cfg["switch"]["password"])
        if not self.has_switch:
            self.switch_error = "mot de passe du switch non configuré"
        self.present = {}            # mac -> port actuel (None = vu par le réseau seulement)
        self.links, self.last_on_port = {}, {}
        self.arp = {}
        self.clients, self.dirty = set(), threading.Event()
        self.wake = threading.Event()
        self.vendors = load_vendors()
        self.sweeps, self.last_sweep = {}, 0
        self.deck_live = 0
        self.my_ip = lan_ip(cfg["switch"]["ip"]) or "localhost"

    def kv(self, k, v=None):
        if v is None:
            r = self.db.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
            return r["v"] if r else None
        self.db.execute("REPLACE INTO kv VALUES(?,?)", (k, v))
        self.db.commit()

    def interval(self):
        return LIVE if self.clients or time.time() - self.deck_live < 15 else IDLE

    def event(self, kind, text, mac=""):
        self.db.execute("INSERT INTO events VALUES(?,?,?,?)", (time.time(), kind, mac, text))
        print(f"[{kind}] {text}", flush=True)

    def save_device(self, d):
        self.db.execute("REPLACE INTO devices(mac,name,ip,host,port,wired,first,last,acked,icon,watts) VALUES"
                        "(:mac,:name,:ip,:host,:port,:wired,:first,:last,:acked,:icon,:watts)", d)

    def machine_of(self, mac):
        return next((i for i, m in self.machines.items() if mac in m["report"].get("macs", [])), None)

    def label(self, mac):
        d, mid = self.devices.get(mac, {}), self.machine_of(mac)
        if d.get("name"):
            return d["name"]
        if mid:
            r = self.machines[mid]["report"]
            return r.get("product") or r.get("host") or mac
        return d.get("host") or self.vendor(mac) or mac

    def vendor(self, mac):
        return "" if int(mac[:2], 16) & 2 else self.vendors.get(mac.replace(":", "")[:6], "")

    # -- détection
    def observe(self, seen, switch_ok):
        """seen : {mac: port ou None}. Compare avec l'état précédent et crée les événements."""
        now = time.time()
        baseline = self.kv("baseline") is None
        uplinks = {p["port"] for p in self.switch["ports"] if p["uplink"]} if switch_ok else set()
        for mac, port in seen.items():
            wired = port is not None and port not in uplinks
            d = self.devices.get(mac)
            new = d is None
            if new:
                d = {"mac": mac, "name": None, "ip": self.arp.get(mac), "host": None, "port": port,
                     "wired": 0, "first": now, "last": now, "acked": 1, "icon": None, "watts": None}
                self.devices[mac] = d
            changed = new or port != d["port"]
            # Pop-up : première fois que cet appareil est branché au switch.
            popup = (wired and not d["wired"]) or (new and (self.notify_uplink or not self.has_switch))
            if popup and not baseline:
                d["acked"] = 0
                self.event("new", f"Nouvel appareil : {self.label(mac)}" + (f", port {port}" if wired else ""), mac)
            elif wired and not baseline and mac not in self.present:
                self.event("plug", f"{self.label(mac)} est de retour sur le port {port}", mac)
            elif wired and self.present.get(mac) not in (None, port) and not baseline:
                self.event("plug", f"{self.label(mac)} est passé sur le port {port}", mac)
            if wired:
                d["wired"] = 1
                self.last_on_port[port] = mac
            if port is not None:
                d["port"] = port
            if changed or now - d["last"] > 300:
                d["last"] = now
                self.save_device(d)
            d["last"] = now
        for mac, port in list(self.present.items()):
            if mac not in seen and port is not None and port not in uplinks and not baseline:
                self.event("unplug", f"{self.label(mac)} n'est plus vu sur le port {port}", mac)
        self.present = dict(seen)
        if baseline and seen:
            self.kv("baseline", "1")
            self.event("info", f"Premier relevé : {len(seen)} appareil(s) enregistré(s)")
        self.db.commit()

    def poll_loop(self):
        client, bad = None, False
        retry_at = 0
        while True:
            t0, ok = time.time(), False
            sw = self.cfg["switch"]
            if self.has_switch and not bad and t0 >= retry_at:
                try:
                    client = client or TendaSwitch(sw["ip"], sw["password"])
                    data = client.read()
                    ok = True
                except BadPassword as e:
                    # On n'insiste pas : le switch se verrouille après plusieurs échecs.
                    bad = True
                    data, self.switch_error = None, f"{e}. Relance « setup » sur le serveur"
                except (ConnectionError, KeyError, TypeError, AttributeError) as e:
                    data, client = None, None
                    self.switch_error, retry_at = str(e), time.time() + 20
            arp = arp_table()
            with self.lock:
                self.arp = arp
                for mac, ip in arp.items():
                    d = self.devices.get(mac)
                    if d and d["ip"] != ip:
                        d["ip"] = ip
                        self.save_device(d)
                if ok:
                    self.switch, self.switch_error, self.switch_seen = data, "", time.time()
                    self.port_changes(data["ports"])
                    seen = {e["mac"]: e["port"] for e in data["macs"] if e["mac"] and e["mac"] != data["mac"]}
                    # La table MAC oublie un appareil muet après 5 min : on le garde si son lien tient
                    # et que son agent répond ou que le débit du lien n'est pas celui de la veille.
                    up = {p["port"]: p for p in data["ports"] if p["up"]}
                    for mac, port in self.present.items():
                        if mac not in seen and port in up and not up[port]["uplink"] \
                                and up[port]["mbps"] >= 100 and self.links_since.get(port, 0) < self.devices[mac]["last"]:
                            seen[mac] = port
                    self.observe(seen, True)
                elif not self.has_switch:
                    self.observe({m: None for m in arp}, False)
                self.offline_check()
                self.energy_tick()
            self.resolve()
            self.dirty.set()
            self.wake.wait(max(1, self.interval() - (time.time() - t0)))
            self.wake.clear()

    links_since = {}

    def port_changes(self, ports):
        for p in ports:
            state = (p["up"], p["mbps"])
            old = self.links.get(p["port"])
            if old != state:
                self.links_since[p["port"]] = time.time()
                if old is not None and not p["uplink"] and old[0] != p["up"]:
                    self.event("link", f"Port {p['port']} : câble " + ("branché" if p["up"] else "débranché ou appareil coupé"))
                if not p["up"]:
                    self.last_on_port.pop(p["port"], None)
            self.links[p["port"]] = state

    def offline_check(self):
        for mid, m in self.machines.items():
            online = time.time() - m["last"] < IDLE * 3
            if m["online"] and not online:
                self.event("down", f"{self.label(mid)} ne répond plus (éteint ou agent arrêté)", mid)
            m["online"] = online

    # -- électricité
    def power(self):
        """Puissance de chaque appareil allumé : saisie par l'utilisateur, sinon estimée."""
        items = {}
        if self.has_switch and time.time() - self.switch_seen < 90:
            items["switch"] = {"w": self.switch_watts, "kind": "saisie" if self.kv("switch_watts") else "estimation"}
        for mid, m in self.machines.items():
            if m["online"]:
                w, chip = estimate_watts(m["report"])
                items[mid] = {"w": w, "kind": "estimation", "chip": chip}
        for mac, d in self.devices.items():
            mid = self.machine_of(mac) or mac
            if d.get("watts") is not None and (mac in self.present or mid in items):
                items[mid] = {**items.get(mid, {}), "w": d["watts"], "kind": "saisie"}
        return items

    def energy_tick(self):
        now, day = time.time(), time.strftime("%Y-%m-%d")
        hours = min(max(now - self.energy_at, 0), 60) / 3600      # serveur en pause : on n'invente pas
        self.energy_at, items = now, self.power()
        for i, p in items.items():
            self.wh[day, i] = self.wh.get((day, i), 0) + p["w"] * hours
        if now - self.energy_saved > 60:
            self.energy_saved = now
            for (d, i), wh in self.wh.items():
                self.db.execute("INSERT INTO energy VALUES(?,?,?) ON CONFLICT(day,id) DO UPDATE SET wh=wh+excluded.wh", (d, i, wh))
            self.wh = {}
            if items:
                self.db.execute("INSERT INTO samples VALUES('total',?,NULL,NULL,NULL,?)", (now, sum(p["w"] for p in items.values())))

    def energy(self):
        def total(prefix):
            r = self.db.execute("SELECT SUM(wh) FROM energy WHERE day LIKE ?", (prefix + "%",)).fetchone()[0] or 0
            return r + sum(v for (d, _), v in self.wh.items() if d.startswith(prefix))
        items = self.power()
        return {"total": sum(p["w"] for p in items.values()), "items": items, "price": self.price,
                "defaultPrice": self.price == PRICE, "switchWatts": self.switch_watts,
                "today": total(time.strftime("%Y-%m-%d")), "month": total(time.strftime("%Y-%m"))}

    def resolve(self):
        """Complète IP et nom des appareils. Balayage ARP espacé : 3 essais rapprochés, puis toutes les 10 min."""
        with self.lock:
            missing = [m for m in self.present if not self.devices[m]["ip"]]
            tries = min([self.sweeps.get(m, 0) for m in missing], default=99)
            gap = 5 if tries < 3 else 600
            asleep = {self.devices[i]["ip"] for i, m in self.machines.items()
                      if not m["online"] and i in self.devices}
            due = (missing or not self.has_switch) and time.time() - self.last_sweep > gap
            named = [(m, d["ip"]) for m, d in self.devices.items()
                     if m in self.present and d["ip"] and d["host"] is None]
        if due:
            self.last_sweep = time.time()
            for m in missing:
                self.sweeps[m] = self.sweeps.get(m, 0) + 1
            me = lan_ip(self.cfg["switch"]["ip"])
            if me and ipaddress.ip_address(me).is_private:
                threading.Thread(target=sweep, args=(me, asleep), daemon=True).start()
        for mac, ip in named[:4]:
            try:
                host = socket.gethostbyaddr(ip)[0].split(".")[0]
            except OSError:
                host = ""
            with self.lock:
                d = self.devices.get(mac)
                if d:
                    d["host"] = "" if host.isdigit() else host
                    self.save_device(d)
                    self.db.commit()

    # -- agents
    def push(self, r):
        macs = [m for m in map(norm_mac, r.get("macs", [])) if m]
        if not macs:
            raise ValueError("aucune adresse MAC")
        r["macs"], mid, now = macs, macs[0], time.time()
        with self.lock:
            m = self.machines.setdefault(mid, {"last": 0, "report": r, "online": False, "saved": 0})
            m["report"] = r
            if not m["online"]:
                self.event("up", f"{self.label(mid)} est en ligne", mid)
            m.update(last=now, online=True)
            d = self.devices.get(mid)
            if d and r.get("ip") and d["ip"] != r["ip"]:      # le serveur ne se voit pas lui-même dans la table ARP
                d["ip"] = str(r["ip"])
                self.save_device(d)
            temps = [t["c"] for t in r.get("temps", []) if isinstance(t.get("c"), (int, float))]
            mem = r.get("mem", {})
            self.db.execute("INSERT INTO samples VALUES(?,?,?,?,?,?)", (
                mid, now, r.get("cpu", {}).get("pct"),
                100 * mem["used"] / mem["total"] if mem.get("total") else None,
                max(temps, default=None), r.get("watts")))
            if now - m.get("saved", 0) > 60:
                m["saved"] = now
                self.db.execute("REPLACE INTO machines VALUES(?,?,?)", (mid, now, json.dumps(r)))
                self.db.execute("DELETE FROM samples WHERE ts<?", (now - HISTORY_DAYS * 86400,))
                self.db.execute("DELETE FROM events WHERE ts<?", (now - 90 * 86400,))
                self.db.commit()
        self.dirty.set()
        return {"interval": self.interval()}

    def history(self, mid, seconds):
        seconds = min(max(seconds, 600), HISTORY_DAYS * 86400)
        step = max(3, seconds / 240)
        with self.lock:
            rows = self.db.execute(
                "SELECT CAST(ts/? AS INT)*? AS t, AVG(cpu) cpu, AVG(mem) mem, MAX(temp) temp, AVG(watts) watts "
                "FROM samples WHERE id=? AND ts>? GROUP BY 1 ORDER BY 1",
                (step, step, mid, time.time() - seconds)).fetchall()
        return {"step": step, "now": time.time(), "rows": [
            [round(r["t"])] + [None if r[k] is None else round(r[k], 1) for k in ("cpu", "mem", "temp", "watts")]
            for r in rows]}

    def state(self):
        with self.lock:
            devs = []
            for mac, d in self.devices.items():
                mid = self.machine_of(mac)
                if mid and mid != mac:
                    continue        # carte secondaire d'une machine déjà listée
                devs.append({**d, "label": self.label(mac), "vendor": self.vendor(mac),
                             "random": bool(int(mac[:2], 16) & 2), "machine": mid,
                             "present": mac in self.present or bool(mid and self.machines[mid]["online"]),
                             "port": self.present.get(mac) if mac in self.present else None,
                             "lastPort": d["port"]})
            known = {d["mac"] for d in devs}
            for mid in self.machines:
                if mid not in known:      # agent vu avant le switch
                    m = self.machines[mid]
                    port = next((self.present[x] for x in m["report"]["macs"] if x in self.present), None)
                    devs.append({"mac": mid, "name": None, "label": self.label(mid), "ip": m["report"].get("ip"),
                                 "host": m["report"].get("host"), "vendor": self.vendor(mid), "random": False,
                                 "machine": mid, "present": m["online"], "port": port, "lastPort": None,
                                 "wired": 0, "acked": 1, "icon": None, "watts": None, "first": m["last"], "last": m["last"]})
            ev = [dict(r) for r in self.db.execute("SELECT * FROM events ORDER BY ts DESC LIMIT 40")]
            return {"now": time.time(), "switch": self.switch, "switchError": self.switch_error,
                    "switchSeen": self.switch_seen, "switchIp": self.cfg["switch"]["ip"],
                    "lastOnPort": self.last_on_port, "portMeta": self.port_meta, "devices": devs, "events": ev,
                    "machines": {i: {"last": m["last"], "online": m["online"], "report": m["report"]}
                                 for i, m in self.machines.items()},
                    "notifyUplink": self.notify_uplink, "power": self.energy(),
                    "url": f"http://{self.my_ip}:{self.cfg['port']}", "token": self.cfg["token"]}

    def deck(self):
        """Résumé compact pour le Stream Deck : totaux, ports, machines et leurs composants."""
        with self.lock:
            sw, machines, ports = self.switch, [], []
            power = self.energy()
            for mid, m in self.machines.items():
                r, on = m["report"], m["online"]
                fu, ft = sum(f["used"] for f in r.get("fs", [])), sum(f["total"] for f in r.get("fs", []))
                port = self.present.get(mid) or (self.devices.get(mid) or {}).get("port")
                machines.append({
                    "name": self.label(mid), "online": on, "port": port, "last": m["last"],
                    "cpu": round(r["cpu"].get("pct") or 0), "threads": len(r["cpu"].get("cores", [])),
                    "ramUsed": r["mem"]["used"], "ramTotal": r["mem"]["total"], "diskUsed": fu, "diskTotal": ft,
                    "diskSize": sum(d["size"] for d in r.get("disks", [])), "disks": len(r.get("disks", [])),
                    "watts": power["items"].get(mid, {}).get("w"), "parts": parts(r)})
            machines.sort(key=lambda x: (not x["online"], x["name"].lower()))
            for p in (sw or {}).get("ports", []):
                here = [x for x, q in self.present.items() if q == p["port"] and (self.machine_of(x) or x) == x]
                last, meta = self.last_on_port.get(p["port"]), (self.port_meta.get(p["port"]) or {}).get("name")
                name = (meta or "Box") if p["uplink"] else self.label(here[0]) if here and (self.devices[here[0]]["name"] or not meta) \
                    else self.label(last) if p["up"] and last in self.devices else meta or ("En veille ?" if p["up"] else "Libre")
                ports.append({"port": p["port"], "up": p["up"], "mbps": p["mbps"], "name": name,
                              "awake": bool(here) or p["uplink"], "down": p["to_kbps"], "sent": p["from_kbps"]})
            new = [{"id": x, "label": self.label(x), "port": self.present.get(x),
                    "hint": (self.port_meta.get(self.present.get(x)) or {}).get("name", "")}
                   for x, d in self.devices.items() if not d["acked"]]
            return {"now": time.time(), "switchError": self.switch_error, "model": (sw or {}).get("model", "Switch"),
                    "ports": ports, "machines": machines, "new": new,
                    "power": {"watts": power["total"], "todayWh": power["today"], "monthWh": power["month"], "price": power["price"]}}

    def broadcast_loop(self):
        while True:
            self.dirty.wait()
            self.dirty.clear()
            if self.clients:
                msg = json.dumps(self.state()).encode()
                for q in list(self.clients):
                    try:
                        q.put_nowait(msg)
                    except queue.Full:
                        pass
            time.sleep(1)


def parts(r):
    """Température par composant : [nom, °C ou None, en veille, seuil élevé, seuil critique]."""
    def hottest(test):
        return max((t["c"] for t in r.get("temps", []) if not t.get("disk") and test(t["comp"])), default=None)
    out = [["CPU", hottest(lambda c: re.search("processeur|ryzen|intel|cpu|core", c, re.I)), False, 75, 90],
           ["RAM", hottest(lambda c: c == "RAM"), False, 75, 90]]
    out += [["GPU", g.get("c"), False, 75, 90] for g in r.get("gpu", [])]
    count = {}
    for d in r.get("disks", []):
        kind = d.get("kind") or "Disque"
        count[kind] = count.get(kind, 0) + 1
        hi, crit = (65, 75) if kind == "NVMe" else (50, 60)
        out.append([f"{kind} {count[kind]}", d.get("c"), bool(d.get("sleep")), hi, crit])
    return out


# ------------------------------------------------------------------ HTTP
class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60
    mon: Monitor = None
    fails = {}

    def log_message(self, *a):
        pass

    def reply(self, code, body=b"", ctype="application/json", headers=()):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if "text" in ctype or "json" in ctype else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def body(self, limit=1_000_000):
        n = int(self.headers.get("Content-Length") or 0)
        if n > limit:
            self.close_connection = True
            raise ValueError("requête trop grosse")
        raw = self.rfile.read(n)
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            raise ValueError("JSON attendu")      # bloque aussi les formulaires d'autres sites
        d = json.loads(raw)
        if not isinstance(d, dict):
            raise ValueError("objet JSON attendu")
        return d

    def session(self):
        m = re.search(r"ylab=([0-9a-f]{64})", self.headers.get("Cookie") or "")
        if not m:
            return False
        with self.mon.lock:
            r = self.mon.db.execute("SELECT 1 FROM sessions WHERE id=? AND expires>?",
                                    (hashlib.sha256(m[1].encode()).hexdigest(), time.time())).fetchone()
        return bool(r)

    def static(self, name, ctype):
        self.reply(200, (HERE / name).read_bytes(), ctype)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        files = {"/": ("web/index.html", "text/html"), "/agent.py": ("agent.py", "text/plain"),
                 "/agent.ps1": ("agent.ps1", "text/plain"), "/install.sh": ("install-agent.sh", "text/plain"),
                 "/install.ps1": ("install-agent.ps1", "text/plain")}
        try:
            if path in files:
                return self.static(*files[path])
            if path == "/favicon.ico":
                return self.reply(204)
            if path == "/rubik.woff2":
                return self.static("web/rubik.woff2", "font/woff2")
            if path == "/api/deck":
                if not self.token_ok("deck_token"):
                    return self.reply(403, {"error": "jeton invalide"})
                if "live=1" in query:
                    if time.time() - self.mon.deck_live > 15:
                        self.mon.wake.set()
                    self.mon.deck_live = time.time()
                return self.reply(200, self.mon.deck())
            if not self.session():
                return self.reply(401, {"error": "connexion requise"})
            if path == "/api/events":
                return self.stream()
            if path == "/api/history":
                q = dict(x.split("=", 1) for x in query.split("&") if "=" in x)
                return self.reply(200, self.mon.history("total" if q.get("id") == "total" else norm_mac(q.get("id", "").replace("%3A", ":")),
                                                        int(q.get("s", 3600))))
            self.reply(404, {"error": "inconnu"})
        except ValueError as e:
            self.reply(400, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            self.close_connection = True

    def stream(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        q = queue.Queue(2)
        self.mon.clients.add(q)
        self.mon.wake.set()             # passe tout de suite en mode direct
        try:
            msg = json.dumps(self.mon.state()).encode()
            while True:
                self.wfile.write(b"data: " + msg + b"\n\n")
                self.wfile.flush()
                try:
                    msg = q.get(timeout=20)
                except queue.Empty:
                    msg = json.dumps(self.mon.state()).encode()
        except OSError:
            pass
        finally:
            self.mon.clients.discard(q)

    def do_POST(self):
        mon, path = self.mon, self.path
        try:
            d = self.body()
            if path == "/api/push":
                if not self.token_ok("token"):
                    return self.reply(403, {"error": "jeton invalide"})
                return self.reply(200, mon.push(d))
            if path == "/api/login":
                return self.login(str(d.get("password", "")))
            if path == "/api/deck/login":
                return self.login(str(d.get("password", "")), deck=True)
            deck = path == "/api/deck/device" and self.token_ok("deck_token")
            if deck:
                path = "/api/device"
            if not deck and not self.session():
                return self.reply(401, {"error": "connexion requise"})
            with mon.lock:
                if path == "/api/settings":
                    if "notifyUplink" in d:
                        mon.notify_uplink = bool(d["notifyUplink"])
                        mon.kv("notify_uplink", "1" if mon.notify_uplink else "0")
                    if "price" in d:
                        mon.price = bounded(d["price"], 5) or PRICE
                        mon.kv("price", str(mon.price))
                    if "switchWatts" in d:
                        w = bounded(d["switchWatts"], 5000)
                        mon.switch_watts = SWITCH_WATTS if w is None else w
                        mon.kv("switch_watts", "" if w is None else str(w))
                elif path == "/api/port":
                    port = str(d["port"])
                    if port not in {p["port"] for p in (mon.switch or {}).get("ports", [])}:
                        return self.reply(404, {"error": "port inconnu"})
                    mon.port_meta[port] = {"name": str(d.get("name") or "").strip()[:40], "icon": icon(d)}
                    mon.kv("ports", json.dumps(mon.port_meta))
                else:
                    mac = norm_mac(d.get("mac", ""))
                    dev = mon.devices.get(mac)
                    if not dev and mac in mon.machines and path == "/api/device":
                        rep, t = mon.machines[mac]["report"], mon.machines[mac]["last"]
                        dev = mon.devices[mac] = {"mac": mac, "name": None, "ip": rep.get("ip"), "host": None, "port": None,
                                                  "wired": 0, "first": t, "last": t, "acked": 1, "icon": None, "watts": None}
                    if path == "/api/forget":
                        mac = norm_mac(d.get("mac", ""))
                        mon.devices.pop(mac, None)
                        mon.machines.pop(mac, None)
                        mon.present.pop(mac, None)
                        for t, c in (("devices", "mac"), ("machines", "id"), ("samples", "id")):
                            mon.db.execute(f"DELETE FROM {t} WHERE {c}=?", (mac,))
                    elif path == "/api/device" and dev:
                        if "name" in d:
                            dev["name"] = str(d["name"] or "").strip()[:40] or None
                        if "icon" in d:
                            dev["icon"] = icon(d)
                        if "watts" in d:
                            dev["watts"] = bounded(d["watts"], 5000)
                        if dev["name"]:
                            port = mon.present.get(mac)
                            if dev["wired"] and mon.port_meta.pop(port, None):
                                mon.kv("ports", json.dumps(mon.port_meta))     # le nom provisoire a servi
                        dev["acked"] = 1
                        mon.save_device(dev)
                    else:
                        return self.reply(404, {"error": "appareil inconnu"})
                    mon.db.commit()
            mon.dirty.set()
            self.reply(200, {"ok": True})
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            self.reply(400, {"error": str(e)})

    def token_ok(self, which):
        return hmac.compare_digest((self.headers.get("X-Token") or "").encode(), self.mon.cfg[which].encode())

    def login(self, pw, deck=False):
        ip = self.client_address[0]
        n, t = self.fails.get(ip, (0, 0))
        if n >= 5 and time.time() - t < 60:
            return self.reply(429, {"error": "Trop d'essais. Attends une minute."})
        if not check_password(pw, self.mon.cfg["ui_password"]):
            self.fails[ip] = (n + 1 if time.time() - t < 60 else 1, time.time())
            return self.reply(401, {"error": "Mot de passe incorrect."})
        self.fails.pop(ip, None)
        if deck:
            return self.reply(200, {"token": self.mon.cfg["deck_token"]})
        sid = secrets.token_hex(32)
        with self.mon.lock:
            self.mon.db.execute("DELETE FROM sessions WHERE expires<?", (time.time(),))
            self.mon.db.execute("INSERT INTO sessions VALUES(?,?)",
                                (hashlib.sha256(sid.encode()).hexdigest(), time.time() + 30 * 86400))
            self.mon.db.commit()
        self.reply(200, {"ok": True}, headers=[
            ("Set-Cookie", f"ylab={sid}; Path=/; HttpOnly; SameSite=Strict; Max-Age={30 * 86400}")])


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], OSError):
            super().handle_error(request, client_address)


def main():
    sys.stdout.reconfigure(errors="replace")       # vieilles consoles Windows
    if sys.argv[1:] == ["setup"]:
        return setup()
    cfg = load_config()
    if not cfg.get("ui_password"):
        sys.exit("Lance d'abord : python3 server.py setup")
    Handler.mon = mon = Monitor(cfg)
    for f in (mon.poll_loop, mon.broadcast_loop):
        threading.Thread(target=guard, args=(f,), daemon=True).start()
    print(f"Y-LAB Monitor : http://{lan_ip(cfg['switch']['ip']) or 'localhost'}:{cfg['port']}", flush=True)
    try:
        Server(("0.0.0.0", cfg["port"]), Handler).serve_forever()
    except KeyboardInterrupt:
        pass


def guard(f):
    while True:
        try:
            f()
        except Exception as e:
            print(f"erreur dans {f.__name__} : {type(e).__name__} {e}", file=sys.stderr, flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
