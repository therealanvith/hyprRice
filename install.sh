#!/usr/bin/env bash
# hyprRice installer for CachyOS (also works on any Arch-based distro)
# Usage: ./install.sh            -> install packages + deploy dotfiles
#        ./install.sh --no-pkgs  -> only deploy dotfiles
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKUP_DIR="$HOME/.dotfiles-backup/$(date +%Y%m%d_%H%M%S)"
INSTALL_PKGS=1
[[ "${1:-}" == "--no-pkgs" ]] && INSTALL_PKGS=0

c() { printf '\e[1;35m==>\e[0m %s\n' "$*"; }
w() { printf '\e[1;33m[!]\e[0m %s\n' "$*"; }

[[ $EUID -eq 0 ]] && { echo "Run as your normal user, not root."; exit 1; }

# ---------------------------------------------------------------- packages
PKGS=(
  # core hyprland
  hyprland hyprlock xdg-desktop-portal-hyprland xdg-desktop-portal-gtk
  polkit-kde-agent qt5-wayland qt6-wayland
  # bar / launcher / notifications / logout / wallpaper
  waybar rofi dunst wlogout awww
  # terminal
  kitty
  # audio
  pipewire pipewire-pulse pipewire-alsa wireplumber pavucontrol playerctl easyeffects
  # network / bluetooth
  networkmanager network-manager-applet bluez bluez-utils blueman
  # screenshot (snipper.sh) + clipboard + notifications
  grim slurp wl-clipboard zenity libnotify
  # Fn-key helpers
  brightnessctl wdisplays gnome-calculator
  # theming
  breeze breeze-gtk breeze-icons papirus-icon-theme xsettingsd
  # fonts
  ttf-jetbrains-mono-nerd noto-fonts noto-fonts-emoji
  # misc apps used by the rice
  mpv nautilus
)

pick_aur_helper() {
  if ! command -v yay &>/dev/null; then
    c "yay not found, installing it..." >&2
    # CachyOS ships yay in its own repos; fall back to building yay-bin from the AUR
    if ! sudo pacman -S --needed --noconfirm yay >&2; then
      sudo pacman -S --needed --noconfirm base-devel git >&2
      local tmp; tmp=$(mktemp -d)
      git clone --depth 1 https://aur.archlinux.org/yay-bin.git "$tmp/yay-bin" >&2
      (cd "$tmp/yay-bin" && makepkg -si --noconfirm >&2)
      rm -rf "$tmp"
    fi
  fi
  echo yay
}

if (( INSTALL_PKGS )); then
  c "Updating system"
  sudo pacman -Syu --noconfirm
  HELPER=$(pick_aur_helper)
  c "Installing packages with $HELPER (repo + AUR)"
  # install one-by-one fallback so a single missing package doesn't kill the run
  if ! "$HELPER" -S --needed --noconfirm "${PKGS[@]}"; then
    w "Bulk install failed, retrying packages individually"
    FAILED=()
    for p in "${PKGS[@]}"; do
      "$HELPER" -S --needed --noconfirm "$p" || FAILED+=("$p")
    done
    if (( ${#FAILED[@]} )); then w "Could not install: ${FAILED[*]}"; fi
  fi

  c "Enabling services"
  sudo systemctl enable --now NetworkManager.service || true
  sudo systemctl enable --now bluetooth.service || true
  systemctl --user enable --now pipewire pipewire-pulse wireplumber 2>/dev/null || true
fi

# ---------------------------------------------------------------- dotfiles
backup_and_link() {   # $1 = source in repo, $2 = destination
  local src="$1" dst="$2"
  if [[ -e "$dst" || -L "$dst" ]]; then
    mkdir -p "$BACKUP_DIR/$(dirname "${dst#$HOME/}")"
    mv "$dst" "$BACKUP_DIR/${dst#$HOME/}"
  fi
  mkdir -p "$(dirname "$dst")"
  cp -r "$src" "$dst"
}

c "Deploying configs (existing ones backed up to $BACKUP_DIR)"
for d in "$REPO_DIR"/config/*; do
  backup_and_link "$d" "$HOME/.config/$(basename "$d")"
done
for f in "$REPO_DIR"/home/.[!.]*; do
  backup_and_link "$f" "$HOME/$(basename "$f")"
done
mkdir -p "$HOME/.local/bin"
for f in "$REPO_DIR"/local/bin/*; do
  backup_and_link "$f" "$HOME/.local/bin/$(basename "$f")"
done
mkdir -p "$HOME/wallpapers" "$HOME/Pictures/Screenshots"
cp -n "$REPO_DIR"/wallpapers/* "$HOME/wallpapers/" 2>/dev/null || true

chmod +x "$HOME/.local/bin/"*.sh "$HOME/.config/waybar/"*.sh

# waybar's network module is pinned to an interface; fix it for this machine
WIFI_IF=$(basename "$(dirname "$(ls -d /sys/class/net/*/wireless 2>/dev/null | head -1)")" 2>/dev/null || true)
if [[ -n "$WIFI_IF" && "$WIFI_IF" != "." && "$WIFI_IF" != "wlan0" ]]; then
  c "Setting waybar wifi interface to $WIFI_IF"
  sed -i "s/\"interface\": \"wlan0\"/\"interface\": \"$WIFI_IF\"/" "$HOME/.config/waybar/config"
fi

fc-cache -f >/dev/null 2>&1 || true

c "Done! Log out and pick 'Hyprland' in your display manager (SDDM on CachyOS)."
if [[ -d "$BACKUP_DIR" ]]; then c "Old configs saved in $BACKUP_DIR"; fi
