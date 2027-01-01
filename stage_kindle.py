# -*- coding: utf-8 -*-
"""Cập nhật Scriptlets Kindle Dashboard (tương thích sh_integration_launcher v4.1.0 trên PW1 5.6.1.1)."""
import os
import requests

KD = "E:\\"
CLOUD_URL = "https://kindle-dash-d2ox.onrender.com"


def write_lf(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(text.replace("\r\n", "\n").encode("utf-8"))


def main():
    if not os.path.exists(KD):
        raise RuntimeError("Chưa thấy ổ E:\\ (hãy cắm cáp USB Kindle vào máy tính)")

    kdir = os.path.join(KD, "kindle-dash")
    os.makedirs(kdir, exist_ok=True)
    if not os.path.exists(os.path.join(kdir, "cacert.pem")):
        ca = requests.get("https://curl.se/ca/cacert.pem", timeout=20).content
        with open(os.path.join(kdir, "cacert.pem"), "wb") as f:
            f.write(ca)

    write_lf(os.path.join(kdir, "saved_cloud_url.txt"), CLOUD_URL + "\n")
    write_lf(
        os.path.join(kdir, "dash.conf"),
        f"""# Cau hinh Kindle Dashboard (PW1 EY21 758x1024)
LAN_BASE="http://192.168.36.100:8080"
CLOUD_BASE="{CLOUD_URL}"
ROT="90"
INTERVAL=900
SAVE_WIFI_POWER=1
BRIGHTNESS=0
""",
    )

    write_lf(
        os.path.join(kdir, "common.sh"),
        """#!/bin/sh
export LD_LIBRARY_PATH="/var/local/kmc/lib:/var/local/kmc/kindlepw2/lib:$LD_LIBRARY_PATH"
KDIR="/mnt/us/kindle-dash"
. "$KDIR/dash.conf"
[ -s "$KDIR/rot.txt" ] && ROT="$(cat "$KDIR/rot.txt")"
[ -z "$CLOUD_BASE" ] && [ -s "$KDIR/saved_cloud_url.txt" ] && CLOUD_BASE="$(cat "$KDIR/saved_cloud_url.txt")"

FBINK=""
if [ -x /mnt/us/libkh/bin/fbink ]; then
  FBINK="/mnt/us/libkh/bin/fbink"
elif [ -x /var/local/kmc/bin/fbink ]; then
  FBINK="/var/local/kmc/bin/fbink"
fi

show_msg() {
  if [ -n "$FBINK" ]; then
    "$FBINK" -q -c -m -y 12 -S 2 "$1" 2>/dev/null || eips 2 10 "$1"
  else
    eips -c
    eips 2 10 "$1"
  fi
}

hide_kindle_ui() {
  lipc-set-prop com.lab126.powerd preventScreenSaver 1 2>/dev/null
  [ -n "$BRIGHTNESS" ] && lipc-set-prop com.lab126.powerd flIntensity "$BRIGHTNESS" 2>/dev/null
  lipc-set-prop com.lab126.pillow interrogatePillow '{"pillowId": "default_status_bar", "function": "nativeBridge.hideMe();"}' 2>/dev/null
  sleep 1
  killall -STOP awesome 2>/dev/null
}

restore_kindle_ui() {
  killall -CONT awesome 2>/dev/null
  sleep 1
  lipc-set-prop com.lab126.pillow interrogatePillow '{"pillowId": "default_status_bar", "function": "nativeBridge.showMe();"}' 2>/dev/null
}

ensure_wifi() {
  lipc-set-prop com.lab126.wifid enable 1 2>/dev/null
  _i=0
  while [ "$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)" != "CONNECTED" ] && [ $_i -lt 30 ]; do
    sleep 2
    _i=$((_i + 1))
  done
  sleep 2
}

http_get() {
  _u="$1"; _o="$2"; _ct="${3:-15}"; _mt="${4:-90}"
  if [ -x /usr/bin/curl ]; then
    /usr/bin/curl --cacert "$KDIR/cacert.pem" -s -f -L --connect-timeout "$_ct" --max-time "$_mt" -o "$_o" "$_u" && [ -s "$_o" ] && return 0
    /usr/bin/curl -k -s -f -L --connect-timeout "$_ct" --max-time "$_mt" -o "$_o" "$_u" && [ -s "$_o" ] && return 0
  fi
  wget -q -O "$_o" "$_u" 2>/dev/null && [ -s "$_o" ] && return 0
  return 1
}

read_battery() {
  BAT="$(gasgauge-info -s 2>/dev/null | tr -dc '0-9')"
  [ -z "$BAT" ] && BAT="$(lipc-get-prop com.lab126.powerd battLevel 2>/dev/null | tr -dc '0-9')"
  CHG="$(lipc-get-prop com.lab126.powerd isCharging 2>/dev/null | tr -dc '0-9')"
  [ -z "$CHG" ] && CHG="0"
}

download_dash() {
  _out="$1"
  _ts="$(date +%s)"
  read_battery
  _qs="rot=$ROT&bat=$BAT&chg=$CHG&t=$_ts"
  rm -f "$_out"
  # Thu LAN truoc (3s), neu PC tat hoac tuong lua chan thi tai tu Render Cloud 24/7
  if http_get "$LAN_BASE/dash.png?$_qs" "$_out" 3 15; then
    return 0
  fi
  if [ -n "$CLOUD_BASE" ]; then
    if http_get "${CLOUD_BASE%/}/dash.png?$_qs" "$_out" 25 110; then
      return 0
    fi
  fi
  return 1
}

draw_img() {
  _img="$1"; _full="$2"
  if [ -n "$FBINK" ]; then
    if [ "$_full" = "1" ]; then
      "$FBINK" -q -c -f -g "file=$_img" && return 0
    else
      "$FBINK" -q -g "file=$_img" && return 0
    fi
  fi
  [ "$_full" = "1" ] && eips -c && sleep 1
  eips -f -g "$_img"
}
""",
    )

    write_lf(
        os.path.join(kdir, "dash.sh"),
        """#!/bin/sh
# Vong lap chinh 24/7: xoay ngang chuan 758x1024, tu tat den nen, tu doc % pin Kindle gui len server.
. /mnt/us/kindle-dash/common.sh
IMG=/tmp/dash.png

hide_kindle_ui
show_msg "Dang ket noi Wi-Fi & tai Dashboard 24/7..."

n=0
while true; do
  . /mnt/us/kindle-dash/common.sh
  lipc-set-prop com.lab126.powerd preventScreenSaver 1 2>/dev/null
  ensure_wifi

  if download_dash "$IMG"; then
    n=$((n + 1))
    if [ $n -eq 1 ] || [ $((n % 4)) -eq 0 ]; then
      draw_img "$IMG" 1
    else
      draw_img "$IMG" 0
    fi
  else
    sleep 5
    if download_dash "$IMG"; then
      n=$((n + 1))
      draw_img "$IMG" 1
    elif [ $n -eq 0 ]; then
      show_msg "Loi ket noi Wi-Fi / Cloud ($(date +%H:%M)). Thu lai..."
    fi
  fi

  if [ "$SAVE_WIFI_POWER" = "1" ] && [ $n -gt 0 ]; then
    lipc-set-prop com.lab126.wifid enable 0 2>/dev/null
  fi
  sleep "$INTERVAL"
done
""",
    )

    write_lf(
        os.path.join(kdir, "once.sh"),
        """#!/bin/sh
# Xem thu 1 lan trong 45 giay roi tu quay ve man hinh Home Kindle
. /mnt/us/kindle-dash/common.sh
hide_kindle_ui
show_msg "Dang tai Dashboard (xoay ${ROT} do)..."
ensure_wifi
if download_dash /tmp/dash.png; then
  draw_img /tmp/dash.png 1
  sleep 45
else
  show_msg "Khong tai duoc anh! Hay kiem tra Wi-Fi tren Kindle."
  sleep 8
fi
restore_kindle_ui
""",
    )

    # Dat so 1, 2, 3 o dau ten de ca 3 muc luon nam canh nhau ngay trang 1!
    # QUAN TRONG: Phai co `# DontUseFBInk` va chay foreground (KHONG dung nohup ... &)!
    for old_f in ("KindleDash_Start.sh", "KindleDash_Test.sh", "KindleDash_Rotate.sh"):
        p_old = os.path.join(KD, "documents", old_f)
        if os.path.exists(p_old):
            os.remove(p_old)

    write_lf(
        os.path.join(KD, "documents", "1_KindleDash_Start.sh"),
        """#!/bin/sh
# Name: 1. Kindle Dashboard - Chay 24/7
# Author: Antigravity
# DontUseFBInk
sh /mnt/us/kindle-dash/dash.sh > /mnt/us/kindle-dash/last.log 2>&1
""",
    )

    write_lf(
        os.path.join(KD, "documents", "2_KindleDash_Rotate.sh"),
        """#!/bin/sh
# Name: 2. Kindle Dashboard - Doi chieu xoay (90/270)
# Author: Antigravity
# DontUseFBInk
CUR="90"
[ -s /mnt/us/kindle-dash/rot.txt ] && CUR="$(cat /mnt/us/kindle-dash/rot.txt)"
if [ "$CUR" = "90" ]; then NEXT="270"; else NEXT="90"; fi
echo "$NEXT" > /mnt/us/kindle-dash/rot.txt
sh /mnt/us/kindle-dash/once.sh > /mnt/us/kindle-dash/last_once.log 2>&1
""",
    )

    write_lf(
        os.path.join(KD, "documents", "3_KindleDash_Test.sh"),
        """#!/bin/sh
# Name: 3. Kindle Dashboard - Xem thu 45 giay
# Author: Antigravity
# DontUseFBInk
sh /mnt/us/kindle-dash/once.sh > /mnt/us/kindle-dash/last_once.log 2>&1
""",
    )

    # Don dep file tam jb.sh (5.3MB) neu da jailbreak xong
    for tmp_f in ("jb.sh",):
        p_tmp = os.path.join(KD, tmp_f)
        if os.path.exists(p_tmp):
            os.remove(p_tmp)

    print("UPDATED KINDLE SCRIPTS SUCCESSFULLY!")


if __name__ == "__main__":
    main()
