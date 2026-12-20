# ============================================================
#  Ranisart VPS Manager — Made by Ranisart
#  PART 1: Config, Events, Help, Basic, SSH, Files, Snapshots,
#          Bandwidth, Firewall, Reallocate, Reinstall View
# ============================================================

import asyncio
import os
import sys
import time
import json
import logging
import requests
from datetime import datetime

import discord
from discord.ext import commands

# ===================== CONFIG / CONSTANTS =====================
# 👇 Agar config.py / utils.py mein defined hain to import karo:
#    from config import *
#    from utils import *

BOT_NAME = "Ranisart VPS Manager"
BOT_VERSION = "1.0"
PREFIX = "!"

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "")
main_admin_ids = set()
DEFAULT_STORAGE_POOL = "default"

UPLOAD_DIR = "/tmp/ranisart_uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

LXC_AVAILABLE = True
DOCKER_AVAILABLE = True
KVM_AVAILABLE = True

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

# ===================== BOT SETUP =====================
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix=PREFIX, intents=intents, help_command=None)

# ===================== GLOBAL DATA =====================
vps_data = {}
admin_data = {"admins": []}

# ============================================================
#  PART 1 — EVENTS + GENERAL COMMANDS
# ============================================================

@bot.event
async def on_ready():
    logger.info(f"{bot.user} connected!")
    logger.info(f"Prefix: {PREFIX}")
    await bot.change_presence(
        activity=discord.Activity(
            type=discord.ActivityType.watching,
            name="Ranisart VPS Manager | Made by Ranisart"
        )
    )
    logger.info(f"{BOT_NAME} ready! Main Admins: {', '.join(main_admin_ids)}")
    logger.info(f"Tools: LXC={LXC_AVAILABLE}, Docker={DOCKER_AVAILABLE}, KVM={KVM_AVAILABLE}")
    if not LXC_AVAILABLE:
        logger.warning("⚠️ LXC not installed — LXC VPS commands will show a friendly error.")
    if not DOCKER_AVAILABLE:
        logger.warning("⚠️ Docker not installed — Docker features disabled.")
    if not KVM_AVAILABLE:
        logger.warning("⚠️ KVM/libvirt not installed — KVM features disabled.")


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
            await ctx.send(embed=create_error_embed("KVM Not Installed", "KVM/libvirt is not installed. Install: `apt install qemu-kvm libvirt-daemon-system virtinst`"))
        elif "docker is not installed" in err_str:
            await ctx.send(embed=create_error_embed("Docker Not Installed", "Docker is not installed. Install: `apt install docker.io`"))
        else:
            logger.error(f"Command error: {error}")
            await ctx.send(embed=create_error_embed("System Error", "Unexpected error."))


# ===================== HELP =====================
@bot.command(name="help")
async def help_command(ctx, *, command: str = None):
    uid = str(ctx.author.id)
    is_admin_user = uid in main_admin_ids or uid in admin_data.get("admins", [])
    is_main = uid in main_admin_ids
    if command:
        cmd = bot.get_command(command.lower())
        if not cmd:
            await ctx.send(embed=create_error_embed("Command Not Found", f"`{command}` not found."))
            return
        e = create_info_embed(f"Help: {PREFIX}{cmd.name}", cmd.help or "No description.")
        add_field(e, "Usage", f"`{PREFIX}{cmd.name} {cmd.signature}`".strip())
        await ctx.send(embed=e)
        return
    e = create_embed("📖 Help Menu", f"Prefix: `{PREFIX}` • **Ranisart VPS Manager** • Made by Ranisart")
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
                  f"`{PREFIX}assign-public <vps#>` `{PREFIX}remove-public <vps#>`\n"
                  f"`{PREFIX}reallocate <vps#> <node_id>`\n"
                  f"`{PREFIX}vps-list` `{PREFIX}list-all` `{PREFIX}status` `{PREFIX}status-summary`\n"
                  f"`{PREFIX}lxc-list` `{PREFIX}set-prefix <new>` `{PREFIX}audit-log`\n"
                  f"`{PREFIX}ports-add-user` `{PREFIX}ports-remove-user` `{PREFIX}ports-revoke`\n"
                  f"`{PREFIX}admin-add @user` `{PREFIX}admin-remove @user`")
    if is_main:
        add_field(e, "👑 Main Admin", f"`{PREFIX}add-admin <user_id>`")
    e.set_footer(text="Ranisart VPS Manager • Made by Ranisart")
    await ctx.send(embed=e)


# ===================== BASIC =====================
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
    if not new_prefix or len(new_prefix) > 5:
        await ctx.send(embed=create_error_embed("Invalid", "1-5 chars."))
        return
    if " " in new_prefix:
        await ctx.send(embed=create_error_embed("Invalid", "No spaces."))
        return
    old = PREFIX
    PREFIX = new_prefix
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


# ===================== SSH / SSHX =====================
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
    if tv.get("suspended", False) and not is_admin_user:
        await ctx.send(embed=create_error_embed("Suspended", "Contact admin."))
        return
    cname = tv["container_name"]
    rp = tv.get("root_password", "")
    pa = tv.get("pinggy_address")
    pub = tv.get("public_ip", "")
    emb = create_embed("🔑 SSH Access", f"`{cname}`", 0x00FF88)
    if pa:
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
    emb.set_footer(text="Ranisart VPS Manager • Made by Ranisart")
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
    if tv.get("suspended", False) and not is_admin_user:
        await ctx.send(embed=create_error_embed("Suspended", "Contact admin."))
        return
    cname = tv["container_name"]
    nid = tv.get("node_id", 1)
    if not LXC_AVAILABLE:
        await ctx.send(embed=create_error_embed("LXC Not Installed", "LXC is not installed. Install: `apt install lxc`"))
        return
    sm = await ctx.send(embed=create_info_embed("🖥️ SSHX", f"Setting up for `{cname}`..."))
    try:
        url = await establish_sshx(cname, nid)
        if not url:
            await sm.edit(embed=create_error_embed("Failed", "Could not get URL."))
            return
        emb = create_embed("🖥️ SSHX Web Terminal", f"`{cname}` ready", 0x00FF88)
        add_field(emb, "Open in Browser", f"{url}", False)
        add_field(emb, "VPS", f"`{cname}`", True)
        emb.set_footer(text="Ranisart VPS Manager • Made by Ranisart")
        try:
            await ctx.author.send(embed=emb)
            await sm.edit(embed=create_success_embed("SSHX Ready", "Check DMs!"))
        except discord.Forbidden:
            await sm.edit(embed=emb)
    except Exception as e:
        await sm.edit(embed=create_error_embed("SSHX Error", str(e)))


# ===================== FILES =====================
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
        msg = await bot.wait_for(
            "message",
            check=lambda m: m.author == ctx.author and m.channel == ctx.channel and m.attachments,
            timeout=120
        )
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
            ok, res = await upload_file_to_vps(
                v["container_name"], v.get("node_id", 1),
                local_path, os.path.join(remote_path, att.filename)
            )
            if ok:
                await ctx.send(embed=create_success_embed("Uploaded", f"`{att.filename}` → `{remote_path}`"))
                if is_zip_file(att.filename):
                    ok2, res2 = await extract_archive_in_vps(
                        v["container_name"], v.get("node_id", 1),
                        os.path.join(remote_path, att.filename), remote_path
                    )
                    if ok2:
                        await ctx.send(embed=create_success_embed("Extracted", res2))
            else:
                await ctx.send(embed=create_error_embed("Upload Failed", res))
            try:
                os.remove(local_path)
            except Exception:
                pass
        except Exception as ex:
            await ctx.send(embed
