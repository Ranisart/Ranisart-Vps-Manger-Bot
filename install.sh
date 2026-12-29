#!/usr/bin/env bash
# ============================================================
#  Ranisart VPS Manager — install.sh
#  Made By Ranisart
# ============================================================

set -u

RED='\033[0;31m'
GRN='\033[0;32m'
YEL='\033[1;33m'
BLU='\033[0;34m'
MAG='\033[0;35m'
CYN='\033[0;36m'
WHT='\033[1;37m'
NC='\033[0m'

RAINBOW=(196 202 208 214 220 226 190 154 118 82 46 47 48 49 50 51)

rainbow_line() {
    local text="$1"
    local len=${#text}
    local out=""
    for (( i=0; i<len; i++ )); do
        local c=${RAINBOW[$((i % ${#RAINBOW[@]}))]}
        out+="\033[38;5;${c}m${text:$i:1}"
    done
    echo -e "${out}${NC}"
}

log()  { echo -e "${CYN}[INFO]${NC} $*"; }
ok()   { echo -e "${GRN}[OK]${NC} $*"; }
warn() { echo -e "${YEL}[WARN]${NC} $*"; }
err()  { echo -e "${RED}[ERR]${NC} $*"; }
step() { echo -e "\n${BLU}===== $* =====${NC}"; }

ascii_banner() {
    rainbow_line '  ######      ###     ##   ##  ####  ##   ######     ###    ######   ######## '
    rainbow_line '  ##    ##   ## ##    ###  ##   ##   ###  ##    ##   ## ##   ##   ##     ##    '
    rainbow_line '  ##    ##  ##   ##   #### ##   ##   ## # ##    ##  ##   ##  ##   ##     ##    '
    rainbow_line '  #######  ##     ##  ## ####   ##   ######  ######  ##     ## ######      ##     '
    rainbow_line '  ##   ##  #########  ##  ###   ##   ##  ### ##   ##  ######### ##   ##     ##    '
    rainbow_line '  ##   ##  ##     ##  ##   ##   ##   ##   ## ##   ##  ##     ## ##    ##    ##    '
    rainbow_line '  ##   ##  ##     ##  ##   ##  ####  ##   ## ##   ##  ##     ## ##    ##    ##    '
    echo ""
    rainbow_line '                        ~ Made By Ranisart ~'
    echo ""
}

banner() {
    clear 2>/dev/null || true
    ascii_banner
    echo -e "${WHT}  ─────────────────────────────────────────────────────────────${NC}"
    echo -e "  ${CYN}Fully Automated LXC (Pure) + Docker VPS Discord Bot Installer${NC}"
    echo -e "  ${CYN}Ubuntu & Debian supported | No Snap Required${NC}"
    echo -e "  ${MAG}Made By Ranisart${NC}  |  ${BLU}https://github.com/Ranisart/Ranisart-Vps-Manger-Bot${NC}"
    echo -e "${WHT}  ─────────────────────────────────────────────────────────────${NC}\n"
}

check_root() {
    if [ "$(id -u)" != "0" ]; then
        err "Run as root: sudo bash $0"
        exit 1
    fi
}

detect_os() {
    if [ -f /etc/os-release ]; then
        . /etc/os-release
        OS=$ID
        VER=$VERSION_ID
    else
        err "Cannot detect OS"
        exit 1
    fi
    log "OS: $OS $VER"
}

apt_update() {
    step "APT Update"
    apt-get update -y
    ok "APT updated"
}

install_base_packages() {
    step "Base Packages"
    DEBIAN_FRONTEND=noninteractive apt-get install -y \
        curl wget unzip tar git ca-certificates gnupg lsb-release \
        iptables iproute2 bridge-utils \
        python3 python3-pip python3-venv \
        build-essential software-properties-common
    ok "Base packages installed"
}

install_python_packages() {
    step "Python Packages"
    python3 -m pip install --break-system-packages --upgrade pip 2>/dev/null || \
        python3 -m pip install --upgrade pip 2>/dev/null || true
    python3 -m pip install --break-system-packages discord.py requests 2>/dev/null || \
        python3 -m pip install discord.py requests
    ok "discord.py + requests installed"
}

install_lxc() {
    step "LXC (Pure — no snap)"
    if command -v lxc-create >/dev/null 2>&1; then
        ok "LXC already installed"
        return 0
    fi
    DEBIAN_FRONTEND=noninteractive apt-get install -y \
        lxc lxc-templates lxc-utils \
        bridge-utils debootstrap libcap2-bin \
        dnsmasq-base uidmap 2>&1 | tee /tmp/lxc_install.log
    if ! command -v lxc-create >/dev/null 2>&1; then
        err "LXC install failed. Check /tmp/lxc_install.log"
        return 1
    fi
    ok "LXC installed"

    if [ ! -f /etc/default/lxc-net ] || ! grep -q "USE_LXC_BRIDGE=\"true\"" /etc/default/lxc-net; then
        cat > /etc/default/lxc-net <<EOF
USE_LXC_BRIDGE="true"
LXC_BRIDGE="lxcbr0"
LXC_ADDR="10.0.3.1"
LXC_NETMASK="255.255.255.0"
LXC_NETWORK="10.0.3.0/24"
LXC_DHCP_RANGE="10.0.3.2,10.0.3.254"
LXC_DHCP_MAX="253"
LXC_DHCP_CONFILE=""
LXC_DOMAIN=""
EOF
    fi
    systemctl enable lxc-net 2>/dev/null || true
    systemctl start lxc-net 2>/dev/null || systemctl restart lxc-net 2>/dev/null || true
    ok "LXC bridge configured"

    sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true
    if ! grep -q "net.ipv4.ip_forward=1" /etc/sysctl.conf 2>/dev/null; then
        echo "net.ipv4.ip_forward=1" >> /etc/sysctl.conf
    fi
    ok "IP forwarding enabled"

    if [ -f /etc/lxc/default.conf ]; then
        if ! grep -q "lxc.net.0.type" /etc/lxc/default.conf; then
            cat >> /etc/lxc/default.conf <<EOF
lxc.net.0.type = veth
lxc.net.0.link = lxcbr0
lxc.net.0.flags = up
lxc.net.0.hwaddr = 00:16:3e:xx:xx:xx
EOF
        fi
    fi
    ok "LXC ready"
    return 0
}

install_lxd() {
    step "LXD (snap — optional)"
    if command -v lxc >/dev/null 2>&1 && lxc version >/dev/null 2>&1; then
        ok "LXD already installed & reachable"
        return 0
    fi
    if ! command -v snap >/dev/null 2>&1; then
        DEBIAN_FRONTEND=noninteractive apt-get install -y snapd 2>&1 | tee /tmp/snapd_install.log || {
            warn "snapd install failed — skipping LXD"
            return 1
        }
        for i in $(seq 1 30); do
            if snap wait system seed.loaded 2>/dev/null; then break; fi
            sleep 2
        done
    fi
    snap install lxd 2>&1 | tee /tmp/lxd_install.log || {
        warn "LXD snap install failed — using pure LXC only"
        return 1
    }
    for i in $(seq 1 15); do
        if lxc version >/dev/null 2>&1; then break; fi
        sleep 2
    done
    if ! lxc profile list >/dev/null 2>&1; then
        lxd init --minimal 2>&1 | tee /tmp/lxd_init.log || true
    fi
    if lxc version >/dev/null 2>&1; then
        ok "LXD installed & reachable"
        return 0
    else
        warn "LXD installed but not reachable"
        return 1
    fi
}

install_docker() {
    step "Docker"
    if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
        ok "Docker already installed & running"
        return 0
    fi
    if command -v docker >/dev/null 2>&1; then
        warn "Docker CLI present but daemon not running, starting..."
        systemctl start docker 2>/dev/null || true
        systemctl enable docker 2>/dev/null || true
        sleep 3
        if docker info >/dev/null 2>&1; then
            ok "Docker started"
            return 0
        fi
    fi
    log "Installing Docker via official repo..."
    install -m 0755 -d /etc/apt/keyrings
    if [ ! -f /etc/apt/keyrings/docker.gpg ]; then
        curl -fsSL https://download.docker.com/linux/$OS/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg 2>/dev/null || true
        chmod a+r /etc/apt/keyrings/docker.gpg
    fi
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/$OS $(lsb_release -cs) stable" \
        > /etc/apt/sources.list.d/docker.list 2>/dev/null || true
    apt-get update -y
    if DEBIAN_FRONTEND=noninteractive apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin 2>&1 | tee /tmp/docker_install.log; then
        ok "Docker installed (official repo)"
    else
        warn "Official repo failed, trying distro docker.io..."
        DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io docker-compose-plugin 2>&1 | tee /tmp/docker_install.log
    fi
    systemctl enable --now docker 2>/dev/null || true
    sleep 3
    REAL_USER="${SUDO_USER:-$USER}"
    if [ "$REAL_USER" != "root" ]; then
        usermod -aG docker "$REAL_USER" 2>/dev/null || true
    fi
    if docker info >/dev/null 2>&1; then
        ok "Docker installed & running"
        return 0
    else
        err "Docker installed but not running"
        return 1
    fi
}

install_kvm() {
    step "KVM (optional)"
    if command -v virsh >/dev/null 2>&1 && command -v virt-install >/dev/null 2>&1; then
        ok "KVM already installed"
        return 0
    fi
    if ! grep -E -q '(vmx|svm)' /proc/cpuinfo 2>/dev/null; then
        warn "CPU virtualization not detected (vmx/svm). KVM may not work."
    fi
    DEBIAN_FRONTEND=noninteractive apt-get install -y \
        qemu-kvm libvirt-daemon-system libvirt-clients \
        bridge-utils virtinst qemu-utils \
        cloud-image-utils genisoimage 2>&1 | tee /tmp/kvm_install.log
    if ! command -v virt-install >/dev/null 2>&1; then
        warn "KVM install failed (some packages missing). KVM disabled."
        return 1
    fi
    systemctl enable --now libvirtd 2>/dev/null || true
    REAL_USER="${SUDO_USER:-$USER}"
    if [ "$REAL_USER" != "root" ]; then
        usermod -aG libvirt "$REAL_USER" 2>/dev/null || true
        usermod -aG kvm "$REAL_USER" 2>/dev/null || true
    fi
    virsh net-list --all 2>/dev/null | grep -q "default" && \
        virsh net-start default 2>/dev/null || true
    virsh net-autostart default 2>/dev/null || true
    ok "KVM installed"
    return 0
}

setup_iptables_persist() {
    step "iptables persistence"
    echo iptables-persistent iptables-persistent/autosave_v4 boolean true | debconf-set-selections
    echo iptables-persistent iptables-persistent/autosave_v6 boolean true | debconf-set-selections
    DEBIAN_FRONTEND=noninteractive apt-get install -y iptables-persistent netfilter-persistent 2>&1 | tee /tmp/iptables_persist.log || true
    mkdir -p /etc/iptables
    iptables-save > /etc/iptables/rules.v4 2>/dev/null || true
    ok "iptables persistence configured"
}

verify_all() {
    step "Verification"
    echo ""
    echo -n "  Python:     "; python3 --version 2>/dev/null || echo "MISSING"
    echo -n "  discord.py: "; python3 -c "import discord; print(discord.__version__)" 2>/dev/null || echo "MISSING"
    echo -n "  requests:   "; python3 -c "import requests; print(requests.__version__)" 2>/dev/null || echo "MISSING"
    echo -n "  Pure LXC:   "
    if command -v lxc-create >/dev/null 2>&1; then echo "✅ READY (lxc-create)"; else echo "❌ NOT INSTALLED"; fi
    echo -n "  LXD CLI:    "
    if command -v lxc >/dev/null 2>&1 && lxc version >/dev/null 2>&1; then echo "✅ READY"; else echo "❌ NOT INSTALLED"; fi
    echo -n "  Docker:     "
    if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then echo "✅ READY"; else echo "❌ NOT READY"; fi
    echo -n "  KVM:        "
    if command -v virsh >/dev/null 2>&1 && command -v virt-install >/dev/null 2>&1; then echo "✅ READY"; else echo "❌ NOT INSTALLED"; fi
    echo -n "  iptables:   "; command -v iptables >/dev/null 2>&1 && echo "✅" || echo "❌"
    echo -n "  IP forward: "; [ "$(cat /proc/sys/net/ipv4/ip_forward 2>/dev/null)" = "1" ] && echo "✅" || echo "❌"
    echo ""
}

prompt_config() {
    step "Bot Configuration"

    if [ -z "${DISCORD_TOKEN:-}" ]; then
        echo -e "${YEL}Enter your Discord Bot Token (leave blank to skip):${NC}"
        read -r -p "  DISCORD_TOKEN: " DISCORD_TOKEN
    else
        log "DISCORD_TOKEN set via environment"
    fi

    if [ -z "${MAIN_ADMIN_ID:-}" ]; then
        echo -e "${YEL}Enter SECOND Main Admin user ID (optional):${NC}"
        read -r -p "  MAIN_ADMIN_ID: " MAIN_ADMIN_ID
    else
        log "MAIN_ADMIN_ID set via environment"
    fi

    if [ -z "${BOT_PREFIX:-}" ]; then
        echo -e "${YEL}Enter Bot Prefix (default: !):${NC}"
        read -r -p "  BOT_PREFIX [!]: " BOT_PREFIX
        BOT_PREFIX="${BOT_PREFIX:-!}"
    else
        log "BOT_PREFIX set via environment: $BOT_PREFIX"
    fi

    export DISCORD_TOKEN MAIN_ADMIN_ID BOT_PREFIX
    echo ""
    ok "Configuration captured"
    echo "  DISCORD_TOKEN: $( [ -n "$DISCORD_TOKEN" ] && echo "SET (${#DISCORD_TOKEN} chars)" || echo "NOT SET" )"
    echo "  MAIN_ADMIN_ID: ${MAIN_ADMIN_ID:-<not set>}"
    echo "  BOT_PREFIX:    ${BOT_PREFIX}"
    echo ""
}

create_systemd_service() {
    step "Systemd Service"
    if [ -z "${DISCORD_TOKEN:-}" ]; then
        warn "DISCORD_TOKEN not set — skipping systemd service"
        return 0
    fi
    BOT_DIR="$(pwd)"
    cat > /etc/systemd/system/ranisart-vps-bot.service <<EOF
[Unit]
Description=Ranisart VPS Manager Bot
After=network.target docker.service lxc-net.service
Wants=docker.service lxc-net.service

[Service]
Type=simple
User=root
WorkingDirectory=$BOT_DIR
Environment="DISCORD_TOKEN=$DISCORD_TOKEN"
Environment="MAIN_ADMIN_ID=${MAIN_ADMIN_ID:-}"
Environment="BOT_PREFIX=${BOT_PREFIX:-!}"
Environment="RANISART_AUTO_SETUP=0"
ExecStart=$(command -v python3) $BOT_DIR/bot.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload
    systemctl enable ranisart-vps-bot.service 2>/dev/null || true
    ok "Systemd service created: ranisart-vps-bot.service"
    echo ""
    echo "  Start:   systemctl start ranisart-vps-bot"
    echo "  Status:  systemctl status ranisart-vps-bot"
    echo "  Logs:    journalctl -u ranisart-vps-bot -f"
    echo "  Stop:    systemctl stop ranisart-vps-bot"
}

main() {
    banner
    check_root
    detect_os
    apt_update
    install_base_packages
    install_python_packages

    LXC_OK=0
    LXD_OK=0
    DOCKER_OK=0
    KVM_OK=0

    if install_lxc; then LXC_OK=1; fi
    if install_lxd; then LXD_OK=1; fi
    if install_docker; then DOCKER_OK=1; fi
    if install_kvm; then KVM_OK=1; fi

    setup_iptables_persist

    if [ "$LXC_OK" = "0" ] && [ "$DOCKER_OK" = "0" ] && [ "$KVM_OK" = "0" ]; then
        warn "No backend available! Bot will start but VPS creation will fail."
    fi

    prompt_config
    verify_all
    create_systemd_service

    echo "============================================================"
    echo "  INSTALL COMPLETE"
    echo "============================================================"
    echo ""
    echo "  Pure LXC: $([ "$LXC_OK" = "1" ] && echo "✅" || echo "❌")"
    echo "  LXD snap: $([ "$LXD_OK" = "1" ] && echo "✅" || echo "❌")"
    echo "  Docker:   $([ "$DOCKER_OK" = "1" ] && echo "✅" || echo "❌")"
    echo "  KVM:      $([ "$KVM_OK" = "1" ] && echo "✅" || echo "❌")"
    echo "  Prefix:   ${BOT_PREFIX:-!}"
    echo ""
    if [ -n "${DISCORD_TOKEN:-}" ]; then
        echo "  Start bot:"
        echo "     systemctl start ranisart-vps-bot"
        echo "     systemctl status ranisart-vps-bot"
        echo "     journalctl -u ranisart-vps-bot -f"
    else
        echo "  Run manually:"
        echo "     export DISCORD_TOKEN='your_token'"
        echo "     export BOT_PREFIX='!'"
        echo "     python3 bot.py"
    fi
    echo ""
    echo "============================================================"
}

main
