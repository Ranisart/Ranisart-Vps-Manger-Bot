#!/bin/bash
# ============================================================
#  Ranisart VPS Manager — Installer
#  Sets up LXC/LXD, Python deps, systemd service, and prefix
# ============================================================

set -e

RED='\033[0;31m'; GRN='\033[0;32m'; YEL='\033[1;33m'; BLU='\033[0;34m'
MAG='\033[0;35m'; CYN='\033[0;36m'; WHT='\033[1;37m'; NC='\033[0m'

rainbow_line() {
    local text="$1"
    local colors=("$RED" "$YEL" "$GRN" "$CYN" "$BLU" "$MAG")
    local i=0
    for (( j=0; j<${#text}; j++ )); do
        printf '%b%s%b' "${colors[$((i % 6))]}" "${text:$j:1}" "$NC"
        i=$((i+1))
    done
    echo ""
}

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
    clear
    ascii_banner
    echo -e "${WHT}  ─────────────────────────────────────────────────────────────${NC}"
    echo -e "  ${CYN}Fully Automated LXC/LXD VPS Discord Bot Installer${NC}"
    echo -e "  ${CYN}Ubuntu & Debian supported | No Snap Required${NC}"
    echo -e "  ${MAG}Made By Ranisart${NC}  |  ${BLU}https://github.com/Ranisart/Ranisart-Vps-Manger-Bot${NC}"
    echo -e "${WHT}  ─────────────────────────────────────────────────────────────${NC}\n"
}

step() { echo -e "${GRN}[+]${NC} $1"; }
warn() { echo -e "${YEL}[!]${NC} $1"; }
err()  { echo -e "${RED}[x]${NC} $1"; }

need_root() {
    if [ "$EUID" -ne 0 ]; then
        err "Please run this script as root (sudo ./install.sh)"
        exit 1
    fi
}

fix_dns() {
    step "Fixing DNS..."
    chattr -i /etc/resolv.conf 2>/dev/null || true
    printf "nameserver 8.8.8.8\nnameserver 1.1.1.1\nnameserver 8.8.4.4\n" > /etc/resolv.conf
}

choose_os() {
    echo -e "${WHT}Select your OS:${NC}"
    echo -e "  ${YEL}1)${NC} Ubuntu"
    echo -e "  ${YEL}2)${NC} Debian"
    read -rp "$(echo -e "${CYN}Enter choice [1-2]: ${NC}")" OS_CHOICE
}

install_lxd_ubuntu() {
    step "Updating system (Ubuntu)..."
    apt update && apt upgrade -y

    step "Installing LXC + LXD via apt (no snap)..."
    apt install -y lxc lxc-utils lxd lxd-client bridge-utils uidmap

    step "Initializing LXD..."
    lxd init --auto || true
    usermod -aG lxd "${SUDO_USER:-$USER}" || true
}

install_lxd_debian() {
    step "Updating system (Debian)..."
    apt update && apt upgrade -y

    step "Installing LXC + LXD via apt (no snap)..."
    apt install -y lxc lxc-utils lxd lxd-client bridge-utils uidmap

    step "Initializing LXD..."
    lxd init --auto || true
    usermod -aG lxd "${SUDO_USER:-$USER}" || true
}

install_python_stack() {
    step "Installing Python 3 / pip..."
    apt install -y python3-pip python3-venv

    step "Allowing pip to break system packages (PEP 668 override)..."
    mkdir -p ~/.config/pip
    echo -e "[global]\nbreak-system-packages = true" > ~/.config/pip/pip.conf

    step "Installing Python dependencies (discord.py, requests)..."
    pip3 install -U discord.py requests
}

deploy_bot() {
    step "Deploying bot.py to /root ..."
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    if [ -f "$SCRIPT_DIR/bot.py" ]; then
        cp "$SCRIPT_DIR/bot.py" /root/bot.py
    else
        err "bot.py not found next to install.sh. Place it in the same folder and re-run."
        exit 1
    fi
}

configure_env() {
    echo -e "\n${WHT}────────── Bot Configuration ──────────${NC}"
    read -rp "$(echo -e "${CYN}Enter your Discord Bot Token: ${NC}")" DISCORD_TOKEN
    read -rp "$(echo -e "${CYN}Enter Main Admin Discord ID: ${NC}")" MAIN_ADMIN_ID

    if [ -z "$DISCORD_TOKEN" ]; then
        err "Bot Token cannot be empty."
        exit 1
    fi
    if [ -z "$MAIN_ADMIN_ID" ]; then
        warn "Main Admin ID empty — only 1st Main Admin (1422824826963492957) will be active."
    fi
}

configure_prefix() {
    echo -e "\n${WHT}────────── Bot Prefix ──────────${NC}"
    echo -e "${CYN}Choose the command prefix for your bot:${NC}"
    echo -e "  ${YEL}1)${NC} ! (default)"
    echo -e "  ${YEL}2)${NC} ?"
    echo -e "  ${YEL}3)${NC} ."
    echo -e "  ${YEL}4)${NC} Custom"
    read -rp "$(echo -e "${CYN}Enter choice [1-4, default 1]: ${NC}")" PREFIX_CHOICE

    case "$PREFIX_CHOICE" in
        2) PREFIX="?" ;;
        3) PREFIX="." ;;
        4)
            read -rp "$(echo -e "${CYN}Enter custom prefix (1-5 chars, no spaces): ${NC}")" CUSTOM_PREFIX
            if [ -z "$CUSTOM_PREFIX" ] || [ ${#CUSTOM_PREFIX} -gt 5 ] || [[ "$CUSTOM_PREFIX" == *" "* ]]; then
                warn "Invalid prefix — using default '!'"
                PREFIX="!"
            else
                PREFIX="$CUSTOM_PREFIX"
            fi
            ;;
        *) PREFIX="!" ;;
    esac
    step "Using prefix: ${PREFIX}"
}

create_service() {
    step "Creating systemd service..."
    cat > /etc/systemd/system/bot.service <<EOF
[Unit]
Description=Ranisart Vps Manager Bot
After=network.target

[Service]
User=root
WorkingDirectory=/root
ExecStart=/usr/bin/python3 /root/bot.py
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1
Environment=DISCORD_TOKEN=${DISCORD_TOKEN}
Environment=MAIN_ADMIN_ID=${MAIN_ADMIN_ID}
Environment="BOT_NAME=Ranisart Vps Manager"
Environment="PREFIX=${PREFIX}"

[Install]
WantedBy=multi-user.target
EOF

    step "Reloading systemd daemon..."
    systemctl daemon-reload

    step "Resetting failure state (if any)..."
    systemctl reset-failed bot 2>/dev/null || true

    step "Starting bot service..."
    systemctl restart bot

    step "Enabling bot service on boot..."
    systemctl enable bot
}

final_message() {
    echo -e "\n${WHT}────────────────────────────────────────${NC}"
    echo -e "${GRN}  Installation complete!${NC}"
    echo -e "${WHT}────────────────────────────────────────${NC}"
    echo -e "  ${CYN}Service name:${NC} bot.service"
    echo -e "  ${CYN}Status:${NC}       systemctl status bot"
    echo -e "  ${CYN}Logs:${NC}         journalctl -u bot -f"
    echo -e "  ${CYN}Restart:${NC}      systemctl restart bot"
    echo -e "  ${CYN}Prefix:${NC}       ${PREFIX}"
    echo -e "${WHT}────────────────────────────────────────${NC}\n"
}

main() {
    banner
    need_root
    fix_dns
    choose_os

    case "$OS_CHOICE" in
        1) install_lxd_ubuntu ;;
        2) install_lxd_debian ;;
        *) err "Invalid choice. Exiting."; exit 1 ;;
    esac

    install_python_stack
    deploy_bot
    configure_env
    configure_prefix
    create_service
    final_message
}

main "$@"
