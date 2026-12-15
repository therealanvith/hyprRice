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

## Album art for Brave

`install.sh` installs `plasma-browser-integration` (its "Plasma" login-screen entry is hidden via pacman `NoExtract`); also add the **Plasma Integration** extension in Brave
(https://chromewebstore.google.com/detail/cimiefiiaegbelhefglklhhakcgmhkai). Without it the music block
still works, just with a placeholder icon instead of the cover.

## Living next to Niri

This rice is installed **alongside** CachyOS's default Niri session and never touches it:

- Niri keeps its own waybar / kitty / rofi / GTK configs and your login shell (**fish**).
- Hyprland points its apps at `~/.config/hyprrice/` instead, via `hl.env(...)` and flags in `hyprland.lua`.
- Inside Hyprland, kitty starts **bash** (`shell /bin/bash` in the rice's kitty.conf, plus `SHELL=/bin/bash`).
- GTK apps in Hyprland use the `hyprRice` theme (Breeze-Dark + Ambxst colours) through `GTK_THEME`.

Don't run `chsh`: fish stays the login shell for Niri.

## Layout

| Repo path         | Installed to                         |
|-------------------|--------------------------------------|
| `config/hypr`     | `~/.config/hypr`                     |
| `hyprrice/*`      | `~/.config/hyprrice/*` (kitty, waybar, rofi, dunst, wlogout, gtkrc-2.0) |
| `themes/hyprRice` | `~/.local/share/themes/hyprRice`     |
| `config/qt*ct`    | new colour scheme file only          |
| `config/easyeffects` | only if you have no EasyEffects config |
| `home/.bashrc`    | `~/.bashrc`                          |
| `local/bin/*`     | `~/.local/bin/`                      |
| `wallpapers/*`    | `~/wallpapers/`                      |

## Keybinds

| Key | Action |
|---|---|
| `SUPER + Return` | kitty |
| `SUPER + D` | rofi launcher |
| `SUPER + Q` | close window |
| `SUPER + L` | lock (hyprlock) |
| `SUPER + Escape` | wlogout |
| `SUPER + SHIFT + S` / `Print` | screenshot a region: copied + saved to ~/Pictures/Screenshots; click the notification to edit (swappy) |
| `SUPER + 1-9` / `SUPER + SHIFT + 1-9` | switch / move to workspace |
| `SUPER + scroll` | cycle workspaces |
| `SUPER + arrows` | move focus |
| `SUPER + SHIFT + arrows` | move window |
| `SUPER + CTRL + arrows` | resize window |
| `SUPER + F` / `SUPER + M` | fullscreen / maximize |
| `SUPER + V` | toggle floating |
| `SUPER + SHIFT + V` | clipboard history (cliphist) |
| `SUPER + SHIFT + Return` | floating kitty |
| `SUPER + S` / `SUPER + ALT + S` | show/hide scratchpad / send window there |
| `SUPER + N` | bring back last notification |
| 3-finger swipe | switch workspace |

**Music block (top centre):** click = play/pause, scroll = seek ±5 s, right-click = jump to the player's window, ⏮ ⏭ = previous/next. Hidden when nothing is playing.

**Idle (hypridle):** dim after 2.5 min, lock at 5 min, screen off at 5.5 min, suspend at 30 min. Volume keys stop at 150%.

**Also:** battery warnings at 20% and 10%; night light warm from 19:30 to 7:00 (moon icon in the bar toggles it); power mode icon in the bar (click to cycle); picture-in-picture videos float in the corner; file dialogs float centred.
