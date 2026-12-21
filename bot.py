# ============================================================
#  Ranisart VPS Manager — Made by Ranisart
#  Full Single-File bot.py (GitHub Ready)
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
from datetime import datetime

import discord
from discord.ext import commands, tasks

# ===================== CONFIG =====================
BOT_NAME = os.getenv("BOT_NAME", "Ranisart VPS Manager")
BOT_VERSION = "1.0"
PREFIX = os.getenv("PREFIX", "?")
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "")

# 1st Main Admin — HARDCODED (Owner)
FIRST_MAIN_ADMIN_ID = "1422824826963492957"
OWNER_IDS = {FIRST_MAIN_ADMIN_ID}

# 2nd Main Admin(s) — Installer / systemd se MAIN_ADMIN_ID
SECOND_MAIN_ADMIN_IDS = set()
_env_main_admin = os.getenv("MAIN_ADMIN_ID", "").strip()
if _env_main_admin:
    for _aid in _env_main_admin.split(","):
        _aid = _aid.strip()
        if _aid.isdigit() and _aid != FIRST_MAIN_ADMIN_ID:
            SECOND_MAIN_ADMIN_IDS.add(_aid)

# Saare Main Admins (1st + 2nd) — Full Access
main_admin_ids = set(OWNER_IDS) | set(SECOND_MAIN_ADMIN_IDS)

# Sirf ye log dusre ko admin/main-admin bana sakte hain (1st + 2nd)
PROMOTER_IDS = set(OWNER_IDS) | set(SECOND_MAIN_ADMIN_IDS)

# Tool detection
def _has_cmd(cmd):
    try:
        return subprocess.run(["which", cmd], capture_output=True).returncode == 0
    except Exception:
        return False

LXC_AVAILABLE = _has_cmd("lxc")
DOCKER_AVAILABLE = _has_cmd("docker")
KVM_AVAILABLE = _has_cmd("virsh")

# Storage & Paths
DEFAULT_STORAGE_POOL = "default"
UPLOAD_DIR = "/tmp/ranisart_uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)
DATA_DIR = os.getenv("DATA_DIR", "/root")

# OS options
OS_OPTIONS = [
    {"label": "Ubuntu 22.04", "value": "ubuntu:22.04"},
    {"label": "Ubuntu 20.04", "value": "ubuntu:20.04"},
    {"label": "Debian 12", "value": "debian:12"},
    {"label": "Debian 11", "value": "debian:11"},
    {"label": "Alpine 3.19", "value": "alpine:3.19"},
]

KVM_OS_OPTIONS = [
    {"label": "Ubuntu 22.04", "value": "ubuntu22.04"},
    {"label": "Ubuntu 20.04", "value": "ubuntu20.04"},
    {"label": "Debian 12", "value": "debian12"},
    {"label": "Debian 11", "value": "debian11"},
]

# ===================== LOGGING =====================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("RanisartVPS")

# ===================== BOT =====================
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix=PREFIX, intents=intents, help_command=None)

# ===================== GLOBAL DATA =====================
vps_data = {}
admin_data = {"admins": []}

# ============================================================
#  EMBED & UTILITY HELPERS
# ============================================================

def create_embed(title, desc="", color=0x00AAFF):
    return discord.Embed(title=title, description=desc, color=color)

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

def get_uptime():
    try:
        with open("/proc/uptime") as f:
            sec = float(f.read().split()[0])
        d = int(sec // 86400)
        h = int((sec % 86400) // 3600)
        m = int((sec % 3600) // 60)
        return f"{d}d {h}h {m}m"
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
#  DATABASE / FILE STORAGE
# ============================================================

def get_db():
    conn = sqlite3.connect(os.path.join(DATA_DIR, "ranisart_vps.db"))
    conn.row_factory = sqlite3.Row
    return conn

def save_vps_data():
    try:
        with open(os.path.join(DATA_DIR, "vps_data.json"), "w") as f:
            json.dump(vps_data, f, indent=2)
    except Exception as e:
        logger.error(f"save_vps_data: {e}")

def load_vps_data():
    global vps_data
    try:
        with open(os.path.join(DATA_DIR, "vps_data.json")) as f:
            vps_data = json.load(f)
    except Exception:
        vps_data = {}

def save_admin_data():
    try:
        with open(os.path.join(DATA_DIR, "admin_data.json"), "w") as f:
            json.dump(admin_data, f, indent=2)
    except Exception:
        pass

def load_admin_data():
    global admin_data
    try:
        with open(os.path.join(DATA_DIR, "admin_data.json")) as f:
            admin_data = json.load(f)
    except Exception:
        admin_data = {"admins": []}

def load_main_admins():
    try:
        with open(os.path.join(DATA_DIR, "main_admins.json")) as f:
            return json.load(f)
    except Exception:
        return []

def save_main_admins(ids):
    try:
        with open(os.path.join(DATA_DIR, "main_admins.json"), "w") as f:
            json.dump(list(ids), f, indent=2)
    except Exception:
        pass

def set_setting(key, value):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()

def log_audit(user_id, action, target, extra=""):
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("""CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT, user_id TEXT, action TEXT, target TEXT, extra TEXT
        )""")
        cur.execute(
            "INSERT INTO audit_logs (timestamp, user_id, action, target, extra) VALUES (?, ?, ?, ?, ?)",
            (datetime.now().isoformat(), str(user_id), action, str(target), extra)
        )
        conn.commit()
        conn.close()
    except Exception:
        pass

# ============================================================
#  NODE & LXC / KVM CORE HELPERS
# ============================================================

def get_nodes():
    nodes_file = os.path.join(DATA_DIR, "nodes.json")
    if os.path.exists(nodes_file):
        try:
            with open(nodes_file) as f:
                data = json.load(f)
                if data:
                    return data
        except Exception:
            pass
    return [{
        "id": 1,
        "name": "Main Node",
        "location": "Local",
        "total_vps": 100,
        "host": "127.0.0.1"
    }]

def get_node(node_id):
    for n in get_nodes():
        if int(n.get("id", 0)) == int(node_id):
            return n
    return None

def get_current_vps_count(node_id):
    cnt = 0
    for vl in vps_data.values():
        for v in vl:
            if int(v.get("node_id", 1)) == int(node_id):
                cnt += 1
    return cnt

async def execute_lxc(cname, cmd_str, node_id=1, timeout=120):
    if not LXC_AVAILABLE:
        raise Exception("LXC is not installed")
    args = ["lxc"] + cmd_str.split()
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0:
            raise Exception((r.stderr or r.stdout or "LXC command failed").strip())
        return r.stdout.strip()
    except subprocess.TimeoutExpired:
        raise Exception("LXC command timed out")

async def apply_lxc_config(cname, node_id=1):
    # Placeholder for custom profile/network config
    return True

async def safe_start_container(cname, node_id=1):
    try:
        await execute_lxc(cname, f"start {cname}", node_id=node_id, timeout=60)
    except Exception as e:
        if "already running" not in str(e).lower():
            raise

async def apply_internal_permissions(cname, node_id=1):
    try:
        await execute_lxc(cname, f'exec {cname} -- bash -c "mkdir -p /run/sshd; chmod 755 /run/sshd"', node_id=node_id, timeout=30)
    except Exception:
        pass

async def setup_ssh_access(cname, node_id=1):
    pw = generate_password()
    try:
        cmd = f'exec {cname} -- bash -c "echo \'root:{pw}\' | chpasswd; mkdir -p /run/sshd; sed -i \'s/#\\?PermitRootLogin.*/PermitRootLogin yes/\' /etc/ssh/sshd_config 2>/dev/null || true"'
        await execute_lxc(cname, cmd, node_id=node_id, timeout=60)
    except Exception as e:
        logger.warning(f"setup_ssh_access warning: {e}")
    return pw

async def establish_pinggy_tunnel(cname, node_id=1):
    # Pinggy/tmate/sshx tunnel placeholder — returns host:port string or None
    return None

async def establish_sshx(cname, node_id=1):
    return None

async def list_vps_files(cname, node_id=1, path="/root"):
    try:
        out = await execute_lxc(cname, f'exec {cname} -- ls -la {path}', node_id=node_id, timeout=30)
        return True, out
    except Exception as e:
        return False, str(e)

async def upload_file_to_vps(cname, node_id, local_path, remote_path):
    try:
        await execute_lxc(cname, f'file push {local_path} {cname}{remote_path}', node_id=node_id, timeout=60)
        return True, "Uploaded"
    except Exception as e:
        return False, str(e)

async def download_file_from_vps(cname, node_id, remote_path, local_path):
    try:
        await execute_lxc(cname, f'file pull {cname}{remote_path} {local_path}', node_id=node_id, timeout=60)
        return True, "Downloaded"
    except Exception as e:
        return False, str(e)

async def extract_archive_in_vps(cname, node_id, archive_path, dest_dir):
    try:
        cmd = f'exec {cname} -- bash -c "cd {dest_dir} && (unzip -o {archive_path} || tar -xf {archive_path})"'
        out = await execute_lxc(cname, cmd, node_id=node_id, timeout=90)
        return True, out or "Extracted"
    except Exception as e:
        return False, str(e)

async def create_snapshot(cname, node_id, snap_name):
    try:
        out = await execute_lxc(cname, f'snapshot {cname} {snap_name}', node_id=node_id, timeout=60)
        return True, out or f"Snapshot {snap_name} created"
    except Exception as e:
        return False, str(e)

def get_snapshots(cname):
    return []

async def restore_snapshot(cname, node_id, snapshot_id):
    return False, "Snapshot restore not configured"

async def get_container_stats(cname, node_id=1):
    status = "stopped"
    cpu = 0.0
    ram_used = 0
    ram_total = 0
    uptime = "N/A"
    try:
        info = await execute_lxc(cname, f"info {cname}", node_id=node_id, timeout=15)
        if "RUNNING" in info.upper() or "Status: Running" in info:
            status = "running"
    except Exception:
        pass
    return {"status": status, "cpu": cpu, "ram": {"used": ram_used, "total": ram_total, "pct": 0}, "disk": "N/A", "uptime": uptime}

async def get_container_bandwidth(cname, node_id=1):
    return {"rx_bytes": 0, "tx_bytes": 0}

def get_firewall_rules(cname):
    return []

async def add_firewall_rule(cname, node_id, protocol, port, source, action):
    return False, "Firewall not configured"

async def reallocate_vps(cname, src_node, dst_node):
    return False, "Reallocate requires multi-node setup"

async def get_user_allocation(uid):
    return 5

def get_user_used_ports(uid):
    return 0

def allocate_ports(uid, amount):
    pass

def deallocate_ports(uid, amount):
    pass

def get_user_forwards(uid):
    return []

async def create_port_forward(uid, cname, vport, node_id):
    return None

async def remove_port_forward(fid, is_admin=False):
    return False, None

def get_public_ip():
    return "127.0.0.1"

async def assign_public_ip_to_vps(cname, node_id):
    return None

async def remove_public_ip_nat(cname):
    return True

async def recreate_port_forwards(cname):
    return 0

async def get_or_create_vps_role(guild):
    try:
        role = discord.utils.get(guild.roles, name="Ranisart VPS")
        if not role:
            role = await guild.create_role(name="Ranisart VPS")
        return role
    except Exception:
        return None

# KVM stubs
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
#  DYNAMIC STATUS TASK
# ============================================================

@tasks.loop(seconds=30)
async def update_bot_status():
    try:
        total_vps = 0
        running = 0
        expired_or_susp = 0
        for uid, vl in vps_data.items():
            for v in vl:
                total_vps += 1
                if v.get("suspended", False) or v.get("status") == "expired":
                    expired_or_susp += 1
                elif v.get("status") == "running":
                    running += 1
        max_cap = sum(n.get("total_vps", 0) for n in get_nodes()) or 100
        status_text = f"{total_vps}/{max_cap} VPS | 🟢 {running} Running | 🔴 {expired_or_susp} Expired"
        await bot.change_presence(
            activity=discord.Activity(type=discord.ActivityType.watching, name=status_text)
        )
    except Exception as e:
        logger.error(f"Status update failed: {e}")

# ============================================================
#  EVENTS
# ============================================================

@bot.event
async def on_ready():
    logger.info(f"{bot.user} connected!")
    logger.info(f"Prefix: {PREFIX}")
    logger.info(f"{BOT_NAME} ready! 1st Admin: {FIRST_MAIN_ADMIN_ID} | 2nd Admin: {', '.join(SECOND_MAIN_ADMIN_IDS) or 'None'}")
    logger.info(f"Tools: LXC={LXC_AVAILABLE}, Docker={DOCKER_AVAILABLE}, KVM={KVM_AVAILABLE}")
    if not LXC_AVAILABLE:
        logger.warning("⚠️ LXC not installed — LXC VPS commands will show a friendly error.")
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
    elif isinstance(error, discord.NotFound):
        await ctx.send(embed=create_error_embed("Not Found", "Resource missing."))
    else:
        err_str = str(error).lower()
        if "lxc is not installed" in err_str:
            await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed. Install: `apt install lxc`"))
        elif "kvm/libvirt is not installed" in err_str:
            await ctx.send(embed=create_error_embed("KVM Not Installed", "Install: `apt install qemu-kvm libvirt-daemon-system virtinst`"))
        else:
            logger.error(f"Command error: {error}")
            await ctx.send(embed=create_error_embed("System Error", "Unexpected error."))

# ============================================================
#  COMMANDS: HELP & BASIC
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
        await ctx.send(embed=e)
        return
    e = create_embed("📖 Help Menu", f"Prefix: `{PREFIX}` • **{BOT_NAME}** • Made by Ranisart")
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
                  f"`{PREFIX}ports-add-user` `{PREFIX}ports-remove-user` `{PREFIX}ports-revoke`\n"
                  f"`{PREFIX}admin-add @user` `{PREFIX}admin-remove @user`")
    if is_main:
        add_field(e, "👑 Main Admin", f"`{PREFIX}add-admin <user_id>`")
    e.set_footer(text="Ranisart VPS Manager • Made by Ranisart")
    await ctx.send(embed=e)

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
    types = {
        "playing": discord.ActivityType.playing,
        "watching": discord.ActivityType.watching,
        "listening": discord.ActivityType.listening,
        "streaming": discord.ActivityType.streaming
    }
    if activity_type.lower() not in types:
        await ctx.send(embed=create_error_embed("Invalid", "playing/watching/listening/streaming"))
        return
    await bot.change_presence(activity=discord.Activity(type=types[activity_type.lower()], name=name))
    await ctx.send(embed=create_success_embed("Status Updated", f"{activity_type}: {name}"))

# ============================================================
#  CREATE LXC / KVM & NODE SELECT VIEWS
# ============================================================

class NodeSelectView(discord.ui.View):
    def __init__(self, ram, cpu, disk, user, ctx):
        super().__init__(timeout=300)
        self.ram, self.cpu, self.disk, self.user, self.ctx = ram, cpu, disk, user, ctx
        options = []
        for n in get_nodes():
            cc = get_current_vps_count(n["id"])
            if cc < n["total_vps"]:
                options.append(discord.SelectOption(
                    label=n["name"], value=str(n["id"]),
                    description=f"{n['location']} - {n['total_vps']-cc} free"
                ))
        if not options:
            self.add_item(discord.ui.Select(placeholder="No nodes available", disabled=True))
        else:
            self.select = discord.ui.Select(placeholder="Select Node", options=options)
            self.select.callback = self.select_node
            self.add_item(self.select)

    async def select_node(self, interaction):
        if str(interaction.user.id) != str(self.ctx.author.id):
            await interaction.response.send_message(embed=create_error_embed("Denied", "Author only"), ephemeral=True)
            return
        node_id = int(self.select.values[0])
        self.select.disabled = True
        await interaction.response.edit_message(view=self)
        os_view = OSSelectView(self.ram, self.cpu, self.disk, self.user, self.ctx, node_id)
        await interaction.followup.send(embed=create_info_embed("Select OS", "Choose OS."), view=os_view)

class OSSelectView(discord.ui.View):
    def __init__(self, ram, cpu, disk, user, ctx, node_id):
        super().__init__(timeout=300)
        self.ram, self.cpu, self.disk, self.user, self.ctx, self.node_id = ram, cpu, disk, user, ctx, node_id
        self.select = discord.ui.Select(
            placeholder="Select OS",
            options=[discord.SelectOption(label=o["label"], value=o["value"]) for o in OS_OPTIONS]
        )
        self.select.callback = self.select_os
        self.add_item(self.select)

    async def select_os(self, interaction):
        if str(interaction.user.id) != str(self.ctx.author.id):
            await interaction.response.send_message(embed=create_error_embed("Denied", "Author only"), ephemeral=True)
            return
        os_version = self.select.values[0]
        self.select.disabled = True
        await interaction.response.edit_message(
            embed=create_info_embed("Creating VPS", f"Deploying {os_version}..."), view=self
        )
        uid = str(self.user.id)
        vps_data.setdefault(uid, [])
        vps_count = len(vps_data[uid]) + 1
        cname = f"ranisart-vps-{uid}-{vps_count}"
        try:
            await execute_lxc(cname, f"init {os_version} {cname} -s {DEFAULT_STORAGE_POOL}", node_id=self.node_id)
            await execute_lxc(cname, f"config set {cname} limits.memory {self.ram*1024}MB", node_id=self.node_id)
            await execute_lxc(cname, f"config set {cname} limits.cpu {self.cpu}", node_id=self.node_id)
            await execute_lxc(cname, f"config device set {cname} root size={self.disk}GB", node_id=self.node_id)
            await apply_lxc_config(cname, self.node_id)
            await safe_start_container(cname, self.node_id)
            await apply_internal_permissions(cname, self.node_id)
            root_password = await setup_ssh_access(cname, self.node_id)
            pinggy_address = await establish_pinggy_tunnel(cname, self.node_id)
            config_str = f"{self.ram}GB RAM / {self.cpu} CPU / {self.disk}GB Disk"
            vps_info = {
                "container_name": cname, "node_id": self.node_id,
                "ram": f"{self.ram}GB", "cpu": str(self.cpu),
                "storage": f"{self.disk}GB", "config": config_str,
                "os_version": os_version, "status": "running",
                "suspended": False, "whitelisted": False,
                "suspension_history": [], "created_at": datetime.now().isoformat(),
                "shared_with": [], "root_password": root_password,
                "pinggy_address": pinggy_address, "id": None,
                "vtype": "lxc", "public_ip": ""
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
            s = create_success_embed("VPS Created", f"`{cname}`")
            add_field(s, "Owner", self.user.mention, True)
            add_field(s, "VPS ID", f"#{vps_count}", True)
            s.set_footer(text="Ranisart VPS Manager • Made by Ranisart")
            await interaction.followup.send(embed=s)
            dm = create_success_embed("VPS Created!", "Your VPS is ready!")
            if pinggy_address:
                th, tp = pinggy_address.split(":")
                add_field(dm, "🔑 SSH", f"**Host:** `{th}`\n**Port:** `{tp}`\n**User:** `root`\n**Password:** `{root_password}`\n```ssh root@{th} -p {tp}```")
            else:
                add_field(dm, "🔑 Password", f"`{root_password}`")
            dm.set_footer(text="Ranisart VPS Manager • Made by Ranisart")
            try:
                await self.user.send(embed=dm)
            except Exception:
                await self.ctx.send(embed=create_info_embed("DM Failed", f"Couldn't DM {self.user.mention}."))
        except Exception as e:
            await interaction.followup.send(embed=create_error_embed("Creation Failed", str(e)))

@bot.command(name="create")
@is_admin()
async def create_vps(ctx, ram: int, cpu: int, disk: int, user: discord.Member):
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed. Install: `apt install lxc`"))
        return
    if ram <= 0 or cpu <= 0 or disk <= 0:
        await ctx.send(embed=create_error_embed("Invalid", "Positive integers required"))
        return
    view = NodeSelectView(ram, cpu, disk, user, ctx)
    await ctx.send(embed=create_info_embed("Create VPS", f"For {user.mention}\nSelect node:"), view=view)

@bot.command(name="create-kvm")
@is_admin()
async def create_kvm(ctx, ram: int, cpu: int, disk: int, user: discord.Member):
    if not KVM_AVAILABLE:
        await ctx.send(embed=create_error_embed("KVM Not Installed", "Install: `apt install qemu-kvm libvirt-daemon-system virtinst`"))
        return
    if ram <= 0 or cpu <= 0 or disk <= 0:
        await ctx.send(embed=create_error_embed("Invalid", "Positive integers required"))
        return
    await ctx.send(embed=create_info_embed("KVM", "KVM provisioning requires libvirt configuration."))

# ============================================================
#  MANAGE & REINSTALL VIEWS
# ============================================================

class ReinstallOSSelectView(discord.ui.View):
    def __init__(self, parent_view, container_name, owner_id, actual_idx, ram_gb, cpu, storage_gb, node_id):
        super().__init__(timeout=300)
        self.parent_view, self.container_name, self.owner_id = parent_view, container_name, owner_id
        self.actual_idx, self.ram_gb, self.cpu, self.storage_gb, self.node_id = actual_idx, ram_gb, cpu, storage_gb, node_id
        self.select = discord.ui.Select(
            placeholder="Select OS",
            options=[discord.SelectOption(label=o["label"], value=o["value"]) for o in OS_OPTIONS]
        )
        self.select.callback = self.select_os
        self.add_item(self.select)

    async def select_os(self, interaction):
        os_version = self.select.values[0]
        self.select.disabled = True
        await interaction.response.edit_message(embed=create_info_embed("Reinstalling", f"Deploying {os_version}..."), view=self)
        try:
            await execute_lxc(self.container_name, f"init {os_version} {self.container_name} -s {DEFAULT_STORAGE_POOL}", node_id=self.node_id)
            await execute_lxc(self.container_name, f"config set {self.container_name} limits.memory {self.ram_gb*1024}MB", node_id=self.node_id)
            await execute_lxc(self.container_name, f"config set {self.container_name} limits.cpu {self.cpu}", node_id=self.node_id)
            await execute_lxc(self.container_name, f"config device set {self.container_name} root size={self.storage_gb}GB", node_id=self.node_id)
            await apply_lxc_config(self.container_name, self.node_id)
            await execute_lxc(self.container_name, f"start {self.container_name}", node_id=self.node_id)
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
        super().__init__(timeout=300)
        self.user_id, self.vps_list, self.selected_index = user_id, vps_list[:], None
        self.is_shared, self.owner_id, self.is_admin, self.actual_index = is_shared, owner_id or user_id, is_admin, actual_index
        self.indices = list(range(len(vps_list)))
        if len(vps_list) > 1:
            opts = [
                discord.SelectOption(
                    label=f"VPS {i+1} ({v.get('config','Custom')})",
                    description=f"Status: {v.get('status','unknown')}",
                    value=str(i)
                ) for i, v in enumerate(vps_list)
            ]
            self.select = discord.ui.Select(placeholder="Select a VPS", options=opts)
            self.select.callback = self.select_vps
            self.add_item(self.select)
            self.initial_embed = create_embed("VPS Management", "Select a VPS")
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
        node = get_node(v.get("node_id", 1))
        node_name = node["name"] if node else "Unknown"
        status = v.get("status", "unknown")
        suspended = v.get("suspended", False)
        color = 0x00FF88 if status == "running" and not suspended else 0xFFAA00 if suspended else 0xFF3366
        cname = v["container_name"]
        vt = "KVM" if v.get("vtype") == "kvm" else "LXC"
        stats = await get_container_stats(cname, v.get("node_id", 1))
        st = stats["status"].upper() + (" (SUSPENDED)" if suspended else "")
        e = create_embed(f"VPS Management [{vt}]", f"`{cname}` on {node_name}", color)
        add_field(e, "📊 Resources", f"**Config:** {v.get('config','Custom')}\n**Status:** `{st}`\n**OS:** {v.get('os_version','ubuntu:22.04')}")
        add_field(e, "📈 Usage", f"**CPU:** {stats['cpu']:.1f}%\n**Memory:** {stats['ram']['used']}/{stats['ram']['total']} MB\n**Uptime:** {stats['uptime']}")
        pa = v.get("pinggy_address")
        if pa and ":" in pa:
            th, tp = pa.split(":")
            add_field(e, "🔌 Tunnel", f"`{th}:{tp}`\n```ssh root@{th} -p {tp}```")
        e.set_footer(text="Ranisart VPS Manager • Made by Ranisart")
        return e

    def add_action_buttons(self):
        for lbl, sty, act in [
            ("▶ Start", discord.ButtonStyle.success, "start"),
            ("⏸ Stop", discord.ButtonStyle.secondary, "stop"),
            ("🔄 Restart", discord.ButtonStyle.primary, "restart"),
            ("🔑 SSH", discord.ButtonStyle.primary, "tmate"),
            ("📊 Stats", discord.ButtonStyle.secondary, "stats")
        ]:
            b = discord.ui.Button(label=lbl, style=sty, row=0)
            b.callback = lambda i, a=act: self.action_callback(i, a)
            self.add_item(b)
        for lbl, sty, act in [
            ("🔄 Reinstall", discord.ButtonStyle.danger, "reinstall"),
            ("🔐 Change Pass", discord.ButtonStyle.danger, "changepass"),
            ("📁 Files", discord.ButtonStyle.secondary, "files")
        ]:
            b = discord.ui.Button(label=lbl, style=sty, row=1)
            b.callback = lambda i, a=act: self.action_callback(i, a)
            self.add_item(b)
        if self.is_admin:
            for lbl, sty, act in [
                ("⚙️ Apply Perms", discord.ButtonStyle.secondary, "applyperm"),
                ("🚫 Suspend", discord.ButtonStyle.danger, "suspend"),
                ("🗑️ Delete", discord.ButtonStyle.danger, "delete")
            ]:
                b = discord.ui.Button(label=lbl, style=sty, row=2)
                b.callback = lambda i, a=act: self.action_callback(i, a)
                self.add_item(b)

    async def select_vps(self, interaction):
        if str(interaction.user.id) != self.user_id and not self.is_admin:
            await interaction.response.send_message(embed=create_error_embed("Access Denied", "Not your VPS!"), ephemeral=True)
            return
        self.selected_index = int(self.select.values[0])
        await interaction.response.defer()
        self.clear_items()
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
        v = vps_data[self.owner_id][actual_idx]
        suspended = v.get("suspended", False)
        if suspended and not self.is_admin and action != "stats":
            await interaction.response.send_message(embed=create_error_embed("Suspended", "VPS suspended."), ephemeral=True)
            return
        cname, node_id = v["container_name"], v.get("node_id", 1)

        if action == "stats":
            stats = await get_container_stats(cname, node_id)
            se = create_info_embed("📈 Stats", f"`{cname}`")
            add_field(se, "Status", f"`{stats['status'].upper()}`", True)
            add_field(se, "CPU", f"{stats['cpu']:.1f}%", True)
            add_field(se, "RAM", f"{stats['ram']['used']}/{stats['ram']['total']} MB", True)
            add_field(se, "Uptime", stats["uptime"], True)
            await interaction.response.send_message(embed=se, ephemeral=True)
            return

        if action == "start":
            try:
                await safe_start_container(cname, node_id)
                v["status"] = "running"
                save_vps_data()
                await interaction.response.send_message(embed=create_success_embed("Started", f"`{cname}`"), ephemeral=True)
            except Exception as e:
                await interaction.response.send_message(embed=create_error_embed("Start Failed", str(e)), ephemeral=True)
            return

        if action == "stop":
            try:
                await execute_lxc(cname, f"stop {cname}", timeout=120, node_id=node_id)
                v["status"] = "stopped"
                save_vps_data()
                await interaction.response.send_message(embed=create_success_embed("Stopped", f"`{cname}`"), ephemeral=True)
            except Exception as e:
                await interaction.response.send_message(embed=create_error_embed("Stop Failed", str(e)), ephemeral=True)
            return

        if action == "restart":
            await interaction.response.defer(ephemeral=True)
            try:
                try:
                    await execute_lxc(cname, f"stop {cname}", timeout=120, node_id=node_id)
                except Exception:
                    pass
                await safe_start_container(cname, node_id)
                await apply_internal_permissions(cname, node_id)
                v["status"] = "running"
                save_vps_data()
                await interaction.followup.send(embed=create_success_embed("Restarted", f"`{cname}`"), ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Restart Failed", str(e)), ephemeral=True)
            return

        if action == "tmate":
            emb = create_embed("🔑 SSH Access", f"`{cname}`", 0x00FF88)
            pa = v.get("pinggy_address")
            if pa and ":" in pa:
                th, tp = pa.split(":")
                add_field(emb, "Host", f"`{th}`", True)
                add_field(emb, "Port", f"`{tp}`", True)
                add_field(emb, "User", "`root`", True)
                add_field(emb, "Password", f"`{v.get('root_password','')}`", False)
                add_field(emb, "Command", f"```ssh root@{th} -p {tp}```", False)
            else:
                add_field(emb, "Password", f"`{v.get('root_password','')}`", False)
            emb.set_footer(text="Ranisart VPS Manager • Made by Ranisart")
            try:
                await interaction.user.send(embed=emb)
                await interaction.response.send_message(embed=create_success_embed("SSH Sent", "Check DMs!"), ephemeral=True)
            except discord.Forbidden:
                await interaction.response.send_message(embed=emb, ephemeral=True)
            return

        if action == "changepass":
            try:
                np = generate_password()
                cp = "echo 'root:" + np + "' | chpasswd"
                await execute_lxc(cname, 'exec ' + cname + ' -- bash -c "' + cp + '"', node_id=node_id, timeout=60)
                v["root_password"] = np
                save_vps_data()
                await interaction.response.send_message(embed=create_success_embed("Changed", f"New: `{np}`"), ephemeral=True)
            except Exception as e:
                await interaction.response.send_message(embed=create_error_embed("Failed", str(e)), ephemeral=True)
            return

        if action == "files":
            ok, out = await list_vps_files(cname, node_id, "/root")
            e = create_info_embed("📁 Files", f"`{cname}` `/root`")
            add_field(e, "Listing", out[:1000] if out else "Empty")
            await interaction.response.send_message(embed=e, ephemeral=True)
            return

        if action == "reinstall":
            if self.is_admin or self.is_shared:
                await interaction.response.send_message(embed=create_error_embed("Denied", "Owner only."), ephemeral=True)
                return
            ram_gb = int(v["ram"].replace("GB", ""))
            cpu = int(v["cpu"])
            storage_gb = int(v["storage"].replace("GB", ""))
            osv = ReinstallOSSelectView(self, cname, self.owner_id, actual_idx, ram_gb, cpu, storage_gb, node_id)
            await interaction.response.send_message(embed=create_info_embed("Select OS", "Choose OS"), view=osv, ephemeral=True)
            return

        if not self.is_admin:
            await interaction.response.send_message(embed=create_error_embed("Denied", "Admin only."), ephemeral=True)
            return

        if action == "applyperm":
            await interaction.response.defer(ephemeral=True)
            try:
                await apply_lxc_config(cname, node_id)
                await apply_internal_permissions(cname, node_id)
                await interaction.followup.send(embed=create_success_embed("Applied", "Permissions updated"), ephemeral=True)
            except Exception as e:
                await interaction.followup.send(embed=create_error_embed("Failed", str(e)), ephemeral=True)
            return

        if action == "suspend":
            v["suspended"] = not v.get("suspended", False)
            save_vps_data()
            if v["suspended"]:
                try:
                    await execute_lxc(cname, f"stop {cname}", timeout=120, node_id=node_id)
                except Exception:
                    pass
                v["status"] = "stopped"
            else:
                await safe_start_container(cname, node_id)
                v["status"] = "running"
            save_vps_data()
            await interaction.response.send_message(
                embed=create_success_embed("Suspend", f"`{cname}` {'suspended' if v['suspended'] else 'unsuspended'}"),
                ephemeral=True
            )
            return

        if action == "delete":
            try:
                await execute_lxc(cname, f"delete {cname} --force", node_id=node_id)
            except Exception:
                pass
            vps_data[self.owner_id].pop(actual_idx, None)
            if not vps_data[self.owner_id]:
                del vps_data[self.owner_id]
            save_vps_data()
            await interaction.response.send_message(embed=create_success_embed("Deleted", f"`{cname}`"), ephemeral=True)
            return

# ============================================================
#  USER COMMANDS: manage, myvps, ssh, sshx, files, snapshot...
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
        await ctx.send(embed=create_info_embed(f"Managing {user.name}", f"For {user.mention}"), view=view)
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
        st = "🟢" if v.get("status") == "running" and not v.get("suspended") else "🔴"
        cards.append(f"**{i}.** `{v['container_name']}` {st}\n`{v.get('config','Custom')}`")
    add_field(e, "Your VPS", "\n\n".join(cards)[:1024])
    e.set_footer(text="Ranisart VPS Manager • Made by Ranisart")
    await ctx.send(embed=e)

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
    cname = tv["container_name"]
    rp = tv.get("root_password", "")
    pa = tv.get("pinggy_address")
    emb = create_embed("🔑 SSH Access", f"`{cname}`", 0x00FF88)
    if pa and ":" in pa:
        th, tp = pa.split(":")
        add_field(emb, "Host", f"`{th}`", True)
        add_field(emb, "Port", f"`{tp}`", True)
        add_field(emb, "User", "`root`", True)
        add_field(emb, "Password", f"`{rp}`", False)
        add_field(emb, "Command", f"```ssh root@{th} -p {tp}```", False)
    else:
        add_field(emb, "Password", f"`{rp}`", False)
    emb.set_footer(text="Ranisart VPS Manager • Made by Ranisart")
    try:
        await ctx.author.send(embed=emb)
        await ctx.send(embed=create_success_embed("SSH Sent", "Check DMs!"))
    except discord.Forbidden:
        await ctx.send(embed=emb)

@bot.command(name="delete-vps")
@is_admin()
async def delete_vps(ctx, user: discord.Member, vps_number: int, *, reason: str = "No reason"):
    uid = str(user.id)
    if uid not in vps_data or vps_number < 1 or vps_number > len(vps_data[uid]):
        await ctx.send(embed=create_error_embed("Invalid", "VPS"))
        return
    v = vps_data[uid][vps_number - 1]
    cname = v["container_name"]
    try:
        await execute_lxc(cname, f"delete {cname} --force", node_id=v.get("node_id", 1))
    except Exception:
        pass
    del vps_data[uid][vps_number - 1]
    if not vps_data[uid]:
        del vps_data[uid]
    save_vps_data()
    log_audit(ctx.author.id, "delete-vps", cname, reason)
    await ctx.send(embed=create_success_embed("Deleted", f"`{cname}`\n**Reason:** {reason}"))

@bot.command(name="status")
@is_admin()
async def system_status(ctx):
    nodes = get_nodes()
    tv = sum(len(vl) for vl in vps_data.values())
    tu = len(vps_data)
    e = create_embed("📊 System Status", "Overview")
    add_field(e, "Bot", f"**Latency:** {round(bot.latency*1000)}ms\n**Version:** {BOT_VERSION}", True)
    add_field(e, "Tools", f"LXC: {'✅' if LXC_AVAILABLE else '❌'}\nDocker: {'✅' if DOCKER_AVAILABLE else '❌'}\nKVM: {'✅' if KVM_AVAILABLE else '❌'}", True)
    add_field(e, "Nodes", f"**Total:** {len(nodes)}", True)
    add_field(e, "Users & VPS", f"**Users:** {tu}\n**VPS:** {tv}", True)
    e.set_footer(text="Ranisart VPS Manager • Made by Ranisart")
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
    if not rows:
        add_field(e, "Logs", "None")
    else:
        add_field(e, "Recent", "\n".join(
            f"`{r['timestamp'][:16]}` <@{r['user_id']}> **{r['action']}** → `{r['target']}`" for r in rows[:20]
        ))
    await ctx.send(embed=e)

@bot.command(name="admin-add")
@is_main_admin()
async def admin_add(ctx, user: discord.Member):
    if str(ctx.author.id) not in PROMOTER_IDS:
        await ctx.send(embed=create_error_embed("Denied", "Only 1st/2nd Main Admin can add admins."))
        return
    uid = str(user.id)
    if uid in main_admin_ids or uid in admin_data.get("admins", []):
        await ctx.send(embed=create_error_embed("Admin", "Already Admin"))
        return
    admin_data["admins"].append(uid)
    save_admin_data()
    await ctx.send(embed=create_success_embed("Added", f"{user.mention} is now Admin."))

@bot.command(name="admin-remove")
@is_main_admin()
async def admin_remove(ctx, user: discord.Member):
    if str(ctx.author.id) not in PROMOTER_IDS:
        await ctx.send(embed=create_error_embed("Denied", "Only 1st/2nd Main Admin can remove admins."))
        return
    uid = str(user.id)
    if uid in main_admin_ids:
        await ctx.send(embed=create_error_embed("Denied", "Cannot remove Main Admin"))
        return
    if uid not in admin_data.get("admins", []):
        await ctx.send(embed=create_error_embed("Not Admin", "Not admin"))
        return
    admin_data["admins"].remove(uid)
    save_admin_data()
    await ctx.send(embed=create_success_embed("Removed", f"{user.mention} removed."))

@bot.command(name="add-admin")
@is_main_admin()
async def add_admin_id(ctx, user_id: str):
    if str(ctx.author.id) not in PROMOTER_IDS:
        await ctx.send(embed=create_error_embed("Denied", "Only 1st/2nd Main Admin can add Main Admins."))
        return
    if user_id in main_admin_ids:
        await ctx.send(embed=create_error_embed("Admin", "Already Main Admin"))
        return
    main_admin_ids.add(user_id)
    save_main_admins(main_admin_ids)
    await ctx.send(embed=create_success_embed("Main Admin Added", f"<@{user_id}>"))

# ============================================================
#  START
# ============================================================

if __name__ == "__main__":
    load_vps_data()
    load_admin_data()
    saved = load_main_admins()
    if saved:
        main_admin_ids.update(str(x) for x in saved)

    if not DISCORD_TOKEN:
        print("❌ DISCORD_TOKEN empty!")
        sys.exit(1)
    try:
        print(f"🚀 Starting {BOT_NAME} (Made by Ranisart)...")
        bot.run(DISCORD_TOKEN)
    except Exception as e:
        import traceback
        print(f"❌ ERROR: {type(e).__name__}: {e}")
        traceback.print_exc()
        sys.exit(1)
