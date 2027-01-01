#!/bin/sh
# Chay dashboard o che do nen (KUAL -> Kindle Dash -> Start dashboard)
DIR="$(cd "$(dirname "$0")" && pwd)"
nohup sh "$DIR/dash.sh" > /tmp/kindledash.log 2>&1 &
