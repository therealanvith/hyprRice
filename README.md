# hyprRice

My Hyprland rice (Lua config, Hyprland 0.57+) — waybar, rofi, dunst, kitty, wlogout, hyprlock, awww wallpaper, Breeze-dark GTK/Qt theming.

## Install (CachyOS / Arch)

```bash
git clone https://github.com/therealanvith/hyprRice.git
cd hyprRice
./install.sh            # installs packages + deploys dotfiles
./install.sh --no-pkgs  # only deploy dotfiles
```

Existing configs are moved to `~/.dotfiles-backup/<timestamp>/` before being replaced.

## Layout

| Repo path       | Installed to      |
|-----------------|-------------------|
| `config/*`      | `~/.config/*`     |
| `home/.*`       | `~/`              |
| `local/bin/*`   | `~/.local/bin/`   |
| `wallpapers/*`  | `~/wallpapers/`   |

## Keybinds

| Key | Action |
|---|---|
| `SUPER + Return` | kitty |
| `SUPER + D` | rofi launcher |
| `SUPER + Q` | close window |
| `SUPER + L` | lock (hyprlock) |
| `SUPER + Escape` | wlogout |
| `SUPER + SHIFT + S` / `Print` | snipper (region screenshot) |
| `SUPER + 1-9` / `SUPER + SHIFT + 1-9` | switch / move to workspace |
| `SUPER + scroll` | cycle workspaces |
