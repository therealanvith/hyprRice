#!/usr/bin/env bash
# Start eww with the Mond clock + dock (safe to re-run)
eww kill >/dev/null 2>&1
pkill -x eww 2>/dev/null                      # stop any stray/duplicate daemons
for _ in $(seq 20); do pgrep -x eww >/dev/null || break; sleep 0.1; done
pkill -9 -x eww 2>/dev/null                   # force-stop anything that ignored that
eww daemon >/dev/null 2>&1
sleep 0.5
eww open mond >/dev/null 2>&1
pkill -f 'eww/scripts/dock-auto.py' 2>/dev/null   # dock + its auto-hide (opens the dock itself)
setsid -f ~/.config/eww/scripts/dock-auto.py >/dev/null 2>&1
eww open music >/dev/null 2>&1
eww open stats >/dev/null 2>&1
