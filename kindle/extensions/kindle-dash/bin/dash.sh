#!/bin/sh
# Vong lap chinh: tai anh tu PC va ve len man hinh moi INTERVAL giay.
# Thoat: giu nut nguon ~15-20 giay den khi Kindle khoi dong lai.
DIR="$(cd "$(dirname "$0")/.." && pwd)"
. "$DIR/dash.conf"
IMG=/tmp/dash.png

# Khong cho vao screensaver / ngu
lipc-set-prop com.lab126.powerd preventScreenSaver 1
sleep 2
# Tat giao dien Kindle de no khong ve de len dashboard
stop lab126_gui 2>/dev/null || /etc/init.d/framework stop 2>/dev/null
sleep 5
eips -c

n=0
while true; do
  lipc-set-prop com.lab126.wifid enable 1 2>/dev/null
  i=0
  while [ "$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)" != "CONNECTED" ] && [ $i -lt 30 ]; do
    sleep 2; i=$((i+1))
  done
  rm -f $IMG
  if wget -q -O $IMG "$URL" && [ -s $IMG ]; then
    n=$((n+1))
    # Moi 4 lan (~1 gio) xoa man hinh hoan toan de chong bong mo (ghosting)
    if [ $((n % 4)) -eq 0 ]; then eips -c; sleep 1; fi
    eips -f -g $IMG
  else
    eips 1 1 "Loi tai dashboard luc $(date +%H:%M) - kiem tra PC / WiFi   "
  fi
  sleep $INTERVAL
done
