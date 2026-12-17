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
  hyprland hyprlock hypridle xdg-desktop-portal-hyprland xdg-desktop-portal-gtk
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
  grim slurp swappy wl-clipboard cliphist libnotify
  # night light / power modes
  hyprsunset power-profiles-daemon
  # album art + correct song info for Brave in the music block (needs the
  # "Plasma Integration" browser extension too; link printed at the end)
  plasma-browser-integration
  # Fn-key helpers
  brightnessctl wdisplays gnome-calculator
  # theming
  breeze breeze-gtk breeze-icons papirus-icon-theme xsettingsd
  # fonts
  ttf-jetbrains-mono-nerd noto-fonts noto-fonts-emoji
  # waybar media module (pixel-exact scrolling)
  python-gobject
  # misc apps used by the rice
  mpv nautilus
  # desktop widgets (Mond clock, dock, now playing, stats) + wallpaper colours
  eww matugen jq imagemagick
  # weather location for the greeting (Wi-Fi / phone GPS / IP via GeoClue)
  geoclue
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
  # plasma-browser-integration pulls in KDE Plasma; keep its "Plasma" entry off
  # the login screen (pacman never extracts the file, so updates won't bring it back)
  if ! grep -q '^NoExtract *= *usr/share/wayland-sessions/plasma.desktop' /etc/pacman.conf; then
    c "Hiding the Plasma session from the login screen"
    sudo sed -i '/^\[options\]/a NoExtract = usr/share/wayland-sessions/plasma.desktop' /etc/pacman.conf
  fi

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

  sudo rm -f /usr/share/wayland-sessions/plasma.desktop   # in case it was installed earlier

  # let the desktop weather (~/.config/eww/scripts/weather.py) ask GeoClue for the location
  sudo install -Dm644 "$REPO_DIR/system/geoclue/90-hyprrice.conf" /etc/geoclue/conf.d/90-hyprrice.conf

  c "Enabling services"
  sudo systemctl enable --now NetworkManager.service || true
  sudo systemctl enable --now bluetooth.service || true
  sudo systemctl enable --now power-profiles-daemon.service || true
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

# Everything below is Hyprland-only. Niri (and its waybar/kitty/GTK/fish setup)
# is never touched: shared apps get their configs from ~/.config/hyprrice and
# Hyprland points them there (see the hl.env lines in hyprland.lua).
c "Deploying configs (anything replaced is backed up to $BACKUP_DIR)"
backup_and_link "$REPO_DIR/config/hypr" "$HOME/.config/hypr"
backup_and_link "$REPO_DIR/hyprrice" "$HOME/.config/hyprrice"
backup_and_link "$REPO_DIR/themes/hyprRice" "$HOME/.local/share/themes/hyprRice"
# Qt colour scheme: a new file only, picked in qt5ct/qt6ct if you want it
for q in qt5ct qt6ct; do
  mkdir -p "$HOME/.config/$q/colors"
  cp -n "$REPO_DIR/config/$q/colors/"* "$HOME/.config/$q/colors/" 2>/dev/null || true
done
# swappy (screenshot editor) settings: only if you don't have your own
if [[ ! -e "$HOME/.config/swappy/config" ]]; then
  mkdir -p "$HOME/.config/swappy"
  cp "$REPO_DIR/config/swappy/config" "$HOME/.config/swappy/config"
fi
# EasyEffects preset: only if you don't have one yet
if [[ ! -e "$HOME/.config/easyeffects" ]]; then
  mkdir -p "$HOME/.config/easyeffects"
  cp -r "$REPO_DIR/config/easyeffects/"* "$HOME/.config/easyeffects/"
fi
# bash is only used inside Hyprland (Niri keeps fish as your login shell)
backup_and_link "$REPO_DIR/home/.bashrc" "$HOME/.bashrc"
mkdir -p "$HOME/.local/bin"
for f in "$REPO_DIR"/local/bin/*; do
  backup_and_link "$f" "$HOME/.local/bin/$(basename "$f")"
done
# desktop widgets (eww) + wallpaper theming (matugen)
backup_and_link "$REPO_DIR/config/eww" "$HOME/.config/eww"
backup_and_link "$REPO_DIR/config/matugen" "$HOME/.config/matugen"
# mpv: Auto HDR script (follows the Display panel's HDR setting)
mkdir -p "$HOME/.config/mpv/scripts"
cp "$REPO_DIR/config/mpv/scripts/autohdr.lua" "$HOME/.config/mpv/scripts/"
sed -i "s|\"~/|\"$HOME/|g" "$HOME/.config/eww/dock-apps.json"   # eww can't expand ~ in icon paths
chmod +x "$HOME/.config/eww/launch.sh" "$HOME/.config/eww/scripts/"*.sh "$HOME/.config/eww/scripts/"*.py
mkdir -p "$HOME/.local/share/icons/dock/dark" "$HOME/.local/share/fonts"
cp "$REPO_DIR"/local/share/icons/dock/dark/* "$HOME/.local/share/icons/dock/dark/"
cp -n "$REPO_DIR"/local/share/fonts/*.ttf "$HOME/.local/share/fonts/" 2>/dev/null || true
mkdir -p "$HOME/wallpapers" "$HOME/Pictures/Screenshots"
cp -n "$REPO_DIR"/wallpapers/* "$HOME/wallpapers/" 2>/dev/null || true

chmod +x "$HOME/.local/bin/"* "$HOME/.config/hyprrice/waybar/"*.sh "$HOME/.config/hyprrice/waybar/"*.py

# waybar's network module is pinned to an interface; fix it for this machine
WIFI_IF=$(basename "$(dirname "$(ls -d /sys/class/net/*/wireless 2>/dev/null | head -1)")" 2>/dev/null || true)
if [[ -n "$WIFI_IF" && "$WIFI_IF" != "." && "$WIFI_IF" != "wlan0" ]]; then
  c "Setting waybar wifi interface to $WIFI_IF"
  sed -i "s/\"interface\": \"wlan0\"/\"interface\": \"$WIFI_IF\"/" "$HOME/.config/hyprrice/waybar/config"
fi

fc-cache -f >/dev/null 2>&1 || true

# colour everything from the wallpaper (waybar, kitty, rofi, dunst, borders, lock screen, widgets)
if command -v matugen &>/dev/null; then
  c "Generating colours from the wallpaper"
  "$HOME/.config/eww/scripts/theme.sh" || w "matugen failed; the shipped default colours are used"
fi

c "Optional boot / login look (GRUB, SDDM, Plymouth): see system/README.md"
c "Done! Niri is unchanged. To use the rice, log out and pick 'Hyprland' at the login screen."
if [[ -d "$BACKUP_DIR" ]]; then c "Old configs saved in $BACKUP_DIR"; fi
if ! fc-list | grep -qi anurati; then
  c "Optional: for the Mond clock's day font, get Anurati (personal use) from https://www.dafont.com/anurati.font"
  c "  and put Anurati-Regular.otf in ~/.local/share/fonts (falls back to Michroma until then)"
fi
c "For album art in the bar, add the Plasma Integration extension in Brave:"
c "  https://chromewebstore.google.com/detail/cimiefiiaegbelhefglklhhakcgmhkai"
