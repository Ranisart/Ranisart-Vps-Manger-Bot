# ============================================================
#  Ranisart VPS Manager — Made by Ranisart
#  bot.py — v5.0 FINAL (all 100+ audit bugs fixed)
# ============================================================

import asyncio
import os
import sys
import time
import json
import logging
import sqlite3
import secrets
import string
import subprocess
import shlex
import re
import shutil
import socket
import ipaddress
import urllib.parse
from datetime import datetime, timedelta
from pathlib import Path

import discord
from discord.ext import commands, tasks

# ===================== CONFIG =====================
BOT_NAME = os.getenv("BOT_NAME", "Ranisart VPS Manager")
BOT_VERSION = "5.0-FINAL"
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "")

BRAND_LOGO_URL = "https://cdn.discordapp.com/attachments/1584804226976981055/1584818301337600100/3a1b6e4665fcf58738d2eb386826eb4d.webp"
BRAND_NAME = "Ranisart VPS Manager"

FIRST_MAIN_ADMIN_ID = "1422824826963492957"
OWNER_IDS = {FIRST_MAIN_ADMIN_ID}

SECOND_MAIN_ADMIN_IDS = set()
_env_main_admin = os.getenv("MAIN_ADMIN_ID", "").strip()
if _env_main_admin:
    for _aid in _env_main_admin.split(","):
        _aid = _aid.strip()
        if _aid.isdigit() and _aid != FIRST_MAIN_ADMIN_ID:
            SECOND_MAIN_ADMIN_IDS.add(_aid)

main_admin_ids = set(OWNER_IDS) | set(SECOND_MAIN_ADMIN_IDS)
PROMOTER_IDS = set(OWNER_IDS) | set(SECOND_MAIN_ADMIN_IDS)

# ===================== CONSTANTS =====================
DATA_DIR = Path("/root")
VPS_DATA_FILE = DATA_DIR / "vps_data.json"
ADMIN_DATA_FILE = DATA_DIR / "admin_data.json"
MAIN_ADMINS_FILE = DATA_DIR / "main_admins.json"
NODES_FILE = DATA_DIR / "nodes.json"
DB_PATH = DATA_DIR / "ranisart_vps.db"
UPLOAD_DIR = Path("/tmp/ranisart_uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

DEFAULT_STORAGE_POOL = "default"
MAX_RAM_GB = 256
MAX_CPU = 64
MAX_DISK_GB = 2048
MIN_RAM_GB = 1
MIN_CPU = 1
MIN_DISK_GB = 1
MAX_VPS_PER_USER = 50
CREATE_COOLDOWN_SECONDS = 30
STATUS_INTERVAL_SECONDS = 60
IPTABLES_PERSIST_PATHS = ["/etc/iptables/rules.v4", "/etc/sysconfig/iptables"]

ALLOWED_URL_SCHEMES = {"http", "https"}

def _has(cmd):
    try:
        return subprocess.run(["which", cmd], capture_output=True, timeout=5).returncode == 0
    except Exception:
        return False

LXC_AVAILABLE = _has("lxc")
DOCKER_AVAILABLE = _has("docker")
KVM_AVAILABLE = _has("virsh") and _has("virt-install") and _has("qemu-img")

OS_OPTIONS = [
    {"label": "Ubuntu 24.04", "value": "images:ubuntu/24.04"},
    {"label": "Ubuntu 22.04", "value": "images:ubuntu/22.04"},
    {"label": "Ubuntu 20.04", "value": "images:ubuntu/20.04"},
    {"label": "Debian 12", "value": "images:debian/12"},
    {"label": "Debian 11", "value": "images:debian/11"},
    {"label": "Debian 10", "value": "images:debian/10"},
    {"label": "Alpine 3.20", "value": "images:alpine/3.20"},
    {"label": "Alpine 3.19", "value": "images:alpine/3.19"},
    {"label": "Arch Linux", "value": "images:archlinux"},
    {"label": "Kali Linux", "value": "images:kali"},
    {"label": "Rocky Linux 9", "value": "images:rockylinux/9"},
    {"label": "Rocky Linux 8", "value": "images:rockylinux/8"},
    {"label": "AlmaLinux 9", "value": "images:almalinux/9"},
    {"label": "AlmaLinux 8", "value": "images:almalinux/8"},
    {"label": "CentOS Stream 9", "value": "images:centos/9-Stream"},
    {"label": "Fedora 40", "value": "images:fedora/40"},
    {"label": "Fedora 39", "value": "images:fedora/39"},
    {"label": "openSUSE Leap 15.6", "value": "images:opensuse/15.6"},
    {"label": "openSUSE Tumbleweed", "value": "images:opensuse/tumbleweed"},
    {"label": "Oracle Linux 9", "value": "images:oracle/9"},
    {"label": "Amazon Linux 2023", "value": "images:amazonlinux/2023"},
    {"label": "Void Linux", "value": "images:voidlinux/current"},
    {"label": "Gentoo", "value": "images:gentoo/current"},
    {"label": "NixOS 24.05", "value": "images:nixos/24.05"},
    {"label": "Linux Mint 22", "value": "images:mint/22"},
]

KVM_OS_OPTIONS = [
    {"label": "Ubuntu 24.04", "value": "ubuntu24.04", "url": "https://cloud-images.ubuntu.com/noble/current/noble-server-cloudimg-amd64.img"},
    {"label": "Ubuntu 22.04", "value": "ubuntu22.04", "url": "https://cloud-images.ubuntu.com/jammy/current/jammy-server-cloudimg-amd64.img"},
    {"label": "Ubuntu 20.04", "value": "ubuntu20.04", "url": "https://cloud-images.ubuntu.com/focal/current/focal-server-cloudimg-amd64.img"},
    {"label": "Debian 12", "value": "debian12", "url": "https://cloud.debian.org/images/cloud/bookworm/latest/debian-12-genericcloud-amd64.qcow2"},
    {"label": "Debian 11", "value": "debian11", "url": "https://cloud.debian.org/images/cloud/bullseye/latest/debian-11-genericcloud-amd64.qcow2"},
    {"label": "Rocky Linux 9", "value": "rocky9", "url": "https://download.rockylinux.org/pub/rocky/9/images/x86_64/Rocky-9-GenericCloud-Base.latest.x86_64.qcow2"},
    {"label": "AlmaLinux 9", "value": "alma9", "url": "https://repo.almalinux.org/almalinux/9/cloud/x86_64/images/AlmaLinux-9-GenericCloud-latest.x86_64.qcow2"},
    {"label": "CentOS Stream 9", "value": "centos9", "url": "https://cloud.centos.org/centos/9-stream/x86_64/images/CentOS-Stream-GenericCloud-9-latest.x86_64.qcow2"},
    {"label": "Fedora 40", "value": "fedora40", "url": "https://download.fedoraproject.org/pub/fedora/linux/releases/40/Cloud/x86_64/images/Fedora-Cloud-Base-Generic.x86_64-40-1.14.qcow2"},
    {"label": "openSUSE Leap 15.6", "value": "opensuse15.6", "url": "https://download.opensuse.org/distribution/leap/15.6/cloud/x86_64/openSUSE-Leap-15.6-Minimal-VM.x86_64-Cloud.qcow2"},
    {"label": "Kali Linux", "value": "kali", "url": "https://cdimage.kali.org/current/kali-linux-2024.2-cloud-genericcloud-amd64.tar.xz"},
    {"label": "Arch Linux", "value": "arch", "url": "https://geo.mirror.pkgbuild.com/images/latest/Arch-Linux-x86_64-cloudimg.qcow2"},
]

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("RanisartVPS")

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

vps_data = {}
admin_data = {"admins": []}
_nodes_cache = {"mtime": 0, "data": None}
_create_cooldowns = {}
_save_lock = asyncio.Lock()
_public_ip_cache = {"ip": None, "ts": 0}
KVM_DIR = Path("/var/lib/libvirt/images")

# ===================== EMBED HELPERS =====================
def create_embed(title, desc="", color=0x00AAFF):
    e = discord.Embed(title=title, description=desc, color=color)
    e.set_thumbnail(url=BRAND_LOGO_URL)
    e.set_author(name=BRAND_NAME, icon_url=BRAND_LOGO_URL)
    return e

def create_info_embed(title, desc=""):
    return create_embed(f"ℹ️ {title}", desc, 0x00AAFF)

def create_success_embed(title, desc=""):
    return create_embed(f"✅ {title}", desc, 0x00FF88)

def create_error_embed(title, desc=""):
    return create_embed(f"❌ {title}", desc, 0xFF3366)

def create_warning_embed(title, desc=""):
    return create_embed(f"⚠️ {title}", desc, 0xFFAA00)

def add_field(embed, name, value, inline=False):
    embed.add_field(name=name, value=value, inline=inline)
    return embed

def set_footer(embed, text=f"{BRAND_NAME} • Made by Ranisart"):
    embed.set_footer(text=text, icon_url=BRAND_LOGO_URL)
    return embed

# ===================== UTILITY =====================
def get_uptime():
    try:
        with open("/proc/uptime") as f:
            sec = float(f.read().split()[0])
        return f"{int(sec//86400)}d {int((sec%86400)//3600)}h {int((sec%3600)//60)}m"
    except Exception:
        return "N/A"

def format_bytes(n):
    n = float(n or 0)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"

def generate_password(length=16):
    chars = string.ascii_letters + string.digits
    return "".join(secrets.choice(chars) for _ in range(length))

def is_zip_file(name):
    return name.lower().endswith((".zip", ".tar", ".tar.gz", ".tgz", ".tar.xz", ".tar.bz2"))

def sanitize_filename(name, default="upload.bin"):
    if not name:
        return default
    name = os.path.basename(name)
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    if name in ("", ".", ".."):
        return default
    return name[:200]

def sanitize_prefix(p):
    if not p or len(p) > 5:
        return None
    if any(c.isspace() for c in p):
        return None
    if any(c in p for c in ('"', "'", "`", "\\", "\n", "\r")):
        return None
    return p

def parse_ram_gb(val):
    try:
        if isinstance(val, (int, float)):
            return max(1, int(val))
        s = str(val).upper().strip()
        m = re.match(r"^([\d.]+)\s*(GB|MB|TB|G|M|T)?", s)
        if not m:
            return 1
        num = float(m.group(1))
        unit = (m.group(2) or "GB").upper()
        if unit in ("MB", "M"):
            return max(1, int(num / 1024))
        if unit in ("TB", "T"):
            return max(1, int(num * 1024))
        return max(1, int(num))
    except Exception:
        return 1

def _norm_remote(p):
    p = str(p or "/root")
    if not p.startswith("/"):
        p = "/" + p
    if ".." in p.split("/"):
        raise ValueError("Path traversal not allowed")
    return p

def _validate_remote_path(p):
    if ".." in str(p).split("/"):
        return False
    return True

def is_safe_url(url):
    try:
        p = urllib.parse.urlparse(url)
        if p.scheme not in ALLOWED_URL_SCHEMES:
            return False
        host = p.hostname
        if not host:
            return False
        try:
            infos = socket.getaddrinfo(host, None)
        except Exception:
            return False
        for info in infos:
            addr = info[4][0]
            try:
                ip = ipaddress.ip_address(addr)
                if ip.is_private or ip.is_loopback or ip.is_reserved or ip.is_link_local or ip.is_multicast:
                    return False
            except ValueError:
                return False
        return True
    except Exception:
        return False

def _safe_fetch(url, timeout=60, max_redirects=3):
    import requests as _req
    cur = url
    for _ in range(max_redirects + 1):
        if not is_safe_url(cur):
            raise ValueError("Unsafe URL (SSRF blocked)")
        r = _req.get(cur, timeout=timeout, allow_redirects=False)
        if r.status_code in (301, 302, 303, 307, 308):
            loc = r.headers.get("Location")
            if not loc:
                raise ValueError("Redirect without location")
            cur = urllib.parse.urljoin(cur, loc)
            continue
        r.raise_for_status()
        return r
    raise ValueError("Too many redirects")

def _persist_iptables():
    for p in IPTABLES_PERSIST_PATHS:
        try:
            subprocess.run(["sh", "-c", f"iptables-save > {p} 2>/dev/null || true"], timeout=10)
        except Exception:
            pass

# ===================== DB =====================
def get_db():
    conn = sqlite3.connect(str(DB_PATH), timeout=10)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    cur.execute("""CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp TEXT, user_id TEXT, action TEXT, target TEXT, extra TEXT
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS port_forwards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT, vps_container TEXT, vps_port INTEGER,
        host_port INTEGER UNIQUE, protocol TEXT, container_ip TEXT
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS public_ips (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        vps_container TEXT, public_ip TEXT, host_port INTEGER,
        container_ip TEXT
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS firewall_rules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        container TEXT, action TEXT, protocol TEXT, port INTEGER, source TEXT
    )""")
    def _col_exists(table, col):
        cur.execute(f"PRAGMA table_info({table})")
        return any(r["name"] == col for r in cur.fetchall())
    if not _col_exists("port_forwards", "container_ip"):
        try:
            cur.execute("ALTER TABLE port_forwards ADD COLUMN container_ip TEXT")
        except Exception:
            pass
    if not _col_exists("public_ips", "container_ip"):
        try:
            cur.execute("ALTER TABLE public_ips ADD COLUMN container_ip TEXT")
        except Exception:
            pass
    try:
        cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_port_forwards_host_port ON port_forwards(host_port)")
    except Exception:
        pass
    conn.commit()
    conn.close()

def set_setting(key, value):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()

def get_setting(key, default=None):
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT value FROM settings WHERE key=?", (key,))
        row = cur.fetchone()
        conn.close()
        return row["value"] if row else default
    except Exception:
        return default

def log_audit(user_id, action, target, extra=""):
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("INSERT INTO audit_logs (timestamp, user_id, action, target, extra) VALUES (?, ?, ?, ?, ?)",
                    (datetime.now().isoformat(), str(user_id), action, str(target), str(extra)[:2000]))
        conn.commit()
        conn.close()
    except Exception:
        pass

# ===================== PERSISTENCE =====================
def _atomic_write_json(path, data):
    tmp = str(path) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
        f.flush()
        try:
            os.fsync(f.fileno())
        except Exception:
            pass
    os.replace(tmp, str(path))

async def save_vps_data_async():
    async with _save_lock:
        try:
            await asyncio.to_thread(_atomic_write_json, VPS_DATA_FILE, vps_data)
        except Exception as e:
            logger.error(f"save_vps_data: {e}")

def save_vps_data():
    try:
        _atomic_write_json(VPS_DATA_FILE, vps_data)
    except Exception as e:
        logger.error(f"save_vps_data: {e}")

def load_vps_data():
    global vps_data
    try:
        if not VPS_DATA_FILE.exists():
            vps_data = {}
            return
        with open(VPS_DATA_FILE) as f:
            vps_data = json.load(f)
        if not isinstance(vps_data, dict):
            raise ValueError("not a dict")
    except Exception as e:
        logger.error(f"load_vps_data failed: {e} — backing up & resetting")
        try:
            if VPS_DATA_FILE.exists():
                backup = VPS_DATA_FILE.with_suffix(f".corrupt.{int(time.time())}.json")
                shutil.copy(VPS_DATA_FILE, backup)
        except Exception:
            pass
        vps_data = {}

def save_admin_data():
    try:
        _atomic_write_json(ADMIN_DATA_FILE, admin_data)
    except Exception:
        pass

def load_admin_data():
    global admin_data
    try:
        with open(ADMIN_DATA_FILE) as f:
            admin_data = json.load(f)
        admins = admin_data.get("admins", [])
        admin_data["admins"] = [str(a) for a in admins if str(a).isdigit()]
    except Exception:
        admin_data = {"admins": []}

def load_main_admins():
    try:
        if not MAIN_ADMINS_FILE.exists():
            return []
        with open(MAIN_ADMINS_FILE) as f:
            data = json.load(f)
        if isinstance(data, list):
            return [str(x) for x in data if str(x).isdigit()]
        return []
    except Exception:
        return []

def save_main_admins(ids):
    try:
        _atomic_write_json(MAIN_ADMINS_FILE, sorted(set(str(x) for x in ids)))
    except Exception:
        pass

# ===================== AUTH =====================
def is_admin_user(uid):
    uid = str(uid)
    return uid in main_admin_ids or uid in admin_data.get("admins", [])

def is_main_admin_user(uid):
    return str(uid) in PROMOTER_IDS

def is_admin():
    async def predicate(ctx):
        if is_admin_user(ctx.author.id):
            return True
        raise commands.CheckFailure("Admin access required.")
    return commands.check(predicate)

def is_main_admin():
    async def predicate(ctx):
        if is_main_admin_user(ctx.author.id):
            return True
        raise commands.CheckFailure("Only Main Admin can use this command.")
    return commands.check(predicate)

# ===================== NODES =====================
def _default_node():
    return {"id": 1, "name": "Local Node", "location": "Local", "total_vps": 100, "host": "127.0.0.1"}

def ensure_nodes_file():
    if not NODES_FILE.exists():
        try:
            _atomic_write_json(NODES_FILE, [_default_node()])
            _nodes_cache["data"] = None
            _nodes_cache["mtime"] = 0
        except Exception:
            pass

def get_nodes():
    ensure_nodes_file()
    try:
        mtime = NODES_FILE.stat().st_mtime_ns
        if _nodes_cache["data"] is not None and _nodes_cache["mtime"] == mtime:
            return _nodes_cache["data"]
        with open(NODES_FILE) as f:
            nodes = json.load(f)
        changed = False
        for n in nodes:
            if n.get("name") == "Main Node":
                n["name"] = "Local Node"
                changed = True
            if "id" not in n:
                n["id"] = 1
                changed = True
            n.setdefault("total_vps", 100)
            n.setdefault("host", "127.0.0.1")
            n.setdefault("location", "Local")
        if changed:
            _atomic_write_json(NODES_FILE, nodes)
            mtime = NODES_FILE.stat().st_mtime_ns
        if not nodes:
            nodes = [_default_node()]
            _atomic_write_json(NODES_FILE, nodes)
        _nodes_cache["mtime"] = mtime
        _nodes_cache["data"] = nodes
        return nodes
    except Exception:
        return [_default_node()]

def get_node(node_id):
    for n in get_nodes():
        if int(n.get("id", 0)) == int(node_id):
            return n
    return None

def get_current_vps_count(node_id):
    return sum(1 for vl in vps_data.values() for v in vl if int(v.get("node_id", 1)) == int(node_id))

# ===================== SHELL / LXC =====================
async def run_cmd(cmd_args, timeout=120):
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd_args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return proc.returncode, (stdout or b"").decode(errors="ignore").strip(), (stderr or b"").decode(errors="ignore").strip()
    except asyncio.TimeoutError:
        try:
            if proc:
                proc.kill()
        except Exception:
            pass
        return 1, "", "Timeout"
    except FileNotFoundError:
        return 1, "", "Command not found"
    except Exception as e:
        return 1, "", str(e)

async def execute_lxc(cname, cmd_str, node_id=1, timeout=120):
    if not LXC_AVAILABLE:
        raise Exception("LXC is not installed")
    args = ["lxc"] + shlex.split(cmd_str)
    rc, out, err = await run_cmd(args, timeout=timeout)
    if rc != 0:
        raise Exception((err or out or "LXC command failed").strip())
    return out

async def _exec_in_container(cname, node_id, bash_cmd, timeout=60):
    if not LXC_AVAILABLE:
        raise Exception("LXC is not installed")
    args = ["lxc", "exec", cname, "--", "bash", "-c", bash_cmd]
    return await run_cmd(args, timeout=timeout)

async def get_container_ip(cname, node_id=1):
    try:
        rc, out, _ = await _exec_in_container(
            cname, node_id,
            "ip -4 -o addr show scope global 2>/dev/null | awk '{print $4}' | cut -d/ -f1 | head -1",
            timeout=10
        )
        ip = (out or "").strip().splitlines()[0].strip() if out else ""
        if ip and re.match(r"^\d+\.\d+\.\d+\.\d+$", ip):
            return ip
        rc2, out2, _ = await _exec_in_container(cname, node_id, "hostname -I 2>/dev/null | awk '{print $1}'", timeout=10)
        ip2 = (out2 or "").strip().splitlines()[0].strip() if out2 else ""
        if ip2 and re.match(r"^\d+\.\d+\.\d+\.\d+$", ip2):
            return ip2
        return None
    except Exception:
        return None

async def apply_lxc_config(cname, node_id=1):
    q = shlex.quote(cname)
    try:
        await execute_lxc(cname, f"config set {q} security.privileged true", node_id, 30)
        await execute_lxc(cname, f"config set {q} security.nesting true", node_id, 30)
        return True
    except Exception as e:
        logger.warning(f"apply_lxc_config: {e}")
        return False

async def safe_start_container(cname, node_id=1):
    q = shlex.quote(cname)
    try:
        await execute_lxc(cname, f"start {q}", node_id, 90)
    except Exception as e:
        msg = str(e).lower()
        if "already running" in msg or "is running" in msg:
            return
        raise

async def apply_internal_permissions(cname, node_id=1):
    try:
        await execute_lxc(
            cname,
            f"exec {shlex.quote(cname)} -- bash -c \"mkdir -p /run/sshd; chmod 755 /run/sshd\"",
            node_id, 30
        )
    except Exception:
        pass

async def setup_ssh_access(cname, node_id=1):
    pw = generate_password()
    try:
        cmd = (
            "set +e; "
            "command -v sshd >/dev/null 2>&1 || command -v ssh >/dev/null 2>&1 || "
            "(apt-get update -y >/dev/null 2>&1 && apt-get install -y openssh-server >/dev/null 2>&1) || "
            "(apk add --no-cache openssh >/dev/null 2>&1) || "
            "(yum install -y openssh-server >/dev/null 2>&1); "
            f"echo 'root:{pw}' | chpasswd 2>/dev/null || echo 'root:{pw}' | passwd --stdin root 2>/dev/null || true; "
            "mkdir -p /run/sshd; "
            "sed -i 's/^#\\?PermitRootLogin.*/PermitRootLogin yes/' /etc/ssh/sshd_config 2>/dev/null || true; "
            "sed -i 's/^#\\?PasswordAuthentication.*/PasswordAuthentication yes/' /etc/ssh/sshd_config 2>/dev/null || true; "
            "(service ssh restart 2>/dev/null || service sshd restart 2>/dev/null || "
            "(pkill sshd 2>/dev/null; sleep 1; /usr/sbin/sshd 2>/dev/null)) || true"
        )
        await _exec_in_container(cname, node_id, cmd, timeout=120)
        rc, out, _ = await _exec_in_container(cname, node_id, "pgrep -x sshd >/dev/null && echo OK || echo NO", timeout=10)
        if "NO" in (out or ""):
            logger.warning(f"sshd not running in {cname}")
    except Exception as e:
        logger.warning(f"SSH setup: {e}")
    return pw

async def establish_pinggy_tunnel(cname, node_id=1):
    try:
        start_cmd = (
            "set +e; "
            "command -v ssh >/dev/null 2>&1 || "
            "(apt-get update -y >/dev/null 2>&1 && apt-get install -y openssh-client >/dev/null 2>&1) || "
            "(apk add --no-cache openssh-client >/dev/null 2>&1) || "
            "(yum install -y openssh-clients >/dev/null 2>&1); "
            "pkill -f 'pinggy|free.pinggy.io' 2>/dev/null; "
            "rm -f /tmp/pinggy.log; "
            "nohup ssh -p 443 -o StrictHostKeyChecking=no "
            "-o UserKnownHostsFile=/dev/null -o ServerAliveInterval=30 "
            "-o ConnectTimeout=15 "
            "-R0:localhost:22 tcp@free.pinggy.io "
            ">/tmp/pinggy.log 2>&1 &"
        )
        await _exec_in_container(cname, node_id, start_cmd, timeout=60)
        for _ in range(35):
            await asyncio.sleep(1)
            rc2, log, _ = await _exec_in_container(cname, node_id, "cat /tmp/pinggy.log 2>/dev/null", timeout=10)
            if not log:
                continue
            for line in log.splitlines():
                s = line.strip()
                tokens = re.findall(r"(?:tcp://)?([A-Za-z0-9.-]+\.(?:pinggy-free\.link|pinggy\.io|pinggy\.link|pinggy\.online)):(\d+)", s)
                if tokens:
                    return f"{tokens[0][0]}:{tokens[0][1]}"
                m = re.search(r"tcp://([A-Za-z0-9.-]+):(\d+)", s)
                if m:
                    return f"{m.group(1)}:{m.group(2)}"
        return None
    except Exception as e:
        logger.error(f"establish_pinggy_tunnel error: {e}")
        return None

async def establish_sshx(cname, node_id=1):
    if not LXC_AVAILABLE:
        raise Exception("LXC is not installed")
    try:
        install_and_start = (
            "set +e; "
            "pkill -f sshx 2>/dev/null; "
            "rm -f /tmp/sshx.log /tmp/sshx_install.log; "
            "if ! command -v sshx >/dev/null 2>&1; then "
            "  if ! command -v curl >/dev/null 2>&1; then "
            "    (apt-get update -y >/tmp/sshx_install.log 2>&1; apt-get install -y curl >>/tmp/sshx_install.log 2>&1) "
            "    || (apk add --no-cache curl >>/tmp/sshx_install.log 2>&1) "
            "    || (yum install -y curl >>/tmp/sshx_install.log 2>&1); "
            "  fi; "
            "  curl -sSfL https://sshx.io/get | sh -s -- -q >>/tmp/sshx_install.log 2>&1; "
            "fi; "
            "if ! command -v sshx >/dev/null 2>&1; then "
            "  echo '__INSTALL_FAILED__' >/tmp/sshx.log; exit 3; "
            "fi; "
            "if command -v script >/dev/null 2>&1; then "
            "  setsid nohup script -q -c 'sshx --shell bash' /dev/null >/tmp/sshx.log 2>&1 < /dev/null & "
            "else "
            "  setsid nohup sshx --shell bash >/tmp/sshx.log 2>&1 < /dev/null & "
            "fi; "
            "echo '__STARTED__' >>/tmp/sshx.log"
        )
        await _exec_in_container(cname, node_id, install_and_start, timeout=180)
        for _ in range(50):
            await asyncio.sleep(1)
            rc2, log, _ = await _exec_in_container(cname, node_id, "cat /tmp/sshx.log 2>/dev/null", timeout=10)
            if not log:
                continue
            if "__INSTALL_FAILED__" in log:
                _, ilog, _ = await _exec_in_container(cname, node_id, "cat /tmp/sshx_install.log 2>/dev/null | tail -40", timeout=10)
                raise Exception("sshx install failed: " + (ilog or "unknown"))
            m = re.search(r"https://sshx\.io/s/[A-Za-z0-9_-]+", log)
            if m:
                return m.group(0)
        _, log, _ = await _exec_in_container(cname, node_id, "cat /tmp/sshx.log 2>/dev/null | tail -50", timeout=10)
        raise Exception("sshx did not print a URL within 50s. Log: " + (log[-300:] if log else "empty"))
    except Exception as e:
        logger.error(f"establish_sshx error: {e}")
        raise

# ===================== FILE OPS =====================
async def list_vps_files(cname, node_id=1, path="/root"):
    try:
        if not _validate_remote_path(path):
            return False, "Path traversal not allowed"
        q = shlex.quote(path)
        return True, await execute_lxc(cname, f"exec {shlex.quote(cname)} -- ls -la {q}", node_id, 30)
    except Exception as e:
        return False, str(e)

async def upload_file_to_vps(cname, node_id, local_path, remote_path):
    try:
        rp = _norm_remote(remote_path)
        await execute_lxc(
            cname,
            f"file push {shlex.quote(local_path)} {shlex.quote(cname + rp)}",
            node_id, 120
        )
        return True, "Uploaded"
    except Exception as e:
        return False, str(e)

async def download_file_from_vps(cname, node_id, remote_path, local_path):
    try:
        rp = _norm_remote(remote_path)
        await execute_lxc(
            cname,
            f"file pull {shlex.quote(cname + rp)} {shlex.quote(local_path)}",
            node_id, 120
        )
        return True, "Downloaded"
    except Exception as e:
        return False, str(e)

async def extract_archive_in_vps(cname, node_id, archive_path, dest_dir):
    try:
        if not _validate_remote_path(archive_path) or not _validate_remote_path(dest_dir):
            return False, "Path traversal not allowed"
        inner = f"cd {shlex.quote(dest_dir)} && (unzip -o {shlex.quote(archive_path)} || tar -xf {shlex.quote(archive_path)})"
        out = await execute_lxc(
            cname,
            f"exec {shlex.quote(cname)} -- bash -c {shlex.quote(inner)}",
            node_id, 120
        )
        return True, out or "Extracted"
    except Exception as e:
        return False, str(e)

# ===================== SNAPSHOTS (LXC-native) =====================
async def create_snapshot(cname, node_id, snap_name):
    try:
        out = await execute_lxc(cname, f"snapshot {shlex.quote(cname)} {shlex.quote(snap_name)}", node_id, 120)
        return True, out or f"Snapshot {snap_name} created"
    except Exception as e:
        return False, str(e)

def get_snapshots(cname):
    snaps = []
    try:
        r = subprocess.run(["lxc", "info", cname], capture_output=True, text=True, timeout=20)
        if r.returncode != 0:
            return snaps
        in_snaps = False
        idx = 0
        for line in r.stdout.splitlines():
            if re.match(r"^\s*Snapshots:\s*$", line):
                in_snaps = True
                continue
            if in_snaps:
                if re.match(r"^\s*$", line):
                    continue
                if re.match(r"^\s*[A-Z][A-Za-z ]+:\s*$", line):
                    break
                m = re.match(r"^\s*([A-Za-z0-9_.-]+)\s*\(taken at.*\)", line)
                if m:
                    idx += 1
                    snaps.append({"id": idx, "snapshot_name": m.group(1), "size": "N/A"})
    except Exception:
        pass
    return snaps

async def restore_snapshot(cname, node_id, snapshot_id):
    for s in get_snapshots(cname):
        if s["id"] == int(snapshot_id):
            try:
                await execute_lxc(cname, f"restore {shlex.quote(cname)} {shlex.quote(s['snapshot_name'])}", node_id, 120)
                return True, f"Restored {s['snapshot_name']}"
            except Exception as e:
                return False, str(e)
    return False, "Snapshot not found"

# ===================== STATS =====================
_UNIT_TO_MB = {"B": 1/1024/1024, "KB": 1/1024, "MB": 1, "GB": 1024, "TB": 1024*1024}

def _to_mb(s):
    try:
        m = re.match(r"^\s*([\d.]+)\s*([A-Za-z]+)?", s)
        if not m:
            return 0.0
        val = float(m.group(1))
        unit = (m.group(2) or "B").upper()
        return val * _UNIT_TO_MB.get(unit, 1.0)
    except Exception:
        return 0.0

async def get_container_stats(cname, node_id=1):
    status, cpu_seconds, ram_used, ram_total, uptime = "stopped", 0.0, 0.0, 0.0, "N/A"
    try:
        out = await execute_lxc(cname, f"info {shlex.quote(cname)}", node_id, 15)
        if "RUNNING" in out.upper() or "Status: Running" in out:
            status = "running"
        for line in out.splitlines():
            if "Memory usage" in line:
                try:
                    p = line.split(":", 1)[1].strip().split("/")
                    ram_used = _to_mb(p[0].strip())
                    ram_total = _to_mb(p[1].strip())
                except Exception:
                    pass
            if "CPU usage" in line:
                try:
                    m = re.search(r"([\d.]+)\s*s", line)
                    if m:
                        cpu_seconds = float(m.group(1))
                except Exception:
                    pass
    except Exception:
        pass
    if status == "running" and (ram_total == 0 or uptime == "N/A"):
        try:
            rc, o, _ = await _exec_in_container(
                cname, node_id,
                "free -m | awk 'NR==2{print $3\" \"$2}'; uptime -p 2>/dev/null || cut -d' ' -f1 /proc/uptime",
                timeout=10
            )
            lines = [l.strip() for l in o.splitlines() if l.strip()]
            if lines and " " in lines[0]:
                u, t = lines[0].split()
                ram_used, ram_total = float(u), float(t)
            if len(lines) > 1:
                uptime = lines[1]
        except Exception:
            pass
    return {
        "status": status,
        "cpu_seconds": cpu_seconds,
        "cpu": 0.0,
        "ram": {
            "used": int(ram_used),
            "total": int(ram_total),
            "pct": (ram_used / ram_total * 100) if ram_total else 0
        },
        "disk": "N/A",
        "uptime": uptime
    }

async def get_container_bandwidth(cname, node_id=1):
    rx = tx = 0
    try:
        rc, out, _ = await _exec_in_container(cname, node_id, "cat /proc/net/dev", timeout=10)
        for line in out.splitlines():
            if ":" in line and "lo" not in line:
                p = line.split(":")[1].split()
                rx += int(p[0])
                tx += int(p[8])
    except Exception:
        pass
    return {"rx_bytes": rx, "tx_bytes": tx}

# ===================== FIREWALL =====================
def get_firewall_rules(cname):
    rules = []
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM firewall_rules WHERE container=?", (cname,))
        for r in cur.fetchall():
            rules.append({"id": r["id"], "action": r["action"], "protocol": r["protocol"], "port": r["port"], "source": r["source"]})
        conn.close()
    except Exception:
        pass
    return rules

async def add_firewall_rule(cname, node_id, protocol, port, source, action):
    try:
        protocol = protocol.lower()
        action = action.lower()
        if protocol not in ("tcp", "udp"):
            return False, "Protocol must be tcp or udp"
        if action not in ("allow", "deny"):
            return False, "Action must be allow or deny"
        try:
            port = int(port)
            if not (1 <= port <= 65535):
                return False, "Port 1-65535"
        except Exception:
            return False, "Invalid port"
        src_arg = []
        if source not in ("any", "", "*"):
            try:
                net = ipaddress.ip_network(source, strict=False)
                src_arg = ["-s", str(net)]
            except Exception:
                return False, "Invalid source IP/CIDR"
        ip = await get_container_ip(cname, node_id)
        if not ip:
            return False, "Could not resolve container IP"
        target = "ACCEPT" if action == "allow" else "DROP"
        args = ["iptables", "-A", "FORWARD", "-d", ip, "-p", protocol, "--dport", str(port)] + src_arg + ["-j", target]
        r = subprocess.run(args, capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            return False, (r.stderr or "iptables failed").strip()
        conn = get_db()
        cur = conn.cursor()
        cur.execute("INSERT INTO firewall_rules (container, action, protocol, port, source) VALUES (?, ?, ?, ?, ?)",
                    (cname, action, protocol, port, source))
        conn.commit()
        conn.close()
        _persist_iptables()
        return True, f"Rule {action} {protocol}/{port} from {source} added"
    except Exception as e:
        return False, str(e)

# ===================== REALLOCATE =====================
async def reallocate_vps(cname, src_node, dst_node):
    src = get_node(src_node)
    dst = get_node(dst_node)
    if not src or not dst:
        return False, "Source or destination node not found"
    if src.get("host") != "127.0.0.1" or dst.get("host") != "127.0.0.1":
        return False, "Remote node migration requires SSH key setup between hosts (not implemented)."
    return True, f"Reallocated `{cname}` metadata from node {src_node} to {dst_node} (local)."

# ===================== PORTS =====================
def get_user_allocation(uid):
    try:
        val = get_setting(f"ports_alloc_{uid}", "5")
        return int(val)
    except Exception:
        return 5

def get_user_used_ports(uid):
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS c FROM port_forwards WHERE user_id=?", (str(uid),))
        row = cur.fetchone()
        conn.close()
        return int(row["c"]) if row else 0
    except Exception:
        return 0

def allocate_ports(uid, amount):
    set_setting(f"ports_alloc_{uid}", get_user_allocation(uid) + amount)

def deallocate_ports(uid, amount):
    set_setting(f"ports_alloc_{uid}", max(0, get_user_allocation(uid) - amount))

def get_user_forwards(uid):
    out = []
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM port_forwards WHERE user_id=?", (str(uid),))
        for r in cur.fetchall():
            out.append({"id": r["id"], "vps_port": r["vps_port"], "host_port": r["host_port"], "vps_container": r["vps_container"]})
        conn.close()
    except Exception:
        pass
    return out

def get_all_used_host_ports():
    used = set()
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT host_port FROM port_forwards")
        for r in cur.fetchall():
            used.add(int(r["host_port"]))
        conn.close()
    except Exception:
        pass
    return used

def allocate_host_port(start=20000, end=60000):
    used = get_all_used_host_ports()
    for p in range(start, end):
        if p not in used:
            return p
    return None

async def get_public_ip():
    now = time.time()
    if _public_ip_cache["ip"] and now - _public_ip_cache["ts"] < 60:
        return _public_ip_cache["ip"]
    try:
        import requests as _req
        r = await asyncio.to_thread(lambda: _req.get("https://api.ipify.org", timeout=5))
        ip = r.text.strip()
        if re.match(r"^\d+\.\d+\.\d+\.\d+$", ip):
            _public_ip_cache["ip"] = ip
            _public_ip_cache["ts"] = now
            return ip
        return None
    except Exception:
        return None

async def create_port_forward(uid, cname, vport, node_id):
    if not LXC_AVAILABLE:
        return None, "LXC not installed"
    try:
        vport = int(vport)
        if not (1 <= vport <= 65535):
            return None, "VPS port must be 1-65535"
    except Exception:
        return None, "Invalid VPS port"
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id FROM port_forwards WHERE vps_container=? AND vps_port=?", (cname, vport))
    if cur.fetchone():
        conn.close()
        return None, "Forward already exists for this VPS port"
    conn.close()
    ip = await get_container_ip(cname, node_id)
    if not ip:
        return None, "Could not resolve container IP"
    for _ in range(10):
        host_port = allocate_host_port()
        if not host_port:
            return None, "No free host ports"
        args = ["iptables", "-t", "nat", "-A", "PREROUTING", "-p", "tcp", "--dport", str(host_port),
                "-j", "DNAT", "--to-destination", f"{ip}:{vport}"]
        r = subprocess.run(args, capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            return None, (r.stderr or "iptables failed").strip()
        try:
            conn = get_db()
            cur = conn.cursor()
            cur.execute("INSERT INTO port_forwards (user_id, vps_container, vps_port, host_port, protocol, container_ip) VALUES (?, ?, ?, ?, 'tcp', ?)",
                        (str(uid), cname, vport, host_port, ip))
            conn.commit()
            conn.close()
            _persist_iptables()
            return host_port, None
        except sqlite3.IntegrityError:
            try:
                subprocess.run(["iptables", "-t", "nat", "-D", "PREROUTING", "-p", "tcp", "--dport", str(host_port),
                                "-j", "DNAT", "--to-destination", f"{ip}:{vport}"], capture_output=True, timeout=10)
            except Exception:
                pass
            try:
                conn.close()
            except Exception:
                pass
            continue
    return None, "Could not allocate unique host port"

async def remove_port_forward(fid, is_admin=False):
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM port_forwards WHERE id=?", (fid,))
        row = cur.fetchone()
        if not row:
            conn.close()
            return False, None
        cname, vport, host_port = row["vps_container"], row["vps_port"], row["host_port"]
        stored_ip = row["container_ip"] if "container_ip" in row.keys() else None
        uid = row["user_id"]
        try:
            ip = stored_ip or await get_container_ip(cname, 1)
            if ip:
                subprocess.run(["iptables", "-t", "nat", "-D", "PREROUTING", "-p", "tcp", "--dport", str(host_port),
                                "-j", "DNAT", "--to-destination", f"{ip}:{vport}"], capture_output=True, timeout=10)
        except Exception:
            pass
        cur.execute("DELETE FROM port_forwards WHERE id=?", (fid,))
        conn.commit()
        conn.close()
        _persist_iptables()
        return True, uid
    except Exception:
        return False, None

async def assign_public_ip_to_vps(cname, node_id):
    try:
        ip = await get_public_ip()
        if not ip:
            return None
        container_ip = await get_container_ip(cname, node_id)
        if not container_ip:
            return None
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT id FROM public_ips WHERE public_ip=? AND host_port=22", (ip,))
        if cur.fetchone():
            conn.close()
            host_port = allocate_host_port()
            if not host_port:
                return None
        else:
            host_port = 22
            conn.close()
        args = ["iptables", "-t", "nat", "-A", "PREROUTING", "-d", ip, "-p", "tcp", "--dport", str(host_port),
                "-j", "DNAT", "--to-destination", f"{container_ip}:22"]
        r = subprocess.run(args, capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            return None
        conn = get_db()
        cur = conn.cursor()
        cur.execute("INSERT INTO public_ips (vps_container, public_ip, host_port, container_ip) VALUES (?, ?, ?, ?)",
                    (cname, ip, host_port, container_ip))
        conn.commit()
        conn.close()
        _persist_iptables()
        return {"public_ip": ip, "host_port": host_port}
    except Exception:
        return None

async def remove_public_ip_nat(cname):
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM public_ips WHERE vps_container=?", (cname,))
        row = cur.fetchone()
        if row:
            stored_ip = row["container_ip"] if "container_ip" in row.keys() else None
            if stored_ip:
                try:
                    subprocess.run(["iptables", "-t", "nat", "-D", "PREROUTING", "-d", row["public_ip"], "-p", "tcp",
                                    "--dport", str(row["host_port"]), "-j", "DNAT", "--to-destination",
                                    f"{stored_ip}:22"], capture_output=True, timeout=10)
                except Exception:
                    pass
        cur.execute("DELETE FROM public_ips WHERE vps_container=?", (cname,))
        conn.commit()
        conn.close()
        _persist_iptables()
        return True
    except Exception:
        return False

async def recreate_port_forwards(cname):
    count = 0
    try:
        node_id = 1
        for vl in vps_data.values():
            for v in vl:
                if v.get("container_name") == cname:
                    node_id = v.get("node_id", 1)
                    break
        current_ip = await get_container_ip(cname, node_id)
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM port_forwards WHERE vps_container=?", (cname,))
        rows = cur.fetchall()
        for r in rows:
            vport, host_port = r["vps_port"], r["host_port"]
            stored_ip = r["container_ip"] if "container_ip" in r.keys() else None
            for old_ip in {stored_ip, current_ip}:
                if not old_ip:
                    continue
                try:
                    subprocess.run(["iptables", "-t", "nat", "-D", "PREROUTING", "-p", "tcp", "--dport", str(host_port),
                                    "-j", "DNAT", "--to-destination", f"{old_ip}:{vport}"], capture_output=True, timeout=10)
                except Exception:
                    pass
            if current_ip:
                r2 = subprocess.run(["iptables", "-t", "nat", "-A", "PREROUTING", "-p", "tcp", "--dport", str(host_port),
                                     "-j", "DNAT", "--to-destination", f"{current_ip}:{vport}"], capture_output=True, timeout=10)
                if r2.returncode == 0:
                    count += 1
            if current_ip and stored_ip != current_ip:
                try:
                    cur.execute("UPDATE port_forwards SET container_ip=? WHERE id=?", (current_ip, r["id"]))
                except Exception:
                    pass
        conn.commit()
        conn.close()
        _persist_iptables()
    except Exception:
        pass
    return count

async def restore_all_port_forwards():
    count = 0
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM port_forwards")
        rows = cur.fetchall()
        conn.close()
        for r in rows:
            cname = r["vps_container"]
            vport, host_port = r["vps_port"], r["host_port"]
            stored_ip = r["container_ip"] if "container_ip" in r.keys() else None
            node_id = 1
            for vl in vps_data.values():
                for v in vl:
                    if v.get("container_name") == cname:
                        node_id = v.get("node_id", 1)
                        break
            current_ip = await get_container_ip(cname, node_id) or stored_ip
            if not current_ip:
                continue
            try:
                subprocess.run(["iptables", "-t", "nat", "-A", "PREROUTING", "-p", "tcp", "--dport", str(host_port),
                                "-j", "DNAT", "--to-destination", f"{current_ip}:{vport}"], capture_output=True, timeout=10)
                count += 1
            except Exception:
                pass
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM public_ips")
        for r in cur.fetchall():
            stored_ip = r["container_ip"] if "container_ip" in r.keys() else None
            if not stored_ip:
                continue
            try:
                subprocess.run(["iptables", "-t", "nat", "-A", "PREROUTING", "-d", r["public_ip"], "-p", "tcp",
                                "--dport", str(r["host_port"]), "-j", "DNAT", "--to-destination", f"{stored_ip}:22"],
                               capture_output=True, timeout=10)
            except Exception:
                pass
        conn.close()
        if count:
            logger.info(f"Restored {count} port forwards")
            _persist_iptables()
    except Exception as e:
        logger.error(f"restore_all_port_forwards: {e}")

# ===================== KVM =====================
def _kvm_disk_path(name):
    return str(KVM_DIR / f"{name}.qcow2")

async def kvm_create_vm(name, ram, cpu, disk, os_key, pw, node_id=1):
    if not KVM_AVAILABLE:
        raise Exception("KVM/libvirt is not installed")
    os_opt = next((o for o in KVM_OS_OPTIONS if o["value"] == os_key), None)
    if not os_opt:
        raise Exception("Unsupported KVM OS")
    os.makedirs(KVM_DIR, exist_ok=True)
    base_img = KVM_DIR / f"{os_key}-base.qcow2"
    if not base_img.exists():
        rc, out, err = await run_cmd(["curl", "-fsSL", "-o", str(base_img), os_opt["url"]], timeout=900)
        if rc != 0:
            raise Exception(f"Base image download failed: {err}")
    disk_path = _kvm_disk_path(name)
    rc, out, err = await run_cmd(["qemu-img", "create", "-f", "qcow2", "-F", "qcow2",
                                  "-b", str(base_img), disk_path, f"{disk}G"], timeout=120)
    if rc != 0:
        raise Exception(f"qemu-img failed: {err}")
    ci_dir = KVM_DIR / f"{name}-ci"
    os.makedirs(ci_dir, exist_ok=True)
    user_data = f"#cloud-config\npassword: {pw}\nchpasswd: {{expire: false}}\nssh_pwauth: true\n"
    (ci_dir / "user-data").write_text(user_data)
    (ci_dir / "meta-data").write_text(f"instance-id: {name}\nlocal-hostname: {name}\n")
    iso_path = KVM_DIR / f"{name}-ci.iso"
    rc, out, err = await run_cmd(["cloud-localds", str(iso_path), str(ci_dir / "user-data"), str(ci_dir / "meta-data")], timeout=60)
    if rc != 0:
        rc2, _, err2 = await run_cmd(["genisoimage", "-output", str(iso_path), "-volid", "cidata",
                                      "-joliet", "-rock", str(ci_dir / "user-data"), str(ci_dir / "meta-data")], timeout=60)
        if rc2 != 0:
            raise Exception(f"cloud-init ISO failed: {err} / {err2}")
    args = [
        "virt-install", "--name", name, "--ram", str(ram * 1024), "--vcpus", str(cpu),
        "--disk", f"path={disk_path},format=qcow2,boot.order=1",
        "--disk", f"path={iso_path},device=cdrom,bus=sata,boot.order=2",
        "--os-variant", "generic", "--network", "network=default,model=virtio",
        "--graphics", "none", "--console", "pty", "--noautoconsole", "--import"
    ]
    rc, out, err = await run_cmd(args, timeout=300)
    if rc != 0:
        raise Exception(f"virt-install failed: {err}")

async def kvm_get_ip(name, timeout=90):
    start = time.time()
    while time.time() - start < timeout:
        rc, out, err = await run_cmd(["virsh", "domifaddr", name, "--source", "lease"], timeout=10)
        if rc == 0 and out:
            m = re.search(r"(\d+\.\d+\.\d+\.\d+)/", out)
            if m:
                return m.group(1)
        rc2, out2, _ = await run_cmd(["virsh", "domifaddr", name, "--source", "arp"], timeout=10)
        if rc2 == 0 and out2:
            m2 = re.search(r"(\d+\.\d+\.\d+\.\d+)/", out2)
            if m2:
                return m2.group(1)
        await asyncio.sleep(3)
    return None

async def kvm_start(name):
    rc, out, err = await run_cmd(["virsh", "start", name], timeout=60)
    if rc != 0 and "already active" not in (err or "").lower():
        raise Exception(err or out or "virsh start failed")

async def kvm_stop(name):
    rc, out, err = await run_cmd(["virsh", "shutdown", name], timeout=30)
    for _ in range(30):
        await asyncio.sleep(2)
        state = kvm_get_state(name)
        if state in ("shut off", "crashed", "unknown"):
            return
    await run_cmd(["virsh", "destroy", name], timeout=30)

async def kvm_delete(name):
    await run_cmd(["virsh", "destroy", name], timeout=30)
    rc, out, err = await run_cmd(["virsh", "undefine", name, "--remove-all-storage", "--nvram"], timeout=60)
    if rc != 0:
        await run_cmd(["virsh", "undefine", name, "--remove-all-storage"], timeout=60)
    disk = Path(_kvm_disk_path(name))
    if disk.exists():
        try:
            disk.unlink()
        except Exception:
            pass
    iso = KVM_DIR / f"{name}-ci.iso"
    if iso.exists():
        try:
            iso.unlink()
        except Exception:
            pass
    return True

def kvm_get_state(name):
    try:
        r = subprocess.run(["virsh", "domstate", name], capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            return r.stdout.strip().lower()
    except Exception:
        pass
    return "unknown"

# ===================== ROLE =====================
async def get_or_create_vps_role(guild):
    try:
        role = discord.utils.get(guild.roles, name="Ranisart VPS")
        if not role:
            role = await guild.create_role(name="Ranisart VPS")
        return role
    except Exception:
        return None

# ===================== EXPIRY LOGIC =====================
async def _do_enforce_expiry():
    changed = False
    now = datetime.now()
    for uid, vl in vps_data.items():
        if not isinstance(vl, list):
            continue
        for v in vl:
            if not isinstance(v, dict) or v.get("suspended"):
                continue
            exp = v.get("expires_at")
            if not exp:
                continue
            try:
                exp_dt = datetime.fromisoformat(exp)
            except Exception:
                continue
            if exp_dt < now:
                v["suspended"] = True
                v["status"] = "expired"
                v.setdefault("suspension_history", []).append(
                    {"time": now.isoformat(), "action": "auto-expire", "by": "system"}
                )
                cname = v["container_name"]
                try:
                    if v.get("vtype") == "kvm":
                        await kvm_stop(cname)
                    elif LXC_AVAILABLE:
                        await execute_lxc(cname, f"stop {shlex.quote(cname)}", v.get("node_id", 1), 120)
                except Exception:
                    pass
                changed = True
    if changed:
        await save_vps_data_async()

@tasks.loop(minutes=10)
async def enforce_expiry():
    await _do_enforce_expiry()

# ===================== STATUS TASK =====================
@tasks.loop(seconds=STATUS_INTERVAL_SECONDS)
async def update_bot_status():
    try:
        total_vps = running = expired = 0
        for vl in vps_data.values():
            for v in vl:
                total_vps += 1
                if v.get("suspended") or v.get("status") == "expired":
                    expired += 1
                elif v.get("status") == "running":
                    running += 1
        max_cap = sum(n.get("total_vps", 0) for n in get_nodes()) or 100
        await bot.change_presence(activity=discord.Activity(
            type=discord.ActivityType.watching,
            name=f"{total_vps}/{max_cap} VPS | 🟢 {running} Running | 🔴 {expired} Expired"
        ))
    except Exception as e:
        logger.error(f"Status update: {e}")

# ===================== EVENTS =====================
@bot.event
async def on_ready():
    init_db()
    load_vps_data()
    load_admin_data()
    for aid in load_main_admins():
        if str(aid).isdigit() and str(aid) != FIRST_MAIN_ADMIN_ID:
            SECOND_MAIN_ADMIN_IDS.add(str(aid))
            PROMOTER_IDS.add(str(aid))
            main_admin_ids.add(str(aid))
    saved_prefix = get_setting("prefix")
    if saved_prefix:
        p = sanitize_prefix(saved_prefix)
        if p:
            bot.command_prefix = p
    logger.info(f"{bot.user} connected!")
    logger.info(f"Prefix: {bot.command_prefix}")
    logger.info(f"{BOT_NAME} v{BOT_VERSION} ready! 1st Admin: {FIRST_MAIN_ADMIN_ID} | 2nd Admin: {', '.join(SECOND_MAIN_ADMIN_IDS) or 'None'}")
    logger.info(f"Tools: LXC={LXC_AVAILABLE}, Docker={DOCKER_AVAILABLE}, KVM={KVM_AVAILABLE}")
    if not update_bot_status.is_running():
        update_bot_status.start()
    if not enforce_expiry.is_running():
        enforce_expiry.start()
    asyncio.create_task(_do_enforce_expiry())
    asyncio.create_task(restore_all_port_forwards())

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(embed=create_error_embed("Missing Argument", f"Use `{bot.command_prefix}help`."))
    elif isinstance(error, commands.BadArgument):
        await ctx.send(embed=create_error_embed("Invalid Argument", "Check input."))
    elif isinstance(error, commands.CheckFailure):
        await ctx.send(embed=create_error_embed("Access Denied", str(error) or "No permission."))
    elif isinstance(error, commands.CommandOnCooldown):
        await ctx.send(embed=create_warning_embed("Cooldown", f"Try again in {error.retry_after:.1f}s."))
    else:
        logger.error(f"Command error: {error}", exc_info=True)
        await ctx.send(embed=create_error_embed("System Error", "Unexpected error. Check logs."))

# ===================== HELP =====================
@bot.command(name="help")
async def help_command(ctx, *, command: str = None):
    p = bot.command_prefix if isinstance(bot.command_prefix, str) else "!"
    is_admin_user_ = is_admin_user(ctx.author.id)
    is_main = is_main_admin_user(ctx.author.id)
    if command:
        cmd = bot.get_command(command.lower())
        if not cmd:
            await ctx.send(embed=create_error_embed("Command Not Found", f"`{command}` not found."))
            return
        e = create_info_embed(f"Help: {p}{cmd.name}", cmd.help or "No description.")
        sig = cmd.signature or ""
        add_field(e, "Usage", f"`{p}{cmd.name} {sig}`".strip())
        set_footer(e)
        await ctx.send(embed=e)
        return
    e = create_embed("📖 Help Menu", f"Prefix: `{p}` • **{BOT_NAME}** v{BOT_VERSION} • Made by Ranisart")
    add_field(e, "🌐 General",
              f"`{p}ping` `{p}uptime` `{p}myvps` `{p}manage` `{p}manage-shared @owner <vps#>`\n"
              f"`{p}ssh <vps#>` `{p}sshx <vps#>`\n"
              f"`{p}ports` `{p}ports add <vps#> <port>` `{p}ports list` `{p}ports remove <id>`\n"
              f"`{p}snapshot <vps#> [name]` `{p}snapshots <vps#>` `{p}restore <vps#> <id>`\n"
              f"`{p}bandwidth <vps#>` `{p}files <vps#> [path]` `{p}upload <vps#>`\n"
              f"`{p}download <vps#> <path>` `{p}extract <vps#> <archive> [dest]`\n"
              f"`{p}firewall <vps#> [tcp/udp port source allow/deny]`\n"
              f"`{p}share-user @user <vps#>` `{p}share-ruser @user <vps#>`")
    if is_admin_user_:
        add_field(e, "🛡️ Admin",
                  f"`{p}create <ram> <cpu> <disk> @user`\n"
                  f"`{p}create-kvm <ram> <cpu> <disk> @user`\n"
                  f"`{p}delete-vps @user <vps#> [reason]`\n"
                  f"`{p}reallocate <vps#> <node_id> [@user]`\n"
                  f"`{p}status` `{p}audit-log [limit]`\n"
                  f"`{p}nodes` `{p}add-node <name> <location> <host> [total_vps]` `{p}remove-node <id>`\n"
                  f"`{p}ports-add-user <amount> @user` `{p}ports-remove-user <amount> @user`\n"
                  f"`{p}ports-revoke <id>`\n"
                  f"`{p}admin-add @user` `{p}admin-remove @user`\n"
                  f"`{p}set-prefix <new>` `{p}set-status <type> <text>`")
    if is_main:
        add_field(e, "👑 Main Admin", f"`{p}add-admin <user_id>` `{p}remove-admin <user_id>`")
    set_footer(e)
    await ctx.send(embed=e)

# ===================== BASIC COMMANDS =====================
@bot.command(name="ping")
async def ping(ctx):
    await ctx.send(embed=create_success_embed("Pong!", f"Latency: {round(bot.latency * 1000)}ms"))

@bot.command(name="uptime")
async def uptime(ctx):
    await ctx.send(embed=create_info_embed("Host Uptime", get_uptime()))

@bot.command(name="set-prefix")
@is_admin()
async def set_prefix(ctx, new_prefix: str):
    p = sanitize_prefix(new_prefix)
    if not p:
        await ctx.send(embed=create_error_embed("Invalid", "1-5 chars, no spaces/quotes/backslash."))
        return
    old = bot.command_prefix
    bot.command_prefix = p
    set_setting("prefix", p)
    log_audit(ctx.author.id, "set-prefix", p, f"old={old}")
    await ctx.send(embed=create_success_embed("Prefix Changed", f"**Old:** `{old}`\n**New:** `{p}`"))

@bot.command(name="set-status")
@is_admin()
async def set_status(ctx, activity_type: str, *, name: str):
    if any(c in name for c in "\n\r"):
        await ctx.send(embed=create_error_embed("Invalid", "No newlines."))
        return
    if len(name) > 128:
        await ctx.send(embed=create_error_embed("Too Long", "Max 128 chars."))
        return
    types = {"playing": discord.ActivityType.playing, "watching": discord.ActivityType.watching,
             "listening": discord.ActivityType.listening, "streaming": discord.ActivityType.streaming}
    if activity_type.lower() not in types:
        await ctx.send(embed=create_error_embed("Invalid", "playing/watching/listening/streaming"))
        return
    await bot.change_presence(activity=discord.Activity(type=types[activity_type.lower()], name=name))
    await ctx.send(embed=create_success_embed("Status Updated", f"{activity_type}: {name}"))

# ===================== SSH COMMANDS =====================
@bot.command(name="ssh")
async def ssh_command(ctx, vps_number: int, user: discord.Member = None):
    requester_id = str(ctx.author.id)
    is_admin_user_ = is_admin_user(requester_id)
    owner_id = str(user.id) if (user and is_admin_user_) else requester_id
    if user and not is_admin_user_:
        await ctx.send(embed=create_error_embed("Access Denied", "Only admins can target."))
        return
    vps_list = vps_data.get(owner_id, [])
    if not vps_list or vps_number < 1 or vps_number > len(vps_list):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    tv = vps_list[vps_number - 1]
    if tv.get("suspended") and not is_admin_user_:
        await ctx.send(embed=create_error_embed("Suspended", "Contact admin."))
        return
    cname = tv["container_name"]
    rp = tv.get("root_password", "")
    pa = tv.get("pinggy_address")
    pub = tv.get("public_ip", "")
    emb = create_embed("🔑 SSH Access", f"**VPS ID:** `#{vps_number}` • `{cname}`", 0x00FF88)
    if pa and ":" in pa:
        th, tp = pa.split(":", 1)
        add_field(emb, "Host", f"`{th}`", True)
        add_field(emb, "Port", f"`{tp}`", True)
        add_field(emb, "User", "`root`", True)
        add_field(emb, "Password", f"`{rp}`", False)
        add_field(emb, "Command", f"```ssh root@{th} -p {tp}```", False)
    else:
        add_field(emb, "Tunnel", "❌ No tunnel. Use Reconnect Tunnel.", False)
        add_field(emb, "Password", f"`{rp}`", False)
    if pub:
        add_field(emb, "🌐 Public IP", f"`{pub}`", False)
    set_footer(emb)
    try:
        await ctx.author.send(embed=emb)
        await ctx.send(embed=create_success_embed("SSH Sent", "Check DMs!"))
    except discord.Forbidden:
        await ctx.send(embed=emb)

@bot.command(name="sshx")
async def sshx_command(ctx, vps_number: int, user: discord.Member = None):
    requester_id = str(ctx.author.id)
    is_admin_user_ = is_admin_user(requester_id)
    owner_id = str(user.id) if (user and is_admin_user_) else requester_id
    if user and not is_admin_user_:
        await ctx.send(embed=create_error_embed("Access Denied", "Only admins can target."))
        return
    vps_list = vps_data.get(owner_id, [])
    if not vps_list or vps_number < 1 or vps_number > len(vps_list):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    tv = vps_list[vps_number - 1]
    if tv.get("suspended") and not is_admin_user_:
        await ctx.send(embed=create_error_embed("Suspended", "Contact admin."))
        return
    if tv.get("vtype") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "SSHX is for LXC only."))
        return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    cname = tv["container_name"]
    nid = tv.get("node_id", 1)
    sm = await ctx.send(embed=create_info_embed("SSHX", f"**VPS ID:** `#{vps_number}` • Setting up for `{cname}`... up to 50s"))
    try:
        url = await establish_sshx(cname, nid)
        if not url:
            await sm.edit(embed=create_error_embed("Failed", "No URL returned."))
            return
        emb = create_embed("🌟 🌐 SSHX Link", f"SSHX web terminal for VPS `#{vps_number}` (`{cname}`):", 0xFFD700)
        add_field(emb, "➤ 🔗 Link", f"`{url}`", False)
        add_field(emb, "➤ ⚠️ Note", "This link gives full terminal access. Do not share it.", False)
        set_footer(emb)
        try:
            await ctx.author.send(embed=emb)
            await sm.edit(embed=create_success_embed("SSHX Ready", "Check DMs!"))
        except discord.Forbidden:
            await sm.edit(embed=emb)
    except Exception as e:
        await sm.edit(embed=create_error_embed("SSHX Error", str(e)[:1000]))

# ===================== FILE COMMANDS =====================
@bot.command(name="files")
async def files_command(ctx, vps_number: int, path: str = "/root"):
    uid = str(ctx.author.id)
    vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    v = vl[vps_number - 1]
    if v.get("vtype") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "KVM."))
        return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    if not _validate_remote_path(path):
        await ctx.send(embed=create_error_embed("Invalid", "Path traversal not allowed."))
        return
    ok, out = await list_vps_files(v["container_name"], v.get("node_id", 1), path)
    e = create_info_embed("📁 Files", f"**VPS ID:** `#{vps_number}` • `{v['container_name']}` `{path}`")
    add_field(e, "Listing", out[:1000] if out else "Empty")
    set_footer(e)
    await ctx.send(embed=e)

@bot.command(name="upload")
async def upload_command(ctx, vps_number: int, remote_path: str = "/root"):
    uid = str(ctx.author.id)
    vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    v = vl[vps_number - 1]
    if v.get("vtype") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "KVM."))
        return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    if not _validate_remote_path(remote_path):
        await ctx.send(embed=create_error_embed("Invalid", "Path traversal not allowed."))
        return
    await ctx.send(embed=create_info_embed("📤 Upload File", f"**VPS ID:** `#{vps_number}` • `{v['container_name']}` → `{remote_path}`\nAttach a file in the next message."))
    try:
        msg = await bot.wait_for("message", check=lambda m: m.author == ctx.author and m.channel == ctx.channel and m.attachments, timeout=120)
    except asyncio.TimeoutError:
        await ctx.send(embed=create_error_embed("Timeout", "No file received."))
        return
    for att in msg.attachments:
        safe_name = sanitize_filename(att.filename)
        local_path = str(UPLOAD_DIR / safe_name)
        try:
            if not is_safe_url(att.url):
                await ctx.send(embed=create_error_embed("Blocked", "Unsafe attachment URL."))
                continue
            r = await asyncio.to_thread(lambda: _safe_fetch(att.url, timeout=60))
            with open(local_path, "wb") as f:
                f.write(r.content)
            ok, res = await upload_file_to_vps(v["container_name"], v.get("node_id", 1), local_path,
                                               os.path.join(remote_path, safe_name))
            if ok:
                await ctx.send(embed=create_success_embed("Uploaded", f"`{safe_name}` → `{remote_path}`"))
                if is_zip_file(safe_name):
                    ok2, res2 = await extract_archive_in_vps(v["container_name"], v.get("node_id", 1),
                                                            os.path.join(remote_path, safe_name), remote_path)
                    if ok2:
                        await ctx.send(embed=create_success_embed("Extracted", res2))
            else:
                await ctx.send(embed=create_error_embed("Upload Failed", res))
            try:
                os.remove(local_path)
            except Exception:
                pass
        except Exception as ex:
            await ctx.send(embed=create_error_embed("Failed", str(ex)[:500]))

@bot.command(name="extract")
async def extract_command(ctx, vps_number: int, archive_path: str, dest_dir: str = "/root"):
    uid = str(ctx.author.id)
    vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    v = vl[vps_number - 1]
    if v.get("vtype") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "KVM."))
        return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    if not _validate_remote_path(archive_path) or not _validate_remote_path(dest_dir):
        await ctx.send(embed=create_error_embed("Invalid", "Path traversal not allowed."))
        return
    ok, res = await extract_archive_in_vps(v["container_name"], v.get("node_id", 1), archive_path, dest_dir)
    await ctx.send(embed=create_success_embed("Extracted", res) if ok else create_error_embed("Failed", res))

@bot.command(name="download")
async def download_command(ctx, vps_number: int, remote_path: str):
    uid = str(ctx.author.id)
    vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    v = vl[vps_number - 1]
    if v.get("vtype") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "KVM."))
        return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    if not _validate_remote_path(remote_path):
        await ctx.send(embed=create_error_embed("Invalid", "Path traversal not allowed."))
        return
    safe_name = sanitize_filename(os.path.basename(remote_path))
    local_path = str(UPLOAD_DIR / safe_name)
    ok, res = await download_file_from_vps(v["container_name"], v.get("node_id", 1), remote_path, local_path)
    if ok and os.path.exists(local_path):
        try:
            await ctx.send(embed=create_success_embed("Download", res), file=discord.File(local_path))
        except Exception as e:
            await ctx.send(embed=create_error_embed("Send Failed", str(e)))
        try:
            os.remove(local_path)
        except Exception:
            pass
    else:
        await ctx.send(embed=create_error_embed("Failed", res))

# ===================== SNAPSHOT COMMANDS =====================
@bot.command(name="snapshot")
async def snapshot_command(ctx, vps_number: int, snapshot_name: str = None):
    uid = str(ctx.author.id)
    vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    v = vl[vps_number - 1]
    if v.get("vtype", "lxc") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "LXC only."))
        return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    sn = snapshot_name or f"snap-{int(time.time())}-{secrets.token_hex(2)}"
    if not re.match(r"^[A-Za-z0-9_.-]+$", sn):
        await ctx.send(embed=create_error_embed("Invalid", "Snapshot name: alnum/._- only."))
        return
    sm = await ctx.send(embed=create_info_embed("📸 Creating Snapshot", f"`{sn}`..."))
    ok, msg = await create_snapshot(v["container_name"], v.get("node_id", 1), sn)
    await sm.edit(embed=create_success_embed("Done", msg) if ok else create_error_embed("Failed", msg))

@bot.command(name="snapshots")
async def snapshots_command(ctx, vps_number: int):
    uid = str(ctx.author.id)
    vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    v = vl[vps_number - 1]
    if v.get("vtype", "lxc") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "LXC only."))
        return
    snaps = get_snapshots(v["container_name"])
    e = create_info_embed("📸 Snapshots", f"**VPS ID:** `#{vps_number}` • `{v['container_name']}`")
    if not snaps:
        add_field(e, "Snapshots", "None.")
    else:
        add_field(e, "Available", "\n".join(f"**ID {s['id']}** `{s['snapshot_name']}` {s['size']}" for s in snaps[:15]))
    set_footer(e)
    await ctx.send(embed=e)

@bot.command(name="restore")
async def restore_command(ctx, vps_number: int, snapshot_id: int):
    uid = str(ctx.author.id)
    vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    v = vl[vps_number - 1]
    if v.get("vtype", "lxc") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "LXC only."))
        return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    sm = await ctx.send(embed=create_info_embed("♻️ Restoring", f"ID {snapshot_id}..."))
    ok, msg = await restore_snapshot(v["container_name"], v.get("node_id", 1), snapshot_id)
    await sm.edit(embed=create_success_embed("Done", msg) if ok else create_error_embed("Failed", msg))

@bot.command(name="bandwidth")
async def bandwidth_command(ctx, vps_number: int):
    uid = str(ctx.author.id)
    vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    v = vl[vps_number - 1]
    if v.get("vtype", "lxc") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "LXC only."))
        return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    bw = await get_container_bandwidth(v["container_name"], v.get("node_id", 1))
    e = create_info_embed("📶 Bandwidth (since boot)", f"**VPS ID:** `#{vps_number}` • `{v['container_name']}`")
    add_field(e, "RX", f"`{format_bytes(bw['rx_bytes'])}`", True)
    add_field(e, "TX", f"`{format_bytes(bw['tx_bytes'])}`", True)
    set_footer(e)
    await ctx.send(embed=e)

@bot.command(name="firewall")
async def firewall_command(ctx, vps_number: int, protocol: str = None, port: int = None, source: str = "any", action: str = "allow"):
    uid = str(ctx.author.id)
    vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    v = vl[vps_number - 1]
    if v.get("vtype", "lxc") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "LXC only."))
        return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    if not protocol or not port:
        rules = get_firewall_rules(v["container_name"])
        e = create_info_embed("🔒 Firewall", f"**VPS ID:** `#{vps_number}` • `{v['container_name']}`")
        if not rules:
            add_field(e, "Rules", "None.")
        else:
            add_field(e, "Rules", "\n".join(f"**{r['id']}** {r['action']} {r['protocol']}/{r['port']} from {r['source']}" for r in rules[:15]))
        add_field(e, "Add", f"`{bot.command_prefix}firewall <vps#> <tcp/udp> <port> [source] [allow/deny]`")
        set_footer(e)
        await ctx.send(embed=e)
        return
    ok, msg = await add_firewall_rule(v["container_name"], v.get("node_id", 1), protocol, port, source, action)
    await ctx.send(embed=create_success_embed("Added", msg) if ok else create_error_embed("Failed", msg))

# ===================== REALLOCATE =====================
@bot.command(name="reallocate")
@is_admin()
async def reallocate(ctx, vps_number: int, target_node_id: int, user: discord.Member = None):
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    requester_id = str(ctx.author.id)
    owner_id = str(user.id) if user else requester_id
    vl = vps_data.get(owner_id, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    tv = vl[vps_number - 1]
    if tv.get("vtype", "lxc") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "LXC only."))
        return
    src = tv.get("node_id", 1)
    if not get_node(target_node_id):
        await ctx.send(embed=create_error_embed("Invalid", "Target node not found."))
        return
    if src == target_node_id:
        await ctx.send(embed=create_error_embed("Same Node", "Already on this node."))
        return
    cname = tv["container_name"]
    sm = await ctx.send(embed=create_info_embed("🚚 Reallocating", f"**VPS ID:** `#{vps_number}` • `{cname}` → node {target_node_id}..."))
    ok, msg = await reallocate_vps(cname, src, target_node_id)
    if ok:
        tv["node_id"] = target_node_id
        await save_vps_data_async()
    await sm.edit(embed=create_success_embed("✅ Migrated", msg) if ok else create_error_embed("Failed", msg))

# ===================== NODES =====================
@bot.command(name="nodes")
@is_admin()
async def nodes_command(ctx):
    nodes = get_nodes()
    e = create_info_embed("🖥️ Nodes", f"Total: {len(nodes)}")
    for n in nodes:
        used = get_current_vps_count(n["id"])
        add_field(
            e,
            f"Node #{n['id']}: {n['name']}",
            f"**Location:** {n.get('location', 'Unknown')}\n"
            f"**Host:** `{n.get('host', '127.0.0.1')}`\n"
            f"**Capacity:** {used}/{n.get('total_vps', 100)} VPS used",
            False
        )
    set_footer(e)
    await ctx.send(embed=e)

@bot.command(name="add-node")
@is_admin()
async def add_node(ctx, name: str, location: str, host: str, total_vps: int = 100):
    if total_vps <= 0:
        await ctx.send(embed=create_error_embed("Invalid", "total_vps must be positive."))
        return
    nodes = get_nodes()
    new_id = max([n.get("id", 0) for n in nodes] + [0]) + 1
    nodes.append({"id": new_id, "name": name, "location": location, "host": host, "total_vps": total_vps})
    _atomic_write_json(NODES_FILE, nodes)
    _nodes_cache["data"] = None
    log_audit(ctx.author.id, "add-node", name, f"host={host} total={total_vps}")
    e = create_success_embed("Node Added", f"**ID:** `{new_id}`\n**Name:** `{name}`\n**Location:** `{location}`\n**Host:** `{host}`\n**Capacity:** {total_vps}")
    set_footer(e)
    await ctx.send(embed=e)

@bot.command(name="remove-node")
@is_admin()
async def remove_node(ctx, node_id: int):
    nodes = get_nodes()
    if node_id == 1:
        await ctx.send(embed=create_error_embed("Denied", "Cannot remove default Local Node (ID 1)."))
        return
    found = next((n for n in nodes if int(n.get("id", 0)) == int(node_id)), None)
    if not found:
        await ctx.send(embed=create_error_embed("Not Found", f"Node ID {node_id} not found."))
        return
    used = get_current_vps_count(node_id)
    if used > 0:
        await ctx.send(embed=create_error_embed("In Use", f"Node #{node_id} has {used} VPS. Migrate/delete them first."))
        return
    nodes = [n for n in nodes if int(n.get("id", 0)) != int(node_id)]
    _atomic_write_json(NODES_FILE, nodes)
    _nodes_cache["data"] = None
    log_audit(ctx.author.id, "remove-node", str(node_id))
    await ctx.send(embed=create_success_embed("Node Removed", f"Node ID `{node_id}` deleted."))

# ===================== REINSTALL VIEW =====================
class ReinstallOSSelectView(discord.ui.View):
    def __init__(self, parent_view, container_name, owner_id, actual_idx, ram_gb, cpu, storage_gb, node_id):
        super().__init__(timeout=300)
        self.parent_view, self.container_name, self.owner_id = parent_view, container_name, owner_id
        self.actual_idx, self.ram_gb, self.cpu, self.storage_gb, self.node_id = actual_idx, ram_gb, cpu, storage_gb, node_id
        self.select = discord.ui.Select(placeholder="Select OS",
                                        options=[discord.SelectOption(label=o["label"], value=o["value"]) for o in OS_OPTIONS[:25]])
        self.select.callback = self.select_os
        self.add_item(self.select)

    async def select_os(self, interaction):
        os_version = self.select.values[0]
        self.select.disabled = True
        await interaction.response.edit_message(embed=create_info_embed("Reinstalling", f"Deploying {os_version}..."), view=self)
        try:
            q = shlex.quote(self.container_name)
            await execute_lxc(self.container_name, f"init {shlex.quote(os_version)} {q} -s {shlex.quote(DEFAULT_STORAGE_POOL)}", self.node_id, 300)
            await execute_lxc(self.container_name, f"config set {q} limits.memory {int(self.ram_gb)*1024}MB", self.node_id)
            await execute_lxc(self.container_name, f"config set {q} limits.cpu {int(self.cpu)}", self.node_id)
            await execute_lxc(self.container_name, f"config device set {q} root size={int(self.storage_gb)}GB", self.node_id)
            await apply_lxc_config(self.container_name, self.node_id)
            await safe_start_container(self.container_name, self.node_id)
            await apply_internal_permissions(self.container_name, self.node_id)
            root_password = await setup_ssh_access(self.container_name, self.node_id)
            pinggy_address = await establish_pinggy_tunnel(self.container_name, self.node_id)
            updated = False
            for vl in vps_data.values():
                for t in vl:
                    if t.get("container_name") == self.container_name:
                        t["os_version"] = os_version
                        t["status"] = "running"
                        t["suspended"] = False
                        t["created_at"] = datetime.now().isoformat()
                        t["root_password"] = root_password
                        t["pinggy_address"] = pinggy_address
                        t["config"] = f"{self.ram_gb}GB RAM / {self.cpu} CPU / {self.storage_gb}GB Disk"
                        updated = True
                        break
                if updated:
                    break
            if updated:
                await save_vps_data_async()
            await interaction.followup.send(embed=create_success_embed("Reinstall Complete", f"`{self.container_name}`"), ephemeral=True)
            self.stop()
        except Exception as e:
            await interaction.followup.send(embed=create_error_embed("Reinstall Failed", str(e)[:1000]), ephemeral=True)
            self.stop()

# ===================== MANAGE VIEW =====================
class ManageView(discord.ui.View):
    def __init__(self, user_id, vps_list, is_shared=False, owner_id=None, is_admin=False, actual_index=None):
        super().__init__(timeout=1800)
        self.user_id, self.vps_list, self.selected_index = user_id, vps_list[:], None
        self.is_shared, self.owner_id, self.is_admin, self.actual_index = is_shared, owner_id or user_id, is_admin, actual_index
        self.indices = list(range(len(vps_list)))
        self.initial_embed = None
        self.select = None
        if len(vps_list) > 1:
            opts = [discord.SelectOption(label=f"VPS #{i+1} ({v.get('config','Custom')})",
                                         description=f"Status: {v.get('status','unknown')}", value=str(i))
                    for i, v in enumerate(vps_list)]
            self.select = discord.ui.Select(placeholder="Select a VPS", options=opts)
            self.select.callback = self.select_vps
            self.add_item(self.select)
            self.initial_embed = create_embed("VPS Management", "Select a VPS")
        else:
            self.selected_index = 0
            self.add_action_buttons()

    async def get_initial_embed(self):
        if self.initial_embed is None or (len(self.vps_list) == 1):
            self.initial_embed = await self.create_vps_embed(self.selected_index or 0)
        return self.initial_embed

    async def create_vps_embed(self, index):
        try:
            v = self.vps_list[index]
        except Exception:
            return create_error_embed("VPS Gone", "This VPS no longer exists.")
        node = get_node(v.get("node_id", 1))
        node_name = node["name"] if node else "Unknown"
        status = v.get("status", "unknown")
        suspended = v.get("suspended", False)
        color = 0x00FF88 if status == "running" and not suspended else 0xFFAA00 if suspended else 0xFF3366
        cname = v["container_name"]
        vt = "KVM" if v.get("vtype") == "kvm" else "LXC"
        if self.is_shared:
            vps_number = (self.actual_index if self.actual_index is not None else 0) + 1
        else:
            actual_idx = self.indices[self.selected_index] if self.selected_index is not None else 0
            vps_number = actual_idx + 1
        if vt == "LXC" and LXC_AVAILABLE:
            stats = await get_container_stats(cname, v.get("node_id", 1))
        elif vt == "KVM":
            stats = {"status": kvm_get_state(cname), "cpu_seconds": 0.0, "cpu": 0.0,
                     "ram": {"used": 0, "total": 0, "pct": 0}, "disk": "N/A", "uptime": "KVM"}
        else:
            stats = {"status": "unknown", "cpu_seconds": 0.0, "cpu": 0.0,
                     "ram": {"used": 0, "total": 0, "pct": 0}, "disk": "N/A", "uptime": "N/A"}
        st = stats["status"].upper() + (" (SUSPENDED)" if suspended else "")
        e = create_embed(f"VPS Management [{vt}]", f"**VPS ID:** `#{vps_number}`\nContainer: `{cname}` on {node_name}", color)
        add_field(e, "📊 Resources",
                  f"**VPS ID:** `#{vps_number}`\n**Config:** {v.get('config','Custom')}\n**Status:** `{st}`\n**OS:** {v.get('os_version','ubuntu:22.04')}")
        add_field(e, "📈 Usage",
                  f"**CPU time:** {stats.get('cpu_seconds', 0):.1f}s\n**Memory:** {stats['ram']['used']}/{stats['ram']['total']} MB\n**Uptime:** {stats['uptime']}")
        pa = v.get("pinggy_address")
        if pa and ":" in pa:
            th, tp = pa.split(":", 1)
            add_field(e, "🔌 Tunnel", f"`{th}:{tp}`\n```ssh root@{th} -p {tp}```")
        set_footer(e)
        return e

    def add_action_buttons(self):
        def make_cb(action_name):
            async def cb(interaction):
                await self.action_callback(interaction, action_name)
            return cb

        row0 = [("▶ Start", discord.ButtonStyle.success, "start"), ("⏸ Stop", discord.ButtonStyle.secondary, "stop"),
                ("🔄 Restart", discord.ButtonStyle.primary, "restart"), ("🔑 SSH", discord.ButtonStyle.primary, "tmate"),
                ("🖥️ SSHX", discord.ButtonStyle.primary, "sshx")]
        for lbl, sty, act in row0:
            b = discord.ui.Button(label=lbl, style=sty, row=0)
            b.callback = make_cb(act)
            self.add_item(b)

        row1 = [("📊 Stats", discord.ButtonStyle.secondary, "stats"), ("🔄 Reinstall", discord.ButtonStyle.danger, "reinstall"),
                ("➕ Add Port", discord.ButtonStyle.primary, "addport"), ("🔐 Change Pass", discord.ButtonStyle.danger, "changepass"),
                ("🔌 Reconnect", discord.ButtonStyle.primary, "reconnect_tunnel")]
        for lbl, sty, act in row1:
            b = discord.ui.Button(label=lbl, style=sty, row=1)
            b.callback = make_cb(act)
            self.add_item(b)

        row2 = [("📸 Snapshot", discord.ButtonStyle.secondary, "snapshot"), ("♻️ Restore", discord.ButtonStyle.secondary, "restore"),
                ("📶 Bandwidth", discord.ButtonStyle.secondary, "bandwidth"), ("📁 Files", discord.ButtonStyle.secondary, "files"),
                ("📤 Upload", discord.ButtonStyle.secondary, "upload")]
        for lbl, sty, act in row2:
            b = discord.ui.Button(label=lbl, style=sty, row=2)
            b.callback = make_cb(act)
            self.add_item(b)

        if self.is_admin:
            row3 = [("⚙️ Apply Perms", discord.ButtonStyle.secondary, "applyperm"), ("🌐 Public IP", discord.ButtonStyle.primary, "publicip"),
                    ("🚚 Migrate", discord.ButtonStyle.primary, "reallocate"), ("🚫 Suspend", discord.ButtonStyle.danger, "suspend"),
                    ("🗑️ Delete", discord.ButtonStyle.danger, "delete")]
            for lbl, sty, act in row3:
                b = discord.ui.Button(label=lbl, style=sty, row=3)
                b.callback = make_cb(act)
                self.add_item(b)

    async def select_vps(self, interaction):
        if str(interaction.user.id) != self.user_id and not self.is_admin:
            await interaction.response.send_message(embed=create_error_embed("Access Denied", "Not your VPS!"), ephemeral=True)
            return
        self.selected_index = int(self.select.values[0])
        await interaction.response.defer()
        if not any(isinstance(i, discord.ui.Button) for i in self.children):
            self.add_action_buttons()
        await interaction.edit_original_response(embed=await self.create_vps_embed(self.selected_index), view=self)

    async def action_callback(self, interaction, action):
        if str(interaction.user.id) != self.user_id and not self.is_admin:
            await interaction.response.send_message(embed=create_error_embed("Access Denied", "Not your VPS!"), ephemeral=True)
            return
        if self.selected_index is None:
            await interaction.response.send_message(embed=create_error_embed("No VPS", "Select first."), ephemeral=True)
            return
        actual_idx = self.actual_index if self.is_shared else self.indices[self.selected_index]
        try:
            v = vps_data[self.owner_id][actual_idx]
        except Exception:
            await interaction.response.send_message(embed=create_error_embed("VPS Gone", "VPS no longer exists."), ephemeral=True)
            return
        suspended = v.get("suspended", False)
        if suspended and not self.is_admin and action not in ("stats",):
            await interaction.response.send_message(embed=create_error_embed("Suspended", "VPS suspended."), ephemeral=True)
            return
        cname, node_id = v["container_name"], v.get("node_id", 1)
        vt = v.get("vtype", "lxc")

        if action == "stats":
            await interaction.response.defer(ephemeral=True)
            se = create_info_embed("📈 Stats", f"`{cname}`")
            if vt == "kvm":
                add_field(se, "Status", f"`{kvm_get_state(cname).upper()}`", True)
            else:
                stats = await get_container_stats(cname, node_id)
                add_field(se, "Status", f"`{stats['status'].upper()}`", True)
                add_field(se, "CPU time", f"{stats.get('cpu_seconds', 0):.1f}s", True)
                add_field(se, "RAM", f"{stats['ram']['used']}/{stats['ram']['total']} MB", True)
                add_field(se, "Uptime", stats["uptime"], True)
            set_footer(se)
            await interaction.followup.send(embed=se, ephemeral=True)
            return

        if action == "start":
            await interaction.response.defer(ephemeral=True)
            try:
                if vt == "kvm":
                    await kvm_start(cname)
                else:
                    await safe_start_container(cname, node_id)
                    await apply_internal_permissions(cname, node_id)
                    await recreate_port_forwards(cname)
                v["status"] = "running"
                await save_vps_data_async()
                await interaction.followup.send(embed=create_success_embed("Started", f"`{cname}`"), ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Start Failed", str(e)[:500]), ephemeral=True)
            return

        if action == "stop":
            await interaction.response.defer(ephemeral=True)
            try:
                if vt == "kvm":
                    await kvm_stop(cname)
                else:
                    await execute_lxc(cname, f"stop {shlex.quote(cname)}", node_id, 120)
                v["status"] = "stopped"
                await save_vps_data_async()
                await interaction.followup.send(embed=create_success_embed("Stopped", f"`{cname}`"), ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Stop Failed", str(e)[:500]), ephemeral=True)
            return

        if action == "restart":
            await interaction.response.defer(ephemeral=True)
            try:
                if vt == "kvm":
                    await kvm_stop(cname)
                    await asyncio.sleep(2)
                    await kvm_start(cname)
                else:
                    try:
                        await execute_lxc(cname, f"stop {shlex.quote(cname)}", node_id, 120)
                    except Exception:
                        pass
                    await safe_start_container(cname, node_id)
                    await apply_internal_permissions(cname, node_id)
                    await recreate_port_forwards(cname)
                v["status"] = "running"
                await save_vps_data_async()
                await interaction.followup.send(embed=create_success_embed("Restarted", f"`{cname}`"), ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Restart Failed", str(e)[:500]), ephemeral=True)
            return

        if action == "tmate":
            await interaction.response.defer(ephemeral=True)
            emb = create_embed("🔑 SSH Access", f"`{cname}`", 0x00FF88)
            pa = v.get("pinggy_address")
            if pa and ":" in pa:
                th, tp = pa.split(":", 1)
                add_field(emb, "Host", f"`{th}`", True)
                add_field(emb, "Port", f"`{tp}`", True)
                add_field(emb, "User", "`root`", True)
                add_field(emb, "Password", f"`{v.get('root_password','')}`", False)
                add_field(emb, "Command", f"```ssh root@{th} -p {tp}```", False)
            else:
                add_field(emb, "Tunnel", "❌ No tunnel.", False)
                add_field(emb, "Password", f"`{v.get('root_password','')}`", False)
            set_footer(emb)
            try:
                await interaction.user.send(embed=emb)
                await interaction.followup.send(embed=create_success_embed("SSH Sent", "Check DMs!"), ephemeral=True)
            except discord.Forbidden:
                await interaction.followup.send(embed=emb, ephemeral=True)
            return

        if action == "sshx":
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            try:
                await interaction.followup.send(embed=create_info_embed("SSHX", f"Installing/starting SSHX for `{cname}`... up to 50s"), ephemeral=True)
                url = await establish_sshx(cname, node_id)
                if not url:
                    await interaction.followup.send(embed=create_error_embed("SSHX Failed", "No URL returned."), ephemeral=True)
                    return
                emb = create_embed("🌟 🌐 SSHX Link", f"SSHX web terminal for VPS `{cname}`:", 0xFFD700)
                add_field(emb, "➤ 🔗 Link", f"`{url}`", False)
                add_field(emb, "➤ ⚠️ Note", "This link gives full terminal access. Do not share it.", False)
                set_footer(emb)
                try:
                    await interaction.user.send(embed=emb)
                    await interaction.followup.send(embed=create_success_embed("SSHX Ready", "Check DMs!"), ephemeral=True)
                except discord.Forbidden:
                    await interaction.followup.send(embed=emb, ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("SSHX Error", str(e)[:1000]), ephemeral=True)
            return

        if action == "reinstall":
            if self.is_admin or self.is_shared:
                await interaction.response.send_message(embed=create_error_embed("Denied", "Owner only."), ephemeral=True)
                return
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            ram_gb = parse_ram_gb(v.get("ram", "1"))
            cpu = int(float(str(v.get("cpu", "1")).replace("CPU", "").strip() or 1))
            storage_gb = parse_ram_gb(v.get("storage", "10"))
            ce = create_warning_embed("Reinstall", f"⚠️ Erases `{cname}`. Continue?")
            parent_view = self

            class CV(discord.ui.View):
                def __init__(self, p):
                    super().__init__(timeout=60)
                    self.p = p

                @discord.ui.button(label="Confirm", style=discord.ButtonStyle.danger)
                async def confirm(self, inter, item):
                    await inter.response.defer(ephemeral=True)
                    try:
                        await execute_lxc(cname, f"delete {shlex.quote(cname)} --force", node_id, 120)
                        osv = ReinstallOSSelectView(parent_view, cname, parent_view.owner_id, actual_idx,
                                                    ram_gb, cpu, storage_gb, node_id)
                        await inter.followup.send(embed=create_info_embed("Select OS", "Choose"), view=osv, ephemeral=True)
                    except Exception as e:
                        await inter.followup.send(embed=create_error_embed("Failed", str(e)[:500]), ephemeral=True)

                @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
                async def cancel(self, inter, item):
                    await inter.response.edit_message(embed=await self.p.create_vps_embed(self.p.selected_index), view=self.p)

            await interaction.response.send_message(embed=ce, view=CV(self), ephemeral=True)
            return

        if action == "addport":
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            owner_id = self.owner_id
            cname_, node_id_ = cname, node_id

            class APM(discord.ui.Modal, title="Add Port"):
                pp = discord.ui.TextInput(label="VPS Port (1-65535)", max_length=5)

                async def on_submit(self, mi):
                    await mi.response.defer(ephemeral=True)
                    try:
                        vp = int(self.pp.value)
                    except Exception:
                        await mi.followup.send(embed=create_error_embed("Invalid", "1-65535"), ephemeral=True)
                        return
                    if vp < 1 or vp > 65535:
                        await mi.followup.send(embed=create_error_embed("Invalid", "1-65535"), ephemeral=True)
                        return
                    alloc = get_user_allocation(owner_id)
                    used = get_user_used_ports(owner_id)
                    if used >= alloc:
                        await mi.followup.send(embed=create_error_embed("Quota", f"Alloc: {alloc}, Used: {used}"), ephemeral=True)
                        return
                    hp, err = await create_port_forward(owner_id, cname_, vp, node_id_)
                    if hp:
                        pub = await get_public_ip()
                        pub_s = pub or "127.0.0.1"
                        await mi.followup.send(embed=create_success_embed("Port Created", f"`{pub_s}:{hp}` → VPS:{vp}"), ephemeral=True)
                    else:
                        await mi.followup.send(embed=create_error_embed("Failed", err or "Could not assign"), ephemeral=True)

            await interaction.response.send_modal(APM())
            return

        if action == "changepass":
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            try:
                np = generate_password()
                inner = f"echo {shlex.quote('root:' + np)} | chpasswd"
                await execute_lxc(cname, f"exec {shlex.quote(cname)} -- bash -c {shlex.quote(inner)}", node_id, 60)
                v["root_password"] = np
                await save_vps_data_async()
                await interaction.followup.send(embed=create_success_embed("Changed", f"New: `{np}`"), ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Failed", str(e)[:500]), ephemeral=True)
            return

        if action == "reconnect_tunnel":
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            try:
                na = await establish_pinggy_tunnel(cname, node_id)
                v["pinggy_address"] = na
                await save_vps_data_async()
                if na and ":" in na:
                    th, tp = na.split(":", 1)
                    await interaction.followup.send(embed=create_success_embed("Reconnected", f"`{th}:{tp}`"), ephemeral=True)
                else:
                    await interaction.followup.send(embed=create_error_embed("Failed", "No tunnel"), ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Failed", str(e)[:500]), ephemeral=True)
            return

        if action == "snapshot":
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            sn = f"snap-{int(time.time())}-{secrets.token_hex(2)}"
            ok, msg = await create_snapshot(cname, node_id, sn)
            await interaction.followup.send(embed=create_success_embed("Snapshot", msg) if ok else create_error_embed("Failed", msg), ephemeral=True)
            return

        if action == "restore":
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            snaps = get_snapshots(cname)
            if not snaps:
                await interaction.response.send_message(embed=create_error_embed("None", "No snapshots"), ephemeral=True)
                return
            opts = [discord.SelectOption(label=f"{s['snapshot_name']} ({s['size']})", value=str(s["id"])) for s in snaps[:25]]

            class SV(discord.ui.View):
                def __init__(self, p):
                    super().__init__(timeout=120)
                    self.p = p

                @discord.ui.select(placeholder="Select snapshot", options=opts)
                async def sel(self, inter, select):
                    await inter.response.defer(ephemeral=True)
                    ok, msg = await restore_snapshot(cname, node_id, int(select.values[0]))
                    await inter.followup.send(embed=create_success_embed("Restored", msg) if ok else create_error_embed("Failed", msg), ephemeral=True)

            await interaction.response.send_message(embed=create_info_embed("Restore", "Select"), view=SV(self), ephemeral=True)
            return

        if action == "bandwidth":
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            bw = await get_container_bandwidth(cname, node_id)
            e = create_info_embed("📶 Bandwidth (since boot)", f"`{cname}`")
            add_field(e, "RX", f"`{format_bytes(bw['rx_bytes'])}`", True)
            add_field(e, "TX", f"`{format_bytes(bw['tx_bytes'])}`", True)
            set_footer(e)
            await interaction.followup.send(embed=e, ephemeral=True)
            return

        if action == "files":
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            ok, out = await list_vps_files(cname, node_id, "/root")
            e = create_info_embed("📁 Files", f"`{cname}` `/root`")
            add_field(e, "Listing", out[:1000] if out else "Empty")
            set_footer(e)
            await interaction.followup.send(embed=e, ephemeral=True)
            return

        if action == "upload":
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            cname_, node_id_ = cname, node_id

            class UploadModal(discord.ui.Modal, title="Upload file to /root"):
                url_in = discord.ui.TextInput(label="Direct file URL", placeholder="https://example.com/file.zip", required=True)
                fname = discord.ui.TextInput(label="Filename (optional)", placeholder="file.zip", required=False)

                async def on_submit(self, mi):
                    await mi.response.defer(ephemeral=True)
                    try:
                        url = self.url_in.value.strip()
                        if not is_safe_url(url):
                            await mi.followup.send(embed=create_error_embed("Blocked", "Unsafe URL (private/loopback/scheme)."), ephemeral=True)
                            return
                        raw_fn = self.fname.value.strip() or os.path.basename(url.split("?")[0])
                        fn = sanitize_filename(raw_fn)
                        local_path = str(UPLOAD_DIR / fn)
                        r = await asyncio.to_thread(lambda: _safe_fetch(url, timeout=90))
                        with open(local_path, "wb") as f:
                            f.write(r.content)
                        ok, res = await upload_file_to_vps(cname_, node_id_, local_path, f"/root/{fn}")
                        if ok:
                            msg = f"`{fn}` → `/root`"
                            if is_zip_file(fn):
                                ok2, res2 = await extract_archive_in_vps(cname_, node_id_, f"/root/{fn}", "/root")
                                if ok2:
                                    msg += f"\nExtracted: {res2[:200]}"
                            await mi.followup.send(embed=create_success_embed("Uploaded", msg), ephemeral=True)
                        else:
                            await mi.followup.send(embed=create_error_embed("Upload Failed", res), ephemeral=True)
                        try:
                            os.remove(local_path)
                        except Exception:
                            pass
                    except Exception as e:
                        await mi.followup.send(embed=create_error_embed("Failed", str(e)[:500]), ephemeral=True)

            await interaction.response.send_modal(UploadModal())
            return

        if not self.is_admin:
            await interaction.response.send_message(embed=create_error_embed("Denied", "Admin only."), ephemeral=True)
            return

        if action == "applyperm":
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            try:
                await apply_lxc_config(cname, node_id)
                if v.get("status") == "running":
                    try:
                        await execute_lxc(cname, f"stop {shlex.quote(cname)}", node_id, 60)
                    except Exception:
                        pass
                    await safe_start_container(cname, node_id)
                await apply_internal_permissions(cname, node_id)
                rd = await recreate_port_forwards(cname)
                await interaction.followup.send(embed=create_success_embed("Applied", f"Re-added: {rd}"), ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Failed", str(e)[:500]), ephemeral=True)
            return

        if action == "publicip":
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            info = await assign_public_ip_to_vps(cname, node_id)
            if not info:
                await interaction.followup.send(embed=create_error_embed("Failed", "Could not assign public IP (need public IP + container IP)."), ephemeral=True)
                return
            v["public_ip"] = info["public_ip"]
            await save_vps_data_async()
            await interaction.followup.send(embed=create_success_embed("Public IP", f"`{info['public_ip']}:{info['host_port']}`"), ephemeral=True)
            return

        if action == "reallocate":
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            cur_cname = cname
            cur_node_id = node_id
            nodes = [n for n in get_nodes() if int(n["id"]) != int(cur_node_id)]
            if not nodes:
                await interaction.response.send_message(embed=create_error_embed("None", "No other node"), ephemeral=True)
                return
            opts = [discord.SelectOption(label=n["name"], value=str(n["id"])) for n in nodes[:25]]

            class RV(discord.ui.View):
                def __init__(self, p):
                    super().__init__(timeout=120)
                    self.p = p

                @discord.ui.select(placeholder="Target node", options=opts)
                async def sel(self, inter, select):
                    await inter.response.defer(ephemeral=True)
                    try:
                        tid = int(select.values[0])
                        ok, msg = await reallocate_vps(cur_cname, cur_node_id, tid)
                        if ok:
                            v["node_id"] = tid
                            await save_vps_data_async()
                        await inter.followup.send(embed=create_success_embed("Migrated", msg) if ok else create_error_embed("Failed", msg), ephemeral=True)
                    except Exception as e:
                        await inter.followup.send(embed=create_error_embed("Migrate Error", str(e)[:500]), ephemeral=True)

            await interaction.response.send_message(embed=create_info_embed("Migrate", "Select target"), view=RV(self), ephemeral=True)
            return

        if action == "suspend":
            await interaction.response.defer(ephemeral=True)
            v["suspended"] = not v.get("suspended", False)
            v.setdefault("suspension_history", []).append(
                {"time": datetime.now().isoformat(), "action": "suspend" if v["suspended"] else "unsuspend", "by": str(interaction.user.id)}
            )
            try:
                if v["suspended"]:
                    if vt == "kvm":
                        await kvm_stop(cname)
                    else:
                        await execute_lxc(cname, f"stop {shlex.quote(cname)}", node_id, 120)
                    v["status"] = "stopped"
                    await save_vps_data_async()
                    msg = f"`{cname}` suspended"
                else:
                    if vt == "kvm":
                        await kvm_start(cname)
                    else:
                        await safe_start_container(cname, node_id)
                        await apply_internal_permissions(cname, node_id)
                        await recreate_port_forwards(cname)
                    v["status"] = "running"
                    v["suspended"] = False
                    try:
                        exp_dt = datetime.fromisoformat(v.get("expires_at", ""))
                        if exp_dt < datetime.now():
                            v["expires_at"] = (datetime.now() + timedelta(days=30)).isoformat()
                    except Exception:
                        v["expires_at"] = (datetime.now() + timedelta(days=30)).isoformat()
                    await save_vps_data_async()
                    msg = f"`{cname}` unsuspended (expiry extended 30d)"
                await interaction.followup.send(embed=create_success_embed("Suspend", msg), ephemeral=True)
            except Exception as e:
                await save_vps_data_async()
                await interaction.followup.send(embed=create_error_embed("Failed", str(e)[:500]), ephemeral=True)
            return

        if action == "delete":
            ce = create_warning_embed("Delete VPS", f"⚠️ Delete `{cname}`?")
            owner_id = self.owner_id

            class DV(discord.ui.View):
                def __init__(self, p):
                    super().__init__(timeout=60)
                    self.p = p

                @discord.ui.button(label="Confirm", style=discord.ButtonStyle.danger)
                async def confirm(self, inter, item):
                    await inter.response.defer(ephemeral=True)
                    try:
                        if v.get("public_ip"):
                            await remove_public_ip_nat(cname)
                        if vt == "kvm":
                            await kvm_delete(cname)
                        else:
                            await execute_lxc(cname, f"delete {shlex.quote(cname)} --force", node_id, 120)
                        conn = get_db()
                        cur = conn.cursor()
                        cur.execute("DELETE FROM port_forwards WHERE vps_container=?", (cname,))
                        cur.execute("DELETE FROM public_ips WHERE vps_container=?", (cname,))
                        conn.commit()
                        conn.close()
                        for ouid, vl in list(vps_data.items()):
                            if not isinstance(vl, list):
                                continue
                            for i, t in enumerate(vl):
                                if isinstance(t, dict) and t.get("container_name") == cname:
                                    vl.pop(i, None)
                                    break
                            if not vl:
                                del vps_data[ouid]
                        await save_vps_data_async()
                        _persist_iptables()
                        await inter.followup.send(embed=create_success_embed("Deleted", f"`{cname}`"), ephemeral=True)
                    except Exception as e:
                        await inter.followup.send(embed=create_error_embed("Failed", str(e)[:500]), ephemeral=True)

                @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
                async def cancel(self, inter, item):
                    await inter.response.edit_message(embed=await self.p.create_vps_embed(self.p.selected_index), view=self.p)

            await interaction.response.send_message(embed=ce, view=DV(self), ephemeral=True)
            return

# ===================== MANAGE / MYVPS =====================
@bot.command(name="manage")
async def manage_vps(ctx, user: discord.Member = None):
    if user:
        if not is_admin_user(ctx.author.id):
            await ctx.send(embed=create_error_embed("Denied", "Admin only."))
            return
        uid = str(user.id)
        vl = vps_data.get(uid, [])
        if not vl:
            await ctx.send(embed=create_error_embed("None", f"{user.mention} has none."))
            return
        view = ManageView(str(ctx.author.id), vl, is_admin=True, owner_id=uid)
        e = create_info_embed(f"Managing {user.name}", f"For {user.mention} | Total VPS: {len(vl)}")
        await ctx.send(embed=e, view=view)
    else:
        uid = str(ctx.author.id)
        vl = vps_data.get(uid, [])
        if not vl:
            await ctx.send(embed=create_error_embed("None", "No VPS"))
            return
        view = ManageView(uid, vl)
        await ctx.send(embed=await view.get_initial_embed(), view=view)

@bot.command(name="myvps")
async def my_vps(ctx):
    uid = str(ctx.author.id)
    vl = vps_data.get(uid, [])
    if not vl:
        await ctx.send(embed=create_error_embed("None", "No VPS"))
        return
    e = create_info_embed("🖥️ My VPS", "Overview")
    cards = []
    for i, v in enumerate(vl, 1):
        vt = "KVM" if v.get("vtype") == "kvm" else "LXC"
        st = "🟢" if v.get("status") == "running" and not v.get("suspended") else "🔴"
        cards.append(f"**VPS ID: #{i}** `{v['container_name']}` [{vt}] {st}\n`{v.get('config','Custom')}`")
    add_field(e, "Your VPS", "\n\n".join(cards)[:1024])
    set_footer(e)
    await ctx.send(embed=e)

# ===================== PORTS =====================
@bot.command(name="ports")
async def ports_command(ctx, subcmd: str = None, *args):
    uid = str(ctx.author.id)
    p = bot.command_prefix if isinstance(bot.command_prefix, str) else "!"
    alloc = get_user_allocation(uid)
    used = get_user_used_ports(uid)
    avail = alloc - used
    if subcmd is None:
        e = create_info_embed("Ports", f"**Alloc:** {alloc}, **Used:** {used}, **Avail:** {avail}")
        add_field(e, "Commands", f"`{p}ports add <vps#> <port>`\n`{p}ports list`\n`{p}ports remove <id>`")
        set_footer(e)
        await ctx.send(embed=e)
        return
    subcmd = subcmd.lower()
    if subcmd == "add":
        if len(args) < 2:
            await ctx.send(embed=create_error_embed("Usage", f"`{p}ports add <vps#> <port>`"))
            return
        if not LXC_AVAILABLE:
            await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
            return
        try:
            vn, vp = int(args[0]), int(args[1])
        except Exception:
            await ctx.send(embed=create_error_embed("Invalid", "Numbers"))
            return
        vl = vps_data.get(uid, [])
        if vn < 1 or vn > len(vl):
            await ctx.send(embed=create_error_embed("Invalid", "VPS"))
            return
        if used >= alloc:
            await ctx.send(embed=create_error_embed("Quota", f"{used}/{alloc}"))
            return
        v = vl[vn - 1]
        if v.get("status") != "running":
            await ctx.send(embed=create_error_embed("Stopped", "Start VPS first."))
            return
        hp, err = await create_port_forward(uid, v["container_name"], vp, v.get("node_id", 1))
        if hp:
            pub = await get_public_ip()
            pub_s = pub or "127.0.0.1"
            await ctx.send(embed=create_success_embed("Port", f"`{pub_s}:{hp}` → VPS:{vp}"))
        else:
            await ctx.send(embed=create_error_embed("Failed", err or "Could not assign"))
    elif subcmd == "list":
        fw = get_user_forwards(uid)
        e = create_info_embed("Ports", f"**Alloc:** {alloc}, **Used:** {used}")
        if not fw:
            add_field(e, "Forwards", "None")
        else:
            add_field(e, "Active", "\n".join(f"**{f['id']}** {f['vps_port']}→{f['host_port']}" for f in fw[:10]))
        set_footer(e)
        await ctx.send(embed=e)
    elif subcmd == "remove":
        if not args:
            await ctx.send(embed=create_error_embed("Usage", f"`{p}ports remove <id>`"))
            return
        try:
            fid = int(args[0])
        except Exception:
            await ctx.send(embed=create_error_embed("Invalid", "Number"))
            return
        ok, owner = await remove_port_forward(fid)
        if ok and str(owner) != uid and not is_admin_user(uid):
            await ctx.send(embed=create_error_embed("Denied", "Not your forward."))
            return
        await ctx.send(embed=create_success_embed("Removed", f"ID {fid}") if ok else create_error_embed("Not Found", "Not found"))
    else:
        await ctx.send(embed=create_error_embed("Unknown", f"Use `{p}ports` for help."))

@bot.command(name="ports-add-user")
@is_admin()
async def ports_add_user(ctx, amount: int, user: discord.Member):
    if amount <= 0:
        await ctx.send(embed=create_error_embed("Invalid", "Positive"))
        return
    allocate_ports(str(user.id), amount)
    await ctx.send(embed=create_success_embed("Allocated", f"{amount} to {user.mention}. Total: {get_user_allocation(str(user.id))}"))

@bot.command(name="ports-remove-user")
@is_admin()
async def ports_remove_user(ctx, amount: int, user: discord.Member):
    if amount <= 0:
        await ctx.send(embed=create_error_embed("Invalid", "Positive"))
        return
    deallocate_ports(str(user.id), amount)
    await ctx.send(embed=create_success_embed("Deallocated", f"Remaining: {get_user_allocation(str(user.id))}"))

@bot.command(name="ports-revoke")
@is_admin()
async def ports_revoke(ctx, forward_id: int):
    ok, uid = await remove_port_forward(forward_id, is_admin=True)
    await ctx.send(embed=create_success_embed("Revoked", f"ID {forward_id}") if ok else create_error_embed("Not Found", "Not found"))

# ===================== SHARING =====================
@bot.command(name="share-user")
async def share_user(ctx, shared_user: discord.Member, vps_number: int):
    uid = str(ctx.author.id)
    sid = str(shared_user.id)
    if shared_user.bot or shared_user.id == ctx.author.id:
        await ctx.send(embed=create_error_embed("Invalid", "Cannot share with bot or yourself."))
        return
    if uid not in vps_data or vps_number < 1 or vps_number > len(vps_data[uid]):
        await ctx.send(embed=create_error_embed("Invalid", "VPS"))
        return
    v = vps_data[uid][vps_number - 1]
    v.setdefault("shared_with", [])
    if sid in v["shared_with"]:
        await ctx.send(embed=create_error_embed("Shared", "Already"))
        return
    v["shared_with"].append(sid)
    await save_vps_data_async()
    await ctx.send(embed=create_success_embed("Shared", f"#{vps_number} with {shared_user.mention}"))

@bot.command(name="share-ruser")
async def revoke_share(ctx, shared_user: discord.Member, vps_number: int):
    uid = str(ctx.author.id)
    sid = str(shared_user.id)
    if uid not in vps_data or vps_number < 1 or vps_number > len(vps_data[uid]):
        await ctx.send(embed=create_error_embed("Invalid", "VPS"))
        return
    v = vps_data[uid][vps_number - 1]
    v.setdefault("shared_with", [])
    if sid not in v["shared_with"]:
        await ctx.send(embed=create_error_embed("Not Shared", "Not shared"))
        return
    v["shared_with"].remove(sid)
    await save_vps_data_async()
    await ctx.send(embed=create_success_embed("Revoked", f"From {shared_user.mention}"))

@bot.command(name="manage-shared")
async def manage_shared_vps(ctx, owner: discord.Member, vps_number: int):
    oid = str(owner.id)
    uid = str(ctx.author.id)
    if owner.bot:
        await ctx.send(embed=create_error_embed("Invalid", "Bot owner."))
        return
    if oid not in vps_data or vps_number < 1 or vps_number > len(vps_data[oid]):
        await ctx.send(embed=create_error_embed("Invalid", "VPS"))
        return
    v = vps_data[oid][vps_number - 1]
    if uid not in v.get("shared_with", []):
        await ctx.send(embed=create_error_embed("Denied", "No access"))
        return
    view = ManageView(uid, [v], is_shared=True, owner_id=oid, actual_index=vps_number - 1)
    await ctx.send(embed=await view.get_initial_embed(), view=view)

# ===================== CREATE VPS (LXC) =====================
class NodeSelectView(discord.ui.View):
    def __init__(self, ram, cpu, disk, user, ctx):
        super().__init__(timeout=300)
        self.ram, self.cpu, self.disk, self.user, self.ctx = ram, cpu, disk, user, ctx
        options = []
        for n in get_nodes():
            cc = get_current_vps_count(n["id"])
            if cc < n["total_vps"]:
                options.append(discord.SelectOption(label=n["name"], value=str(n["id"]),
                                                    description=f"{n['location']} - {n['total_vps']-cc} free"))
        if not options:
            self.add_item(discord.ui.Select(placeholder="No nodes available", disabled=True))
            self.select = None
        else:
            self.select = discord.ui.Select(placeholder="Select Node", options=options)
            self.select.callback = self.select_node
            self.add_item(self.select)

    async def select_node(self, interaction):
        if str(interaction.user.id) != str(self.ctx.author.id):
            await interaction.response.send_message(embed=create_error_embed("Denied", "Author only"), ephemeral=True)
            return
        node_id = int(self.select.values[0])
        node = get_node(node_id)
        if not node or get_current_vps_count(node_id) >= node.get("total_vps", 100):
            await interaction.response.send_message(embed=create_error_embed("Full", "Node is now full."), ephemeral=True)
            return
        self.select.disabled = True
        await interaction.response.edit_message(view=self)
        os_view = OSSelectView(self.ram, self.cpu, self.disk, self.user, self.ctx, node_id)
        await interaction.followup.send(embed=create_info_embed("Select OS", "Choose OS."), view=os_view)

class OSSelectView(discord.ui.View):
    def __init__(self, ram, cpu, disk, user, ctx, node_id):
        super().__init__(timeout=300)
        self.ram, self.cpu, self.disk, self.user, self.ctx, self.node_id = ram, cpu, disk, user, ctx, node_id
        self.select = discord.ui.Select(placeholder="Select OS",
                                        options=[discord.SelectOption(label=o["label"], value=o["value"]) for o in OS_OPTIONS[:25]])
        self.select.callback = self.select_os
        self.add_item(self.select)

    async def select_os(self, interaction):
        if str(interaction.user.id) != str(self.ctx.author.id):
            await interaction.response.send_message(embed=create_error_embed("Denied", "Author only"), ephemeral=True)
            return
        os_version = self.select.values[0]
        os_label = next((o["label"] for o in OS_OPTIONS if o["value"] == os_version), os_version)
        self.select.disabled = True
        await interaction.response.edit_message(embed=create_info_embed("Creating VPS", f"Deploying {os_version}..."), view=self)
        uid = str(self.user.id)
        vps_data.setdefault(uid, [])
        if not isinstance(vps_data[uid], list):
            vps_data[uid] = []
        vps_count = len(vps_data[uid]) + 1
        cname = f"ranisart-vps-{uid}-{vps_count}-{secrets.token_hex(3)}"
        try:
            q = shlex.quote(cname)
            await execute_lxc(cname, f"init {shlex.quote(os_version)} {q} -s {shlex.quote(DEFAULT_STORAGE_POOL)}", self.node_id, 300)
            await execute_lxc(cname, f"config set {q} limits.memory {int(self.ram)*1024}MB", self.node_id)
            await execute_lxc(cname, f"config set {q} limits.cpu {int(self.cpu)}", self.node_id)
            await execute_lxc(cname, f"config device set {q} root size={int(self.disk)}GB", self.node_id)
            await apply_lxc_config(cname, self.node_id)
            await safe_start_container(cname, self.node_id)
            await apply_internal_permissions(cname, self.node_id)
            root_password = await setup_ssh_access(cname, self.node_id)
            pinggy_address = await establish_pinggy_tunnel(cname, self.node_id)
            config_str = f"{self.ram}GB RAM / {self.cpu} CPU / {self.disk}GB Disk"
            now = datetime.now()
            expire = now + timedelta(days=30)
            vps_info = {
                "container_name": cname, "node_id": self.node_id, "ram": f"{self.ram}GB", "cpu": str(self.cpu),
                "storage": f"{self.disk}GB", "config": config_str, "os_version": os_version, "os_label": os_label,
                "status": "running", "suspended": False, "suspension_history": [],
                "created_at": now.isoformat(), "expires_at": expire.isoformat(),
                "shared_with": [], "root_password": root_password, "pinggy_address": pinggy_address,
                "vtype": "lxc", "public_ip": ""
            }
            vps_data[uid].append(vps_info)
            await save_vps_data_async()
            _create_cooldowns[uid] = time.time()
            if self.ctx.guild:
                r = await get_or_create_vps_role(self.ctx.guild)
                if r:
                    try:
                        await self.user.add_roles(r)
                    except Exception:
                        pass
            pub = create_embed("🌟 🎉 VPS Created Successfully!", f"Your new VPS is ready to use!\nOwner: {self.user.mention}", 0x00FF88)
            add_field(pub, "➤ 📊 VPS Details",
                      f"**VPS ID:** #{vps_count}\n**Container:** `{cname}`\n**Configuration:** {config_str}\n"
                      f"**Operating System:** `{os_label}`\n**Status:** 🟢 Running")
            dm_ok = True
            dm = create_embed("🌟 🎉 VPS Created Successfully!", "Your new VPS is ready to use!", 0x00FF88)
            add_field(dm, "➤ 📊 VPS Details",
                      f"**VPS ID:** #{vps_count}\n**Container:** `{cname}`\n**Configuration:** {config_str}\n"
                      f"**Operating System:** `{os_label}`\n**Status:** 🟢 Running\n"
                      f"**Created:** {now.strftime('%Y-%m-%d %H:%M:%S')}\n"
                      f"**Expiration:** {expire.strftime('%Y-%m-%d %H:%M:%S')} (30 days)")
            add_field(dm, "➤ 🔐 SSH Credentials & Access",
                      f"🔑 **Login Credentials:**\n**Username:** `root`\n**Password:** `{root_password}`", False)
            if pinggy_address and ":" in pinggy_address:
                th, tp = pinggy_address.split(":", 1)
                add_field(dm, "➤ 🌐 Pinggy SSH Tunnel",
                          f"**Host:** `{th}`\n**Port:** `{tp}`\n```ssh root@{th} -p {tp}```", False)
            else:
                add_field(dm, "➤ 🌐 Pinggy SSH Tunnel",
                          "⚠️ Pinggy could not publish an endpoint during deployment. "
                          "Use **Reconnect Tunnel** in VPS management.", False)
            set_footer(dm)
            try:
                await self.user.send(embed=dm)
            except Exception:
                dm_ok = False
            if dm_ok:
                add_field(pub, "📩 Credentials", "SSH credentials have been sent to your DMs.", False)
            else:
                add_field(pub, "📩 Credentials", f"⚠️ Couldn't DM {self.user.mention}. Enable DMs and use `!ssh {vps_count}`.", False)
            set_footer(pub)
            await interaction.followup.send(embed=pub)
        except Exception as e:
            await interaction.followup.send(embed=create_error_embed("Creation Failed", str(e)[:1000]))

@bot.command(name="create")
@is_admin()
async def create_vps(ctx, ram: int, cpu: int, disk: int, user: discord.Member):
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "Install: `apt install lxc`"))
        return
    if ram < MIN_RAM_GB or ram > MAX_RAM_GB:
        await ctx.send(embed=create_error_embed("Invalid RAM", f"{MIN_RAM_GB}-{MAX_RAM_GB} GB"))
        return
    if cpu < MIN_CPU or cpu > MAX_CPU:
        await ctx.send(embed=create_error_embed("Invalid CPU", f"{MIN_CPU}-{MAX_CPU}"))
        return
    if disk < MIN_DISK_GB or disk > MAX_DISK_GB:
        await ctx.send(embed=create_error_embed("Invalid Disk", f"{MIN_DISK_GB}-{MAX_DISK_GB} GB"))
        return
    if user.bot:
        await ctx.send(embed=create_error_embed("Invalid", "Cannot create for bot."))
        return
    uid = str(user.id)
    if len(vps_data.get(uid, [])) >= MAX_VPS_PER_USER:
        await ctx.send(embed=create_error_embed("Limit", f"Max {MAX_VPS_PER_USER} VPS per user."))
        return
    last = _create_cooldowns.get(uid, 0)
    if time.time() - last < CREATE_COOLDOWN_SECONDS:
        await ctx.send(embed=create_warning_embed("Cooldown", f"Wait {int(CREATE_COOLDOWN_SECONDS - (time.time()-last))}s."))
        return
    view = NodeSelectView(ram, cpu, disk, user, ctx)
    e = create_info_embed("Create VPS", f"For {user.mention}\nSelect node:")
    await ctx.send(embed=e, view=view)

# ===================== CREATE KVM =====================
@bot.command(name="create-kvm")
@is_admin()
async def create_kvm(ctx, ram: int, cpu: int, disk: int, user: discord.Member):
    if not KVM_AVAILABLE:
        await ctx.send(embed=create_error_embed("KVM Not Installed", "Need `virsh` + `virt-install` + `qemu-img`."))
        return
    if ram < MIN_RAM_GB or ram > MAX_RAM_GB or cpu < MIN_CPU or cpu > MAX_CPU or disk < MIN_DISK_GB or disk > MAX_DISK_GB:
        await ctx.send(embed=create_error_embed("Invalid", "Out of range."))
        return
    if user.bot:
        await ctx.send(embed=create_error_embed("Invalid", "Cannot create for bot."))
        return

    class KV(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=300)
            self.select = discord.ui.Select(
                placeholder="Select KVM OS",
                options=[discord.SelectOption(label=o["label"], value=o["value"]) for o in KVM_OS_OPTIONS]
            )
            self.select.callback = self.sel
            self.add_item(self.select)

        async def sel(self, interaction):
            if str(interaction.user.id) != str(ctx.author.id):
                await interaction.response.send_message(embed=create_error_embed("Denied", "Author only"), ephemeral=True)
                return
            os_key = self.select.values[0]
            self.select.disabled = True
            await interaction.response.edit_message(embed=create_info_embed("Creating KVM", os_key), view=self)
            uid = str(user.id)
            vps_data.setdefault(uid, [])
            vps_count = len(vps_data[uid]) + 1
            vm_name = f"ranisart-kvm-{uid}-{vps_count}-{secrets.token_hex(3)}"
            pw = generate_password()
            try:
                await kvm_create_vm(vm_name, ram, cpu, disk, os_key, pw)
                ip = await kvm_get_ip(vm_name, 90)
                vps_info = {"container_name": vm_name, "node_id": 1, "ram": f"{ram}GB", "cpu": str(cpu), "storage": f"{disk}GB",
                            "config": f"{ram}GB RAM / {cpu} CPU / {disk}GB Disk (KVM)", "os_version": os_key, "status": "running",
                            "suspended": False, "suspension_history": [], "created_at": datetime.now().isoformat(),
                            "shared_with": [], "root_password": pw, "pinggy_address": f"{ip}:22" if ip else None,
                            "vtype": "kvm", "public_ip": ""}
                vps_data[uid].append(vps_info)
                await save_vps_data_async()
                if ctx.guild:
                    r = await get_or_create_vps_role(ctx.guild)
                    if r:
                        try:
                            await user.add_roles(r)
                        except Exception:
                            pass
                s = create_success_embed("KVM Created", f"**VPS ID:** `#{vps_count}` • `{vm_name}`")
                if ip:
                    add_field(s, "SSH", f"`ssh root@{ip}`\nPassword: `{pw}`")
                set_footer(s)
                await interaction.followup.send(embed=s)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Failed", str(e)[:1000]))

    e = create_info_embed("Create KVM", f"For {user.mention}\n{ram}GB / {cpu}CPU / {disk}GB\nSelect OS:")
    await ctx.send(embed=e, view=KV())

# ===================== DELETE VPS =====================
@bot.command(name="delete-vps")
@is_admin()
async def delete_vps(ctx, user: discord.Member, vps_number: int, *, reason: str = "No reason"):
    uid = str(user.id)
    if uid not in vps_data or vps_number < 1 or vps_number > len(vps_data[uid]):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    v = vps_data[uid][vps_number - 1]
    cname = v["container_name"]
    ce = create_warning_embed("Delete VPS", f"⚠️ Delete **VPS ID #{vps_number}** `{cname}`?\nReason: {reason}")
    view = discord.ui.View(timeout=60)

    async def confirm_cb(inter):
        if str(inter.user.id) != str(ctx.author.id):
            await inter.response.send_message(embed=create_error_embed("Denied", "Author only"), ephemeral=True)
            return
        await inter.response.defer(ephemeral=True)
        try:
            if v.get("public_ip"):
                await remove_public_ip_nat(cname)
            if v.get("vtype") == "kvm":
                await kvm_delete(cname)
            else:
                await execute_lxc(cname, f"delete {shlex.quote(cname)} --force", v.get("node_id", 1), 120)
            conn = get_db()
            cur = conn.cursor()
            cur.execute("DELETE FROM port_forwards WHERE vps_container=?", (cname,))
            cur.execute("DELETE FROM public_ips WHERE vps_container=?", (cname,))
            conn.commit()
            conn.close()
            for ouid, vl in list(vps_data.items()):
                if not isinstance(vl, list):
                    continue
                for i, t in enumerate(vl):
                    if isinstance(t, dict) and t.get("container_name") == cname:
                        vl.pop(i, None)
                        break
                if not vl:
                    del vps_data[ouid]
            await save_vps_data_async()
            _persist_iptables()
            log_audit(ctx.author.id, "delete-vps", cname, f"owner={uid} reason={reason}")
            await inter.followup.send(embed=create_success_embed("Deleted", f"`{cname}`"), ephemeral=True)
        except Exception as e:
            await inter.followup.send(embed=create_error_embed("Failed", str(e)[:500]), ephemeral=True)

    async def cancel_cb(inter):
        await inter.response.edit_message(embed=create_info_embed("Cancelled", "Deletion cancelled."), view=None)

    btn_ok = discord.ui.Button(label="Confirm Delete", style=discord.ButtonStyle.danger)
    btn_ok.callback = confirm_cb
    btn_no = discord.ui.Button(label="Cancel", style=discord.ButtonStyle.secondary)
    btn_no.callback = cancel_cb
    view.add_item(btn_ok)
    view.add_item(btn_no)
    await ctx.send(embed=ce, view=view)

# ===================== STATUS / AUDIT / ADMINS =====================
@bot.command(name="status")
@is_admin()
async def status_command(ctx):
    total = running = stopped = suspended = kvm_count = lxc_count = 0
    for vl in vps_data.values():
        for v in vl:
            total += 1
            if v.get("suspended"):
                suspended += 1
            if v.get("status") == "running":
                running += 1
            elif v.get("status") == "stopped":
                stopped += 1
            if v.get("vtype") == "kvm":
                kvm_count += 1
            else:
                lxc_count += 1
    e = create_info_embed("📊 Bot Status", f"**{BOT_NAME}** v{BOT_VERSION}")
    add_field(e, "VPS", f"**Total:** {total}\n**Running:** {running}\n**Stopped:** {stopped}\n**Suspended:** {suspended}", True)
    add_field(e, "Types", f"**LXC:** {lxc_count}\n**KVM:** {kvm_count}", True)
    add_field(e, "Tools", f"**LXC:** {'✅' if LXC_AVAILABLE else '❌'}\n**Docker:** {'✅' if DOCKER_AVAILABLE else '❌'}\n**KVM:** {'✅' if KVM_AVAILABLE else '❌'}", True)
    add_field(e, "Host Uptime", get_uptime(), True)
    add_field(e, "Nodes", str(len(get_nodes())), True)
    set_footer(e)
    await ctx.send(embed=e)

@bot.command(name="audit-log")
@is_admin()
async def audit_log_command(ctx, limit: int = 20):
    limit = max(1, min(limit, 100))
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,))
        rows = cur.fetchall()
        conn.close()
    except Exception:
        rows = []
    e = create_info_embed("📜 Audit Log", f"Last {len(rows)} entries")
    if not rows:
        add_field(e, "Entries", "None.")
    else:
        lines = []
        for r in rows[:limit]:
            ts = (r["timestamp"] or "")[:19]
            lines.append(f"`{ts}` **{r['action']}** by <@{r['user_id']}> → `{r['target']}`" + (f" ({r['extra'][:40]})" if r['extra'] else ""))
        add_field(e, "Recent", "\n".join(lines)[:1024])
    set_footer(e)
    await ctx.send(embed=e)

@bot.command(name="admin-add")
@is_admin()
async def admin_add(ctx, user: discord.Member):
    uid = str(user.id)
    if uid in admin_data["admins"] or uid in main_admin_ids:
        await ctx.send(embed=create_error_embed("Already", "Already admin."))
        return
    admin_data["admins"].append(uid)
    save_admin_data()
    log_audit(ctx.author.id, "admin-add", uid)
    await ctx.send(embed=create_success_embed("Admin Added", f"{user.mention} is now admin."))

@bot.command(name="admin-remove")
@is_admin()
async def admin_remove(ctx, user: discord.Member):
    uid = str(user.id)
    if uid in main_admin_ids:
        await ctx.send(embed=create_error_embed("Denied", "Cannot remove main admin."))
        return
    if uid not in admin_data["admins"]:
        await ctx.send(embed=create_error_embed("Not Admin", "Not an admin."))
        return
    admin_data["admins"].remove(uid)
    save_admin_data()
    log_audit(ctx.author.id, "admin-remove", uid)
    await ctx.send(embed=create_success_embed("Admin Removed", f"{user.mention} removed."))

@bot.command(name="add-admin")
@is_main_admin()
async def add_main_admin(ctx, user_id: str):
    if not user_id.isdigit():
        await ctx.send(embed=create_error_embed("Invalid", "Numeric user ID required."))
        return
    if user_id in PROMOTER_IDS:
        await ctx.send(embed=create_error_embed("Already", "Already main admin."))
        return
    SECOND_MAIN_ADMIN_IDS.add(user_id)
    PROMOTER_IDS.add(user_id)
    main_admin_ids.add(user_id)
    save_main_admins(PROMOTER_IDS)
    log_audit(ctx.author.id, "add-admin", user_id)
    await ctx.send(embed=create_success_embed("Main Admin Added", f"`{user_id}`"))

@bot.command(name="remove-admin")
@is_main_admin()
async def remove_main_admin(ctx, user_id: str):
    if user_id == FIRST_MAIN_ADMIN_ID:
        await ctx.send(embed=create_error_embed("Denied", "Cannot remove first admin."))
        return
    if user_id not in PROMOTER_IDS:
        await ctx.send(embed=create_error_embed("Not Found", "Not a main admin."))
        return
    PROMOTER_IDS.discard(user_id)
    SECOND_MAIN_ADMIN_IDS.discard(user_id)
    main_admin_ids.discard(user_id)
    save_main_admins(PROMOTER_IDS)
    log_audit(ctx.author.id, "remove-admin", user_id)
    await ctx.send(embed=create_success_embed("Main Admin Removed", f"`{user_id}`"))

# ===================== RUN =====================
if __name__ == "__main__":
    if not DISCORD_TOKEN:
        print("ERROR: DISCORD_TOKEN env var not set!")
        sys.exit(1)
    try:
        bot.run(DISCORD_TOKEN)
    except Exception as e:
        logger.error(f"Fatal: {e}", exc_info=True)
        sys.exit(1)
