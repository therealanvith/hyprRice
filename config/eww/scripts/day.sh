#!/usr/bin/env bash
# Upper-case weekday with wide spacing (used by the eww clock and hyprlock).
date +%A | tr '[:lower:]' '[:upper:]' | sed 's/./&\xe2\x80\x82/g; s/\xe2\x80\x82$//'
