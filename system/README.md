# System pieces (optional)

Everything here lives outside your home folder, so `install.sh` doesn't touch it
except for the GeoClue file. Install the parts you want by hand.

| Folder | What it is | Goes to |
|---|---|---|
| `geoclue/90-hyprrice.conf` | Lets the desktop weather ask GeoClue for your location (installed by `install.sh`) | `/etc/geoclue/conf.d/` |
| `sddm/mond/` | "Mond" login screen, styled like hyprlock, coloured from the wallpaper | `/usr/local/share/sddm-mond/` (symlinked as `/usr/share/sddm/themes/mond`) |
| `sddm/10-mond.conf` | Selects the theme and runs the greeter on Wayland | `/etc/sddm.conf.d/` |
| `plymouth/archring/` | Boot splash: Arch logo with a ring of dots on black | `/usr/share/plymouth/themes/` |
| `grub/mond/` | GRUB menu theme: black, Quicksand, glass cards with OS icons | `/boot/grub/themes/mond/` |
| `zram/` | Compressed swap in RAM (half the RAM, zstd) + swap tuning, so a memory hog slows things down instead of freezing them | `/etc/systemd/zram-generator.conf`, `/etc/sysctl.d/99-zram.conf` |
| `logind/10-lid-suspend.conf` | Closing the lid always suspends (on battery, charger or docked) | `/etc/systemd/logind.conf.d/` |

## Login screen (SDDM)

```sh
sudo pacman -S --needed sddm qt6-declarative layer-shell-qt kwin
sudo install -d -o "$USER" /usr/local/share/sddm-mond   # owned by you, so theme.sh can refresh it
cp system/sddm/mond/* /usr/local/share/sddm-mond/
sudo ln -sfn /usr/local/share/sddm-mond /usr/share/sddm/themes/mond
sudo install -Dm644 system/sddm/10-mond.conf /etc/sddm.conf.d/10-mond.conf
sudo systemctl enable sddm   # disable your old display manager first
```

`~/.config/eww/scripts/theme.sh` writes the blurred wallpaper to `bg.png` whenever the
wallpaper changes. To keep the login colours in step too, add this to
`~/.config/matugen/config.toml`:

```toml
[templates.sddm]
input_path = "~/.config/matugen/templates/sddm-theme.conf"
output_path = "/usr/local/share/sddm-mond/theme.conf"
```

The password field logs in by itself as soon as it holds exactly 4 digits (a PIN).
If your password starts with 4 digits, remove the `onTextChanged` check in `Main.qml`.
Preview it outside SDDM with `qml6 Main.qml`.

## Boot splash (Plymouth)

```sh
sudo cp -r system/plymouth/archring /usr/share/plymouth/themes/
sudo plymouth-set-default-theme archring
sudo dracut-rebuild        # or: sudo mkinitcpio -P
```

The kernel command line needs `quiet splash`.

## GRUB theme

```sh
sudo cp -r system/grub/mond /boot/grub/themes/
# in /etc/default/grub:  GRUB_THEME="/boot/grub/themes/mond/theme.txt"
sudo grub-mkconfig -o /boot/grub/grub.cfg
```

`theme.txt` is laid out for 3 menu entries on a 1920x1200 screen (`boot_menu` `top`
and `height`); adjust those for more entries. With Secure Boot and a signed
standalone GRUB, the theme's modules (`png`, `gfxterm`, fonts) must be built into the image.

## Lid closes = suspend

```sh
sudo install -Dm644 system/logind/10-lid-suspend.conf /etc/systemd/logind.conf.d/10-lid-suspend.conf
```

Takes effect after a reboot (restarting logind ends your session).

## zram swap

```sh
sudo pacman -S --needed zram-generator
sudo install -Dm644 system/zram/zram-generator.conf /etc/systemd/zram-generator.conf
sudo install -Dm644 system/zram/99-zram.conf /etc/sysctl.d/99-zram.conf
sudo systemctl daemon-reload && sudo systemctl start systemd-zram-setup@zram0 dev-zram0.swap
sudo sysctl --system
```
