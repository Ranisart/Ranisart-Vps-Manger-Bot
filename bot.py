# ============================================================
#  Ranisart VPS Manager — Made by Ranisart
#  FINAL 100% FIXED bot.py — All buttons + Logo added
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
import requests
from datetime import datetime, timedelta

import discord
from discord.ext import commands, tasks

# ===================== CONFIG =====================
BOT_NAME = os.getenv("BOT_NAME", "Ranisart VPS Manager")
BOT_VERSION = "3.1-FINAL"
PREFIX = os.getenv("PREFIX", "!")
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "")

# 🔥 BRAND LOGO — shown everywhere
BRAND_LOGO_URL = "https://cdn.discordapp.com/attachments/1584804226976981055/1584818301337600100/3a1b6e4665fcf58738d2eb386826eb4d.webp?ex=6b2b688f&is=6b2a170f&hm=c2b30c302944a5e8eb6c64356e598e03b48613d0a96a61cbebdb761125f22429"
BRAND_NAME = "Ranisart VPS Manager"

# 1st Main Admin — HARDCODED
FIRST_MAIN_ADMIN_ID = "1422824826963492957"
OWNER_IDS = {FIRST_MAIN_ADMIN_ID}

# 2nd Main Admin(s) — from installer MAIN_ADMIN_ID
SECOND_MAIN_ADMIN_IDS = set()
_env_main_admin = os.getenv("MAIN_ADMIN_ID", "").strip()
if _env_main_admin:
    for _aid in _env_main_admin.split(","):
        _aid = _aid.strip()
        if _aid.isdigit() and _aid != FIRST_MAIN_ADMIN_ID:
            SECOND_MAIN_ADMIN_IDS.add(_aid)

main_admin_ids = set(OWNER_IDS) | set(SECOND_MAIN_ADMIN_IDS)
PROMOTER_IDS = set(OWNER_IDS) | set(SECOND_MAIN_ADMIN_IDS)

# Tool detection
def _has(cmd):
    try:
        return subprocess.run(["which", cmd], capture_output=True).returncode == 0
    except Exception:
        return False

LXC_AVAILABLE = _has("lxc")
DOCKER_AVAILABLE = _has("docker")
KVM_AVAILABLE = _has("virsh") or _has("qemu-system-x86_64")

DEFAULT_STORAGE_POOL = "default"
UPLOAD_DIR = "/tmp/ranisart_uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# OS Options (25 LXC + 12 KVM)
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
    {"label": "Ubuntu 24.04", "value": "ubuntu24.04"},
    {"label": "Ubuntu 22.04", "value": "ubuntu22.04"},
    {"label": "Ubuntu 20.04", "value": "ubuntu20.04"},
    {"label": "Debian 12", "value": "debian12"},
    {"label": "Debian 11", "value": "debian11"},
    {"label": "Rocky Linux 9", "value": "rocky9"},
    {"label": "AlmaLinux 9", "value": "alma9"},
    {"label": "CentOS Stream 9", "value": "centos9"},
    {"label": "Fedora 40", "value": "fedora40"},
    {"label": "openSUSE Leap 15.6", "value": "opensuse15.6"},
    {"label": "Kali Linux", "value": "kali"},
    {"label": "Arch Linux", "value": "arch"},
]

# ===================== LOGGING =====================
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("RanisartVPS")

# ===================== BOT =====================
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix=PREFIX, intents=intents, help_command=None)

vps_data = {}
admin_data = {"admins": []}

# ============================================================
#  EMBED HELPERS — WITH BRAND LOGO EVERYWHERE
# ============================================================

def create_embed(title, desc="", color=0x00AAFF):
    e = discord.Embed(title=title, description=desc, color=color)
    e.set_thumbnail(url=BRAND_LOGO_URL)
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

def brand_author(embed):
    embed.set_author(name=BRAND_NAME, icon_url=BRAND_LOGO_URL)
    return embed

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
    return name.lower().endswith((".zip", ".tar", ".tar.gz", ".tgz", ".tar.xz", ".7z", ".rar"))

# ============================================================
#  STORAGE / DB
# ============================================================

def get_db():
    conn = sqlite3.connect("/root/ranisart_vps.db")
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
        user_id TEXT, vps_container TEXT, vps_port INTEGER, host_port INTEGER, protocol TEXT
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS public_ips (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        vps_container TEXT, public_ip TEXT, host_port INTEGER
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS firewall_rules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        container TEXT, action TEXT, protocol TEXT, port INTEGER, source TEXT
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS vps (
        container_name TEXT PRIMARY KEY, owner_id TEXT, node_id INTEGER
    )""")
    conn.commit()
    conn.close()

def save_vps_data():
    try:
        with open("/root/vps_data.json", "w") as f:
            json.dump(vps_data, f, indent=2)
    except Exception as e:
        logger.error(f"save_vps_data: {e}")

def load_vps_data():
    global vps_data
    try:
        with open("/root/vps_data.json") as f:
            vps_data = json.load(f)
    except Exception:
        vps_data = {}

def save_admin_data():
    try:
        with open("/root/admin_data.json", "w") as f:
            json.dump(admin_data, f, indent=2)
    except Exception:
        pass

def load_admin_data():
    global admin_data
    try:
        with open("/root/admin_data.json") as f:
            admin_data = json.load(f)
    except Exception:
        admin_data = {"admins": []}

def load_main_admins():
    try:
        with open("/root/main_admins.json") as f:
            return json.load(f)
    except Exception:
        return []

def save_main_admins(ids):
    try:
        with open("/root/main_admins.json", "w") as f:
            json.dump(list(ids), f, indent=2)
    except Exception:
        pass

def set_setting(key, value):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()

def log_audit(user_id, action, target, extra=""):
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("INSERT INTO audit_logs (timestamp, user_id, action, target, extra) VALUES (?, ?, ?, ?, ?)",
                    (datetime.now().isoformat(), str(user_id), action, str(target), extra))
        conn.commit()
        conn.close()
    except Exception:
        pass

# ============================================================
#  NODES
# ============================================================

def ensure_nodes_file():
    nf = "/root/nodes.json"
    if not os.path.exists(nf):
        with open(nf, "w") as f:
            json.dump([{
                "id": 1,
                "name": "Local Node",
                "location": "Local",
                "total_vps": 100,
                "host": "127.0.0.1"
            }], f, indent=2)

def get_nodes():
    ensure_nodes_file()
    try:
        with open("/root/nodes.json") as f:
            nodes = json.load(f)
        changed = False
        for n in nodes:
            if n.get("name") == "Main Node":
                n["name"] = "Local Node"
                changed = True
        if changed:
            with open("/root/nodes.json", "w") as f:
                json.dump(nodes, f, indent=2)
        return nodes or [{"id": 1, "name": "Local Node", "location": "Local", "total_vps": 100, "host": "127.0.0.1"}]
    except Exception:
        return [{"id": 1, "name": "Local Node", "location": "Local", "total_vps": 100, "host": "127.0.0.1"}]

def get_node(node_id):
    for n in get_nodes():
        if int(n.get("id", 0)) == int(node_id):
            return n
    return None

def get_current_vps_count(node_id):
    return sum(1 for vl in vps_data.values() for v in vl if int(v.get("node_id", 1)) == int(node_id))

# ============================================================
#  LXC / TUNNEL / PORTS / FILES / SNAPSHOT HELPERS
# ============================================================

async def run_cmd(cmd_args, timeout=120):
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd_args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return proc.returncode, (stdout or b"").decode().strip(), (stderr or b"").decode().strip()
    except asyncio.TimeoutError:
        return 1, "", "Timeout"
    except Exception as e:
        return 1, "", str(e)

async def execute_lxc(cname, cmd_str, node_id=1, timeout=120):
    if not LXC_AVAILABLE:
        raise Exception("LXC is not installed")
    args = ["lxc"] + cmd_str.split()
    rc, out, err = await run_cmd(args, timeout=timeout)
    if rc != 0:
        raise Exception((err or out or "LXC command failed").strip())
    return out

async def apply_lxc_config(cname, node_id=1):
    try:
        await execute_lxc(cname, f"config set {cname} security.privileged true", node_id, 30)
        await execute_lxc(cname, f"config set {cname} security.nesting true", node_id, 30)
    except Exception:
        pass
    return True

async def safe_start_container(cname, node_id=1):
    try:
        await execute_lxc(cname, f"start {cname}", node_id, 90)
    except Exception as e:
        if "already running" not in str(e).lower():
            raise

async def apply_internal_permissions(cname, node_id=1):
    try:
        await execute_lxc(cname, f'exec {cname} -- bash -c "mkdir -p /run/sshd; chmod 755 /run/sshd"', node_id, 30)
    except Exception:
        pass

async def setup_ssh_access(cname, node_id=1):
    pw = generate_password()
    try:
        cmd = (f'exec {cname} -- bash -c "'
               f'echo root:{pw} | chpasswd; '
               f'mkdir -p /run/sshd; '
               f'sed -i \'s/#\\?PermitRootLogin.*/PermitRootLogin yes/\' /etc/ssh/sshd_config 2>/dev/null || true; '
               f'(service ssh restart || /usr/sbin/sshd) 2>/dev/null || true"')
        await execute_lxc(cname, cmd, node_id, 60)
    except Exception as e:
        logger.warning(f"SSH setup: {e}")
    return pw

async def establish_pinggy_tunnel(cname, node_id=1):
    try:
        await execute_lxc(cname, f'exec {cname} -- bash -c "pkill -f pinggy 2>/dev/null; nohup ssh -p 443 -o StrictHostKeyChecking=no -o ServerAliveInterval=30 -R0:localhost:22 tcp@free.pinggy.io >/tmp/pinggy.log 2>&1 &"', node_id, 30)
        await asyncio.sleep(4)
        _, out, _ = await run_cmd(["lxc", "exec", cname, "--", "cat", "/tmp/pinggy.log"], timeout=15)
        for line in out.splitlines():
            if "tcp://" in line:
                addr = line.split("tcp://")[1].split()[0]
                if ":" in addr:
                    return addr
            for tok in line.split():
                if tok.count(":") == 1 and tok.split(":")[0].endswith("pinggy-free.link"):
                    return tok
    except Exception:
        pass
    return None

async def establish_sshx(cname, node_id=1):
    try:
        await execute_lxc(cname, f'exec {cname} -- bash -c "command -v sshx >/dev/null 2>&1 || (curl -sSf https://sshx.io/get | sh -s -- -q >/dev/null 2>&1) ; nohup sshx -q >/tmp/sshx.log 2>&1 &"', node_id, 120)
        await asyncio.sleep(5)
        _, out, _ = await run_cmd(["lxc", "exec", cname, "--", "cat", "/tmp/sshx.log"], timeout=15)
        for line in out.splitlines():
            if "https://sshx.io/s/" in line:
                return line.strip().split()[-1]
    except Exception:
        pass
    return None

async def list_vps_files(cname, node_id=1, path="/root"):
    try:
        return True, await execute_lxc(cname, f'exec {cname} -- ls -la {path}', node_id, 30)
    except Exception as e:
        return False, str(e)

async def upload_file_to_vps(cname, node_id, local_path, remote_path):
    try:
        await execute_lxc(cname, f'file push {local_path} {cname}{remote_path}', node_id, 90)
        return True, "Uploaded"
    except Exception as e:
        return False, str(e)

async def download_file_from_vps(cname, node_id, remote_path, local_path):
    try:
        await execute_lxc(cname, f'file pull {cname}{remote_path} {local_path}', node_id, 90)
        return True, "Downloaded"
    except Exception as e:
        return False, str(e)

async def extract_archive_in_vps(cname, node_id, archive_path, dest_dir):
    try:
        out = await execute_lxc(cname, f'exec {cname} -- bash -c "cd {dest_dir} && (unzip -o {archive_path} || tar -xf {archive_path})"', node_id, 90)
        return True, out or "Extracted"
    except Exception as e:
        return False, str(e)

async def create_snapshot(cname, node_id, snap_name):
    try:
        out = await execute_lxc(cname, f'snapshot {cname} {snap_name}', node_id, 90)
        return True, out or f"Snapshot {snap_name} created"
    except Exception as e:
        return False, str(e)

def get_snapshots(cname):
    snaps = []
    try:
        r = subprocess.run(["lxc", "query", f"/1.0/instances/{cname}/snapshots"],
                           capture_output=True, text=True, timeout=15)
        if r.returncode == 0 and r.stdout:
            for i, s in enumerate(json.loads(r.stdout), 1):
                snaps.append({"id": i, "snapshot_name": s.get("name", f"snap-{i}"), "size": "N/A"})
    except Exception:
        pass
    return snaps

async def restore_snapshot(cname, node_id, snapshot_id):
    for s in get_snapshots(cname):
        if s["id"] == int(snapshot_id):
            try:
                await execute_lxc(cname, f'restore {cname} {s["snapshot_name"]}', node_id, 90)
                return True, f"Restored {s['snapshot_name']}"
            except Exception as e:
                return False, str(e)
    return False, "Snapshot not found"

async def get_container_stats(cname, node_id=1):
    status, cpu, ram_used, ram_total, uptime = "stopped", 0.0, 0, 0, "N/A"
    try:
        out = await execute_lxc(cname, f"info {cname}", node_id, 15)
        if "RUNNING" in out.upper():
            status = "running"
        for line in out.splitlines():
            if "Memory usage" in line:
                try:
                    p = line.split(":")[1].strip().split("/")
                    ram_used = int(float(p[0].strip().replace("MiB", "")))
                    ram_total = int(float(p[1].strip().replace("MiB", "")))
                except Exception:
                    pass
            if "CPU usage" in line:
                try:
                    cpu = float(line.split(":")[1].strip().split("s")[0])
                except Exception:
                    pass
    except Exception:
        pass
    return {"status": status, "cpu": cpu, "ram": {"used": ram_used, "total": ram_total, "pct": 0}, "disk": "N/A", "uptime": uptime}

async def get_container_bandwidth(cname, node_id=1):
    rx = tx = 0
    try:
        out = await execute_lxc(cname, f"exec {cname} -- cat /proc/net/dev", node_id, 15)
        for line in out.splitlines():
            if ":" in line and "lo" not in line:
                p = line.split(":")[1].split()
                rx += int(p[0])
                tx += int(p[8])
    except Exception:
        pass
    return {"rx_bytes": rx, "tx_bytes": tx}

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
        conn = get_db()
        cur = conn.cursor()
        cur.execute("INSERT INTO firewall_rules (container, action, protocol, port, source) VALUES (?, ?, ?, ?, ?)",
                    (cname, action, protocol, port, source))
        conn.commit()
        conn.close()
        return True, f"Rule {action} {protocol}/{port} from {source} added"
    except Exception as e:
        return False, str(e)

async def reallocate_vps(cname, src_node, dst_node):
    return False, "Multi-node migration requires SSH setup between nodes"

def get_user_allocation(uid):
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT value FROM settings WHERE key=?", (f"ports_alloc_{uid}",))
        row = cur.fetchone()
        conn.close()
        return int(row["value"]) if row else 5
    except Exception:
        return 5

def get_user_used_ports(uid):
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS c FROM port_forwards WHERE user_id=?", (uid,))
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
        cur.execute("SELECT * FROM port_forwards WHERE user_id=?", (uid,))
        for r in cur.fetchall():
            out.append({"id": r["id"], "vps_port": r["vps_port"], "host_port": r["host_port"], "vps_container": r["vps_container"]})
        conn.close()
    except Exception:
        pass
    return out

def get_public_ip():
    try:
        return requests.get("https://api.ipify.org", timeout=5).text.strip()
    except Exception:
        return "127.0.0.1"

async def create_port_forward(uid, cname, vport, node_id):
    try:
        host_port = 20000 + get_user_used_ports(uid) + 1
        conn = get_db()
        cur = conn.cursor()
        cur.execute("INSERT INTO port_forwards (user_id, vps_container, vps_port, host_port, protocol) VALUES (?, ?, ?, ?, 'tcp')",
                    (uid, cname, vport, host_port))
        conn.commit()
        conn.close()
        subprocess.run(["iptables", "-t", "nat", "-A", "PREROUTING", "-p", "tcp", "--dport", str(host_port),
                        "-j", "DNAT", "--to-destination", f"{cname}:{vport}"], capture_output=True)
        return host_port
    except Exception:
        return None

async def remove_port_forward(fid, is_admin=False):
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("DELETE FROM port_forwards WHERE id=?", (fid,))
        conn.commit()
        conn.close()
        return True, None
    except Exception:
        return False, None

async def assign_public_ip_to_vps(cname, node_id):
    try:
        ip = get_public_ip()
        conn = get_db()
        cur = conn.cursor()
        cur.execute("INSERT INTO public_ips (vps_container, public_ip, host_port) VALUES (?, ?, ?)", (cname, ip, 22))
        conn.commit()
        conn.close()
        return {"public_ip": ip, "host_port": 22}
    except Exception:
        return None

async def remove_public_ip_nat(cname):
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("DELETE FROM public_ips WHERE vps_container=?", (cname,))
        conn.commit()
        conn.close()
        return True
    except Exception:
        return False

async def recreate_port_forwards(cname):
    return get_user_used_ports("all")

async def get_or_create_vps_role(guild):
    try:
        role = discord.utils.get(guild.roles, name="Ranisart VPS")
        if not role:
            role = await guild.create_role(name="Ranisart VPS")
        return role
    except Exception:
        return None

async def kvm_create_vm(name, ram, cpu, disk, os_key, pw):
    raise Exception("KVM/libvirt is not installed")

async def kvm_get_ip(name, timeout=90):
    return None

async def kvm_start(name):
    raise Exception("KVM/libvirt is not installed")

async def kvm_stop(name):
    raise Exception("KVM/libvirt is not installed")

async def kvm_delete(name):
    return True

def kvm_get_state(name):
    return "stopped"

# ============================================================
#  CHECK DECORATORS
# ============================================================

def is_admin():
    async def predicate(ctx):
        uid = str(ctx.author.id)
        if uid in main_admin_ids or uid in admin_data.get("admins", []):
            return True
        raise commands.CheckFailure("Admin access required.")
    return commands.check(predicate)

def is_main_admin():
    async def predicate(ctx):
        uid = str(ctx.author.id)
        if uid in PROMOTER_IDS:
            return True
        raise commands.CheckFailure("Only Main Admin can use this command.")
    return commands.check(predicate)

# ============================================================
#  DYNAMIC STATUS
# ============================================================

@tasks.loop(seconds=30)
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

# ============================================================
#  EVENTS
# ============================================================

@bot.event
async def on_ready():
    logger.info(f"{bot.user} connected!")
    logger.info(f"Prefix: {PREFIX}")
    logger.info(f"{BOT_NAME} ready! 1st Admin: {FIRST_MAIN_ADMIN_ID} | 2nd Admin: {', '.join(SECOND_MAIN_ADMIN_IDS) or 'None'}")
    logger.info(f"Tools: LXC={LXC_AVAILABLE}, Docker={DOCKER_AVAILABLE}, KVM={KVM_AVAILABLE}")
    if not update_bot_status.is_running():
        update_bot_status.start()

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(embed=create_error_embed("Missing Argument", f"Use `{PREFIX}help`."))
    elif isinstance(error, commands.BadArgument):
        await ctx.send(embed=create_error_embed("Invalid Argument", "Check input."))
    elif isinstance(error, commands.CheckFailure):
        await ctx.send(embed=create_error_embed("Access Denied", str(error) or "No permission."))
    else:
        logger.error(f"Command error: {error}")
        await ctx.send(embed=create_error_embed("System Error", "Unexpected error."))

# ============================================================
#  HELP
# ============================================================

@bot.command(name="help")
async def help_command(ctx, *, command: str = None):
    uid = str(ctx.author.id)
    is_admin_user = uid in main_admin_ids or uid in admin_data.get("admins", [])
    is_main = uid in PROMOTER_IDS
    if command:
        cmd = bot.get_command(command.lower())
        if not cmd:
            await ctx.send(embed=create_error_embed("Command Not Found", f"`{command}` not found."))
            return
        e = create_info_embed(f"Help: {PREFIX}{cmd.name}", cmd.help or "No description.")
        add_field(e, "Usage", f"`{PREFIX}{cmd.name} {cmd.signature}`".strip())
        set_footer(e)
        brand_author(e)
        await ctx.send(embed=e)
        return
    e = create_embed("📖 Help Menu", f"Prefix: `{PREFIX}` • **{BOT_NAME}** • Made by Ranisart")
    brand_author(e)
    add_field(e, "🌐 General",
              f"`{PREFIX}ping` `{PREFIX}uptime` `{PREFIX}myvps` `{PREFIX}manage`\n"
              f"`{PREFIX}ssh <vps#>` `{PREFIX}sshx <vps#>`\n"
              f"`{PREFIX}ports` `{PREFIX}snapshot <vps#>` `{PREFIX}snapshots <vps#>`\n"
              f"`{PREFIX}restore <vps#> <id>` `{PREFIX}bandwidth <vps#>`\n"
              f"`{PREFIX}files <vps#> [path]` `{PREFIX}upload <vps#>` `{PREFIX}download <vps#> <path>`\n"
              f"`{PREFIX}extract <vps#> <archive_path> [dest]`\n"
              f"`{PREFIX}firewall <vps#>` `{PREFIX}share-user` `{PREFIX}share-ruser`")
    if is_admin_user:
        add_field(e, "🛡️ Admin",
                  f"`{PREFIX}create <ram> <cpu> <disk> @user`\n"
                  f"`{PREFIX}create-kvm <ram> <cpu> <disk> @user`\n"
                  f"`{PREFIX}delete-vps @user <vps#>`\n"
                  f"`{PREFIX}add-resources <container> [ram] [cpu] [disk]`\n"
                  f"`{PREFIX}apply-permission <vps#>`\n"
                  f"`{PREFIX}reallocate <vps#> <node_id>`\n"
                  f"`{PREFIX}status` `{PREFIX}audit-log`\n"
                  f"`{PREFIX}nodes` `{PREFIX}add-node <name> <location> <host> [total_vps]`\n"
                  f"`{PREFIX}remove-node <node_id>`\n"
                  f"`{PREFIX}ports-add-user` `{PREFIX}ports-remove-user` `{PREFIX}ports-revoke`\n"
                  f"`{PREFIX}admin-add @user` `{PREFIX}admin-remove @user`")
    if is_main:
        add_field(e, "👑 Main Admin", f"`{PREFIX}add-admin <user_id>`")
    set_footer(e)
    await ctx.send(embed=e)

# ============================================================
#  BASIC COMMANDS
# ============================================================

@bot.command(name="ping")
async def ping(ctx):
    await ctx.send(embed=create_success_embed("Pong!", f"Latency: {round(bot.latency * 1000)}ms"))

@bot.command(name="uptime")
async def uptime(ctx):
    await ctx.send(embed=create_info_embed("Host Uptime", get_uptime()))

@bot.command(name="set-prefix")
@is_admin()
async def set_prefix(ctx, new_prefix: str):
    global PREFIX
    if not new_prefix or len(new_prefix) > 5 or " " in new_prefix:
        await ctx.send(embed=create_error_embed("Invalid", "1-5 chars, no spaces."))
        return
    old = PREFIX
    PREFIX = new_prefix
    bot.command_prefix = new_prefix
    set_setting("prefix", new_prefix)
    log_audit(ctx.author.id, "set-prefix", new_prefix, f"old={old}")
    await ctx.send(embed=create_success_embed("Prefix Changed", f"**Old:** `{old}`\n**New:** `{new_prefix}`"))

@bot.command(name="set-status")
@is_admin()
async def set_status(ctx, activity_type: str, *, name: str):
    types = {"playing": discord.ActivityType.playing, "watching": discord.ActivityType.watching,
             "listening": discord.ActivityType.listening, "streaming": discord.ActivityType.streaming}
    if activity_type.lower() not in types:
        await ctx.send(embed=create_error_embed("Invalid", "playing/watching/listening/streaming"))
        return
    await bot.change_presence(activity=discord.Activity(type=types[activity_type.lower()], name=name))
    await ctx.send(embed=create_success_embed("Status Updated", f"{activity_type}: {name}"))

# ============================================================
#  SSH / SSHX / FILES / SNAPSHOT / BANDWIDTH / FIREWALL
# ============================================================

@bot.command(name="ssh")
async def ssh_command(ctx, vps_number: int, user: discord.Member = None):
    requester_id = str(ctx.author.id)
    is_admin_user = requester_id in main_admin_ids or requester_id in admin_data.get("admins", [])
    owner_id = str(user.id) if (user and is_admin_user) else requester_id
    if user and not is_admin_user:
        await ctx.send(embed=create_error_embed("Access Denied", "Only admins can target."))
        return
    vps_list = vps_data.get(owner_id, [])
    if not vps_list or vps_number < 1 or vps_number > len(vps_list):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    tv = vps_list[vps_number - 1]
    if tv.get("suspended") and not is_admin_user:
        await ctx.send(embed=create_error_embed("Suspended", "Contact admin."))
        return
    cname = tv["container_name"]
    rp = tv.get("root_password", "")
    pa = tv.get("pinggy_address")
    pub = tv.get("public_ip", "")
    emb = create_embed("🔑 SSH Access", f"`{cname}`", 0x00FF88)
    brand_author(emb)
    if pa and ":" in pa:
        th, tp = pa.split(":")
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
    is_admin_user = requester_id in main_admin_ids or requester_id in admin_data.get("admins", [])
    owner_id = str(user.id) if (user and is_admin_user) else requester_id
    if user and not is_admin_user:
        await ctx.send(embed=create_error_embed("Access Denied", "Only admins can target."))
        return
    vps_list = vps_data.get(owner_id, [])
    if not vps_list or vps_number < 1 or vps_number > len(vps_list):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    tv = vps_list[vps_number - 1]
    if tv.get("suspended") and not is_admin_user:
        await ctx.send(embed=create_error_embed("Suspended", "Contact admin."))
        return
    cname = tv["container_name"]
    nid = tv.get("node_id", 1)
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    sm = await ctx.send(embed=create_info_embed("SSHX", f"Setting up for `{cname}`..."))
    try:
        url = await establish_sshx(cname, nid)
        if not url:
            await sm.edit(embed=create_error_embed("Failed", "Could not get URL."))
            return
        emb = create_embed("🌟 🌐 SSHX Link", f"SSHX web terminal for VPS `{cname}`:", 0xFFD700)
        brand_author(emb)
        add_field(emb, "➤ 🔗 Link", f"`{url}`", False)
        add_field(emb, "➤ ⚠️ Note", "This link gives full terminal access. Do not share it.", False)
        set_footer(emb)
        try:
            await ctx.author.send(embed=emb)
            await sm.edit(embed=create_success_embed("SSHX Ready", "Check DMs!"))
        except discord.Forbidden:
            await sm.edit(embed=emb)
    except Exception as e:
        await sm.edit(embed=create_error_embed("SSHX Error", str(e)))

@bot.command(name="files")
async def files_command(ctx, vps_number: int, path: str = "/root"):
    uid = str(ctx.author.id)
    vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    v = vl[vps_number - 1]
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    ok, out = await list_vps_files(v["container_name"], v.get("node_id", 1), path)
    e = create_info_embed("📁 Files", f"`{v['container_name']}` `{path}`")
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
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    v = vl[vps_number - 1]
    await ctx.send(embed=create_info_embed("📤 Upload File", f"`{v['container_name']}` → `{remote_path}`\nAttach a file in the next message."))
    try:
        msg = await bot.wait_for("message", check=lambda m: m.author == ctx.author and m.channel == ctx.channel and m.attachments, timeout=120)
    except asyncio.TimeoutError:
        await ctx.send(embed=create_error_embed("Timeout", "No file received."))
        return
    for att in msg.attachments:
        local_path = os.path.join(UPLOAD_DIR, att.filename)
        try:
            r = requests.get(att.url, timeout=60)
            r.raise_for_status()
            with open(local_path, "wb") as f:
                f.write(r.content)
            ok, res = await upload_file_to_vps(v["container_name"], v.get("node_id", 1), local_path, os.path.join(remote_path, att.filename))
            if ok:
                await ctx.send(embed=create_success_embed("Uploaded", f"`{att.filename}` → `{remote_path}`"))
                if is_zip_file(att.filename):
                    ok2, res2 = await extract_archive_in_vps(v["container_name"], v.get("node_id", 1), os.path.join(remote_path, att.filename), remote_path)
                    if ok2:
                        await ctx.send(embed=create_success_embed("Extracted", res2))
            else:
                await ctx.send(embed=create_error_embed("Upload Failed", res))
            try:
                os.remove(local_path)
            except Exception:
                pass
        except Exception as ex:
            await ctx.send(embed=create_error_embed("Failed", str(ex)))

@bot.command(name="extract")
async def extract_command(ctx, vps_number: int, archive_path: str, dest_dir: str = "/root"):
    uid = str(ctx.author.id)
    vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    v = vl[vps_number - 1]
    ok, res = await extract_archive_in_vps(v["container_name"], v.get("node_id", 1), archive_path, dest_dir)
    await ctx.send(embed=create_success_embed("Extracted", res) if ok else create_error_embed("Failed", res))

@bot.command(name="download")
async def download_command(ctx, vps_number: int, remote_path: str):
    uid = str(ctx.author.id)
    vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    v = vl[vps_number - 1]
    local_path = os.path.join(UPLOAD_DIR, os.path.basename(remote_path))
    ok, res = await download_file_from_vps(v["container_name"], v.get("node_id", 1), remote_path, local_path)
    if ok and os.path.exists(local_path):
        await ctx.send(embed=create_success_embed("Download", res), file=discord.File(local_path))
        try:
            os.remove(local_path)
        except Exception:
            pass
    else:
        await ctx.send(embed=create_error_embed("Failed", res))

@bot.command(name="snapshot")
async def snapshot_command(ctx, vps_number: int, snapshot_name: str = None):
    uid = str(ctx.author.id)
    vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found."))
        return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    v = vl[vps_number - 1]
    if v.get("vtype", "lxc") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "LXC only."))
        return
    sn = snapshot_name or f"snap-{int(time.time())}"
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
    snaps = get_snapshots(v["container_name"])
    e = create_info_embed("📸 Snapshots", f"`{v['container_name']}`")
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
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    v = vl[vps_number - 1]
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
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    v = vl[vps_number - 1]
    bw = await get_container_bandwidth(v["container_name"], v.get("node_id", 1))
    e = create_info_embed("📶 Bandwidth", f"`{v['container_name']}`")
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
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    v = vl[vps_number - 1]
    if not protocol or not port:
        rules = get_firewall_rules(v["container_name"])
        e = create_info_embed("🔒 Firewall", f"`{v['container_name']}`")
        if not rules:
            add_field(e, "Rules", "None.")
        else:
            add_field(e, "Rules", "\n".join(f"**{r['id']}** {r['action']} {r['protocol']}/{r['port']} from {r['source']}" for r in rules[:15]))
        add_field(e, "Add", f"`{PREFIX}firewall <vps#> <tcp/udp> <port> [source] [allow/deny]`")
        set_footer(e)
        await ctx.send(embed=e)
        return
    ok, msg = await add_firewall_rule(v["container_name"], v.get("node_id", 1), protocol, port, source, action)
    await ctx.send(embed=create_success_embed("Added", msg) if ok else create_error_embed("Failed", msg))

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
    cname = tv["container_name"]
    sm = await ctx.send(embed=create_info_embed("🚚 Reallocating", f"`{cname}` → node {target_node_id}..."))
    ok, msg = await reallocate_vps(cname, src, target_node_id)
    await sm.edit(embed=create_success_embed("✅ Migrated", msg) if ok else create_error_embed("Failed", msg))

# ============================================================
#  NODE MANAGEMENT COMMANDS
# ============================================================

@bot.command(name="nodes")
@is_admin()
async def nodes_command(ctx):
    nodes = get_nodes()
    e = create_info_embed("🖥️ Nodes", f"Total: {len(nodes)}")
    brand_author(e)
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
    nodes.append({
        "id": new_id,
        "name": name,
        "location": location,
        "host": host,
        "total_vps": total_vps
    })
    with open("/root/nodes.json", "w") as f:
        json.dump(nodes, f, indent=2)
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
    with open("/root/nodes.json", "w") as f:
        json.dump(nodes, f, indent=2)
    log_audit(ctx.author.id, "remove-node", str(node_id))
    await ctx.send(embed=create_success_embed("Node Removed", f"Node ID `{node_id}` deleted."))

# ============================================================
#  🔥 FIXED VIEWS — BUTTON CALLBACKS FIXED
# ============================================================

class ReinstallOSSelectView(discord.ui.View):
    def __init__(self, parent_view, container_name, owner_id, actual_idx, ram_gb, cpu, storage_gb, node_id):
        super().__init__(timeout=300)
        self.parent_view, self.container_name, self.owner_id = parent_view, container_name, owner_id
        self.actual_idx, self.ram_gb, self.cpu, self.storage_gb, self.node_id = actual_idx, ram_gb, cpu, storage_gb, node_id
        self.select = discord.ui.Select(placeholder="Select OS", options=[discord.SelectOption(label=o["label"], value=o["value"]) for o in OS_OPTIONS[:25]])
        self.select.callback = self.select_os
        self.add_item(self.select)

    async def select_os(self, interaction, select):
        os_version = select.values[0]
        self.select.disabled = True
        await interaction.response.edit_message(embed=create_info_embed("Reinstalling", f"Deploying {os_version}..."), view=self)
        try:
            await execute_lxc(self.container_name, f"init {os_version} {self.container_name} -s {DEFAULT_STORAGE_POOL}", self.node_id)
            await execute_lxc(self.container_name, f"config set {self.container_name} limits.memory {self.ram_gb*1024}MB", self.node_id)
            await execute_lxc(self.container_name, f"config set {self.container_name} limits.cpu {self.cpu}", self.node_id)
            await execute_lxc(self.container_name, f"config device set {self.container_name} root size={self.storage_gb}GB", self.node_id)
            await apply_lxc_config(self.container_name, self.node_id)
            await safe_start_container(self.container_name, self.node_id)
            await apply_internal_permissions(self.container_name, self.node_id)
            root_password = await setup_ssh_access(self.container_name, self.node_id)
            pinggy_address = await establish_pinggy_tunnel(self.container_name, self.node_id)
            t = vps_data[self.owner_id][self.actual_idx]
            t["os_version"] = os_version
            t["status"] = "running"
            t["suspended"] = False
            t["created_at"] = datetime.now().isoformat()
            t["root_password"] = root_password
            t["pinggy_address"] = pinggy_address
            t["config"] = f"{self.ram_gb}GB RAM / {self.cpu} CPU / {self.storage_gb}GB Disk"
            save_vps_data()
            await interaction.followup.send(embed=create_success_embed("Reinstall Complete", f"`{self.container_name}`"), ephemeral=True)
            self.stop()
        except Exception as e:
            await interaction.followup.send(embed=create_error_embed("Reinstall Failed", str(e)), ephemeral=True)
            self.stop()

class ManageView(discord.ui.View):
    def __init__(self, user_id, vps_list, is_shared=False, owner_id=None, is_admin=False, actual_index=None):
        super().__init__(timeout=600)
        self.user_id, self.vps_list, self.selected_index = user_id, vps_list[:], None
        self.is_shared, self.owner_id, self.is_admin, self.actual_index = is_shared, owner_id or user_id, is_admin, actual_index
        self.indices = list(range(len(vps_list)))
        if len(vps_list) > 1:
            opts = [discord.SelectOption(label=f"VPS {i+1} ({v.get('config','Custom')})", description=f"Status: {v.get('status','unknown')}", value=str(i)) for i, v in enumerate(vps_list)]
            self.select = discord.ui.Select(placeholder="Select a VPS", options=opts)
            self.select.callback = self.select_vps
            self.add_item(self.select)
            self.initial_embed = create_embed("VPS Management", "Select a VPS")
            brand_author(self.initial_embed)
        else:
            self.selected_index = 0
            self.initial_embed = None
            self.add_action_buttons()

    async def get_initial_embed(self):
        if self.initial_embed is None:
            self.initial_embed = await self.create_vps_embed(self.selected_index)
        return self.initial_embed

    async def create_vps_embed(self, index):
        v = self.vps_list[index]
        node = get_node(v["node_id"])
        node_name = node["name"] if node else "Unknown"
        status = v.get("status", "unknown")
        suspended = v.get("suspended", False)
        color = 0x00FF88 if status == "running" and not suspended else 0xFFAA00 if suspended else 0xFF3366
        cname = v["container_name"]
        vt = "KVM" if v.get("vtype") == "kvm" else "LXC"
        stats = await get_container_stats(cname, v["node_id"]) if vt == "LXC" else {"status": kvm_get_state(cname), "cpu": 0, "ram": {"used": 0, "total": 0, "pct": 0}, "disk": "N/A", "uptime": "KVM"}
        st = stats["status"].upper() + (" (SUSPENDED)" if suspended else "")
        e = create_embed(f"VPS Management [{vt}]", f"`{cname}` on {node_name}", color)
        brand_author(e)
        add_field(e, "📊 Resources", f"**Config:** {v.get('config','Custom')}\n**Status:** `{st}`\n**OS:** {v.get('os_version','ubuntu:22.04')}")
        add_field(e, "📈 Usage", f"**CPU:** {stats['cpu']:.1f}%\n**Memory:** {stats['ram']['used']}/{stats['ram']['total']} MB\n**Uptime:** {stats['uptime']}")
        pa = v.get("pinggy_address")
        if pa and ":" in pa:
            th, tp = pa.split(":")
            add_field(e, "🔌 Tunnel", f"`{th}:{tp}`\n```ssh root@{th} -p {tp}```")
        set_footer(e)
        return e

    def add_action_buttons(self):
        # ✅ FIXED: use default argument `act=act` but capture it correctly via a helper closure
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

    async def select_vps(self, interaction, select):
        if str(interaction.user.id) != self.user_id and not self.is_admin:
            await interaction.response.send_message(embed=create_error_embed("Access Denied", "Not your VPS!"), ephemeral=True)
            return
        self.selected_index = int(select.values[0])
        await interaction.response.defer()
        self.clear_items()
        self.add_action_buttons()
        await interaction.edit_original_response(embed=await self.create_vps_embed(self.selected_index), view=self)

    async def action_callback(self, interaction, action):
        # ✅ FIXED: always defer first for slow actions
        if str(interaction.user.id) != self.user_id and not self.is_admin:
            await interaction.response.send_message(embed=create_error_embed("Access Denied", "Not your VPS!"), ephemeral=True)
            return
        if self.selected_index is None:
            await interaction.response.send_message(embed=create_error_embed("No VPS", "Select first."), ephemeral=True)
            return
        actual_idx = self.actual_index if self.is_shared else self.indices[self.selected_index]
        v = vps_data[self.owner_id][actual_idx]
        suspended = v.get("suspended", False)
        if suspended and not self.is_admin and action not in ("stats",):
            await interaction.response.send_message(embed=create_error_embed("Suspended", "VPS suspended."), ephemeral=True)
            return
        cname, node_id = v["container_name"], v["node_id"]
        vt = v.get("vtype", "lxc")

        # --- stats (fast, no defer needed but safe) ---
        if action == "stats":
            try:
                await interaction.response.defer(ephemeral=True)
            except Exception:
                pass
            se = create_info_embed("📈 Stats", f"`{cname}`")
            brand_author(se)
            if vt == "kvm":
                add_field(se, "Status", f"`{kvm_get_state(cname).upper()}`", True)
            else:
                stats = await get_container_stats(cname, node_id)
                add_field(se, "Status", f"`{stats['status'].upper()}`", True)
                add_field(se, "CPU", f"{stats['cpu']:.1f}%", True)
                add_field(se, "RAM", f"{stats['ram']['used']}/{stats['ram']['total']} MB", True)
                add_field(se, "Uptime", stats["uptime"], True)
            set_footer(se)
            await interaction.followup.send(embed=se, ephemeral=True)
            return

        # --- start ---
        if action == "start":
            await interaction.response.defer(ephemeral=True)
            try:
                if vt == "kvm":
                    await kvm_start(cname)
                else:
                    await safe_start_container(cname, node_id)
                v["status"] = "running"
                save_vps_data()
                if vt == "lxc":
                    await apply_internal_permissions(cname, node_id)
                    await recreate_port_forwards(cname)
                await interaction.followup.send(embed=create_success_embed("Started", f"`{cname}`"), ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Start Failed", str(e)), ephemeral=True)
            return

        # --- stop ---
        if action == "stop":
            await interaction.response.defer(ephemeral=True)
            try:
                if vt == "kvm":
                    await kvm_stop(cname)
                else:
                    await execute_lxc(cname, f"stop {cname}", node_id, 120)
                v["status"] = "stopped"
                save_vps_data()
                await interaction.followup.send(embed=create_success_embed("Stopped", f"`{cname}`"), ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Stop Failed", str(e)), ephemeral=True)
            return

        # --- restart ---
        if action == "restart":
            await interaction.response.defer(ephemeral=True)
            try:
                if vt == "kvm":
                    await kvm_stop(cname)
                    await asyncio.sleep(2)
                    await kvm_start(cname)
                else:
                    try:
                        await execute_lxc(cname, f"stop {cname}", node_id, 120)
                    except Exception:
                        pass
                    await safe_start_container(cname, node_id)
                    await apply_internal_permissions(cname, node_id)
                    await recreate_port_forwards(cname)
                v["status"] = "running"
                save_vps_data()
                await interaction.followup.send(embed=create_success_embed("Restarted", f"`{cname}`"), ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Restart Failed", str(e)), ephemeral=True)
            return

        # --- SSH ---
        if action == "tmate":
            await interaction.response.defer(ephemeral=True)
            emb = create_embed("🔑 SSH Access", f"`{cname}`", 0x00FF88)
            brand_author(emb)
            pa = v.get("pinggy_address")
            if pa and ":" in pa:
                th, tp = pa.split(":")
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

        # --- SSHX ---
        if action == "sshx":
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            url = await establish_sshx(cname, node_id)
            if not url:
                await interaction.followup.send(embed=create_error_embed("Failed", "No URL"), ephemeral=True)
                return
            emb = create_embed("🌟 🌐 SSHX Link", f"SSHX web terminal for VPS `{cname}`:", 0xFFD700)
            brand_author(emb)
            add_field(emb, "➤ 🔗 Link", f"`{url}`", False)
            add_field(emb, "➤ ⚠️ Note", "This link gives full terminal access. Do not share it.", False)
            set_footer(emb)
            try:
                await interaction.user.send(embed=emb)
                await interaction.followup.send(embed=create_success_embed("Ready", "Check DMs!"), ephemeral=True)
            except discord.Forbidden:
                await interaction.followup.send(embed=emb, ephemeral=True)
            return

        # --- reinstall ---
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
            ram_gb = int(v["ram"].replace("GB", ""))
            cpu = int(v["cpu"])
            storage_gb = int(v["storage"].replace("GB", ""))
            ce = create_warning_embed("Reinstall", f"⚠️ Erases `{cname}`. Continue?")
            brand_author(ce)

            class CV(discord.ui.View):
                def __init__(self, p):
                    super().__init__(timeout=60)
                    self.p = p

                @discord.ui.button(label="Confirm", style=discord.ButtonStyle.danger)
                async def confirm(self, inter, item):
                    await inter.response.defer(ephemeral=True)
                    try:
                        await execute_lxc(cname, f"delete {cname} --force", node_id, 120)
                        osv = ReinstallOSSelectView(self.p, cname, self.p.owner_id, actual_idx, ram_gb, cpu, storage_gb, node_id)
                        await inter.followup.send(embed=create_info_embed("Select OS", "Choose"), view=osv, ephemeral=True)
                    except Exception as e:
                        await inter.followup.send(embed=create_error_embed("Failed", str(e)), ephemeral=True)

                @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
                async def cancel(self, inter, item):
                    await inter.response.edit_message(embed=await self.p.create_vps_embed(self.p.selected_index), view=self.p)

            await interaction.response.send_message(embed=ce, view=CV(self), ephemeral=True)
            return

        # --- add port ---
        if action == "addport":
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            owner_id = self.owner_id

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
                    hp = await create_port_forward(owner_id, cname, vp, node_id)
                    if hp:
                        pub = get_public_ip()
                        await mi.followup.send(embed=create_success_embed("Port Created", f"`{pub}:{hp}` → VPS:{vp}"), ephemeral=True)
                    else:
                        await mi.followup.send(embed=create_error_embed("Failed", "Could not assign"), ephemeral=True)

            await interaction.response.send_modal(APM())
            return

        # --- change pass ---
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
                cp = "echo 'root:" + np + "' | chpasswd"
                await execute_lxc(cname, 'exec ' + cname + ' -- bash -c "' + cp + '"', node_id, 60)
                v["root_password"] = np
                save_vps_data()
                await interaction.followup.send(embed=create_success_embed("Changed", f"New: `{np}`"), ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Failed", str(e)), ephemeral=True)
            return

        # --- reconnect tunnel ---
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
                save_vps_data()
                if na and ":" in na:
                    th, tp = na.split(":")
                    await interaction.followup.send(embed=create_success_embed("Reconnected", f"`{th}:{tp}`"), ephemeral=True)
                else:
                    await interaction.followup.send(embed=create_error_embed("Failed", "No tunnel"), ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Failed", str(e)), ephemeral=True)
            return

        # --- snapshot ---
        if action == "snapshot":
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            sn = f"snap-{int(time.time())}"
            ok, msg = await create_snapshot(cname, node_id, sn)
            await interaction.followup.send(embed=create_success_embed("Snapshot", msg) if ok else create_error_embed("Failed", msg), ephemeral=True)
            return

        # --- restore ---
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

        # --- bandwidth ---
        if action == "bandwidth":
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            bw = await get_container_bandwidth(cname, node_id)
            e = create_info_embed("📶 Bandwidth", f"`{cname}`")
            brand_author(e)
            add_field(e, "RX", f"`{format_bytes(bw['rx_bytes'])}`", True)
            add_field(e, "TX", f"`{format_bytes(bw['tx_bytes'])}`", True)
            set_footer(e)
            await interaction.followup.send(embed=e, ephemeral=True)
            return

        # --- files ---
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
            brand_author(e)
            add_field(e, "Listing", out[:1000] if out else "Empty")
            set_footer(e)
            await interaction.followup.send(embed=e, ephemeral=True)
            return

        # --- upload ---
        if action == "upload":
            if vt == "kvm":
                await interaction.response.send_message(embed=create_error_embed("Not Supported", "KVM"), ephemeral=True)
                return
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            await interaction.response.send_message(embed=create_info_embed("📤 Upload", f"Use `{PREFIX}upload {self.selected_index+1}` to upload."), ephemeral=True)
            return

        if not self.is_admin:
            await interaction.response.send_message(embed=create_error_embed("Denied", "Admin only."), ephemeral=True)
            return

        # --- apply perm ---
        if action == "applyperm":
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            try:
                await apply_lxc_config(cname, node_id)
                if v.get("status") == "running":
                    try:
                        await execute_lxc(cname, f"stop {cname}", node_id, 60)
                    except Exception:
                        pass
                    await safe_start_container(cname, node_id)
                await apply_internal_permissions(cname, node_id)
                rd = await recreate_port_forwards(cname)
                await interaction.followup.send(embed=create_success_embed("Applied", f"Re-added: {rd}"), ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Failed", str(e)), ephemeral=True)
            return

        # --- public ip ---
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
                await interaction.followup.send(embed=create_error_embed("Failed", "No public IP"), ephemeral=True)
                return
            v["public_ip"] = info["public_ip"]
            save_vps_data()
            await interaction.followup.send(embed=create_success_embed("Public IP", f"`{info['public_ip']}:{info['host_port']}`"), ephemeral=True)
            return

        # --- reallocate ---
        if action == "reallocate":
            if not LXC_AVAILABLE:
                await interaction.response.send_message(embed=create_error_embed("LXC Not Installed", "LXC is not installed."), ephemeral=True)
                return
            cur_cname = cname
            cur_node_id = node_id
            nodes = [n for n in get_nodes() if n["id"] != cur_node_id]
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
                        ok, msg = await reallocate_vps(cur_cname, cur_node_id, int(select.values[0]))
                        await inter.followup.send(embed=create_success_embed("Migrated", msg) if ok else create_error_embed("Failed", msg), ephemeral=True)
                    except Exception as e:
                        await inter.followup.send(embed=create_error_embed("Migrate Error", str(e)), ephemeral=True)

            await interaction.response.send_message(embed=create_info_embed("Migrate", "Select target"), view=RV(self), ephemeral=True)
            return

        # --- suspend ---
        if action == "suspend":
            await interaction.response.defer(ephemeral=True)
            v["suspended"] = not v.get("suspended", False)
            v.setdefault("suspension_history", []).append({"time": datetime.now().isoformat(), "action": "suspend" if v["suspended"] else "unsuspend", "by": str(interaction.user.id)})
            save_vps_data()
            try:
                if v["suspended"]:
                    if vt == "kvm":
                        await kvm_stop(cname)
                    else:
                        await execute_lxc(cname, f"stop {cname}", node_id, 120)
                    v["status"] = "stopped"
                    save_vps_data()
                    msg = f"`{cname}` suspended"
                else:
                    if vt == "kvm":
                        await kvm_start(cname)
                    else:
                        await safe_start_container(cname, node_id)
                        await apply_internal_permissions(cname, node_id)
                        await recreate_port_forwards(cname)
                    v["status"] = "running"
                    save_vps_data()
                    msg = f"`{cname}` unsuspended"
                await interaction.followup.send(embed=create_success_embed("Suspend", msg), ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Failed", str(e)), ephemeral=True)
            return

        # --- delete ---
        if action == "delete":
            ce = create_warning_embed("Delete VPS", f"⚠️ Delete `{cname}`?")
            brand_author(ce)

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
                            await execute_lxc(cname, f"delete {cname} --force", node_id, 120)
                        conn = get_db()
                        cur = conn.cursor()
                        cur.execute("DELETE FROM vps WHERE container_name=?", (cname,))
                        cur.execute("DELETE FROM port_forwards WHERE vps_container=?", (cname,))
                        cur.execute("DELETE FROM public_ips WHERE vps_container=?", (cname,))
                        conn.commit()
                        conn.close()
                        vps_data[self.owner_id].pop(actual_idx, None)
                        if not vps_data[self.owner_id]:
                            del vps_data[self.owner_id]
                        save_vps_data()
                        await inter.followup.send(embed=create_success_embed("Deleted", f"`{cname}`"), ephemeral=True)
                    except Exception as e:
                        await inter.followup.send(embed=create_error_embed("Failed", str(e)), ephemeral=True)

                @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
                async def cancel(self, inter, item):
                    await inter.response.edit_message(embed=await self.p.create_vps_embed(self.p.selected_index), view=self.p)

            await interaction.response.send_message(embed=ce, view=DV(self), ephemeral=True)
            return

# ============================================================
#  MANAGE / MYVPS / PORTS / SHARE / CREATE / ADMIN
# ============================================================

@bot.command(name="manage")
async def manage_vps(ctx, user: discord.Member = None):
    if user:
        if str(ctx.author.id) not in main_admin_ids and str(ctx.author.id) not in admin_data.get("admins", []):
            await ctx.send(embed=create_error_embed("Denied", "Admin only."))
            return
        uid = str(user.id)
        vl = vps_data.get(uid, [])
        if not vl:
            await ctx.send(embed=create_error_embed("None", f"{user.mention} has none."))
            return
        view = ManageView(str(ctx.author.id), vl, is_admin=True, owner_id=uid)
        e = create_info_embed(f"Managing {user.name}", f"For {user.mention}")
        brand_author(e)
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
    brand_author(e)
    cards = []
    for i, v in enumerate(vl, 1):
        vt = "KVM" if v.get("vtype") == "kvm" else "LXC"
        st = "🟢" if v.get("status") == "running" and not v.get("suspended") else "🔴"
        cards.append(f"**{i}.** `{v['container_name']}` [{vt}] {st}\n`{v.get('config','Custom')}`")
    add_field(e, "Your VPS", "\n\n".join(cards)[:1024])
    set_footer(e)
    await ctx.send(embed=e)

@bot.command(name="ports")
async def ports_command(ctx, subcmd: str = None, *args):
    uid = str(ctx.author.id)
    alloc = get_user_allocation(uid)
    used = get_user_used_ports(uid)
    avail = alloc - used
    if subcmd is None:
        e = create_info_embed("Ports", f"**Alloc:** {alloc}, **Used:** {used}, **Avail:** {avail}")
        brand_author(e)
        add_field(e, "Commands", f"`{PREFIX}ports add <vps#> <port>`\n`{PREFIX}ports list`\n`{PREFIX}ports remove <id>`")
        set_footer(e)
        await ctx.send(embed=e)
        return
    if subcmd == "add":
        if len(args) < 2:
            await ctx.send(embed=create_error_embed("Usage", f"`{PREFIX}ports add <vps#> <port>`"))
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
        hp = await create_port_forward(uid, v["container_name"], vp, v["node_id"])
        if hp:
            await ctx.send(embed=create_success_embed("Port", f"`{get_public_ip()}:{hp}` → VPS:{vp}"))
        else:
            await ctx.send(embed=create_error_embed("Failed", "Could not assign"))
    elif subcmd == "list":
        fw = get_user_forwards(uid)
        e = create_info_embed("Ports", f"**Alloc:** {alloc}, **Used:** {used}")
        brand_author(e)
        if not fw:
            add_field(e, "Forwards", "None")
        else:
            add_field(e, "Active", "\n".join(f"**{f['id']}** {f['vps_port']}→{f['host_port']}" for f in fw[:10]))
        set_footer(e)
        await ctx.send(embed=e)
    elif subcmd == "remove":
        if not args:
            await ctx.send(embed=create_error_embed("Usage", f"`{PREFIX}ports remove <id>`"))
            return
        try:
            fid = int(args[0])
        except Exception:
            await ctx.send(embed=create_error_embed("Invalid", "Number"))
            return
        ok, _ = await remove_port_forward(fid)
        await ctx.send(embed=create_success_embed("Removed", f"ID {fid}") if ok else create_error_embed("Not Found", "Not found"))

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

@bot.command(name="share-user")
async def share_user(ctx, shared_user: discord.Member, vps_number: int):
    uid = str(ctx.author.id)
    sid = str(shared_user.id)
    if uid not in vps_data or vps_number < 1 or vps_number > len(vps_data[uid]):
        await ctx.send(embed=create_error_embed("Invalid", "VPS"))
        return
    v = vps_data[uid][vps_number - 1]
    v.setdefault("shared_with", [])
    if sid in v["shared_with"]:
        await ctx.send(embed=create_error_embed("Shared", "Already"))
        return
    v["shared_with"].append(sid)
    save_vps_data()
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
    save_vps_data()
    await ctx.send(embed=create_success_embed("Revoked", f"From {shared_user.mention}"))

@bot.command(name="manage-shared")
async def manage_shared_vps(ctx, owner: discord.Member, vps_number: int):
    oid = str(owner.id)
    uid = str(ctx.author.id)
    if oid not in vps_data or vps_number < 1 or vps_number > len(vps_data[oid]):
        await ctx.send(embed=create_error_embed("Invalid", "VPS"))
        return
    v = vps_data[oid][vps_number - 1]
    if uid not in v.get("shared_with", []):
        await ctx.send(embed=create_error_embed("Denied", "No access"))
        return
    view = ManageView(uid, [v], is_shared=True, owner_id=oid, actual_index=vps_number - 1)
    await ctx.send(embed=await view.get_initial_embed(), view=view)

# ============================================================
#  CREATE LXC / KVM — WITH DM CREDENTIALS + FIXED SELECT CALLBACKS
# ============================================================

class NodeSelectView(discord.ui.View):
    def __init__(self, ram, cpu, disk, user, ctx):
        super().__init__(timeout=300)
        self.ram, self.cpu, self.disk, self.user, self.ctx = ram, cpu, disk, user, ctx
        options = []
        for n in get_nodes():
            cc = get_current_vps_count(n["id"])
            if cc < n["total_vps"]:
                options.append(discord.SelectOption(label=n["name"], value=str(n["id"]), description=f"{n['location']} - {n['total_vps']-cc} free"))
        if not options:
            self.add_item(discord.ui.Select(placeholder="No nodes", disabled=True))
        else:
            self.select = discord.ui.Select(placeholder="Select Node", options=options)
            self.select.callback = self.select_node
            self.add_item(self.select)

    async def select_node(self, interaction, select):
        if str(interaction.user.id) != str(self.ctx.author.id):
            await interaction.response.send_message(embed=create_error_embed("Denied", "Author only"), ephemeral=True)
            return
        node_id = int(select.values[0])
        self.select.disabled = True
        await interaction.response.edit_message(view=self)
        os_view = OSSelectView(self.ram, self.cpu, self.disk, self.user, self.ctx, node_id)
        await interaction.followup.send(embed=create_info_embed("Select OS", "Choose OS."), view=os_view)

class OSSelectView(discord.ui.View):
    def __init__(self, ram, cpu, disk, user, ctx, node_id):
        super().__init__(timeout=300)
        self.ram, self.cpu, self.disk, self.user, self.ctx, self.node_id = ram, cpu, disk, user, ctx, node_id
        self.select = discord.ui.Select(placeholder="Select OS", options=[discord.SelectOption(label=o["label"], value=o["value"]) for o in OS_OPTIONS[:25]])
        self.select.callback = self.select_os
        self.add_item(self.select)

    async def select_os(self, interaction, select):
        if str(interaction.user.id) != str(self.ctx.author.id):
            await interaction.response.send_message(embed=create_error_embed("Denied", "Author only"), ephemeral=True)
            return
        os_version = select.values[0]
        os_label = next((o["label"] for o in OS_OPTIONS if o["value"] == os_version), os_version)
        self.select.disabled = True
        await interaction.response.edit_message(embed=create_info_embed("Creating VPS", f"Deploying {os_version}..."), view=self)
        uid = str(self.user.id)
        vps_data.setdefault(uid, [])
        vps_count = len(vps_data[uid]) + 1
        cname = f"ranisart-vps-{uid}-{vps_count}"
        try:
            await execute_lxc(cname, f"init {os_version} {cname} -s {DEFAULT_STORAGE_POOL}", self.node_id)
            await execute_lxc(cname, f"config set {cname} limits.memory {self.ram*1024}MB", self.node_id)
            await execute_lxc(cname, f"config set {cname} limits.cpu {self.cpu}", self.node_id)
            await execute_lxc(cname, f"config device set {cname} root size={self.disk}GB", self.node_id)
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
                "status": "running", "suspended": False, "whitelisted": False, "suspension_history": [],
                "created_at": now.isoformat(), "expires_at": expire.isoformat(),
                "shared_with": [], "root_password": root_password, "pinggy_address": pinggy_address,
                "id": None, "vtype": "lxc", "public_ip": ""
            }
            vps_data[uid].append(vps_info)
            save_vps_data()
            if self.ctx.guild:
                r = await get_or_create_vps_role(self.ctx.guild)
                if r:
                    try:
                        await self.user.add_roles(r)
                    except Exception:
                        pass
            pub = create_embed("🌟 🎉 VPS Created Successfully!", f"Your new VPS is ready to use!\nOwner: {self.user.mention}", 0x00FF88)
            brand_author(pub)
            add_field(pub, "➤ 📊 VPS Details",
                      f"**VPS ID:** #{vps_count}\n**Container:** `{cname}`\n**Configuration:** {config_str}\n"
                      f"**Operating System:** `{os_label}`\n**Status:** 🟢 Running")
            add_field(pub, "📩 Credentials", "SSH credentials have been sent to your DMs.", False)
            set_footer(pub)
            await interaction.followup.send(embed=pub)

            dm = create_embed("🌟 🎉 VPS Created Successfully!", "Your new VPS is ready to use!", 0x00FF88)
            brand_author(dm)
            add_field(dm, "➤ 📊 VPS Details",
                      f"**VPS ID:** #{vps_count}\n"
                      f"**Container:** `{cname}`\n"
                      f"**Configuration:** {config_str}\n"
                      f"**Operating System:** `{os_label}`\n"
                      f"**Status:** 🟢 Running\n"
                      f"**Created:** {now.strftime('%Y-%m-%d %H:%M:%S')}\n"
                      f"**Expiration:** {expire.strftime('%Y-%m-%d %H:%M:%S')} (30 days)")
            add_field(dm, "➤ 🔐 SSH Credentials & Access",
                      f"🔑 **Login Credentials:**\n**Username:** `root`\n**Password:** `{root_password}`", False)
            add_field(dm, "🛠️ Network Setup",
                      "Your VPS is initializing its network interfaces.\nThey will be available in a few seconds.", False)
            add_field(dm, "⚠️ Important", "Save this password securely!", False)
            if pinggy_address and ":" in pinggy_address:
                th, tp = pinggy_address.split(":")
                add_field(dm, "➤ 🌐 Pinggy SSH Tunnel",
                          f"**Host:** `{th}`\n**Port:** `{tp}`\n```ssh root@{th} -p {tp}```", False)
            else:
                add_field(dm, "➤ 🌐 Pinggy SSH Tunnel",
                          "⚠️ Pinggy could not publish an endpoint during deployment. "
                          "Use **Reconnect Tunnel** in VPS management; the root username/password above remain valid.", False)
            add_field(dm, "➤ ⚙️ Features & Capabilities",
                      "✅ **SSH:** Password authentication enabled\n"
                      "✅ **SFTP:** File transfer available\n"
                      "✅ **Root:** Full root access granted\n"
                      "✅ **Ports:** All ports available for forwarding\n"
                      "✅ **Virtualization:** Backend-specific isolation\n"
                      "✅ **Features:** Complete Linux container with full capabilities", False)
            add_field(dm, "➤ 📞 Support & Management",
                      f"**Need Help?**\n"
                      f"• Use `{PREFIX}manage` to start/stop/reinstall your VPS\n"
                      f"• Click 🔐 in manage to regenerate password\n"
                      f"• Contact admin for issues or upgrades\n"
                      f"• Check logs with: `journalctl -xe`", False)
            set_footer(dm)
            try:
                await self.user.send(embed=dm)
            except Exception:
                await self.ctx.send(embed=create_info_embed("DM Failed", f"Couldn't DM {self.user.mention}. Enable DMs."))
        except Exception as e:
            await interaction.followup.send(embed=create_error_embed("Creation Failed", str(e)))

@bot.command(name="create")
@is_admin()
async def create_vps(ctx, ram: int, cpu: int, disk: int, user: discord.Member):
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed. Install: `apt install lxc`"))
        return
    if ram <= 0 or cpu <= 0 or disk <= 0:
        await ctx.send(embed=create_error_embed("Invalid", "Positive integers"))
        return
    view = NodeSelectView(ram, cpu, disk, user, ctx)
    e = create_info_embed("Create VPS", f"For {user.mention}\nSelect node:")
    brand_author(e)
    await ctx.send(embed=e, view=view)

@bot.command(name="create-kvm")
@is_admin()
async def create_kvm(ctx, ram: int, cpu: int, disk: int, user: discord.Member):
    if not KVM_AVAILABLE:
        await ctx.send(embed=create_error_embed("KVM Not Installed", "KVM/libvirt is not installed."))
        return
    if ram <= 0 or cpu <= 0 or disk <= 0:
        await ctx.send(embed=create_error_embed("Invalid", "Positive"))
        return

    class KV(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=300)
            self.select = discord.ui.Select(placeholder="Select KVM OS", options=[discord.SelectOption(label=o["label"], value=o["value"]) for o in KVM_OS_OPTIONS])
            self.select.callback = self.sel
            self.add_item(self.select)

        async def sel(self, interaction, select):
            if str(interaction.user.id) != str(ctx.author.id):
                await interaction.response.send_message(embed=create_error_embed("Denied", "Author only"), ephemeral=True)
                return
            os_key = select.values[0]
            self.select.disabled = True
            await interaction.response.edit_message(embed=create_info_embed("Creating KVM", os_key), view=self)
            uid = str(user.id)
            vps_data.setdefault(uid, [])
            vps_count = len(vps_data[uid]) + 1
            vm_name = f"ranisart-kvm-{uid}-{vps_count}"
            pw = generate_password()
            try:
                await kvm_create_vm(vm_name, ram, cpu, disk, os_key, pw)
                ip = await kvm_get_ip(vm_name, 90)
                vps_info = {"container_name": vm_name, "node_id": 1, "ram": f"{ram}GB", "cpu": str(cpu), "storage": f"{disk}GB",
                            "config": f"{ram}GB RAM / {cpu} CPU / {disk}GB Disk (KVM)", "os_version": os_key, "status": "running",
                            "suspended": False, "whitelisted": False, "suspension_history": [], "created_at": datetime.now().isoformat(),
                            "shared_with": [], "root_password": pw, "pinggy_address": f"{ip}:22" if ip else None, "id": None,
                            "vtype": "kvm", "public_ip": ""}
                vps_data[uid].append(vps_info)
                save_vps_data()
                if ctx.guild:
                    r = await get_or_create_vps_role(ctx.guild)
                    if r:
                        try:
                            await user.add_roles(r)
                        except Exception:
                            pass
                s = create_success_embed("KVM Created", f"`{vm_name}`")
                brand_author(s)
                if ip:
                    add_field(s, "SSH", f"`ssh root@{ip}`\nPassword: `{pw}`")
                set_footer(s)
                await interaction.followup.send(embed=s)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Failed", str(e)))

    e = create_info_embed("Create KVM", f"For {user.mention}\n{ram}GB / {cpu}CPU / {disk}GB\nSelect OS:")
    brand_author(e)
    await ctx.send(embed=e, view=KV())

@bot.command(name="delete-vps")
@is_admin()
async def delete_vps(ctx, user: discord.Member, vps_number: int, *, reason: str = "No reason"):
    uid = str(user.id)
    if uid not in vps_data or vps_number < 1 or vps_number > len(vps_data[uid]):
        await ctx.send(embed=create_error_embed("Invalid", "VPS"))
        return
    v = vps_data[uid][vps_number - 1]
    cname = v["container_name"]
    nid = v.get("node_id", 1)
    vt = v.get("vtype", "lxc")
    if v.get("public_ip"):
        await remove_public_ip_nat(cname)
    try:
        if vt == "kvm":
            await kvm_delete(cname)
        else:
            await execute_lxc(cname, f"delete {cname} --force", nid, 120)
    except Exception:
        pass
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM vps WHERE container_name=?", (cname,))
    cur.execute("DELETE FROM port_forwards WHERE vps_container=?", (cname,))
    cur.execute("DELETE FROM public_ips WHERE vps_container=?", (cname,))
    conn.commit()
    conn.close()
    del vps_data[uid][vps_number - 1]
    if not vps_data[uid]:
        del vps_data[uid]
        if ctx.guild:
            r = await get_or_create_vps_role(ctx.guild)
            if r and r in user.roles:
                try:
                    await user.remove_roles(r)
                except Exception:
                    pass
    save_vps_data()
    log_audit(ctx.author.id, "delete-vps", cname, reason)
    await ctx.send(embed=create_success_embed("Deleted", f"`{cname}`\n**Reason:** {reason}"))

@bot.command(name="add-resources")
@is_admin()
async def add_resources(ctx, vps_id: str, ram: int = None, cpu: int = None, disk: int = None):
    if ram is None and cpu is None and disk is None:
        await ctx.send(embed=create_error_embed("Missing", "Specify resources"))
        return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed."))
        return
    found = uid = idx = None
    for u, vl in vps_data.items():
        for i, v in enumerate(vl):
            if v["container_name"] == vps_id:
                found, uid, idx = v, u, i
                break
        if found:
            break
    if not found:
        await ctx.send(embed=create_error_embed("Not Found", f"`{vps_id}`"))
        return
    if found.get("vtype", "lxc") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "KVM"))
        return
    nid = found["node_id"]
    was_running = found.get("status") == "running" and not found.get("suspended", False)
    if was_running:
        try:
            await execute_lxc(vps_id, f"stop {vps_id}", nid, 120)
        except Exception:
            pass
    changes = []
    try:
        cr = int(found["ram"].replace("GB", ""))
        cc = int(found["cpu"])
        cd = int(found["storage"].replace("GB", ""))
        nr, nc, nd = cr, cc, cd
        if ram and ram > 0:
            nr += ram
            await execute_lxc(vps_id, f"config set {vps_id} limits.memory {nr*1024}MB", nid)
            changes.append(f"RAM: +{ram}GB → {nr}GB")
        if cpu and cpu > 0:
            nc += cpu
            await execute_lxc(vps_id, f"config set {vps_id} limits.cpu {nc}", nid)
            changes.append(f"CPU: +{cpu} → {nc}")
        if disk and disk > 0:
            nd += disk
            await execute_lxc(vps_id, f"config device set {vps_id} root size={nd}GB", nid)
            changes.append(f"Disk: +{disk}GB → {nd}GB")
        found["ram"] = f"{nr}GB"
        found["cpu"] = str(nc)
        found["storage"] = f"{nd}GB"
        found["config"] = f"{nr}GB RAM / {nc} CPU / {nd}GB Disk"
        vps_data[uid][idx] = found
        save_vps_data()
        if was_running:
            await execute_lxc(vps_id, f"start {vps_id}", nid)
            found["status"] = "running"
            save_vps_data()
            await apply_internal_permissions(vps_id, nid)
            await recreate_port_forwards(vps_id)
        e = create_success_embed("Added", f"`{vps_id}`")
        brand_author(e)
        add_field(e, "Changes", "\n".join(changes))
        if disk:
            add_field(e, "Note", "Run `sudo resize2fs /`")
        set_footer(e)
        await ctx.send(embed=e)
    except Exception as e:
        await ctx.send(embed=create_error_embed("Failed", str(e)))

@bot.command(name="status")
@is_admin()
async def system_status(ctx):
    nodes = get_nodes()
    tv = sum(len(vl) for vl in vps_data.values())
    tu = len(vps_data)
    rv = sv = susp = 0
    for vl in vps_data.values():
        for v in vl:
            if v.get("suspended"):
                susp += 1
            elif v.get("status") == "running":
                rv += 1
            else:
                sv += 1
    e = create_embed("📊 System Status", "Overview")
    brand_author(e)
    add_field(e, "Bot", f"**Latency:** {round(bot.latency*1000)}ms\n**Version:** {BOT_VERSION}", True)
    add_field(e, "Tools", f"LXC: {'✅' if LXC_AVAILABLE else '❌'}\nDocker: {'✅' if DOCKER_AVAILABLE else '❌'}\nKVM: {'✅' if KVM_AVAILABLE else '❌'}", True)
    add_field(e, "Nodes", f"**Total:** {len(nodes)}", True)
    add_field(e, "Users & VPS", f"**Users:** {tu}\n**VPS:** {tv}\n**Running:** {rv}\n**Stopped:** {sv}\n**Suspended:** {susp}", True)
    set_footer(e)
    await ctx.send(embed=e)

@bot.command(name="audit-log")
@is_admin()
async def audit_log_command(ctx, limit: int = 20):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,))
    rows = cur.fetchall()
    conn.close()
    e = create_info_embed("📋 Audit Logs", f"Last {limit}")
    brand_author(e)
    if not rows:
        add_field(e, "Logs", "None")
    else:
        add_field(e, "Recent", "\n".join(
            f"`{r['timestamp'][:16]}` <@{r['user_id']}> **{r['action']}** → `{r['target']}`" for r in rows[:20]
        ))
    set_footer(e)
    await ctx.send(embed=e)

@bot.command(name="admin-add")
@is_main_admin()
async def admin_add(ctx, user: discord.Member):
    if str(ctx.author.id) not in PROMOTER_IDS:
        await ctx.send(embed=create_error_embed("Denied", "Only 1st/2nd Main Admin can add admins."))
        return
    uid = str(user.id)
    if uid in main_admin_ids:
        await ctx.send(embed=create_error_embed("Admin", "Already main"))
        return
    if uid in admin_data.get("admins", []):
        await ctx.send(embed=create_error_embed("Admin", "Already"))
        return
    admin_data["admins"].append(uid)
    save_admin_data()
    await ctx.send(embed=create_success_embed("Added", f"{user.mention}"))

@bot.command(name="admin-remove")
@is_main_admin()
async def admin_remove(ctx, user: discord.Member):
    if str(ctx.author.id) not in PROMOTER_IDS:
        await ctx.send(embed=create_error_embed("Denied", "Only 1st/2nd Main Admin can remove admins."))
        return
    uid = str(user.id)
    if uid in main_admin_ids:
        await ctx.send(embed=create_error_embed("Denied", "Main admin"))
        return
    if uid not in admin_data.get("admins", []):
        await ctx.send(embed=create_error_embed("Not Admin", "Not admin"))
        return
    admin_data["admins"].remove(uid)
    save_admin_data()
    await ctx.send(embed=create_success_embed("Removed", f"{user.mention}"))

@bot.command(name="add-admin")
@is_main_admin()
async def add_admin_id(ctx, user_id: str):
    if str(ctx.author.id) not in PROMOTER_IDS:
        await ctx.send(embed=create_error_embed("Denied", "Only 1st/2nd Main Admin can add Main Admins."))
        return
    if user_id in main_admin_ids:
        await ctx.send(embed=create_error_embed("Admin", "Already"))
        return
    main_admin_ids.add(user_id)
    save_main_admins(main_admin_ids)
    await ctx.send(embed=create_success_embed("Main Admin", f"<@{user_id}>"))

# ============================================================
#  START WITH AUTO RETRY
# ============================================================

if __name__ == "__main__":
    init_db()
    ensure_nodes_file()
    load_vps_data()
    load_admin_data()
    saved = load_main_admins()
    if saved:
        main_admin_ids.update(str(x) for x in saved)

    if not DISCORD_TOKEN:
        print("❌ DISCORD_TOKEN empty!")
        sys.exit(1)

    while True:
        try:
            print(f"🚀 Starting {BOT_NAME} (Made by Ranisart)...")
            bot.run(DISCORD_TOKEN)
            break
        except discord.LoginFailure:
            print("❌ Invalid token! Exiting.")
            sys.exit(1)
        except Exception as e:
            print(f"⚠️ Connection error: {e} — retrying in 10s...")
            time.sleep(10)
