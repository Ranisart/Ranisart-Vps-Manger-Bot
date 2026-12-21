import discord
from discord.ext import commands
import asyncio
import subprocess
import json
from datetime import datetime, timedelta
import shlex
import logging
import shutil
import os
import sys
import time
import sqlite3
import random
import requests
import secrets
import string
import re
import threading
from typing import Optional, List, Dict, Any

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

# ===================== ENV =====================
ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")

def load_env():
    env = {}
    if not os.path.exists(ENV_PATH):
        return env
    try:
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, _, v = line.partition("=")
                k, v = k.strip(), v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
                    v = v[1:-1]
                env[k] = v
    except Exception as e:
        print(f"[env] load error: {e}")
    return env

def save_env(updates: Dict[str, str]):
    existing = load_env()
    existing.update(updates)
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        for k, v in existing.items():
            f.write(f"{k}={v}\n")

def _tool_exists(name: str) -> bool:
    try:
        return shutil.which(name) is not None
    except Exception:
        return False

LXC_AVAILABLE = _tool_exists("lxc")
DOCKER_AVAILABLE = _tool_exists("docker")
KVM_AVAILABLE = _tool_exists("virsh")

# ===================== CONFIG =====================
_env = load_env()
DISCORD_TOKEN = (_env.get("DISCORD_TOKEN", "") or os.getenv("DISCORD_TOKEN", "")).strip()
BOT_NAME = _env.get("BOT_NAME", "Ranisart Vps Manager")
PREFIX = _env.get("PREFIX", "?")
YOUR_SERVER_IP = _env.get("YOUR_SERVER_IP", "127.0.0.1")
GITHUB_USER = "Ranisart"
GITHUB_REPO = "Ranisart-Vps-Manger-Bot"
GITHUB_URL = f"https://github.com/{GITHUB_USER}/{GITHUB_REPO}"
BOT_VERSION = "14.1-ADVANCED"
BOT_DEVELOPER = "Ranisart"

_raw_admins = _env.get("MAIN_ADMIN_ID", "")
MAIN_ADMIN_IDS_ENV = [u.strip() for u in _raw_admins.split(",") if u.strip()]
MAIN_ADMIN_ID = int(MAIN_ADMIN_IDS_ENV[0]) if MAIN_ADMIN_IDS_ENV else 0
VPS_USER_ROLE_ID = int(_env.get("VPS_USER_ROLE_ID", "0") or 0)
DEFAULT_STORAGE_POOL = _env.get("DEFAULT_STORAGE_POOL", "default")

OS_OPTIONS = [
    {"label": "Ubuntu 20.04 LTS", "value": "ubuntu:20.04"},
    {"label": "Ubuntu 22.04 LTS", "value": "ubuntu:22.04"},
    {"label": "Ubuntu 24.04 LTS", "value": "ubuntu:24.04"},
    {"label": "Debian 10 (Buster)", "value": "images:debian/10"},
    {"label": "Debian 11 (Bullseye)", "value": "images:debian/11"},
    {"label": "Debian 12 (Bookworm)", "value": "images:debian/12"},
    {"label": "Debian 13 (Trixie)", "value": "images:debian/13"},
]

KVM_OS_OPTIONS = [
    {"label": "Ubuntu 20.04 LTS", "value": "ubuntu20.04"},
    {"label": "Ubuntu 22.04 LTS", "value": "ubuntu22.04"},
    {"label": "Ubuntu 24.04 LTS", "value": "ubuntu24.04"},
    {"label": "Debian 11 (Bullseye)", "value": "debian11"},
    {"label": "Debian 12 (Bookworm)", "value": "debian12"},
]

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s",
                    handlers=[logging.FileHandler("bot.log"), logging.StreamHandler()])
logger = logging.getLogger("ranisart_vps_bot")

# ===================== FIRST TIME SETUP =====================
def first_time_setup():
    global DISCORD_TOKEN, MAIN_ADMIN_ID, MAIN_ADMIN_IDS_ENV, PREFIX
    need_token = not DISCORD_TOKEN
    need_admin = not MAIN_ADMIN_IDS_ENV
    need_prefix = not _env.get("PREFIX")
    if not (need_token or need_admin or need_prefix):
        return
    print("\n" + "=" * 60)
    print("  RANISART VPS MANAGER BOT - FIRST TIME SETUP")
    print("=" * 60)
    updates = {}
    if need_token:
        tok = input("Enter Discord Bot Token: ").strip()
        if not tok:
            print("Token required. Exiting."); sys.exit(1)
        DISCORD_TOKEN = tok; updates["DISCORD_TOKEN"] = tok
    if need_admin:
        print("\nEnter Main Admin Discord User ID (numeric).")
        aid = input("Main Admin ID: ").strip()
        if not aid.isdigit():
            print("Invalid ID. Exiting."); sys.exit(1)
        MAIN_ADMIN_IDS_ENV = [aid]; MAIN_ADMIN_ID = int(aid)
        updates["MAIN_ADMIN_ID"] = aid
    if need_prefix:
        pref = input("Enter Command Prefix (default: ?): ").strip() or "?"
        PREFIX = pref; updates["PREFIX"] = pref
    updates["BOT_NAME"] = BOT_NAME
    save_env(updates)
    print("\nSetup complete. Starting bot...\n")

first_time_setup()

# ===================== DATABASE =====================
def get_db():
    conn = sqlite3.connect("vps.db")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db(); cur = conn.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS admins (user_id TEXT PRIMARY KEY)")
    cur.execute("CREATE TABLE IF NOT EXISTS main_admins (user_id TEXT PRIMARY KEY)")
    for uid in MAIN_ADMIN_IDS_ENV:
        cur.execute("INSERT OR IGNORE INTO main_admins (user_id) VALUES (?)", (uid,))
    cur.execute("""CREATE TABLE IF NOT EXISTS nodes (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, location TEXT,
        total_vps INTEGER, tags TEXT DEFAULT '[]', api_key TEXT, url TEXT,
        is_local INTEGER DEFAULT 0, max_cpu INTEGER DEFAULT 100, max_ram INTEGER DEFAULT 100,
        last_seen TEXT DEFAULT '')""")
    cur.execute("SELECT COUNT(*) FROM nodes WHERE is_local = 1")
    if cur.fetchone()[0] == 0:
        cur.execute("INSERT INTO nodes (name, location, total_vps, tags, api_key, url, is_local) VALUES (?,?,?,?,?,?,?)",
                    ("Local Node", "Local", 100, "[]", None, None, 1))
    cur.execute("""CREATE TABLE IF NOT EXISTS vps (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, node_id INTEGER DEFAULT 1,
        container_name TEXT UNIQUE NOT NULL, ram TEXT NOT NULL, cpu TEXT NOT NULL, storage TEXT NOT NULL,
        config TEXT NOT NULL, os_version TEXT DEFAULT 'ubuntu:22.04', status TEXT DEFAULT 'stopped',
        suspended INTEGER DEFAULT 0, whitelisted INTEGER DEFAULT 0, created_at TEXT NOT NULL,
        expires_at TEXT DEFAULT '', shared_with TEXT DEFAULT '[]', suspension_history TEXT DEFAULT '[]',
        root_password TEXT DEFAULT '', vtype TEXT DEFAULT 'lxc', public_ip TEXT DEFAULT '',
        pinggy_address TEXT DEFAULT '', auto_restart INTEGER DEFAULT 0,
        console_log TEXT DEFAULT '', template_name TEXT DEFAULT '', notes TEXT DEFAULT '')""")
    cur.execute("PRAGMA table_info(vps)")
    cols = [c[1] for c in cur.fetchall()]
    addcols = [
        ("os_version", "TEXT DEFAULT 'ubuntu:22.04'"), ("node_id", "INTEGER DEFAULT 1"),
        ("root_password", "TEXT DEFAULT ''"), ("vtype", "TEXT DEFAULT 'lxc'"),
        ("public_ip", "TEXT DEFAULT ''"), ("expires_at", "TEXT DEFAULT ''"),
        ("pinggy_address", "TEXT DEFAULT ''"), ("auto_restart", "INTEGER DEFAULT 0"),
        ("console_log", "TEXT DEFAULT ''"), ("template_name", "TEXT DEFAULT ''"),
        ("notes", "TEXT DEFAULT ''"),
    ]
    for cn, cd in addcols:
        if cn not in cols:
            cur.execute(f"ALTER TABLE vps ADD COLUMN {cn} {cd}")
    cur.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    defaults = [("cpu_threshold", "90"), ("ram_threshold", "90"), ("prefix", PREFIX),
                ("maintenance", "0"), ("auto_restart", "0")]
    for k, v in defaults:
        cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?,?)", (k, v))
    cur.execute("CREATE TABLE IF NOT EXISTS port_allocations (user_id TEXT PRIMARY KEY, allocated_ports INTEGER DEFAULT 0)")
    cur.execute("""CREATE TABLE IF NOT EXISTS port_forwards (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, vps_container TEXT,
        vps_port INTEGER, host_port INTEGER, created_at TEXT)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS public_ips (
        id INTEGER PRIMARY KEY AUTOINCREMENT, vps_container TEXT, public_ip TEXT,
        host_port INTEGER, vps_port INTEGER, created_at TEXT, UNIQUE(vps_container, vps_port))""")
    cur.execute("""CREATE TABLE IF NOT EXISTS snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT, vps_container TEXT, snapshot_name TEXT,
        snapshot_path TEXT, size TEXT DEFAULT 'Unknown', created_at TEXT, created_by TEXT DEFAULT '')""")
    cur.execute("""CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, action TEXT,
        target TEXT DEFAULT '', details TEXT DEFAULT '', timestamp TEXT)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS firewall_rules (
        id INTEGER PRIMARY KEY AUTOINCREMENT, vps_container TEXT, rule_type TEXT,
        protocol TEXT, port INTEGER, source TEXT DEFAULT 'any', action TEXT DEFAULT 'allow',
        comment TEXT DEFAULT '', created_at TEXT)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS templates (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, os_version TEXT,
        ram TEXT, cpu TEXT, storage TEXT, created_at TEXT)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS backups (
        id INTEGER PRIMARY KEY AUTOINCREMENT, file_path TEXT, size TEXT, created_at TEXT)""")
    conn.commit(); conn.close()

def get_setting(key, default=None):
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT value FROM settings WHERE key=?", (key,))
    row = cur.fetchone(); conn.close()
    return row[0] if row else default

def set_setting(key, value):
    conn = get_db(); cur = conn.cursor()
    cur.execute("INSERT OR REPLACE INTO settings (key,value) VALUES (?,?)", (key, str(value)))
    conn.commit(); conn.close()

def log_audit(user_id, action, target="", details=""):
    try:
        conn = get_db(); cur = conn.cursor()
        cur.execute("INSERT INTO audit_logs (user_id,action,target,details,timestamp) VALUES (?,?,?,?,?)",
                    (str(user_id), action, target, details, datetime.now().isoformat()))
        conn.commit(); conn.close()
    except Exception:
        pass

def get_nodes():
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT * FROM nodes")
    nodes = [dict(r) for r in cur.fetchall()]; conn.close()
    for n in nodes: n["tags"] = json.loads(n["tags"])
    return nodes

def get_node(nid):
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT * FROM nodes WHERE id=?", (nid,))
    row = cur.fetchone(); conn.close()
    if row:
        n = dict(row); n["tags"] = json.loads(n["tags"]); return n
    return None

def get_current_vps_count(nid):
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM vps WHERE node_id=?", (nid,))
    c = cur.fetchone()[0]; conn.close(); return c

def get_vps_data():
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT * FROM vps")
    rows = cur.fetchall(); conn.close()
    data = {}
    for row in rows:
        uid = row["user_id"]; data.setdefault(uid, [])
        v = dict(row)
        v["shared_with"] = json.loads(v["shared_with"])
        v["suspension_history"] = json.loads(v["suspension_history"])
        v["suspended"] = bool(v["suspended"])
        v["whitelisted"] = bool(v["whitelisted"])
        v["auto_restart"] = bool(v.get("auto_restart", 0))
        v["os_version"] = v.get("os_version", "ubuntu:22.04")
        v["vtype"] = v.get("vtype", "lxc")
        v["public_ip"] = v.get("public_ip", "")
        v["expires_at"] = v.get("expires_at", "")
        v["pinggy_address"] = v.get("pinggy_address", "")
        v["console_log"] = v.get("console_log", "")
        v["template_name"] = v.get("template_name", "")
        v["notes"] = v.get("notes", "")
        data[uid].append(v)
    return data

def get_admins():
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT user_id FROM admins")
    rows = cur.fetchall(); conn.close()
    return [r["user_id"] for r in rows]

def get_main_admins():
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT user_id FROM main_admins")
    rows = cur.fetchall(); conn.close()
    ids = [r["user_id"] for r in rows]
    return ids if ids else ([str(MAIN_ADMIN_ID)] if MAIN_ADMIN_ID else [])

def save_main_admins():
    conn = get_db(); cur = conn.cursor()
    cur.execute("DELETE FROM main_admins")
    for uid in main_admin_ids:
        cur.execute("INSERT INTO main_admins (user_id) VALUES (?)", (uid,))
    conn.commit(); conn.close()

def save_vps_data():
    conn = get_db(); cur = conn.cursor()
    for uid, vps_list in vps_data.items():
        for v in vps_list:
            sj = json.dumps(v["shared_with"]); hj = json.dumps(v["suspension_history"])
            si = 1 if v["suspended"] else 0; wi = 1 if v.get("whitelisted", False) else 0
            ar = 1 if v.get("auto_restart", False) else 0
            osv = v.get("os_version", "ubuntu:22.04")
            ca = v.get("created_at", datetime.now().isoformat())
            nid = v.get("node_id", 1); rp = v.get("root_password", "")
            vt = v.get("vtype", "lxc"); pip = v.get("public_ip", "")
            ea = v.get("expires_at", ""); pa = v.get("pinggy_address", "")
            cl = v.get("console_log", ""); tn = v.get("template_name", "")
            nt = v.get("notes", "")
            if "id" not in v or v["id"] is None:
                cur.execute("""INSERT INTO vps (user_id,node_id,container_name,ram,cpu,storage,config,os_version,status,suspended,whitelisted,created_at,shared_with,suspension_history,root_password,vtype,public_ip,expires_at,pinggy_address,auto_restart,console_log,template_name,notes)
                               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (uid, nid, v["container_name"], v["ram"], v["cpu"], v["storage"], v["config"], osv, v["status"], si, wi, ca, sj, hj, rp, vt, pip, ea, pa, ar, cl, tn, nt))
                v["id"] = cur.lastrowid
            else:
                cur.execute("""UPDATE vps SET user_id=?,node_id=?,container_name=?,ram=?,cpu=?,storage=?,config=?,os_version=?,status=?,suspended=?,whitelisted=?,shared_with=?,suspension_history=?,root_password=?,vtype=?,public_ip=?,expires_at=?,pinggy_address=?,auto_restart=?,console_log=?,template_name=?,notes=? WHERE id=?""",
                            (uid, nid, v["container_name"], v["ram"], v["cpu"], v["storage"], v["config"], osv, v["status"], si, wi, sj, hj, rp, vt, pip, ea, pa, ar, cl, tn, nt, v["id"]))
    conn.commit(); conn.close()

def save_admin_data():
    conn = get_db(); cur = conn.cursor()
    cur.execute("DELETE FROM admins")
    for aid in admin_data["admins"]:
        cur.execute("INSERT INTO admins (user_id) VALUES (?)", (aid,))
    conn.commit(); conn.close()

def get_user_allocation(uid):
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT allocated_ports FROM port_allocations WHERE user_id=?", (uid,))
    row = cur.fetchone(); conn.close(); return row[0] if row else 0

def get_user_used_ports(uid):
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM port_forwards WHERE user_id=?", (uid,))
    r = cur.fetchone(); conn.close(); return r[0]

def allocate_ports(uid, amt):
    # FIX: explicit UPDATE then INSERT — no fragile subquery in REPLACE
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT allocated_ports FROM port_allocations WHERE user_id=?", (uid,))
    row = cur.fetchone()
    if row:
        cur.execute("UPDATE port_allocations SET allocated_ports = allocated_ports + ? WHERE user_id=?", (amt, uid))
    else:
        cur.execute("INSERT INTO port_allocations (user_id, allocated_ports) VALUES (?, ?)", (uid, amt))
    conn.commit(); conn.close()

def deallocate_ports(uid, amt):
    conn = get_db(); cur = conn.cursor()
    cur.execute("UPDATE port_allocations SET allocated_ports=GREATEST(0,allocated_ports-?) WHERE user_id=?", (amt, uid))
    conn.commit(); conn.close()

def get_available_host_port(nid):
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT host_port FROM port_forwards WHERE vps_container IN (SELECT container_name FROM vps WHERE node_id=?)", (nid,))
    used = set(r[0] for r in cur.fetchall()); conn.close()
    for _ in range(200):
        p = random.randint(20000, 60000)
        if p not in used: return p
    return None

def find_node_id_for_container(cn):
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT node_id FROM vps WHERE container_name=?", (cn,))
    row = cur.fetchone(); conn.close(); return row[0] if row else 1

# ===================== EXEC / HELPERS =====================
async def execute_lxc(cn, cmd, timeout=120, node_id=None):
    if not LXC_AVAILABLE:
        raise Exception("LXC is not installed. Install: apt install lxc")
    if node_id is None:
        node_id = find_node_id_for_container(cn)
    node = get_node(node_id)
    if not node:
        raise Exception(f"Node {node_id} not found")
    full = f"lxc {cmd}"
    if node["is_local"]:
        try:
            proc = await asyncio.create_subprocess_exec(*shlex.split(full), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            try:
                so, se = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            except asyncio.TimeoutError:
                proc.kill(); await proc.wait()
                raise asyncio.TimeoutError(f"Timed out after {timeout}s")
            if proc.returncode != 0:
                err = se.decode().strip() if se else "Command failed"
                raise Exception(f"Local LXC failed: {err}")
            return so.decode().strip() if so else True
        except asyncio.TimeoutError:
            raise
        except Exception as e:
            logger.error(f"LXC Error: {full} - {e}"); raise
    else:
        url = f"{node['url']}/api/execute"
        try:
            r = requests.post(url, json={"command": full}, params={"api_key": node["api_key"]}, timeout=timeout)
            r.raise_for_status(); res = r.json()
            if res.get("returncode", 1) != 0:
                raise Exception(f"Remote failed: {res.get('stderr', 'Unknown')}")
            return res.get("stdout", True)
        except requests.exceptions.RequestException as e:
            raise Exception(f"Remote failed on {node['name']}: {e}")

async def safe_start_container(cn, node_id):
    try:
        await execute_lxc(cn, f"start {cn}", node_id=node_id)
    except Exception as e:
        err = str(e).lower()
        if "already running" not in err and "is running" not in err:
            raise

async def apply_lxc_config(cn, node_id):
    for k, v in [("security.nesting", "true"), ("security.syscalls.intercept.mknod", "true"), ("security.syscalls.intercept.setxattr", "true")]:
        try: await execute_lxc(cn, f"config set {cn} {k} {v}", node_id=node_id, timeout=30)
        except Exception: pass
    try: await execute_lxc(cn, f'config set {cn} raw.lxc "lxc.apparmor.profile = unconfined"', node_id=node_id, timeout=30)
    except Exception: pass

async def apply_internal_permissions(cn, node_id):
    for _ in range(10):
        try:
            st = await execute_lxc(cn, f"info {cn}", node_id=node_id, timeout=15)
            if isinstance(st, str) and "running" in st.lower(): break
        except Exception: pass
        await asyncio.sleep(3)
    await asyncio.sleep(2)
    script = ("mkdir -p /etc/sysctl.d; "
              "printf 'net.ipv4.ip_unprivileged_port_start=0\\n' > /etc/sysctl.d/99-custom.conf; "
              "printf 'net.ipv4.ping_group_range=0 2147483647\\n' >> /etc/sysctl.d/99-custom.conf; "
              "printf 'fs.inotify.max_user_watches=524288\\n' >> /etc/sysctl.d/99-custom.conf; "
              "printf 'kernel.unprivileged_userns_clone=1\\n' >> /etc/sysctl.d/99-custom.conf; "
              "sysctl -p /etc/sysctl.d/99-custom.conf 2>/dev/null || true; true")
    try: await execute_lxc(cn, f'exec {cn} -- bash -c "{script}"', node_id=node_id, timeout=60)
    except Exception: pass

# ===================== FILES =====================
UPLOAD_DIR = "/tmp/vps-uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

def format_bytes(b):
    if b < 1024: return f"{b} B"
    if b < 1048576: return f"{b/1024:.1f} KB"
    if b < 1073741824: return f"{b/1048576:.1f} MB"
    return f"{b/1073741824:.2f} GB"

def is_zip_file(path):
    return path.lower().endswith((".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz", ".7z"))

def strip_ansi(t):
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", t or "")

async def upload_file_to_vps(cn, node_id, local_path, remote_path):
    if not LXC_AVAILABLE: return False, "LXC not installed"
    try:
        proc = await asyncio.create_subprocess_exec("lxc", "file", "push", local_path, f"{cn}{remote_path}", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        so, se = await proc.communicate()
        if proc.returncode != 0: return False, se.decode().strip() or "Push failed"
        return True, f"Uploaded to {remote_path}"
    except Exception as e: return False, str(e)

async def extract_archive_in_vps(cn, node_id, archive_path, dest_dir="/root"):
    if not LXC_AVAILABLE: return False, "LXC not installed"
    try:
        l = archive_path.lower()
        if l.endswith(".zip"): cmd = f"unzip -o {shlex.quote(archive_path)} -d {shlex.quote(dest_dir)}"
        elif l.endswith((".tar.gz", ".tgz")): cmd = f"tar -xzf {shlex.quote(archive_path)} -C {shlex.quote(dest_dir)}"
        elif l.endswith(".tar.bz2"): cmd = f"tar -xjf {shlex.quote(archive_path)} -C {shlex.quote(dest_dir)}"
        elif l.endswith(".tar.xz"): cmd = f"tar -xJf {shlex.quote(archive_path)} -C {shlex.quote(dest_dir)}"
        elif l.endswith(".tar"): cmd = f"tar -xf {shlex.quote(archive_path)} -C {shlex.quote(dest_dir)}"
        elif l.endswith(".7z"): cmd = f"7z x -y {shlex.quote(archive_path)} -o{shlex.quote(dest_dir)}"
        else: return False, "Unsupported format"
        await execute_lxc(cn, f'exec {cn} -- bash -c "mkdir -p {shlex.quote(dest_dir)}; {cmd}"', node_id=node_id, timeout=300)
        return True, f"Extracted to {dest_dir}"
    except Exception as e: return False, str(e)

async def list_vps_files(cn, node_id, path="/root"):
    if not LXC_AVAILABLE: return False, "LXC not installed"
    try:
        out = await execute_lxc(cn, f'exec {cn} -- bash -c "ls -la {shlex.quote(path)} 2>/dev/null || echo NotFound"', node_id=node_id, timeout=30)
        return True, strip_ansi(out) if isinstance(out, str) else ""
    except Exception as e: return False, str(e)

async def download_file_from_vps(cn, node_id, remote_path, local_path):
    if not LXC_AVAILABLE: return False, "LXC not installed"
    try:
        proc = await asyncio.create_subprocess_exec("lxc", "file", "pull", f"{cn}{remote_path}", local_path, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        so, se = await proc.communicate()
        if proc.returncode != 0: return False, se.decode().strip() or "Pull failed"
        return True, f"Downloaded to {local_path}"
    except Exception as e: return False, str(e)

# ===================== SSHX / PINGGY =====================
SSHX_LOG_PATH = "/root/.sshx_url.log"
PINGGY_LOG_PATH = "/root/.pinggy_tunnel.log"

async def _kill_sshx(cn, node_id):
    kill = "pkill -9 -f sshx >/dev/null 2>&1 || true; pkill -9 -f 'sshx.io' >/dev/null 2>&1 || true; rm -f " + SSHX_LOG_PATH + " 2>/dev/null || true; true"
    try: await execute_lxc(cn, 'exec ' + cn + ' -- bash -c "' + kill + '"', node_id=node_id, timeout=15)
    except Exception: pass

async def _start_sshx(cn, node_id):
    cmd = "setsid stdbuf -oL -eL nohup sshx > " + SSHX_LOG_PATH + " 2>&1 < /dev/null & echo $!"
    try:
        await execute_lxc(cn, 'exec ' + cn + ' -- bash -c "' + cmd + '"', node_id=node_id, timeout=20)
        return True
    except Exception: return False

async def establish_sshx(cn, node_id, retries=12, wait=2):
    if not LXC_AVAILABLE: return None
    try: await execute_lxc(cn, 'exec ' + cn + ' -- bash -c "command -v sshx >/dev/null 2>&1"', node_id=node_id, timeout=30)
    except Exception:
        try: await execute_lxc(cn, 'exec ' + cn + ' -- bash -c "curl -sSf https://sshx.io/get | sh"', node_id=node_id, timeout=180)
        except Exception: return None
    await _kill_sshx(cn, node_id); await asyncio.sleep(1)
    if not await _start_sshx(cn, node_id): return None
    restarted = False
    for _ in range(retries):
        await asyncio.sleep(wait)
        try:
            out = await execute_lxc(cn, 'exec ' + cn + ' -- bash -c "cat ' + SSHX_LOG_PATH + ' 2>/dev/null || true"', node_id=node_id)
        except Exception: out = ""
        clean = strip_ansi(out if isinstance(out, str) else "")
        m = re.search(r"https://sshx\.io/s/[^\s\"'<>]+", clean)
        if m: return m.group(0).rstrip(".,;)]}")
        if not restarted:
            try:
                alive = await execute_lxc(cn, 'exec ' + cn + ' -- bash -c "pgrep -f sshx >/dev/null && echo yes || echo no"', node_id=node_id)
                if isinstance(alive, str) and "no" in alive.lower():
                    restarted = True; await _kill_sshx(cn, node_id); await asyncio.sleep(0.5); await _start_sshx(cn, node_id)
            except Exception: pass
    return None

def parse_pinggy_address(t):
    if not t: return None
    c = strip_ansi(t)
    m = re.search(r"tcp://([A-Za-z0-9\.\-]+):(\d+)", c, re.IGNORECASE)
    if m: return f"{m.group(1)}:{m.group(2)}"
    m = re.search(r"([A-Za-z0-9\.\-]+\.pinggy\.(?:io|link|online)):(\d+)", c, re.IGNORECASE)
    if m: return f"{m.group(1)}:{m.group(2)}"
    return None

async def _kill_pinggy(cn, node_id):
    kills = ["pkill -9 -f 'free.pinggy.io' || true", "pkill -9 -f 'pinggy' || true", "pkill -9 -f 'ssh.*443.*pinggy' || true", "rm -f " + PINGGY_LOG_PATH]
    inner = "; ".join(kills)
    try: await execute_lxc(cn, 'exec ' + cn + ' -- bash -c "' + inner + '"', node_id=node_id, timeout=15)
    except Exception: pass

async def _start_pinggy(cn, node_id):
    cmd = ("setsid stdbuf -oL -eL nohup ssh -p 443 -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=/dev/null "
           "-o PasswordAuthentication=no -o BatchMode=yes -o ServerAliveInterval=30 -o ConnectTimeout=15 "
           "-R0:localhost:22 qr+tcp@free.pinggy.io > " + PINGGY_LOG_PATH + " 2>&1 < /dev/null & echo $!")
    try:
        await execute_lxc(cn, 'exec ' + cn + ' -- bash -c "' + cmd + '"', node_id=node_id, timeout=20)
        return True
    except Exception: return False

async def establish_pinggy_tunnel(cn, node_id, retries=8, wait=2):
    if not LXC_AVAILABLE: return None
    try:
        chk = "command -v ssh >/dev/null || (DEBIAN_FRONTEND=noninteractive apt-get update -y && DEBIAN_FRONTEND=noninteractive apt-get install -y openssh-client)"
        await execute_lxc(cn, 'exec ' + cn + ' -- bash -c "' + chk + '"', node_id=node_id, timeout=120)
    except Exception: pass
    await _kill_pinggy(cn, node_id); await asyncio.sleep(1)
    if not await _start_pinggy(cn, node_id): return None
    restarted = False
    for _ in range(retries):
        await asyncio.sleep(wait)
        try:
            out = await execute_lxc(cn, 'exec ' + cn + ' -- bash -c "cat ' + PINGGY_LOG_PATH + ' 2>/dev/null || true"', node_id=node_id)
        except Exception: out = ""
        addr = parse_pinggy_address(out if isinstance(out, str) else "")
        if addr: return addr
        if not restarted:
            try:
                alive = await execute_lxc(cn, 'exec ' + cn + ' -- bash -c "pgrep -f \'free.pinggy.io\' >/dev/null && echo yes || echo no"', node_id=node_id)
                if isinstance(alive, str) and "no" in alive.lower():
                    restarted = True; await _kill_pinggy(cn, node_id); await asyncio.sleep(0.5); await _start_pinggy(cn, node_id)
            except Exception: pass
    return None

# ===================== PUBLIC IP / NAT =====================
_cached_public_ip = None

def get_public_ip():
    global _cached_public_ip
    if _cached_public_ip: return _cached_public_ip
    try:
        r = requests.get("https://ifconfig.me/ip", timeout=5)
        ip = r.text.strip()
        if ip: _cached_public_ip = ip; return ip
    except Exception: pass
    return YOUR_SERVER_IP

def get_next_public_port(cn):
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT host_port FROM public_ips")
    used = set(r[0] for r in cur.fetchall()); conn.close()
    for _ in range(200):
        p = random.randint(20000, 60000)
        if p not in used: return p
    return 20000

async def setup_host_nat():
    try:
        subprocess.run(["sysctl", "-w", "net.ipv4.ip_forward=1"], capture_output=True)
        with open("/etc/sysctl.d/99-ipforward.conf", "w") as f:
            f.write("net.ipv4.ip_forward=1\n")
        subprocess.run(["sysctl", "-p", "/etc/sysctl.d/99-ipforward.conf"], capture_output=True)
        r = subprocess.run(["ip", "route", "show", "default"], capture_output=True, text=True)
        m = re.search(r"dev\s+(\S+)", r.stdout); iface = m.group(1) if m else "eth0"
        subprocess.run(["iptables", "-t", "nat", "-C", "POSTROUTING", "-o", iface, "-j", "MASQUERADE"], capture_output=True)
        subprocess.run(["iptables", "-t", "nat", "-A", "POSTROUTING", "-o", iface, "-j", "MASQUERADE"], capture_output=True)
        return True
    except Exception: return False

async def assign_public_ip(cn, node_id):
    if not LXC_AVAILABLE: return None
    try:
        await setup_host_nat()
        hp = get_next_public_port(cn)
        out = await execute_lxc(cn, 'exec ' + cn + ' -- bash -c "hostname -I | awk \'{print $1}\'"', node_id=node_id, timeout=15)
        ip = out.strip() if isinstance(out, str) and out.strip() else None
        if not ip: return None
        subprocess.run(["iptables", "-t", "nat", "-A", "PREROUTING", "-p", "tcp", "--dport", str(hp), "-j", "DNAT", "--to-destination", f"{ip}:22"], capture_output=True)
        subprocess.run(["iptables", "-t", "nat", "-A", "POSTROUTING", "-s", ip, "-j", "SNAT", "--to-source", get_public_ip()], capture_output=True)
        pub = get_public_ip()
        conn = get_db(); cur = conn.cursor()
        cur.execute("INSERT OR REPLACE INTO public_ips (vps_container,public_ip,host_port,vps_port,created_at) VALUES (?,?,?,?,?)",
                    (cn, pub, hp, 22, datetime.now().isoformat()))
        conn.commit(); conn.close()
        return {"public_ip": pub, "host_port": hp, "vps_ip": ip}
    except Exception as e:
        logger.error(f"assign_public_ip: {e}"); return None

async def remove_public_ip(cn):
    try:
        conn = get_db(); cur = conn.cursor()
        cur.execute("SELECT host_port FROM public_ips WHERE vps_container=?", (cn,))
        row = cur.fetchone(); conn.close()
        if row:
            hp = row[0]
            r = subprocess.run(["iptables", "-t", "nat", "-L", "PREROUTING", "--line-numbers"], capture_output=True, text=True)
            for line in r.stdout.splitlines():
                if f"dpt:{hp}" in line:
                    num = line.split()[0]
                    subprocess.run(["iptables", "-t", "nat", "-D", "PREROUTING", num], capture_output=True); break
        conn = get_db(); cur = conn.cursor()
        cur.execute("DELETE FROM public_ips WHERE vps_container=?", (cn,)); conn.commit(); conn.close()
        return True
    except Exception: return False

# ===================== SNAPSHOTS =====================
SNAP_DIR = "/var/lib/lxc-snapshots"
os.makedirs(SNAP_DIR, exist_ok=True)

async def create_snapshot(cn, nid, name):
    if not LXC_AVAILABLE: return False, "LXC not installed"
    safe_name = re.sub(r'[^a-zA-Z0-9_\-]', '_', name)  # FIX: sanitize
    try:
        sp = os.path.join(SNAP_DIR, f"{cn}-{safe_name}-{int(time.time())}.tar.gz")
        was_run = False
        try:
            st = await execute_lxc(cn, f"info {cn}", node_id=nid, timeout=15)
            if isinstance(st, str) and "running" in st.lower():
                was_run = True
                await execute_lxc(cn, f"stop {cn}", node_id=nid, timeout=120)
        except Exception: pass
        await execute_lxc(cn, f"export {cn} {sp} --optimized-storage=false", node_id=nid, timeout=600)
        if was_run: await safe_start_container(cn, nid)
        size = f"{os.path.getsize(sp)/(1024*1024):.1f} MB" if os.path.exists(sp) else "Unknown"
        conn = get_db(); cur = conn.cursor()
        cur.execute("INSERT INTO snapshots (vps_container,snapshot_name,snapshot_path,size,created_at) VALUES (?,?,?,?,?)",
                    (cn, safe_name, sp, size, datetime.now().isoformat()))
        conn.commit(); conn.close()
        return True, f"Snapshot {safe_name} ({size})"
    except Exception as e: return False, str(e)

async def restore_snapshot(cn, nid, sid):
    if not LXC_AVAILABLE: return False, "LXC not installed"
    try:
        conn = get_db(); cur = conn.cursor()
        cur.execute("SELECT * FROM snapshots WHERE id=? AND vps_container=?", (sid, cn))
        row = cur.fetchone(); conn.close()
        if not row: return False, "Not found"
        sp = row["snapshot_path"]
        if not os.path.exists(sp): return False, "File missing"
        await execute_lxc(cn, f"stop {cn}", node_id=nid, timeout=120)
        await execute_lxc(cn, f"delete {cn} --force", node_id=nid, timeout=120)
        await execute_lxc("", f"import {sp} {cn} --pool={DEFAULT_STORAGE_POOL}", node_id=nid, timeout=600)
        await safe_start_container(cn, nid)
        await apply_internal_permissions(cn, nid)
        return True, f"Restored {row['snapshot_name']}"
    except Exception as e: return False, str(e)

def get_snapshots(cn):
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT * FROM snapshots WHERE vps_container=? ORDER BY created_at DESC", (cn,))
    rows = cur.fetchall(); conn.close()
    return [dict(r) for r in rows]

# ===================== BANDWIDTH / FIREWALL =====================
async def get_container_bandwidth(cn, nid):
    if not LXC_AVAILABLE: return {"rx_bytes": 0, "tx_bytes": 0}
    try:
        proc = await asyncio.create_subprocess_exec("lxc", "exec", cn, "--", "cat", "/proc/net/dev", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        so, _ = await proc.communicate()
        lines = so.decode().splitlines()
        rx = tx = 0
        for l in lines[2:]:
            p = l.split()
            if len(p) >= 10 and p[0] != "lo:":
                rx += int(p[1]); tx += int(p[9])
        return {"rx_bytes": rx, "tx_bytes": tx}
    except Exception: return {"rx_bytes": 0, "tx_bytes": 0}

async def add_firewall_rule(cn, nid, protocol, port, source="any", action="allow"):
    if not LXC_AVAILABLE: return False, "LXC not installed"
    try:
        # FIX: omit -s when source == "any" (iptables rejects "any")
        src_arg = "" if source.lower() in ("any", "*", "0.0.0.0/0") else f"-s {source} "
        cmd = f"iptables -A INPUT -p {protocol} --dport {port} {src_arg}-j {'ACCEPT' if action=='allow' else 'DROP'}"
        await execute_lxc(cn, f'exec {cn} -- bash -c "{cmd}"', node_id=nid, timeout=30)
        conn = get_db(); cur = conn.cursor()
        cur.execute("INSERT INTO firewall_rules (vps_container,rule_type,protocol,port,source,action,created_at) VALUES (?,?,?,?,?,?,?)",
                    (cn, "custom", protocol, port, source, action, datetime.now().isoformat()))
        conn.commit(); conn.close()
        return True, f"{action} {protocol}/{port} from {source}"
    except Exception as e: return False, str(e)

def get_firewall_rules(cn):
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT * FROM firewall_rules WHERE vps_container=? ORDER BY id DESC", (cn,))
    rows = cur.fetchall(); conn.close()
    return [dict(r) for r in rows]

# ===================== KVM =====================
KVM_IMAGE_URLS = {
    "ubuntu20.04": "https://cloud-images.ubuntu.com/focal/current/focal-server-cloudimg-amd64.img",
    "ubuntu22.04": "https://cloud-images.ubuntu.com/jammy/current/jammy-server-cloudimg-amd64.img",
    "ubuntu24.04": "https://cloud-images.ubuntu.com/noble/current/noble-server-cloudimg-amd64.img",
    "debian11": "https://cloud.debian.org/images/cloud/bullseye/latest/debian-11-generic-amd64.qcow2",
    "debian12": "https://cloud.debian.org/images/cloud/bookworm/latest/debian-12-generic-amd64.qcow2",
}
KVM_IMAGE_DIR = "/var/lib/libvirt/images"
KVM_SSH_KEY = "/root/.ssh/kvm_id_rsa"

def kvm_get_state(vm):
    if not KVM_AVAILABLE: return "unavailable"
    try:
        r = subprocess.run(["virsh", "domstate", vm], capture_output=True, text=True, timeout=15)
        return r.stdout.strip().lower() if r.returncode == 0 else "unknown"
    except Exception: return "unknown"

def kvm_ensure_ssh_key():
    if not KVM_AVAILABLE: return ""
    if not os.path.exists(KVM_SSH_KEY):
        os.makedirs(os.path.dirname(KVM_SSH_KEY), exist_ok=True)
        subprocess.run(["ssh-keygen", "-t", "rsa", "-b", "2048", "-f", KVM_SSH_KEY, "-N", ""], capture_output=True)
    return open(KVM_SSH_KEY + ".pub").read().strip()

async def kvm_create_vm(vm, ram, cpu, disk, os_key, pw):
    if not KVM_AVAILABLE: raise Exception("KVM/libvirt not installed")
    pub = kvm_ensure_ssh_key()
    url = KVM_IMAGE_URLS.get(os_key)
    if not url: raise Exception("Unsupported OS")
    os.makedirs(KVM_IMAGE_DIR, exist_ok=True)
    base = os.path.join(KVM_IMAGE_DIR, f"base-{os_key}.qcow2")
    if not os.path.exists(base) or os.path.getsize(base) < 50_000_000:
        proc = await asyncio.create_subprocess_exec("curl", "-L", "-o", base, url, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        await proc.communicate()
    dp = os.path.join(KVM_IMAGE_DIR, f"{vm}.qcow2")
    if os.path.exists(dp): os.remove(dp)
    proc = await asyncio.create_subprocess_exec("qemu-img", "create", "-f", "qcow2", "-F", "qcow2", "-b", base, dp, f"{disk}G", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    await proc.communicate()
    seed = os.path.join(KVM_IMAGE_DIR, f"{vm}-seed.iso")
    meta_file = f"/tmp/{vm}-meta.yaml"; user_file = f"/tmp/{vm}-user.yaml"
    open(meta_file, "w").write(f"instance-id: {vm}\nlocal-hostname: {vm}\n")
    open(user_file, "w").write(f"#cloud-config\nhostname: {vm}\nusers:\n  - name: root\n    ssh-authorized-keys:\n      - {pub}\n    lock_passwd: false\nchpasswd:\n  list: |\n    root:{pw}\n  expire: false\nssh_pwauth: true\ndisable_root: false\n")
    proc = await asyncio.create_subprocess_exec("cloud-localds", seed, user_file, meta_file, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    await proc.communicate()
    cmd = ["virt-install", "--name", vm, "--memory", str(ram * 1024), "--vcpus", str(cpu), "--disk", f"path={dp},format=qcow2,bus=virtio", "--disk", f"path={seed},device=cdrom", "--os-variant", "ubuntu22.04" if "ubuntu" in os_key else "debian11", "--network", "network=default,model=virtio", "--graphics", "none", "--console", "pty,target_type=serial", "--noautoconsole", "--import"]
    proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    so, se = await proc.communicate()
    if proc.returncode != 0: raise Exception(f"virt-install failed: {se.decode()}")

async def kvm_start(vm):
    if not KVM_AVAILABLE: return
    proc = await asyncio.create_subprocess_exec("virsh", "start", vm, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE); await proc.communicate()

async def kvm_stop(vm):
    if not KVM_AVAILABLE: return
    proc = await asyncio.create_subprocess_exec("virsh", "shutdown", vm, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE); await proc.communicate()

async def kvm_delete(vm):
    if not KVM_AVAILABLE: return
    try:
        proc = await asyncio.create_subprocess_exec("virsh", "destroy", vm, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE); await proc.communicate()
    except Exception: pass
    subprocess.run(["virsh", "undefine", vm, "--remove-all-storage", "--nvram"], capture_output=True)

async def kvm_get_ip(vm, timeout=60):
    start = time.time()
    while time.time() - start < timeout:
        try:
            r = subprocess.run(["virsh", "domifaddr", vm, "--source", "lease"], capture_output=True, text=True, timeout=10)
            for line in r.stdout.splitlines():
                m = re.search(r"(\d+\.\d+\.\d+\.\d+)/", line)
                if m: return m.group(1)
        except Exception: pass
        await asyncio.sleep(3)
    return ""

# ===================== HELPERS =====================
def generate_password(length=16):
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))

async def setup_ssh_access(cn, nid):
    pw = generate_password()
    if not LXC_AVAILABLE: return pw
    cmds = [
        "DEBIAN_FRONTEND=noninteractive apt-get update -y",
        "DEBIAN_FRONTEND=noninteractive apt-get install -y openssh-server",
        "echo 'root:" + pw + "' | chpasswd",
        "printf 'PermitRootLogin yes\\nPasswordAuthentication yes\\n' | cat - /etc/ssh/sshd_config > /tmp/sshd_config.new && mv /tmp/sshd_config.new /etc/ssh/sshd_config",
        "mkdir -p /run/sshd",
        "systemctl enable ssh 2>/dev/null || systemctl enable sshd 2>/dev/null || true",
        "systemctl restart ssh 2>/dev/null || systemctl restart sshd 2>/dev/null || service ssh restart 2>/dev/null || service sshd restart 2>/dev/null || true"
    ]
    for c in cmds:
        try: await execute_lxc(cn, 'exec ' + cn + ' -- bash -c "' + c + '"', node_id=nid, timeout=180)
        except Exception: pass
    return pw

def get_host_cpu():
    try:
        if HAS_PSUTIL: return psutil.cpu_percent(interval=1)
        r = subprocess.run(["top", "-bn1"], capture_output=True, text=True)
        for l in r.stdout.split("\n"):
            if "%Cpu(s):" in l:
                p = l.split()
                return float(p[1]) + float(p[3]) + float(p[5]) + float(p[9]) + float(p[11]) + float(p[13]) + float(p[15])
        return 0.0
    except Exception: return 0.0

def get_host_ram():
    try:
        if HAS_PSUTIL: return psutil.virtual_memory().percent
        r = subprocess.run(["free", "-m"], capture_output=True, text=True)
        lines = r.stdout.splitlines()
        if len(lines) > 1:
            m = lines[1].split(); total, used = int(m[1]), int(m[2])
            return (used / total * 100) if total else 0.0
        return 0.0
    except Exception: return 0.0

def get_host_disk():
    try:
        if HAS_PSUTIL:
            d = psutil.disk_usage("/")
            return f"{d.used//(1024**3)}/{d.total//(1024**3)} GB ({d.percent}%)"
        r = subprocess.run(["df", "-h", "/"], capture_output=True, text=True)
        lines = r.stdout.splitlines()
        if len(lines) > 1:
            p = lines[1].split(); return f"{p[2]}/{p[1]} ({p[4]})"
        return "Unknown"
    except Exception: return "Unknown"

async def get_host_stats(nid):
    node = get_node(nid)
    if not node:
        return {"cpu": 0.0, "ram": 0.0, "disk": "Unknown"}
    if node["is_local"]:
        return {"cpu": get_host_cpu(), "ram": get_host_ram(), "disk": get_host_disk()}
    try:
        r = requests.get(f"{node['url']}/api/get_host_stats", params={"api_key": node["api_key"]}, timeout=8)
        r.raise_for_status(); s = r.json(); s["disk"] = s.get("disk", "Unknown"); return s
    except Exception:
        return {"cpu": 0.0, "ram": 0.0, "disk": "Unknown"}

async def resource_monitor_loop():
    await bot.wait_until_ready()
    last_bk = time.time()
    while not bot.is_closed() and resource_monitor_active:
        try:
            for n in get_nodes():
                stats = await get_host_stats(n["id"])
                if stats.get("cpu", 0) > CPU_THRESHOLD or stats.get("ram", 0) > RAM_THRESHOLD:
                    logger.warning(f"Node {n['name']} high usage: CPU {stats['cpu']:.1f}% RAM {stats['ram']:.1f}%")
            if time.time() - last_bk > 3600:
                try:
                    fn = f"vps_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
                    shutil.copy("vps.db", fn)
                    last_bk = time.time()
                except Exception:
                    pass
        except Exception as e:
            logger.error(f"monitor: {e}")
        await asyncio.sleep(60)

async def get_container_stats(cn, nid=None):
    if not LXC_AVAILABLE:
        return {"status": "unavailable", "cpu": 0.0, "ram": {"used": 0, "total": 0, "pct": 0}, "disk": "N/A", "uptime": "LXC N/A"}
    if nid is None: nid = find_node_id_for_container(cn)
    node = get_node(nid)
    if node and node["is_local"]:
        return {
            "status": await get_c_status(cn), "cpu": await get_c_cpu(cn),
            "ram": await get_c_ram(cn), "disk": await get_c_disk(cn), "uptime": await get_c_uptime(cn),
        }
    try:
        r = requests.post(f"{node['url']}/api/get_container_stats", json={"container": cn}, params={"api_key": node["api_key"]}, timeout=10)
        r.raise_for_status(); return r.json()
    except Exception:
        return {"status": "unknown", "cpu": 0.0, "ram": {"used": 0, "total": 0, "pct": 0}, "disk": "Unknown", "uptime": "Unknown"}

async def get_c_status(cn):
    try:
        proc = await asyncio.create_subprocess_exec("lxc", "info", cn, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        so, _ = await proc.communicate()
        for l in so.decode().splitlines():
            if l.startswith("Status: "): return l.split(": ", 1)[1].strip().lower()
        return "unknown"
    except Exception: return "unknown"

async def get_c_cpu(cn):
    try:
        proc = await asyncio.create_subprocess_exec("lxc", "exec", cn, "--", "top", "-bn1", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        so, _ = await proc.communicate()
        for l in so.decode().splitlines():
            if "%Cpu(s):" in l:
                p = l.split()
                return float(p[1]) + float(p[3]) + float(p[5]) + float(p[9]) + float(p[11]) + float(p[13]) + float(p[15])
        return 0.0
    except Exception: return 0.0

async def get_c_ram(cn):
    try:
        proc = await asyncio.create_subprocess_exec("lxc", "exec", cn, "--", "free", "-m", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        so, _ = await proc.communicate()
        lines = so.decode().splitlines()
        if len(lines) > 1:
            p = lines[1].split(); total, used = int(p[1]), int(p[2])
            return {"used": used, "total": total, "pct": (used / total * 100) if total else 0.0}
        return {"used": 0, "total": 0, "pct": 0.0}
    except Exception: return {"used": 0, "total": 0, "pct": 0.0}

async def get_c_disk(cn):
    try:
        proc = await asyncio.create_subprocess_exec("lxc", "exec", cn, "--", "df", "-h", "/", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        so, _ = await proc.communicate()
        for l in so.decode().splitlines():
            if "/dev/" in l and " /" in l:
                p = l.split()
                if len(p) >= 5: return f"{p[2]}/{p[1]} ({p[4]})"
        return "Unknown"
    except Exception: return "Unknown"

async def get_c_uptime(cn):
    try:
        proc = await asyncio.create_subprocess_exec("lxc", "exec", cn, "--", "uptime", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        so, _ = await proc.communicate()
        return so.decode().strip() if so else "Unknown"
    except Exception: return "Unknown"

def get_uptime():
    try: return subprocess.run(["uptime"], capture_output=True, text=True).stdout.strip()
    except Exception: return "Unknown"

def get_default_pool():
    try:
        r = subprocess.run(["lxc", "storage", "list", "--format", "csv"], capture_output=True, text=True)
        lines = r.stdout.strip().split("\n")
        if lines and lines[0]: return lines[0].split(",")[0]
    except Exception: pass
    return "default"

DEFAULT_STORAGE_POOL = _env.get("DEFAULT_STORAGE_POOL", get_default_pool())

# ===================== PORT FORWARD =====================
async def create_port_forward(uid, container, vport, nid):
    if not LXC_AVAILABLE: return None
    hp = get_available_host_port(nid)
    if not hp: return None
    try:
        await execute_lxc(container, f"config device add {container} tcp_proxy_{hp} proxy listen=tcp:0.0.0.0:{hp} connect=tcp:127.0.0.1:{vport}", node_id=nid)
        await execute_lxc(container, f"config device add {container} udp_proxy_{hp} proxy listen=udp:0.0.0.0:{hp} connect=udp:127.0.0.1:{vport}", node_id=nid)
        conn = get_db(); cur = conn.cursor()
        cur.execute("INSERT INTO port_forwards (user_id,vps_container,vps_port,host_port,created_at) VALUES (?,?,?,?,?)",
                    (uid, container, vport, hp, datetime.now().isoformat()))
        conn.commit(); conn.close(); return hp
    except Exception: return None

async def remove_port_forward(fid, is_admin=False):
    if not LXC_AVAILABLE: return False, None
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT user_id,vps_container,host_port FROM port_forwards WHERE id=?", (fid,))
    row = cur.fetchone()
    if not row: conn.close(); return False, None
    uid, container, hp = row
    nid = find_node_id_for_container(container)
    try:
        await execute_lxc(container, f"config device remove {container} tcp_proxy_{hp}", node_id=nid)
        await execute_lxc(container, f"config device remove {container} udp_proxy_{hp}", node_id=nid)
        cur.execute("DELETE FROM port_forwards WHERE id=?", (fid,)); conn.commit(); conn.close()
        return True, uid
    except Exception: conn.close(); return False, None

def get_user_forwards(uid):
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT * FROM port_forwards WHERE user_id=? ORDER BY created_at DESC", (uid,))
    rows = cur.fetchall(); conn.close(); return [dict(r) for r in rows]

async def recreate_port_forwards(cn):
    if not LXC_AVAILABLE: return 0
    nid = find_node_id_for_container(cn); readded = 0
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT vps_port,host_port FROM port_forwards WHERE vps_container=?", (cn,))
    for r in cur.fetchall():
        vp, hp = r["vps_port"], r["host_port"]
        try:
            await execute_lxc(cn, f"config device add {cn} tcp_proxy_{hp} proxy listen=tcp:0.0.0.0:{hp} connect=tcp:127.0.0.1:{vp}", node_id=nid)
            await execute_lxc(cn, f"config device add {cn} udp_proxy_{hp} proxy listen=udp:0.0.0.0:{hp} connect=udp:127.0.0.1:{vp}", node_id=nid)
            readded += 1
        except Exception: pass
    conn.close(); return readded

# ===================== INIT =====================
init_db()
vps_data = get_vps_data()
admin_data = {"admins": get_admins()}
main_admin_ids = set(get_main_admins())
CPU_THRESHOLD = int(get_setting("cpu_threshold", 90))
RAM_THRESHOLD = int(get_setting("ram_threshold", 90))
_saved_prefix = get_setting("prefix", PREFIX)
if _saved_prefix: PREFIX = _saved_prefix
resource_monitor_active = True

def get_prefix(client, message):
    return PREFIX

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix=get_prefix, intents=intents, help_command=None)

def truncate_text(t, ml=1024):
    if not t: return t
    return t if len(t) <= ml else t[:ml - 3] + "..."

def create_embed(title, description="", color=0x1A1A1A):
    embed = discord.Embed(
        title=truncate_text(f"{BOT_NAME} - {title}", 256),
        description=truncate_text(description, 4096),
        color=color,
        url=GITHUB_URL
    )
    embed.set_footer(text=f"Made by Ranisart | {BOT_NAME} v{BOT_VERSION} | {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    return embed

def add_field(embed, name, value, inline=False):
    embed.add_field(name=truncate_text(name, 256), value=truncate_text(str(value), 1024), inline=inline)
    return embed

def create_success_embed(t, d=""): return create_embed(t, d, 0x00FF88)
def create_error_embed(t, d=""): return create_embed(t, d, 0xFF3366)
def create_info_embed(t, d=""): return create_embed(t, d, 0x00CCFF)
def create_warning_embed(t, d=""): return create_embed(t, d, 0xFFAA00)

def _is_admin_user(user_id):
    uid = str(user_id)
    return uid in main_admin_ids or uid == str(MAIN_ADMIN_ID) or uid in admin_data.get("admins", [])

def is_admin():
    async def predicate(ctx):
        if _is_admin_user(ctx.author.id): return True
        raise commands.CheckFailure("You need admin permissions.")
    return commands.check(predicate)

def is_main_admin():
    async def predicate(ctx):
        uid = str(ctx.author.id)
        if uid in main_admin_ids or uid == str(MAIN_ADMIN_ID): return True
        raise commands.CheckFailure("Only a main admin can use this.")
    return commands.check(predicate)

# ===================== LOOPS =====================
async def status_loop():
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            total = running = stopped = suspended = expired = 0
            now = datetime.now()
            for vl in vps_data.values():
                for v in vl:
                    total += 1
                    if v.get("suspended"): suspended += 1
                    if v.get("status") == "running" and not v.get("suspended"): running += 1
                    elif v.get("status") != "running" and not v.get("suspended"): stopped += 1
                    if v.get("expires_at"):
                        try:
                            if datetime.fromisoformat(v["expires_at"]) < now: expired += 1
                        except Exception: pass
            cap = sum(n["total_vps"] for n in get_nodes())
            maint = get_setting("maintenance", "0") == "1"
            st = f"{total}/{cap} VPS | Run:{running} Stop:{stopped} Susp:{suspended} Exp:{expired}"
            if maint: st = f"[MAINTENANCE] {st}"
            await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.watching, name=st[:128]))
        except Exception as e:
            logger.error(f"status_loop: {e}")
        await asyncio.sleep(30)

async def expiry_loop():
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            now = datetime.now(); changed = False
            for uid, vl in vps_data.items():
                for v in vl:
                    if v.get("expires_at") and not v.get("suspended") and not v.get("whitelisted"):
                        try:
                            exp = datetime.fromisoformat(v["expires_at"])
                            if exp < now:
                                v["suspended"] = True; v["status"] = "stopped"
                                v.setdefault("suspension_history", []).append({"time": now.isoformat(), "action": "auto-expire", "by": "system"})
                                cn = v["container_name"]; nid = v.get("node_id", 1)
                                try:
                                    if v.get("vtype") == "kvm": await kvm_stop(cn)
                                    else: await execute_lxc(cn, f"stop {cn}", timeout=120, node_id=nid)
                                except Exception: pass
                                changed = True
                        except Exception: pass
            if changed: save_vps_data()
        except Exception as e:
            logger.error(f"expiry_loop: {e}")
        await asyncio.sleep(300)

async def autorestart_loop():
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            if get_setting("auto_restart", "0") == "1":
                for uid, vl in vps_data.items():
                    for v in vl:
                        if v.get("auto_restart") and v.get("status") == "running" and not v.get("suspended") and v.get("vtype", "lxc") == "lxc":
                            try:
                                st = await get_c_status(v["container_name"])
                                if st and "running" not in st.lower():
                                    await safe_start_container(v["container_name"], v.get("node_id", 1))
                                    await apply_internal_permissions(v["container_name"], v.get("node_id", 1))
                                    logger.info(f"Auto-restarted {v['container_name']}")
                            except Exception: pass
        except Exception as e:
            logger.error(f"autorestart_loop: {e}")
        await asyncio.sleep(60)

# ===================== EVENTS =====================
@bot.event
async def on_ready():
    logger.info(f"{bot.user} connected! Prefix: {PREFIX}")
    logger.info(f"{BOT_NAME} ready! Main Admins: {', '.join(main_admin_ids)}")
    logger.info(f"Tools: LXC={LXC_AVAILABLE}, Docker={DOCKER_AVAILABLE}, KVM={KVM_AVAILABLE}")
    bot.loop.create_task(status_loop())
    bot.loop.create_task(expiry_loop())
    bot.loop.create_task(autorestart_loop())
    bot.loop.create_task(resource_monitor_loop())

@bot.event
async def on_disconnect():
    global resource_monitor_active
    resource_monitor_active = False

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound): return
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(embed=create_error_embed("Missing Argument", f"Use {PREFIX}help."))
    elif isinstance(error, commands.BadArgument):
        await ctx.send(embed=create_error_embed("Invalid Argument", "Check input."))
    elif isinstance(error, commands.CheckFailure):
        await ctx.send(embed=create_error_embed("Access Denied", str(error) or "No permission."))
    elif isinstance(error, discord.NotFound):
        await ctx.send(embed=create_error_embed("Not Found", "Resource missing."))
    else:
        es = str(error).lower()
        if "lxc is not installed" in es:
            await ctx.send(embed=create_error_embed("LXC Not Installed", "Install: apt install lxc"))
        elif "kvm/libvirt is not installed" in es:
            await ctx.send(embed=create_error_embed("KVM Not Installed", "Install qemu-kvm libvirt-daemon-system virtinst"))
        else:
            logger.error(f"Command error: {error}")
            await ctx.send(embed=create_error_embed("System Error", "Unexpected error."))

# ===================== SETUP =====================
@bot.command(name="setup")
async def setup_cmd(ctx):
    uid = str(ctx.author.id)
    if MAIN_ADMIN_ID and uid not in main_admin_ids:
        await ctx.send(embed=create_error_embed("Access Denied", "Only main admin can run setup.")); return
    def check(m): return m.author == ctx.author and m.channel == ctx.channel
    await ctx.send(embed=create_info_embed("Setup Wizard", "Step 1/2: Reply with Main Admin Discord ID (numeric). Type cancel to abort."))
    try:
        msg = await bot.wait_for("message", check=check, timeout=120)
        if msg.content.lower() == "cancel":
            await ctx.send(embed=create_warning_embed("Cancelled", "Setup cancelled.")); return
        new_admin = msg.content.strip()
        if not new_admin.isdigit():
            await ctx.send(embed=create_error_embed("Invalid", "Numeric ID")); return
        main_admin_ids.add(new_admin); save_main_admins()
        await ctx.send(embed=create_info_embed("Setup Wizard", "Step 2/2: Reply with command prefix (e.g. ? ! $)."))
        msg2 = await bot.wait_for("message", check=check, timeout=120)
        if msg2.content.lower() == "cancel":
            await ctx.send(embed=create_warning_embed("Cancelled", "Setup cancelled.")); return
        new_prefix = msg2.content.strip()
        if not new_prefix or len(new_prefix) > 5 or " " in new_prefix:
            await ctx.send(embed=create_error_embed("Invalid Prefix", "1-5 chars, no spaces")); return
        global PREFIX
        PREFIX = new_prefix; set_setting("prefix", new_prefix)
        save_env({"MAIN_ADMIN_ID": ",".join(main_admin_ids), "PREFIX": new_prefix, "BOT_NAME": BOT_NAME})
        await ctx.send(embed=create_success_embed("Setup Complete", f"Admin: <@{new_admin}>\nPrefix: {new_prefix}\nUse {new_prefix}help now."))
    except asyncio.TimeoutError:
        await ctx.send(embed=create_error_embed("Timeout", "Setup timed out."))

# ===================== HELP =====================
@bot.command(name="help")
async def help_command(ctx, *, command=None):
    uid = str(ctx.author.id)
    is_admin_user = _is_admin_user(uid)
    is_main = uid in main_admin_ids or uid == str(MAIN_ADMIN_ID)
    if command:
        cmd = bot.get_command(command.lower())
        if not cmd:
            await ctx.send(embed=create_error_embed("Command Not Found", f"{command} not found.")); return
        e = create_info_embed(f"Help: {PREFIX}{cmd.name}", cmd.help or "No description.")
        add_field(e, "Usage", f"{PREFIX}{cmd.name} {cmd.signature}".strip())
        await ctx.send(embed=e); return
    e = create_embed("Help Menu", f"Prefix: {PREFIX} | GitHub: {GITHUB_URL}")
    add_field(e, "General",
              f"{PREFIX}ping {PREFIX}uptime {PREFIX}status {PREFIX}myvps {PREFIX}manage\n"
              f"{PREFIX}ssh <vps#> {PREFIX}sshx <vps#>\n"
              f"{PREFIX}ports {PREFIX}port-add <vps#> <vps_port> {PREFIX}port-remove <id>\n"
              f"{PREFIX}snapshot <vps#> {PREFIX}snapshots <vps#> {PREFIX}restore <vps#> <id>\n"
              f"{PREFIX}bandwidth <vps#> {PREFIX}firewall <vps#>\n"
              f"{PREFIX}files <vps#> [path] {PREFIX}upload <vps#> [path]\n"
              f"{PREFIX}download <vps#> <path> {PREFIX}extract <vps#> <archive> [dest]")
    if is_admin_user:
        add_field(e, "Admin",
                  f"{PREFIX}create <ram> <cpu> <disk> @user [days] [os]\n"
                  f"{PREFIX}create-kvm <ram> <cpu> <disk> @user [os]\n"
                  f"{PREFIX}delete-vps @user <vps#>\n"
                  f"{PREFIX}add-resources <vps#> [ram] [cpu] [disk] [@user]\n"
                  f"{PREFIX}apply-permisson <vps#>\n"
                  f"{PREFIX}assign-public <vps#> {PREFIX}remove-public <vps#>\n"
                  f"{PREFIX}reallocate <vps#> <node_id>\n"
                  f"{PREFIX}clone <vps#> [new_name]\n"
                  f"{PREFIX}exec <vps#> <cmd> {PREFIX}exec-container <name> <cmd>\n"
                  f"{PREFIX}console <vps#> {PREFIX}rename <vps#> <new>\n"
                  f"{PREFIX}expire <vps#> <days> {PREFIX}whitelist <vps#>\n"
                  f"{PREFIX}suspend-all {PREFIX}resume-all\n"
                  f"{PREFIX}vps-list {PREFIX}list-all {PREFIX}status\n"
                  f"{PREFIX}stats-all {PREFIX}check {PREFIX}sync\n"
                  f"{PREFIX}backup {PREFIX}backup-list {PREFIX}broadcast <msg>\n"
                  f"{PREFIX}whois @user {PREFIX}logs [n] {PREFIX}audit-log [n]\n"
                  f"{PREFIX}maintenance on/off {PREFIX}autorestart on/off\n"
                  f"{PREFIX}ports-add-user @user <amt> {PREFIX}ports-remove-user @user <amt>\n"
                  f"{PREFIX}ports-revoke @user\n"
                  f"{PREFIX}admin-add @user {PREFIX}admin-remove @user\n"
                  f"{PREFIX}set-prefix <new> {PREFIX}set-status <type> <name>\n"
                  f"{PREFIX}node-add <name> <url> <api_key> <total>\n"
                  f"{PREFIX}node-list {PREFIX}node-remove <id>\n"
                  f"{PREFIX}template-create <name> <ram> <cpu> <disk> <os>\n"
                  f"{PREFIX}setup")
    if is_main:
        add_field(e, "Main Admin", f"{PREFIX}add-admin <user_id>")
    await ctx.send(embed=e)

# ===================== BASIC =====================
@bot.command(name="ping")
async def ping(ctx):
    await ctx.send(embed=create_success_embed("Pong!", f"Latency: {round(bot.latency*1000)}ms"))

@bot.command(name="uptime")
async def uptime(ctx):
    await ctx.send(embed=create_info_embed("Host Uptime", get_uptime()))

@bot.command(name="set-prefix")
@is_admin()
async def set_prefix(ctx, new_prefix: str):
    global PREFIX
    if not new_prefix or len(new_prefix) > 5 or " " in new_prefix:
        await ctx.send(embed=create_error_embed("Invalid", "1-5 chars, no spaces.")); return
    old = PREFIX; PREFIX = new_prefix; set_setting("prefix", new_prefix)
    log_audit(ctx.author.id, "set-prefix", new_prefix, f"old={old}")
    save_env({"PREFIX": new_prefix})
    await ctx.send(embed=create_success_embed("Prefix Changed", f"Old: {old}\nNew: {new_prefix}"))

@bot.command(name="set-status")
@is_admin()
async def set_status(ctx, activity_type: str, *, name: str):
    types = {"playing": discord.ActivityType.playing, "watching": discord.ActivityType.watching,
             "listening": discord.ActivityType.listening, "streaming": discord.ActivityType.streaming}
    if activity_type.lower() not in types:
        await ctx.send(embed=create_error_embed("Invalid", "playing/watching/listening/streaming")); return
    await bot.change_presence(activity=discord.Activity(type=types[activity_type.lower()], name=name))
    await ctx.send(embed=create_success_embed("Status Updated", f"{activity_type}: {name}"))

@bot.command(name="status")
async def status_command(ctx):
    total = running = stopped = suspended = expired = 0
    now = datetime.now()
    for vl in vps_data.values():
        for v in vl:
            total += 1
            if v.get("suspended"): suspended += 1
            if v.get("status") == "running" and not v.get("suspended"): running += 1
            elif v.get("status") != "running" and not v.get("suspended"): stopped += 1
            if v.get("expires_at"):
                try:
                    if datetime.fromisoformat(v["expires_at"]) < now: expired += 1
                except Exception: pass
    cap = sum(n["total_vps"] for n in get_nodes())
    e = create_embed("Bot Status", "Live VPS statistics")
    add_field(e, "Total Created", f"{total} / {cap}", True)
    add_field(e, "Running", str(running), True)
    add_field(e, "Stopped", str(stopped), True)
    add_field(e, "Suspended", str(suspended), True)
    add_field(e, "Expired", str(expired), True)
    add_field(e, "Nodes", str(len(get_nodes())), True)
    add_field(e, "Users with VPS", str(len(vps_data)), True)
    add_field(e, "LXC", "Available" if LXC_AVAILABLE else "Missing", True)
    add_field(e, "KVM", "Available" if KVM_AVAILABLE else "Missing", True)
    add_field(e, "Maintenance", "ON" if get_setting("maintenance", "0") == "1" else "OFF", True)
    add_field(e, "Auto-Restart", "ON" if get_setting("auto_restart", "0") == "1" else "OFF", True)
    add_field(e, "GitHub", GITHUB_URL, False)
    await ctx.send(embed=e)

# ===================== MY VPS / MANAGE =====================
@bot.command(name="myvps")
async def myvps(ctx):
    uid = str(ctx.author.id)
    vl = vps_data.get(uid, [])
    e = create_info_embed("My VPS", f"<@{uid}>")
    if not vl:
        add_field(e, "VPS", "You don't have any VPS. Contact an admin.")
    else:
        for i, v in enumerate(vl, 1):
            status = "SUSPENDED" if v.get("suspended") else v.get("status", "?")
            line = f"`{v['container_name']}` | {v.get('config','')} | {status}"
            if v.get("expires_at"):
                try:
                    exp = datetime.fromisoformat(v["expires_at"])
                    line += f" | exp: {exp.strftime('%Y-%m-%d')}"
                except Exception: pass
            add_field(e, f"VPS #{i}", line, False)
    await ctx.send(embed=e)

@bot.command(name="manage")
async def manage_cmd(ctx, user: discord.Member = None):
    is_adm = _is_admin_user(ctx.author.id)
    if user and not is_adm:
        await ctx.send(embed=create_error_embed("Denied", "Admins only.")); return
    target = user or ctx.author
    uid = str(target.id)
    vl = vps_data.get(uid, [])
    if not vl:
        await ctx.send(embed=create_error_embed("No VPS", f"<@{uid}> has no VPS.")); return
    # FIX: pass the SAME list reference as vps_data[uid] so delete_cb stays in sync
    emb = create_info_embed("Manage VPS", f"<@{uid}> — {len(vl)} VPS")
    for i, v in enumerate(vl, 1):
        status = "SUSPENDED" if v.get("suspended") else v.get("status", "?")
        add_field(emb, f"#{i} {v['container_name']}", f"{v.get('config','')} | {status} | type: {v.get('vtype','lxc')}", False)
    view = ManageView(ctx.author.id, uid, vl)
    await ctx.send(embed=emb, view=view)

# ===================== SSH / SSHX =====================
@bot.command(name="ssh")
async def ssh_command(ctx, vps_number: int, user: discord.Member = None):
    rid = str(ctx.author.id)
    is_adm = _is_admin_user(rid)
    oid = str(user.id) if (user and is_adm) else rid
    if user and not is_adm:
        await ctx.send(embed=create_error_embed("Denied", "Admins only.")); return
    vl = vps_data.get(oid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    tv = vl[vps_number - 1]
    if tv.get("suspended") and not is_adm:
        await ctx.send(embed=create_error_embed("Suspended", "Contact admin.")); return
    cn = tv["container_name"]; rp = tv.get("root_password", ""); pa = tv.get("pinggy_address"); pub = tv.get("public_ip", "")
    emb = create_embed("SSH Access", f"{cn}", 0x00FF88)
    if pa:
        th, tp = pa.split(":"); add_field(emb, "Host", th, True); add_field(emb, "Port", tp, True)
        add_field(emb, "User", "root", True); add_field(emb, "Password", rp, False)
        add_field(emb, "Command", f"ssh root@{th} -p {tp}", False)
    else:
        add_field(emb, "Tunnel", "No tunnel. Use Reconnect Tunnel.", False)
        add_field(emb, "Password", rp, False)
    if pub: add_field(emb, "Public IP", pub, False)
    try:
        await ctx.author.send(embed=emb); await ctx.send(embed=create_success_embed("SSH Sent", "Check DMs!"))
    except discord.Forbidden:
        await ctx.send(embed=emb)

@bot.command(name="sshx")
async def sshx_command(ctx, vps_number: int, user: discord.Member = None):
    rid = str(ctx.author.id)
    is_adm = _is_admin_user(rid)
    oid = str(user.id) if (user and is_adm) else rid
    if user and not is_adm:
        await ctx.send(embed=create_error_embed("Denied", "Admins only.")); return
    vl = vps_data.get(oid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    tv = vl[vps_number - 1]
    if tv.get("suspended") and not is_adm:
        await ctx.send(embed=create_error_embed("Suspended", "Contact admin.")); return
    cn = tv["container_name"]; nid = tv.get("node_id", 1)
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "Install: apt install lxc")); return
    sm = await ctx.send(embed=create_info_embed("SSHX", f"Setting up for {cn}..."))
    try:
        url = await establish_sshx(cn, nid)
        if not url:
            await sm.edit(embed=create_error_embed("Failed", "No URL")); return
        emb = create_embed("SSHX Web Terminal", f"{cn} ready", 0x00FF88)
        add_field(emb, "Open in Browser", url, False); add_field(emb, "VPS", cn, True)
        try:
            await ctx.author.send(embed=emb); await sm.edit(embed=create_success_embed("SSHX Ready", "Check DMs!"))
        except discord.Forbidden:
            await sm.edit(embed=emb)
    except Exception as e:
        await sm.edit(embed=create_error_embed("SSHX Error", str(e)))

# ===================== FILES =====================
@bot.command(name="files")
async def files_command(ctx, vps_number: int, path: str = "/root"):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "Install LXC")); return
    v = vl[vps_number - 1]
    ok, out = await list_vps_files(v["container_name"], v.get("node_id", 1), path)
    e = create_info_embed("Files", f"{v['container_name']} {path}")
    add_field(e, "Listing", out[:1000] if out else "Empty")
    await ctx.send(embed=e)

@bot.command(name="upload")
async def upload_command(ctx, vps_number: int, remote_path: str = "/root"):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "Install LXC")); return
    v = vl[vps_number - 1]
    await ctx.send(embed=create_info_embed("Upload", f"{v['container_name']} -> {remote_path}\nAttach file in next message."))
    try:
        msg = await bot.wait_for("message", check=lambda m: m.author == ctx.author and m.channel == ctx.channel and m.attachments, timeout=120)
    except asyncio.TimeoutError:
        await ctx.send(embed=create_error_embed("Timeout", "No file")); return
    for att in msg.attachments:
        lp = os.path.join(UPLOAD_DIR, att.filename)
        try:
            # FIX: send User-Agent so Discord CDN doesn't 403
            r = requests.get(att.url, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            open(lp, "wb").write(r.content)
            ok, res = await upload_file_to_vps(v["container_name"], v.get("node_id", 1), lp, os.path.join(remote_path, att.filename))
            if ok:
                await ctx.send(embed=create_success_embed("Uploaded", f"{att.filename} -> {remote_path}"))
                if is_zip_file(att.filename):
                    ok2, res2 = await extract_archive_in_vps(v["container_name"], v.get("node_id", 1), os.path.join(remote_path, att.filename), remote_path)
                    if ok2: await ctx.send(embed=create_success_embed("Extracted", res2))
            else:
                await ctx.send(embed=create_error_embed("Upload Failed", res))
            try: os.remove(lp)
            except Exception: pass
        except Exception as ex:
            await ctx.send(embed=create_error_embed("Failed", str(ex)))

@bot.command(name="download")
async def download_command(ctx, vps_number: int, remote_path: str):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "Install LXC")); return
    v = vl[vps_number - 1]
    # FIX: strip trailing slash so basename is non-empty
    rp = remote_path.rstrip("/")
    fname = os.path.basename(rp)
    if not fname:
        await ctx.send(embed=create_error_embed("Invalid Path", "Give a file path, not a directory")); return
    lp = os.path.join(UPLOAD_DIR, fname)
    ok, res = await download_file_from_vps(v["container_name"], v.get("node_id", 1), remote_path, lp)
    if ok and os.path.exists(lp):
        await ctx.send(embed=create_success_embed("Download", res), file=discord.File(lp))
        try: os.remove(lp)
        except Exception: pass
    else:
        await ctx.send(embed=create_error_embed("Failed", res))

@bot.command(name="extract")
async def extract_command(ctx, vps_number: int, archive_path: str, dest_dir: str = "/root"):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "Install LXC")); return
    v = vl[vps_number - 1]
    ok, res = await extract_archive_in_vps(v["container_name"], v.get("node_id", 1), archive_path, dest_dir)
    await ctx.send(embed=create_success_embed("Extracted", res) if ok else create_error_embed("Failed", res))

# ===================== SNAPSHOT / BANDWIDTH / FIREWALL =====================
@bot.command(name="snapshot")
async def snapshot_command(ctx, vps_number: int, snapshot_name: str = None):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "Install LXC")); return
    v = vl[vps_number - 1]
    if v.get("vtype") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "LXC only")); return
    sn = snapshot_name or f"snap-{int(time.time())}"
    sm = await ctx.send(embed=create_info_embed("Snapshot", f"{sn}..."))
    ok, msg = await create_snapshot(v["container_name"], v.get("node_id", 1), sn)
    await sm.edit(embed=create_success_embed("Done", msg) if ok else create_error_embed("Failed", msg))

@bot.command(name="snapshots")
async def snapshots_command(ctx, vps_number: int):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    v = vl[vps_number - 1]; snaps = get_snapshots(v["container_name"])
    e = create_info_embed("Snapshots", f"{v['container_name']}")
    if not snaps: add_field(e, "Snapshots", "None.")
    else: add_field(e, "Available", "\n".join(f"ID {s['id']} {s['snapshot_name']} {s['size']}" for s in snaps[:15]))
    await ctx.send(embed=e)

@bot.command(name="restore")
async def restore_command(ctx, vps_number: int, snapshot_id: int):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "Install LXC")); return
    v = vl[vps_number - 1]
    sm = await ctx.send(embed=create_info_embed("Restoring", f"ID {snapshot_id}..."))
    ok, msg = await restore_snapshot(v["container_name"], v.get("node_id", 1), snapshot_id)
    await sm.edit(embed=create_success_embed("Done", msg) if ok else create_error_embed("Failed", msg))

@bot.command(name="bandwidth")
async def bandwidth_command(ctx, vps_number: int):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    v = vl[vps_number - 1]
    bw = await get_container_bandwidth(v["container_name"], v.get("node_id", 1))
    e = create_info_embed("Bandwidth", f"{v['container_name']}")
    add_field(e, "RX", format_bytes(bw['rx_bytes']), True)
    add_field(e, "TX", format_bytes(bw['tx_bytes']), True)
    await ctx.send(embed=e)

@bot.command(name="firewall")
async def firewall_command(ctx, vps_number: int, protocol: str = None, port: int = None, source: str = "any", action: str = "allow"):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "Install LXC")); return
    v = vl[vps_number - 1]
    if not protocol or not port:
        rules = get_firewall_rules(v["container_name"])
        e = create_info_embed("Firewall", f"{v['container_name']}")
        if not rules: add_field(e, "Rules", "None.")
        else: add_field(e, "Rules", "\n".join(f"{r['id']} {r['action']} {r['protocol']}/{r['port']} from {r['source']}" for r in rules[:15]))
        add_field(e, "Add", f"{PREFIX}firewall <vps#> <tcp/udp> <port> [source] [allow/deny]")
        await ctx.send(embed=e); return
    ok, msg = await add_firewall_rule(v["container_name"], v.get("node_id", 1), protocol, port, source, action)
    await ctx.send(embed=create_success_embed("Added", msg) if ok else create_error_embed("Failed", msg))

# ===================== PORTS =====================
@bot.command(name="ports")
async def ports_cmd(ctx):
    uid = str(ctx.author.id)
    alloc = get_user_allocation(uid); used = get_user_used_ports(uid)
    fwds = get_user_forwards(uid)
    e = create_info_embed("My Ports", f"Allocated: {alloc} | Used: {used}")
    if not fwds: add_field(e, "Forwards", "None")
    else:
        add_field(e, "Forwards", "\n".join(f"ID {f['id']} | host:{f['host_port']} -> {f['vps_container']}:{f['vps_port']}" for f in fwds[:20]))
    await ctx.send(embed=e)

@bot.command(name="port-add")
async def port_add(ctx, vps_number: int, vps_port: int):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    if get_user_used_ports(uid) >= get_user_allocation(uid):
        await ctx.send(embed=create_error_embed("Limit", "No ports allocated. Contact admin.")); return
    v = vl[vps_number - 1]
    hp = await create_port_forward(uid, v["container_name"], vps_port, v.get("node_id", 1))
    if not hp:
        await ctx.send(embed=create_error_embed("Failed", "Could not allocate port")); return
    e = create_success_embed("Port Forwarded", f"{v['container_name']}:{vps_port} -> {get_public_ip()}:{hp}")
    add_field(e, "Host", get_public_ip(), True); add_field(e, "Port", str(hp), True)
    await ctx.send(embed=e)

@bot.command(name="port-remove")
async def port_remove(ctx, forward_id: int):
    uid = str(ctx.author.id)
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT user_id FROM port_forwards WHERE id=?", (forward_id,))
    row = cur.fetchone(); conn.close()
    if not row or row[0] != uid:
        await ctx.send(embed=create_error_embed("Invalid", "Not yours")); return
    ok, _ = await remove_port_forward(forward_id)
    await ctx.send(embed=create_success_embed("Removed", str(forward_id)) if ok else create_error_embed("Failed", "Could not remove"))

@bot.command(name="ports-add-user")
@is_admin()
async def ports_add_user(ctx, user: discord.Member, amt: int):
    uid = str(user.id); allocate_ports(uid, amt)
    await ctx.send(embed=create_success_embed("Ports Allocated", f"<@{uid}> +{amt} (total: {get_user_allocation(uid)})"))

@bot.command(name="ports-remove-user")
@is_admin()
async def ports_remove_user(ctx, user: discord.Member, amt: int):
    uid = str(user.id); deallocate_ports(uid, amt)
    await ctx.send(embed=create_success_embed("Ports Removed", f"<@{uid}> -{amt} (total: {get_user_allocation(uid)})"))

@bot.command(name="ports-revoke")
@is_admin()
async def ports_revoke(ctx, user: discord.Member):
    conn = get_db(); cur = conn.cursor()
    cur.execute("DELETE FROM port_allocations WHERE user_id=?", (str(user.id),))
    conn.commit(); conn.close()
    await ctx.send(embed=create_success_embed("Ports Revoked", f"<@{user.id}> allocation cleared"))

# ===================== ADMIN COMMANDS =====================
@bot.command(name="exec")
@is_admin()
async def exec_command(ctx, vps_number: int, *, cmd: str):
    # FIX: only numeric vps_number; use ?exec-container for name-based
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found. Use ?exec-container <name> for name-based exec.")); return
    v = vl[vps_number - 1]; cn = v["container_name"]
    try:
        out = await execute_lxc(cn, f'exec {cn} -- bash -c "{cmd}"', node_id=v.get("node_id", 1), timeout=60)
        e = create_info_embed("Exec", f"{cn}"); add_field(e, "Output", str(out)[:1000])
        await ctx.send(embed=e)
    except Exception as ex:
        await ctx.send(embed=create_error_embed("Exec Failed", str(ex)))

@bot.command(name="exec-container")
@is_admin()
async def exec_container_cmd(ctx, container_name: str, *, cmd: str):
    # FIX: separate name-based exec
    try:
        out = await execute_lxc(container_name, f'exec {container_name} -- bash -c "{cmd}"', node_id=find_node_id_for_container(container_name), timeout=60)
        e = create_info_embed("Exec", f"{container_name}"); add_field(e, "Output", str(out)[:1000])
        await ctx.send(embed=e)
    except Exception as ex:
        await ctx.send(embed=create_error_embed("Exec Failed", str(ex)))

@bot.command(name="console")
@is_admin()
async def console_cmd(ctx, vps_number: int):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    v = vl[vps_number - 1]; cn = v["container_name"]
    try:
        out = await execute_lxc(cn, f'console {cn}', node_id=v.get("node_id", 1), timeout=10)
        await ctx.send(embed=create_info_embed("Console", f"{cn}"))
    except Exception as e:
        try:
            log = subprocess.run(["lxc", "info", cn], capture_output=True, text=True).stdout
            add = create_info_embed("Console", f"{cn}")
            add_field(add, "Info", log[:1000])
            await ctx.send(embed=add)
        except Exception:
            await ctx.send(embed=create_error_embed("Console Unavailable", str(e)))

@bot.command(name="clone")
@is_admin()
async def clone_vps(ctx, vps_number: int, new_name: str = None):
    # FIX: clone under original VPS owner's uid, not admin's
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "Install LXC")); return
    v = vl[vps_number - 1]; src = v["container_name"]; nid = v.get("node_id", 1)
    owner_uid = v.get("user_id", uid)  # original owner from DB
    dst = new_name or f"{src}-clone-{secrets.token_hex(2)}"
    sm = await ctx.send(embed=create_info_embed("Cloning", f"{src} -> {dst}..."))
    try:
        await execute_lxc(src, f"copy {src} {dst} --pool={DEFAULT_STORAGE_POOL}", node_id=nid, timeout=900)
        await apply_lxc_config(dst, nid)
        await safe_start_container(dst, nid)
        await apply_internal_permissions(dst, nid)
        pw = await setup_ssh_access(dst, nid)
        pa = await establish_pinggy_tunnel(dst, nid)
        nv = {
            "user_id": owner_uid, "node_id": nid, "container_name": dst,
            "ram": v["ram"], "cpu": v["cpu"], "storage": v["storage"],
            "config": v["config"], "os_version": v["os_version"], "status": "running",
            "suspended": False, "whitelisted": False, "created_at": datetime.now().isoformat(),
            "expires_at": "", "shared_with": [], "suspension_history": [],
            "root_password": pw, "vtype": "lxc", "public_ip": "", "pinggy_address": pa,
            "auto_restart": False, "console_log": "", "template_name": "", "notes": f"clone of {src}",
            "id": None,
        }
        vps_data.setdefault(owner_uid, []).append(nv); save_vps_data()
        await sm.edit(embed=create_success_embed("Cloned", f"{dst} created (pw: {pw}) for <@{owner_uid}>"))
    except Exception as e:
        await sm.edit(embed=create_error_embed("Clone Failed", str(e)))

@bot.command(name="rename")
@is_admin()
async def rename_vps(ctx, vps_number: int, new_name: str):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "Install LXC")); return
    if not re.match(r'^[a-zA-Z0-9][a-zA-Z0-9_.\-]{0,62}$', new_name):
        await ctx.send(embed=create_error_embed("Invalid Name", "Alphanumeric, _ . - only (max 63 chars)")); return
    v = vl[vps_number - 1]; old = v["container_name"]; nid = v.get("node_id", 1)
    if v.get("vtype") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "KVM rename not implemented")); return
    sm = await ctx.send(embed=create_info_embed("Renaming", f"{old} -> {new_name}..."))
    # FIX: check existence by trying `lxc info` and inverting logic properly
    exists = False
    try:
        await execute_lxc(new_name, f"info {new_name}", node_id=nid, timeout=10)
        exists = True
    except Exception:
        exists = False
    if exists:
        await sm.edit(embed=create_error_embed("Name Exists", f"Container {new_name} already exists")); return
    was_running = False
    try:
        st = await execute_lxc(old, f"info {old}", node_id=nid, timeout=15)
        if isinstance(st, str) and "running" in st.lower():
            was_running = True
            await execute_lxc(old, f"stop {old}", node_id=nid, timeout=120)
        await execute_lxc(old, f"rename {old} {new_name}", node_id=nid, timeout=120)
        if was_running:
            await safe_start_container(new_name, nid)
    except Exception as e:
        await sm.edit(embed=create_error_embed("Rename Failed", str(e))); return
    try:
        conn = get_db(); cur = conn.cursor()
        cur.execute("UPDATE vps SET container_name=? WHERE container_name=?", (new_name, old))
        cur.execute("UPDATE port_forwards SET vps_container=? WHERE vps_container=?", (new_name, old))
        cur.execute("UPDATE public_ips SET vps_container=? WHERE vps_container=?", (new_name, old))
        cur.execute("UPDATE snapshots SET vps_container=? WHERE vps_container=?", (new_name, old))
        cur.execute("UPDATE firewall_rules SET vps_container=? WHERE vps_container=?", (new_name, old))
        conn.commit(); conn.close()
        v["container_name"] = new_name; save_vps_data()
        log_audit(ctx.author.id, "rename-vps", new_name, f"old={old}")
        await sm.edit(embed=create_success_embed("Renamed", f"{old} -> {new_name}"))
    except Exception as e:
        await sm.edit(embed=create_warning_embed("Partial", f"Container renamed but DB update failed: {e}"))

@bot.command(name="expire")
@is_admin()
async def expire_cmd(ctx, vps_number: int, days: int):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    v = vl[vps_number - 1]
    if days <= 0:
        v["expires_at"] = ""
    else:
        v["expires_at"] = (datetime.now() + timedelta(days=days)).isoformat()
    save_vps_data()
    await ctx.send(embed=create_success_embed("Expiry Set", f"{v['container_name']} -> {v['expires_at'] or 'never'}"))

@bot.command(name="whitelist")
@is_admin()
async def whitelist_cmd(ctx, vps_number: int):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    v = vl[vps_number - 1]
    v["whitelisted"] = not v.get("whitelisted", False)
    save_vps_data()
    await ctx.send(embed=create_success_embed("Whitelist", f"{v['container_name']} whitelisted: {v['whitelisted']}"))

@bot.command(name="suspend-all")
@is_admin()
async def suspend_all(ctx):
    changed = 0
    for uid, vl in vps_data.items():
        for v in vl:
            if not v.get("suspended"):
                v["suspended"] = True; v["status"] = "stopped"; changed += 1
                try:
                    cn = v["container_name"]; nid = v.get("node_id", 1)
                    if v.get("vtype") == "kvm": await kvm_stop(cn)
                    else: await execute_lxc(cn, f"stop {cn}", timeout=120, node_id=nid)
                except Exception: pass
    save_vps_data()
    await ctx.send(embed=create_success_embed("Suspend All", f"Suspended {changed} VPS"))

@bot.command(name="resume-all")
@is_admin()
async def resume_all(ctx):
    changed = 0
    for uid, vl in vps_data.items():
        for v in vl:
            if v.get("suspended"):
                v["suspended"] = False; changed += 1
                try:
                    cn = v["container_name"]; nid = v.get("node_id", 1)
                    if v.get("vtype") == "kvm": await kvm_start(cn)
                    else:
                        await safe_start_container(cn, nid)
                        await apply_internal_permissions(cn, nid); await recreate_port_forwards(cn)
                    v["status"] = "running"
                except Exception: pass
    save_vps_data()
    await ctx.send(embed=create_success_embed("Resume All", f"Resumed {changed} VPS"))

@bot.command(name="stats-all")
@is_admin()
async def stats_all(ctx):
    e = create_embed("All VPS Stats", "Live snapshot")
    cnt = 0
    for uid, vl in vps_data.items():
        for v in vl:
            if cnt >= 15: break
            cnt += 1
            cn = v["container_name"]
            if v.get("vtype") == "kvm":
                add_field(e, cn, f"KVM | {kvm_get_state(cn)} | owner: <@{uid}>", True)
            else:
                st = await get_container_stats(cn, v.get("node_id", 1))
                add_field(e, cn, f"{st['status']} | CPU {st['cpu']:.1f}% | RAM {st['ram']['used']}/{st['ram']['total']} MB", True)
        if cnt >= 15: break
    await ctx.send(embed=e)

@bot.command(name="check")
@is_admin()
async def check_health(ctx):
    e = create_embed("Health Check", "")
    add_field(e, "LXC", "Available" if LXC_AVAILABLE else "MISSING", True)
    add_field(e, "KVM", "Available" if KVM_AVAILABLE else "MISSING", True)
    add_field(e, "Docker", "Available" if DOCKER_AVAILABLE else "MISSING", True)
    add_field(e, "Disk", get_host_disk(), True)
    add_field(e, "RAM", f"{get_host_ram():.1f}%", True)
    add_field(e, "CPU", f"{get_host_cpu():.1f}%", True)
    try:
        ipt = subprocess.run(["iptables", "-t", "nat", "-L", "POSTROUTING", "-n"], capture_output=True, text=True).stdout
        add_field(e, "NAT", "Rules present" if "MASQUERADE" in ipt else "No MASQUERADE", True)
    except Exception:
        add_field(e, "NAT", "iptables missing", True)
    await ctx.send(embed=e)

@bot.command(name="sync")
@is_admin()
async def sync_db(ctx):
    global vps_data, admin_data
    vps_data = get_vps_data()
    admin_data = {"admins": get_admins()}
    await ctx.send(embed=create_success_embed("Synced", f"VPS: {sum(len(x) for x in vps_data.values())}"))

@bot.command(name="backup")
@is_admin()
async def backup_cmd(ctx):
    try:
        fn = f"vps_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        shutil.copy("vps.db", fn)
        size = f"{os.path.getsize(fn)/(1024*1024):.2f} MB"
        conn = get_db(); cur = conn.cursor()
        cur.execute("INSERT INTO backups (file_path,size,created_at) VALUES (?,?,?)", (fn, size, datetime.now().isoformat()))
        conn.commit(); conn.close()
        await ctx.send(embed=create_success_embed("Backup Created", f"{fn} ({size})"))
    except Exception as e:
        await ctx.send(embed=create_error_embed("Backup Failed", str(e)))

@bot.command(name="backup-list")
@is_admin()
async def backup_list(ctx):
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT * FROM backups ORDER BY id DESC LIMIT 20")
    rows = cur.fetchall(); conn.close()
    e = create_info_embed("Backups", f"{len(rows)}")
    if not rows: add_field(e, "Backups", "None")
    else: add_field(e, "List", "\n".join(f"ID {r['id']} {r['file_path']} ({r['size']})" for r in rows))
    await ctx.send(embed=e)

@bot.command(name="broadcast")
@is_admin()
async def broadcast(ctx, *, msg: str):
    sent = 0
    for uid in list(vps_data.keys()):
        try:
            u = await bot.fetch_user(int(uid))
            if u:
                await u.send(embed=create_info_embed("Announcement", msg))
                sent += 1
        except Exception: pass
    await ctx.send(embed=create_success_embed("Broadcast Sent", f"{sent} users"))

@bot.command(name="whois")
@is_admin()
async def whois(ctx, user: discord.Member):
    uid = str(user.id); vl = vps_data.get(uid, [])
    e = create_info_embed("User Info", f"<@{uid}>")
    add_field(e, "VPS Count", str(len(vl)), True)
    add_field(e, "Ports Alloc", str(get_user_allocation(uid)), True)
    add_field(e, "Ports Used", str(get_user_used_ports(uid)), True)
    if vl:
        add_field(e, "VPS List", "\n".join(f"{v['container_name']} ({v.get('status','?')})" for v in vl[:10]))
    await ctx.send(embed=e)

@bot.command(name="logs")
@is_admin()
async def logs_cmd(ctx, limit: int = 20):
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT user_id, action, target, details, timestamp FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,))
    rows = cur.fetchall(); conn.close()
    e = create_info_embed("Audit Logs", f"Last {len(rows)} entries")
    if not rows:
        add_field(e, "Logs", "No audit entries yet.")
    else:
        lines = [f"`{r['timestamp'][:19]}` <@{r['user_id']}> **{r['action']}** {r['target']} {r['details']}" for r in rows]
        add_field(e, "Entries", "\n".join(lines)[:1020])
    await ctx.send(embed=e)

@bot.command(name="audit-log")
@is_admin()
async def audit_log_cmd(ctx, limit: int = 20):
    await logs_cmd(ctx, limit)

@bot.command(name="maintenance")
@is_admin()
async def maintenance_cmd(ctx, state: str):
    if state.lower() not in ("on", "off"):
        await ctx.send(embed=create_error_embed("Invalid", "on/off")); return
    set_setting("maintenance", "1" if state.lower() == "on" else "0")
    await ctx.send(embed=create_success_embed("Maintenance", f"Mode: {state.lower()}"))

@bot.command(name="autorestart")
@is_admin()
async def autorestart_cmd(ctx, state: str):
    if state.lower() not in ("on", "off"):
        await ctx.send(embed=create_error_embed("Invalid", "on/off")); return
    set_setting("auto_restart", "1" if state.lower() == "on" else "0")
    await ctx.send(embed=create_success_embed("Auto-Restart", f"Mode: {state.lower()}"))

@bot.command(name="node-add")
@is_admin()
async def node_add(ctx, name: str, url: str, api_key: str, total_vps: int):
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("INSERT INTO nodes (name,location,total_vps,tags,api_key,url,is_local) VALUES (?,?,?,?,?,?,?)",
                    (name, "Remote", total_vps, "[]", api_key, url, 0))
        conn.commit()
        await ctx.send(embed=create_success_embed("Node Added", name))
    except Exception as e:
        await ctx.send(embed=create_error_embed("Failed", str(e)))
    conn.close()

@bot.command(name="node-list")
@is_admin()
async def node_list(ctx):
    e = create_info_embed("Nodes", f"{len(get_nodes())} nodes")
    for n in get_nodes():
        add_field(e, f"{n['id']}. {n['name']}", f"{n['location']} | {get_current_vps_count(n['id'])}/{n['total_vps']} | local={bool(n['is_local'])}", True)
    await ctx.send(embed=e)

@bot.command(name="node-remove")
@is_admin()
async def node_remove(ctx, node_id: int):
    conn = get_db(); cur = conn.cursor()
    cur.execute("DELETE FROM nodes WHERE id=? AND is_local=0", (node_id,))
    conn.commit(); conn.close()
    await ctx.send(embed=create_success_embed("Node Removed", str(node_id)))

@bot.command(name="template-create")
@is_admin()
async def template_create(ctx, name: str, ram: str, cpu: str, disk: str, osv: str):
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("INSERT INTO templates (name,os_version,ram,cpu,storage,created_at) VALUES (?,?,?,?,?,?)",
                    (name, osv, ram, cpu, disk, datetime.now().isoformat()))
        conn.commit()
        await ctx.send(embed=create_success_embed("Template Saved", name))
    except Exception as e:
        await ctx.send(embed=create_error_embed("Failed", str(e)))
    conn.close()

@bot.command(name="apply-permisson")
@is_admin()
async def apply_permisson(ctx, vps_number: int):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    v = vl[vps_number - 1]; cn = v["container_name"]; nid = v.get("node_id", 1)
    try:
        await apply_lxc_config(cn, nid)
        if v.get("status") == "running":
            try: await execute_lxc(cn, f"stop {cn}", node_id=nid, timeout=60)
            except Exception: pass
            await safe_start_container(cn, nid)
        await apply_internal_permissions(cn, nid)
        rd = await recreate_port_forwards(cn)
        await ctx.send(embed=create_success_embed("Applied", f"Re-added: {rd}"))
    except Exception as e:
        await ctx.send(embed=create_error_embed("Failed", str(e)))

@bot.command(name="assign-public")
@is_admin()
async def assign_public(ctx, vps_number: int, user: discord.Member = None):
    rid = str(ctx.author.id); oid = str(user.id) if user else rid
    vl = vps_data.get(oid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    v = vl[vps_number - 1]; cn = v["container_name"]; nid = v.get("node_id", 1)
    info = await assign_public_ip(cn, nid)
    if not info:
        await ctx.send(embed=create_error_embed("Failed", "No public IP")); return
    v["public_ip"] = info["public_ip"]; save_vps_data()
    await ctx.send(embed=create_success_embed("Public IP", f"{info['public_ip']}:{info['host_port']}"))

@bot.command(name="remove-public")
@is_admin()
async def remove_public(ctx, vps_number: int, user: discord.Member = None):
    rid = str(ctx.author.id); oid = str(user.id) if user else rid
    vl = vps_data.get(oid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    v = vl[vps_number - 1]; cn = v["container_name"]
    await remove_public_ip(cn)
    v["public_ip"] = ""; save_vps_data()
    await ctx.send(embed=create_success_embed("Removed", cn))

@bot.command(name="add-resources")
@is_admin()
async def add_resources(ctx, vps_number: int, ram: int = None, cpu: int = None, disk: int = None, user: discord.Member = None):
    rid = str(ctx.author.id); oid = str(user.id) if user else rid
    vl = vps_data.get(oid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    v = vl[vps_number - 1]; cn = v["container_name"]; nid = v.get("node_id", 1)
    if v.get("vtype") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "LXC only")); return
    try:
        if ram: await execute_lxc(cn, f"config set {cn} limits.memory {ram*1024}MB", node_id=nid, timeout=30)
        if cpu: await execute_lxc(cn, f"config set {cn} limits.cpu {cpu}", node_id=nid, timeout=30)
        if disk: await execute_lxc(cn, f"config device set {cn} root size={disk}GB", node_id=nid, timeout=30)
        v["ram"] = f"{ram}GB" if ram else v["ram"]
        v["cpu"] = str(cpu) if cpu else v["cpu"]
        v["storage"] = f"{disk}GB" if disk else v["storage"]
        v["config"] = f"{v['ram'].replace('GB','')}GB RAM / {v['cpu']} CPU / {v['storage'].replace('GB','')}GB Disk"
        save_vps_data()
        await ctx.send(embed=create_success_embed("Resources Updated", v["config"]))
    except Exception as e:
        await ctx.send(embed=create_error_embed("Failed", str(e)))

# ===================== CREATE / DELETE =====================
@bot.command(name="create")
@is_admin()
async def create_vps(ctx, ram: int, cpu: int, disk: int, user: discord.Member, days: int = 0, os_choice: str = "ubuntu:22.04"):
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "Install LXC")); return
    # FIX: validate os_choice against OS_OPTIONS
    valid_os = {o["value"] for o in OS_OPTIONS}
    if os_choice not in valid_os:
        await ctx.send(embed=create_error_embed("Invalid OS", f"Valid: {', '.join(sorted(valid_os))}")); return
    uid = str(user.id)
    node = None
    for n in get_nodes():
        if get_current_vps_count(n["id"]) < n["total_vps"]:
            node = n; break
    if not node:
        await ctx.send(embed=create_error_embed("No Capacity", "All nodes full.")); return
    cn = f"vps-{user.id}-{secrets.token_hex(3)}"
    osv = os_choice
    try:
        await execute_lxc(cn, f"init {osv} {cn} -s {DEFAULT_STORAGE_POOL}", node_id=node["id"])
        await execute_lxc(cn, f"config set {cn} limits.memory {ram*1024}MB", node_id=node["id"])
        await execute_lxc(cn, f"config set {cn} limits.cpu {cpu}", node_id=node["id"])
        await execute_lxc(cn, f"config device set {cn} root size={disk}GB", node_id=node["id"])
        await apply_lxc_config(cn, node["id"])
        await execute_lxc(cn, f"start {cn}", node_id=node["id"])
        await apply_internal_permissions(cn, node["id"])
        pw = await setup_ssh_access(cn, node["id"])
        pa = await establish_pinggy_tunnel(cn, node["id"])
    except Exception as e:
        await ctx.send(embed=create_error_embed("Create Failed", str(e))); return
    v = {
        "user_id": uid, "node_id": node["id"], "container_name": cn,
        "ram": f"{ram}GB", "cpu": str(cpu), "storage": f"{disk}GB",
        "config": f"{ram}GB RAM / {cpu} CPU / {disk}GB Disk",
        "os_version": osv, "status": "running", "suspended": False, "whitelisted": False,
        "created_at": datetime.now().isoformat(),
        "expires_at": (datetime.now() + timedelta(days=days)).isoformat() if days > 0 else "",
        "shared_with": [], "suspension_history": [],
        "root_password": pw, "vtype": "lxc", "public_ip": "", "pinggy_address": pa,
        "auto_restart": False, "console_log": "", "template_name": "", "notes": "", "id": None,
    }
    vps_data.setdefault(uid, []).append(v); save_vps_data()
    log_audit(ctx.author.id, "create-vps", cn, f"user={uid}")
    emb = create_success_embed("VPS Created", f"{cn} for <@{uid}>")
    add_field(emb, "Config", v["config"], True); add_field(emb, "Node", node["name"], True)
    add_field(emb, "Password", pw, False)
    if pa:
        th, tp = pa.split(":"); add_field(emb, "Tunnel", f"{th}:{tp}", False)
    if days > 0: add_field(emb, "Expires", v["expires_at"], False)
    await ctx.send(embed=emb)

@bot.command(name="create-kvm")
@is_admin()
async def create_kvm(ctx, ram: int, cpu: int, disk: int, user: discord.Member, os_key: str = "ubuntu22.04"):
    if not KVM_AVAILABLE:
        await ctx.send(embed=create_error_embed("KVM Not Installed", "Install KVM")); return
    if os_key not in KVM_IMAGE_URLS:
        await ctx.send(embed=create_error_embed("Invalid OS", f"Valid: {', '.join(KVM_IMAGE_URLS.keys())}")); return
    uid = str(user.id); vm = f"kvm-{user.id}-{secrets.token_hex(3)}"
    pw = generate_password()
    try:
        await kvm_create_vm(vm, ram, cpu, disk, os_key, pw)
        ip = await kvm_get_ip(vm, timeout=60)
        v = {
            "user_id": uid, "node_id": 1, "container_name": vm,
            "ram": f"{ram}GB", "cpu": str(cpu), "storage": f"{disk}GB",
            "config": f"{ram}GB RAM / {cpu} CPU / {disk}GB Disk (KVM)",
            "os_version": os_key, "status": "running", "suspended": False, "whitelisted": False,
            "created_at": datetime.now().isoformat(), "expires_at": "",
            "shared_with": [], "suspension_history": [], "root_password": pw,
            "vtype": "kvm", "public_ip": ip or "", "pinggy_address": "",
            "auto_restart": False, "console_log": "", "template_name": "", "notes": "", "id": None,
        }
        vps_data.setdefault(uid, []).append(v); save_vps_data()
        log_audit(ctx.author.id, "create-kvm", vm, f"user={uid}")
        emb = create_success_embed("KVM Created", f"{vm} for <@{uid}>")
        add_field(emb, "Config", v["config"], True)
        add_field(emb, "Password", pw, False)
        if ip: add_field(emb, "IP", ip, False)
        else: add_field(emb, "IP", "Not detected yet (check `virsh domifaddr " + vm + "`)", False)
        await ctx.send(embed=emb)
    except Exception as e:
        await ctx.send(embed=create_error_embed("KVM Create Failed", str(e)))

@bot.command(name="delete-vps")
@is_admin()
async def delete_vps(ctx, user: discord.Member, vps_number: int):
    uid = str(user.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    v = vl[vps_number - 1]; cn = v["container_name"]; nid = v.get("node_id", 1)
    # FIX: only delete DB rows AFTER LXC delete succeeds (no ghost rows)
    try:
        if v.get("vtype") == "kvm":
            await kvm_delete(cn)
        else:
            try: await execute_lxc(cn, f"stop {cn}", node_id=nid, timeout=120)
            except Exception: pass
            await execute_lxc(cn, f"delete {cn} --force", node_id=nid, timeout=120)
    except Exception as e:
        await ctx.send(embed=create_error_embed("Delete Failed", f"LXC delete failed, DB untouched: {e}")); return
    try:
        conn = get_db(); cur = conn.cursor()
        cur.execute("DELETE FROM port_forwards WHERE vps_container=?", (cn,))
        cur.execute("DELETE FROM public_ips WHERE vps_container=?", (cn,))
        cur.execute("DELETE FROM snapshots WHERE vps_container=?", (cn,))
        cur.execute("DELETE FROM firewall_rules WHERE vps_container=?", (cn,))
        cur.execute("DELETE FROM vps WHERE container_name=?", (cn,))
        conn.commit(); conn.close()
        vl.pop(vps_number - 1)
        if not vl: vps_data.pop(uid, None)
        log_audit(ctx.author.id, "delete-vps", cn, f"user={uid}")
        await ctx.send(embed=create_success_embed("Deleted", cn))
    except Exception as e:
        await ctx.send(embed=create_warning_embed("Partial", f"Container deleted but DB cleanup failed: {e}"))

@bot.command(name="list-all")
@is_admin()
async def list_all(ctx):
    e = create_info_embed("All VPS", f"Total: {sum(len(x) for x in vps_data.values())}")
    cnt = 0
    for uid, vl in vps_data.items():
        for v in vl:
            if cnt >= 25: break
            cnt += 1
            status = "SUSP" if v.get("suspended") else v.get("status", "?")
            add_field(e, v["container_name"], f"<@{uid}> | {v.get('config','')} | {status}", False)
        if cnt >= 25: break
    await ctx.send(embed=e)

@bot.command(name="vps-list")
@is_admin()
async def vps_list(ctx):
    await list_all(ctx)

@bot.command(name="reallocate")
@is_admin()
async def reallocate(ctx, vps_number: int, new_node_id: int):
    uid = str(ctx.author.id); vl = vps_data.get(uid, [])
    if not vl or vps_number < 1 or vps_number > len(vl):
        await ctx.send(embed=create_error_embed("Invalid", "VPS not found.")); return
    v = vl[vps_number - 1]
    if v.get("vtype") == "kvm":
        await ctx.send(embed=create_error_embed("Not Supported", "LXC only")); return
    new_node = get_node(new_node_id)
    if not new_node:
        await ctx.send(embed=create_error_embed("Invalid Node", str(new_node_id))); return
    old_nid = v.get("node_id", 1)
    if old_nid == new_node_id:
        await ctx.send(embed=create_warning_embed("No-op", "Already on that node")); return
    old_node = get_node(old_nid)
    if not old_node or not new_node.get("url"):
        # FIX: same-host reallocate isn't a thing; multi-node needs remote daemon
        await ctx.send(embed=create_error_embed("Not Supported", "Reallocate needs both nodes to be remote-capable. Same-host move doesn't exist in LXC.")); return
    cn = v["container_name"]
    try:
        try: await execute_lxc(cn, f"stop {cn}", node_id=old_nid, timeout=120)
        except Exception: pass
        # FIX: copy to remote + delete local (proper migration)
        remote_name = f"{new_node.get('name','remote')}:{cn}"
        await execute_lxc(cn, f"copy {cn} {remote_name} --pool={DEFAULT_STORAGE_POOL}", node_id=new_node_id, timeout=900)
        await execute_lxc(cn, f"delete {cn} --force", node_id=old_nid, timeout=120)
        v["node_id"] = new_node_id
        save_vps_data()
        await safe_start_container(cn, new_node_id)
        await apply_internal_permissions(cn, new_node_id)
        await ctx.send(embed=create_success_embed("Reallocated", f"{cn} -> node {new_node_id}"))
    except Exception as e:
        await ctx.send(embed=create_error_embed("Reallocate Failed", str(e)))

@bot.command(name="admin-add")
@is_admin()
async def admin_add(ctx, user: discord.Member):
    uid = str(user.id)
    if uid in admin_data["admins"]:
        await ctx.send(embed=create_warning_embed("Already Admin", f"<@{uid}>")); return
    admin_data["admins"].append(uid); save_admin_data()
    log_audit(ctx.author.id, "admin-add", uid)
    await ctx.send(embed=create_success_embed("Admin Added", f"<@{uid}>"))

@bot.command(name="admin-remove")
@is_admin()
async def admin_remove(ctx, user: discord.Member):
    uid = str(user.id)
    if uid not in admin_data["admins"]:
        await ctx.send(embed=create_warning_embed("Not Admin", f"<@{uid}>")); return
    admin_data["admins"].remove(uid); save_admin_data()
    log_audit(ctx.author.id, "admin-remove", uid)
    await ctx.send(embed=create_success_embed("Admin Removed", f"<@{uid}>"))

@bot.command(name="add-admin")
@is_main_admin()
async def add_admin_main(ctx, user_id: str):
    if not user_id.isdigit():
        await ctx.send(embed=create_error_embed("Invalid", "Numeric ID required")); return
    main_admin_ids.add(user_id); save_main_admins()
    save_env({"MAIN_ADMIN_ID": ",".join(main_admin_ids)})
    log_audit(ctx.author.id, "add-admin", user_id)
    await ctx.send(embed=create_success_embed("Main Admin Added", f"<@{user_id}>"))

# ===================== VIEWS =====================
# ReinstallOSSelectView defined BEFORE ManageView (order-safe)
class ReinstallOSSelectView(discord.ui.View):
    def __init__(self, container_name, node_id, owner_id, on_done=None):
        super().__init__(timeout=120)
        self.container_name = container_name
        self.node_id = node_id
        self.owner_id = owner_id
        self.on_done = on_done
        sel = discord.ui.Select(placeholder="Choose OS to reinstall...", row=0)
        for opt in OS_OPTIONS:
            sel.add_option(label=opt["label"], value=opt["value"])
        sel.callback = self.select_cb
        self.add_item(sel)

    async def select_cb(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Not yours", ephemeral=True); return
        osv = interaction.data["values"][0]
        await interaction.response.defer(ephemeral=True)
        try:
            cn = self.container_name; nid = self.node_id
            await execute_lxc(cn, f"stop {cn}", node_id=nid, timeout=120)
            await execute_lxc(cn, f"delete {cn} --force", node_id=nid, timeout=120)
            await execute_lxc(cn, f"init {osv} {cn} -s {DEFAULT_STORAGE_POOL}", node_id=nid)
            await apply_lxc_config(cn, nid)
            await execute_lxc(cn, f"start {cn}", node_id=nid)
            await apply_internal_permissions(cn, nid)
            pw = await setup_ssh_access(cn, nid)
            pa = await establish_pinggy_tunnel(cn, nid)
            for uid, vl in vps_data.items():
                for v in vl:
                    if v["container_name"] == cn:
                        v["os_version"] = osv; v["root_password"] = pw; v["pinggy_address"] = pa
            save_vps_data()
            await interaction.followup.send(f"✅ Reinstalled {cn} with {osv}. New password: `{pw}`", ephemeral=True)
            if self.on_done:
                # FIX: handle both sync and async callbacks
                if asyncio.iscoroutinefunction(self.on_done):
                    await self.on_done()
                else:
                    self.on_done()
        except Exception as e:
            await interaction.followup.send(f"❌ Failed: {e}", ephemeral=True)
        self.stop()

class ManageView(discord.ui.View):
    def __init__(self, requester_id, owner_id, vps_list):
        super().__init__(timeout=180)
        self.requester_id = requester_id
        self.owner_id = owner_id
        self.vps_list = vps_list  # same reference as vps_data[owner_id]
        self.selected_index = 0
        self.add_action_buttons()

    def add_action_buttons(self):
        # FIX: max 5 buttons per row. Row 0: 5, Row 1: 4.
        start = discord.ui.Button(label="Start", style=discord.ButtonStyle.success, row=0)
        start.callback = self.start_cb
        stop = discord.ui.Button(label="Stop", style=discord.ButtonStyle.danger, row=0)
        stop.callback = self.stop_cb
        restart = discord.ui.Button(label="Restart", style=discord.ButtonStyle.primary, row=0)
        restart.callback = self.restart_cb
        ssh = discord.ui.Button(label="SSH Info", style=discord.ButtonStyle.secondary, row=0)
        ssh.callback = self.ssh_cb
        sshx = discord.ui.Button(label="SSHX", style=discord.ButtonStyle.secondary, row=0)
        sshx.callback = self.sshx_cb
        tunnel = discord.ui.Button(label="Reconnect Tunnel", style=discord.ButtonStyle.secondary, row=1)
        tunnel.callback = self.tunnel_cb
        reinstall = discord.ui.Button(label="Reinstall OS", style=discord.ButtonStyle.danger, row=1)
        reinstall.callback = self.reinstall_cb
        delete = discord.ui.Button(label="Delete", style=discord.ButtonStyle.danger, row=1)
        delete.callback = self.delete_cb
        refresh = discord.ui.Button(label="Refresh", style=discord.ButtonStyle.primary, row=1)
        refresh.callback = self.refresh_cb
        for b in (start, stop, restart, ssh, sshx, tunnel, reinstall, delete, refresh):
            self.add_item(b)

    def _get_vps(self):
        if 0 <= self.selected_index < len(self.vps_list):
            return self.vps_list[self.selected_index]
        return None

    async def interaction_check(self, interaction: discord.Interaction):
        if interaction.user.id == self.requester_id: return True
        await interaction.response.send_message("Not yours", ephemeral=True)
        return False

    async def start_cb(self, interaction):
        v = self._get_vps()
        if not v: await interaction.response.send_message("None", ephemeral=True); return
        await interaction.response.defer()
        try:
            if v.get("vtype") == "kvm": await kvm_start(v["container_name"])
            else:
                await safe_start_container(v["container_name"], v.get("node_id", 1))
                await apply_internal_permissions(v["container_name"], v.get("node_id", 1))
            v["status"] = "running"; save_vps_data()
            await interaction.followup.send(f"✅ Started {v['container_name']}")
        except Exception as e:
            await interaction.followup.send(f"❌ {e}")

    async def stop_cb(self, interaction):
        v = self._get_vps()
        if not v: await interaction.response.send_message("None", ephemeral=True); return
        await interaction.response.defer()
        try:
            if v.get("vtype") == "kvm": await kvm_stop(v["container_name"])
            else: await execute_lxc(v["container_name"], f"stop {v['container_name']}", node_id=v.get("node_id", 1), timeout=120)
            v["status"] = "stopped"; save_vps_data()
            await interaction.followup.send(f"✅ Stopped {v['container_name']}")
        except Exception as e:
            await interaction.followup.send(f"❌ {e}")

    async def restart_cb(self, interaction):
        v = self._get_vps()
        if not v: await interaction.response.send_message("None", ephemeral=True); return
        await interaction.response.defer()
        try:
            cn = v["container_name"]; nid = v.get("node_id", 1)
            if v.get("vtype") == "kvm":
                await kvm_stop(cn); await kvm_start(cn)
            else:
                try: await execute_lxc(cn, f"stop {cn}", node_id=nid, timeout=120)
                except Exception: pass
                await safe_start_container(cn, nid)
                await apply_internal_permissions(cn, nid)
            v["status"] = "running"; save_vps_data()
            await interaction.followup.send(f"✅ Restarted {cn}")
        except Exception as e:
            await interaction.followup.send(f"❌ {e}")

    async def ssh_cb(self, interaction):
        v = self._get_vps()
        if not v: await interaction.response.send_message("None", ephemeral=True); return
        pa = v.get("pinggy_address", ""); rp = v.get("root_password", "")
        if not pa:
            await interaction.response.send_message("No tunnel. Click Reconnect Tunnel.", ephemeral=True); return
        th, tp = pa.split(":")
        await interaction.response.send_message(f"`ssh root@{th} -p {tp}`\nPass: `{rp}`", ephemeral=True)

    async def sshx_cb(self, interaction):
        v = self._get_vps()
        if not v: await interaction.response.send_message("None", ephemeral=True); return
        await interaction.response.defer(ephemeral=True)
        try:
            url = await establish_sshx(v["container_name"], v.get("node_id", 1))
            if url: await interaction.followup.send(f"Open: {url}", ephemeral=True)
            else: await interaction.followup.send("Failed to get SSHX URL", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ {e}", ephemeral=True)

    async def tunnel_cb(self, interaction):
        v = self._get_vps()
        if not v: await interaction.response.send_message("None", ephemeral=True); return
        await interaction.response.defer()
        try:
            pa = await establish_pinggy_tunnel(v["container_name"], v.get("node_id", 1))
            v["pinggy_address"] = pa or ""; save_vps_data()
            if pa: await interaction.followup.send(f"✅ Tunnel: `{pa}`")
            else: await interaction.followup.send("❌ Failed to establish tunnel")
        except Exception as e:
            await interaction.followup.send(f"❌ {e}")

    async def reinstall_cb(self, interaction):
        v = self._get_vps()
        if not v: await interaction.response.send_message("None", ephemeral=True); return
        view = ReinstallOSSelectView(v["container_name"], v.get("node_id", 1), self.requester_id)
        await interaction.response.send_message("Choose OS to reinstall:", view=view, ephemeral=True)

    async def delete_cb(self, interaction):
        v = self._get_vps()
        if not v: await interaction.response.send_message("None", ephemeral=True); return
        await interaction.response.defer()
        try:
            cn = v["container_name"]; nid = v.get("node_id", 1)
            if v.get("vtype") == "kvm": await kvm_delete(cn)
            else:
                try: await execute_lxc(cn, f"stop {cn}", node_id=nid, timeout=120)
                except Exception: pass
                await execute_lxc(cn, f"delete {cn} --force", node_id=nid, timeout=120)
            conn = get_db(); cur = conn.cursor()
            for t in ("port_forwards", "public_ips", "snapshots", "firewall_rules"):
                cur.execute(f"DELETE FROM {t} WHERE vps_container=?", (cn,))
            cur.execute("DELETE FROM vps WHERE container_name=?", (cn,))
            conn.commit(); conn.close()
            # FIX: vps_list is same reference as vps_data[owner_id], so pop once
            try:
                self.vps_list.remove(v)
            except ValueError:
                pass
            save_vps_data()
            await interaction.followup.send(f"✅ Deleted {cn}")
        except Exception as e:
            await interaction.followup.send(f"❌ {e}")

    async def refresh_cb(self, interaction):
        v = self._get_vps()
        if not v: await interaction.response.send_message("None", ephemeral=True); return
        st = await get_container_stats(v["container_name"], v.get("node_id", 1))
        await interaction.response.send_message(
            f"Status: **{st['status']}**\nCPU: {st['cpu']:.1f}%\nRAM: {st['ram']['used']}/{st['ram']['total']} MB\nDisk: {st['disk']}\nUptime: {st['uptime']}",
            ephemeral=True
        )

# ===================== RUN =====================
if __name__ == "__main__":
    if not DISCORD_TOKEN:
        print("❌ DISCORD_TOKEN missing"); sys.exit(1)
    try:
        bot.run(DISCORD_TOKEN)
    except Exception as e:
        logger.error(f"Bot crashed: {e}")
        sys.exit(1)
