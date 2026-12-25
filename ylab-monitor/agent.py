#!/usr/bin/env python3
"""Agent Y-LAB pour Linux : lit le matériel et l'envoie au dashboard. Aucune dépendance.
Usage : agent.py http://SERVEUR:8099 JETON   (ou « agent.py --print » pour voir les mesures)"""
import glob, json, os, re, shutil, subprocess, sys, time, urllib.request


def rd(p, d=""):
    try:
        with open(p, errors="replace") as f:
            return f.read().strip()
    except OSError:
        return d


def run(*cmd, timeout=15):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def cached(ttl):
    def deco(f):
        box = {"t": -1e9, "v": None}

        def w():
            if time.monotonic() - box["t"] > ttl:
                box["v"], box["t"] = f(), time.monotonic()
            return box["v"]
        return w
    return deco


@cached(3600)
def identity():
    m = re.search(r"model name\s*:\s*(.+)", rd("/proc/cpuinfo"))
    o = re.search(r'PRETTY_NAME="?([^"\n]+)', rd("/etc/os-release"))
    prod, vend = rd("/sys/class/dmi/id/product_name"), rd("/sys/class/dmi/id/sys_vendor")
    if "lenovo" in vend.lower():        # Lenovo met le nom lisible dans product_version
        prod = "Lenovo " + (rd("/sys/class/dmi/id/product_version") or prod)
    if re.search(r"to be filled|system product|default string|^$", prod, re.I):
        prod = ""
    return {"host": os.uname().nodename, "os": o[1] if o else "Linux", "kernel": os.uname().release,
            "product": prod, "cpu_model": re.sub(r"\((R|TM)\)|CPU|@.*", "", m[1]).strip() if m else ""}


def default_iface():
    for line in rd("/proc/net/route").splitlines()[1:]:
        f = line.split()
        if f[1] == "00000000" and f[2] != "00000000":
            return f[0]
    return ""


def physical():
    return [os.path.basename(p) for p in sorted(glob.glob("/sys/class/net/*"))
            if os.path.exists(p + "/device") and not os.path.exists(p + "/wireless")]


def net():
    """La 1re MAC identifie la machine : c'est celle que le switch voit."""
    dflt, phys = default_iface(), physical()
    order = sorted(set(phys + ([dflt] if dflt else [])), key=lambda i: (i != dflt, i not in phys, i))
    macs = []
    for i in order:
        m = rd(f"/sys/class/net/{i}/address")
        if re.fullmatch(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", m) and m != "00:00:00:00:00:00" and m not in macs:
            macs.append(m)
    # Derrière un pont (Proxmox), le débit du lien se lit sur la carte physique.
    card = dflt if dflt in phys else next((i for i in phys if rd(f"/sys/class/net/{i}/carrier") == "1"), dflt)
    st = f"/sys/class/net/{card}/statistics/"
    sp = rd(f"/sys/class/net/{card}/speed")
    ip = re.search(r"inet (\S+?)/", run("ip", "-4", "-o", "addr", "show", "dev", dflt)) if dflt else None
    return macs, ip[1] if ip else "", {"iface": card, "mbps": int(sp) if sp.isdigit() else 0,
                                       "rx": int(rd(st + "rx_bytes") or 0), "tx": int(rd(st + "tx_bytes") or 0)}


def cpu_ticks():
    out = []
    for line in rd("/proc/stat").splitlines():
        if line.startswith("cpu"):
            v = [int(x) for x in line.split()[1:9]]
            out.append((sum(v), v[3] + v[4]))
    return out


def memory():
    m = {k: int(v) * 1024 for k, v in re.findall(r"^(\w+):\s+(\d+) kB", rd("/proc/meminfo"), re.M)}
    return {"total": m["MemTotal"], "used": m["MemTotal"] - m.get("MemAvailable", m["MemFree"]),
            "swap_total": m.get("SwapTotal", 0), "swap_used": m.get("SwapTotal", 0) - m.get("SwapFree", 0)}


CHIPS = {"coretemp": "Processeur", "k10temp": "Processeur", "zenpower": "Processeur", "acpitz": "Carte mère",
         "nvme": "SSD NVMe", "drivetemp": "Disque", "amdgpu": "Carte graphique", "radeon": "Carte graphique",
         "iwlwifi_1": "Carte Wi-Fi", "nouveau": "Carte graphique", "pch_skylake": "Chipset",
         "jc42": "RAM", "spd5118": "RAM", "soc_dts0": "Processeur", "soc_dts1": "Processeur"}


def temps_fans():
    temps, fans = [], []
    for h in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        chip = rd(h + "/name")
        comp = CHIPS.get(chip, "Chipset" if chip.startswith("pch") else "Carte Wi-Fi" if "wifi" in chip else chip)
        disk = ""
        if chip in ("drivetemp", "nvme"):
            d = glob.glob(h + "/device/block/*") or glob.glob(h + "/device/nvme*n*")
            disk = os.path.basename(d[0]) if d else ""
        for p in sorted(glob.glob(h + "/temp*_input")):
            try:
                c = int(rd(p)) / 1000
            except ValueError:
                continue
            if 0 < c < 130:
                temps.append({"comp": comp, "name": rd(p.replace("_input", "_label")) or disk, "c": round(c, 1), "disk": disk})
        for p in sorted(glob.glob(h + "/fan*_input")):
            v = rd(p)
            if v.isdigit():
                fans.append({"name": rd(p.replace("_input", "_label")) or f"{comp} {os.path.basename(p)[:4]}", "rpm": int(v)})
    if not any(t["comp"] == "Processeur" for t in temps):       # Atom et autres sans coretemp
        for z in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
            typ, v = rd(z + "/type"), rd(z + "/temp")
            if v.lstrip("-").isdigit() and 0 < int(v) / 1000 < 130 and re.search("cpu|pkg|soc|dts", typ, re.I):
                temps.append({"comp": "Processeur", "name": typ, "c": round(int(v) / 1000, 1), "disk": ""})
    return temps, fans


@cached(300)
def smart_temps():
    """Disques USB (DAS) : SMART. « -n standby » laisse dormir un disque à l'arrêt."""
    out = {}        # {disque: (température ou None, en veille)}
    if shutil.which("smartctl") and os.geteuid() == 0:
        for p in glob.glob("/sys/block/sd*"):
            dev = os.path.basename(p)
            for args in ((), ("-d", "sat"), ("-d", "sat,12"), ("-d", "usbjmicron")):
                txt = run("smartctl", "-n", "standby", "-A", "-j", *args, "/dev/" + dev)
                try:
                    c = json.loads(txt).get("temperature", {}).get("current")
                except ValueError:
                    c = None
                if c or re.search(r"in standby mode", txt, re.I):
                    out[dev] = (c, not c)
                    break
    return out


@cached(60)
def block_devices():
    out = []
    for p in sorted(glob.glob("/sys/block/*")):
        n = os.path.basename(p)
        if re.match(r"(loop|ram|zram|dm-|md|sr|zd|nbd|fd)", n) or re.search(r"boot\d|rpmb", n):
            continue
        size = int(rd(p + "/size") or 0) * 512
        if size > 1e9:
            kind = "eMMC" if n.startswith("mmc") else "NVMe" if n.startswith("nvme") else \
                "HDD" if rd(p + "/queue/rotational") == "1" else "SSD"
            out.append({"dev": n, "model": rd(p + "/device/model") or rd(p + "/device/name") or n, "size": size,
                        "kind": kind, "usb": "/usb" in os.path.realpath(p)})
    return out


def filesystems():
    out, seen = [], set()
    for line in rd("/proc/mounts").splitlines():
        src, mnt, fs = line.split()[:3]
        if fs not in ("ext2", "ext3", "ext4", "btrfs", "xfs", "zfs", "f2fs", "ntfs", "ntfs3", "fuseblk", "exfat", "vfat") or src in seen:
            continue
        seen.add(src)
        mnt = mnt.replace("\\040", " ")
        try:
            s = os.statvfs(mnt)
        except OSError:
            continue
        total = s.f_blocks * s.f_frsize
        if total > 2e9:       # ignore /boot et l'EFI
            out.append({"mount": mnt, "fs": fs, "total": total, "used": total - s.f_bfree * s.f_frsize})
    return out


def gpu():
    if not shutil.which("nvidia-smi"):
        return []
    return parse_nvidia(run("nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw",
                            "--format=csv,noheader,nounits"))


def parse_nvidia(txt):
    out = []
    for line in txt.strip().splitlines():
        f = [x.strip() for x in line.split(",")]
        if len(f) == 6:
            v = [float(x) if re.fullmatch(r"[\d.]+", x) else None for x in f[1:]]
            out.append({"name": f[0], "pct": v[0], "mem_used": (v[1] or 0) * 2**20, "mem_total": (v[2] or 0) * 2**20,
                        "c": v[3], "watts": v[4]})
    return out


@cached(30)
def containers():
    try:
        return [{"name": c["name"], "status": c["status"], "type": "VM" if c.get("type") == "virtual-machine" else "conteneur",
                 "mem": ((c.get("state") or {}).get("memory") or {}).get("usage", 0)}
                for c in json.loads(run("incus", "list", "--all-projects", "-f", "json"))] if shutil.which("incus") else []
    except (ValueError, KeyError, TypeError):
        return []


def energy():
    v = rd("/sys/class/powercap/intel-rapl:0/energy_uj")
    return int(v) if v.isdigit() else None


class Sampler:
    def __init__(self):
        self.t, self.cpu, self.net, self.e = time.monotonic(), cpu_ticks(), net()[2], energy()

    def sample(self):
        t, cpu, (macs, ip, n), e = time.monotonic(), cpu_ticks(), net(), energy()
        dt = max(t - self.t, 0.1)
        pct = [round(100 * (1 - (b[1] - a[1]) / max(b[0] - a[0], 1)), 1) for a, b in zip(self.cpu, cpu)]
        pct = [min(100, max(0, p)) for p in pct]
        same = n["iface"] == self.net["iface"]
        temps, fans = temps_fans()
        disks = [dict(d) for d in block_devices()]
        have = {x["disk"]: x["c"] for x in reversed(temps) if x["disk"]}
        smart = smart_temps()
        for d in disks:
            c, d["sleep"] = smart.get(d["dev"], (None, False))
            d["c"] = have.get(d["dev"], c)
            if d["dev"] not in have and c:
                temps.append({"comp": "Disque", "name": d["model"], "c": c, "disk": d["dev"]})
        names = {d["dev"]: d["model"] for d in disks}
        for t in temps:
            if t["name"] == t["disk"] and t["disk"] in names:
                t["name"] = names[t["disk"]]
        g = gpu()
        temps += [{"comp": "Carte graphique", "name": x["name"], "c": x["c"], "disk": ""} for x in g if x["c"]]
        ident = dict(identity())
        model = ident.pop("cpu_model")
        r = {**ident, "agent": "linux", "macs": macs, "ip": ip, "uptime": float(rd("/proc/uptime", "0").split()[0]),
             "cpu": {"model": model, "pct": pct[0] if pct else 0, "cores": pct[1:], "load": [float(x) for x in rd("/proc/loadavg").split()[:3]]},
             "mem": memory(), "temps": temps, "fans": fans, "disks": disks, "fs": filesystems(), "gpu": g,
             "watts": round((e - self.e) / 1e6 / dt, 1) if e is not None and self.e is not None and e >= self.e else None,
             "net": {"iface": n["iface"], "mbps": n["mbps"],
                     "rx": max(0, n["rx"] - self.net["rx"]) / dt if same else 0, "tx": max(0, n["tx"] - self.net["tx"]) / dt if same else 0},
             "containers": containers()}
        self.t, self.cpu, self.net, self.e = t, cpu, n, e
        return r


def main():
    s = Sampler()
    if sys.argv[1:] == ["--print"]:
        time.sleep(1)
        return print(json.dumps(s.sample(), indent=1, ensure_ascii=False))
    url = (sys.argv[1] if len(sys.argv) > 1 else os.environ["YLAB_SERVER"]).rstrip("/") + "/api/push"
    token = sys.argv[2] if len(sys.argv) > 2 else os.environ["YLAB_TOKEN"]
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    wait, failed = 2, False
    while True:
        time.sleep(wait)
        try:
            req = urllib.request.Request(url, json.dumps(s.sample()).encode(),
                                         {"Content-Type": "application/json", "X-Token": token})
            with opener.open(req, timeout=10) as r:
                wait = min(max(json.load(r).get("interval", 15), 2), 60)
            if failed:
                print("dashboard de nouveau joignable", flush=True)
            failed = False
        except (OSError, ValueError) as e:
            if not failed:
                print(f"envoi impossible : {e}", flush=True)
            wait, failed = 15, True


if __name__ == "__main__":
    main()
