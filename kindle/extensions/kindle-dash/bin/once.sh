#!/bin/sh
# Thu tai va hien 1 lan (giao dien Kindle van chay; cham man hinh de quay lai)
DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$DIR/dash.conf"
if wget -q -O /tmp/dash.png "$URL" && [ -s /tmp/dash.png ]; then
  sleep 2
  eips -f -g /tmp/dash.png
else
  eips 1 1 "Khong tai duoc $URL"
fi
