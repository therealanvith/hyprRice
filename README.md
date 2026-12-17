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
| `config/eww`      | `~/.config/eww` (desktop widgets)    |
| `config/matugen`  | `~/.config/matugen` (wallpaper colours) |
| `local/share/icons/dock`, `local/share/fonts` | `~/.local/share/...` (dock icons, Quicksand + Michroma) |
| `system/*`        | optional GRUB / SDDM / Plymouth themes, see [`system/README.md`](system/README.md) |

## Desktop widgets (eww)

On an empty workspace the desktop shows a Rainmeter "Mond"-style clock, a now-playing card,
system-stat rings and a mac-style dock, all frosted with Hyprland blur.

- **Clock**: day / date / time plus a greeting and the weather for your area, e.g.
  "24°C Overcast · Gachibowli, Hyderabad" (set `NAME` in `config/eww/scripts/greet.sh`).
  The location comes from GeoClue (Wi-Fi positioning, or your phone's GPS shared over the
  network), named with OpenStreetMap; weather is from Open-Meteo. IP location is often
  hundreds of km off on mobile data, so **click the greeting to pin your area by name**
  (it's dropped automatically when a precise fix shows you've moved). The day font is **Anurati**, which is
  personal-use only and not included: get it from <https://www.dafont.com/anurati.font>.
- **Dock**: apps live in `~/.config/eww/dock-apps.json`. Left-click opens, **right-click picks an
  icon up and left-click on another drops it there** (the order is saved).
- **Now playing**: cover art, cover-tinted card, progress bar and controls (needs the Plasma
  Integration extension, see above). The waybar music pill hides on empty workspaces.
- Restart the widgets: `~/.config/eww/launch.sh`

### Bar panels

Right-click a waybar icon for its panel (click outside to close); left-click is the quick action.

| Icon | Left-click | Right-click panel |
|---|---|---|
| Wi-Fi | Wi-Fi on/off | Networks, Ethernet, captive-portal sign-in |
| Bluetooth | Bluetooth on/off | Paired and nearby devices |
| Volume | Mute | "Dolby Atmos": EasyEffects profiles built from the laptop's Windows Dolby tuning, output picker |
| Night light | Night light on/off | **Display**: HDR, colour mode (sRGB / Vivid / HDR), brightness, SDR brightness in HDR, night-light warmth |
| Battery | Next power mode | (one item: power-mode icon + battery %, coloured by mode) |

The screen runs at 10-bit colour; the Display panel's choices are saved in
`~/.config/hypr/display.lua`, which `hyprland.lua` reads. When the bar gets crowded,
`bar-fit.py` drops the song title first, then the Wi-Fi / Bluetooth names.

### Games

`game %command%` as a Steam launch option (`local/bin/game`): gamemode, plus `-g` gamescope,
`-u` FSR upscaling, `-h` MangoHud, `-l N` fps cap. Hyprland gives game windows tearing,
no blur and idle-inhibit.

### Wallpaper colours

`~/.config/eww/scripts/theme.sh [wallpaper]` runs matugen on the wallpaper and recolours waybar,
kitty, rofi, dunst, window borders, the lock screen and the widgets, then reloads them.
The lock screen (`hyprlock`) uses the same Mond layout.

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
