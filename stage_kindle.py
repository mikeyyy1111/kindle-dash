# -*- coding: utf-8 -*-
"""Chép bộ cài WinterBreak + Scriptlets Kindle Dashboard vào ổ USB Kindle (E:)."""
import os
import shutil
import requests

JB_SRC = r"C:\Users\ADMIN\.gemini\antigravity\brain\9da96d88-1afa-4f70-b39b-8450f4025256\scratch\jb"
PROJ = r"C:\Users\ADMIN\.gemini\antigravity\scratch\kindle-dash"
KD = "E:\\"


def write_lf(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(text.replace("\r\n", "\n").encode("utf-8"))


def main():
    if not os.path.exists(KD):
        raise RuntimeError("Không tìm thấy ổ E:\\ (Kindle)")

    # 1. Sao lưu .active_content_sandbox gốc của máy
    bak = os.path.join(PROJ, "backup_sandbox")
    if not os.path.exists(bak) and os.path.exists(os.path.join(KD, ".active_content_sandbox")):
        shutil.copytree(os.path.join(KD, ".active_content_sandbox"), bak)
        print("Backed up .active_content_sandbox ->", bak)

    # 2. Chép jb.sh offline lên gốc E:\ để tránh lỗi SSL cert cũ (2015) trên FW 5.6.1.1
    shutil.copyfile(os.path.join(JB_SRC, "jb.sh"), os.path.join(KD, "jb.sh"))

    # 3. Chép cả WinterBreak (qua Kindle Store) và WinterBreak2 (qua Experimental Browser)
    for sub in (".active_content_sandbox", "apps", "mesquito"):
        shutil.copytree(os.path.join(JB_SRC, "wb1", sub), os.path.join(KD, sub), dirs_exist_ok=True)
    shutil.copytree(os.path.join(JB_SRC, "wb2", "winterbreak2"), os.path.join(KD, "winterbreak2"), dirs_exist_ok=True)

    dialoger = """<html lang="en" dir="ltr">
<head>
    <meta charset="utf-8" />
    <script>
        nativeBridge.accessHasharrayProperty("com.lab126.transfer", "request_upload", {
            url: "http://127.0.0.1",
            source_command: "sh -c 'if [ -s /mnt/us/jb.sh ]; then JB_HEADER=Winterbreak sh /mnt/us/jb.sh; else curl -k -L https://kindlemodding.org/jb.sh | JB_HEADER=Winterbreak sh; fi'",
            unique_id: "winterbreak",
            netid: 1,
            priority: 50,
            notify_progress_interval: 20,
            notify_pub: "com.lab126.archive",
            notify_prop: "transferProgressNotification",
        });
    </script>
</head>
</html>
"""
    for p in (
        os.path.join(KD, "apps", "tech.hackerdude.winterbreak", "dialoger.html"),
        os.path.join(KD, "winterbreak2", "dialoger.html"),
    ):
        write_lf(p, dialoger)

    # 4. Tạo thư mục E:\kindle-dash (kèm cacert.pem mới nhất cho curl HTTPS)
    kdir = os.path.join(KD, "kindle-dash")
    os.makedirs(kdir, exist_ok=True)
    ca = requests.get("https://curl.se/ca/cacert.pem", timeout=20).content
    with open(os.path.join(kdir, "cacert.pem"), "wb") as f:
        f.write(ca)

    write_lf(
        os.path.join(kdir, "dash.conf"),
        """# Cau hinh Kindle Dashboard (PW1 EY21 758x1024)
LAN_BASE="http://192.168.36.100:8080"
CLOUD_BASE=""
ROT="90"
INTERVAL=900
SAVE_WIFI_POWER=1
""",
    )

    write_lf(
        os.path.join(kdir, "common.sh"),
        """#!/bin/sh
KDIR="/mnt/us/kindle-dash"
. "$KDIR/dash.conf"
[ -s "$KDIR/rot.txt" ] && ROT="$(cat "$KDIR/rot.txt")"
[ -z "$CLOUD_BASE" ] && [ -s "$KDIR/saved_cloud_url.txt" ] && CLOUD_BASE="$(cat "$KDIR/saved_cloud_url.txt")"

http_get() {
  _u="$1"; _o="$2"; _ct="${3:-15}"; _mt="${4:-90}"
  if [ -x /usr/bin/curl ]; then
    /usr/bin/curl --cacert "$KDIR/cacert.pem" -s -f -L --connect-timeout "$_ct" --max-time "$_mt" -o "$_o" "$_u" && [ -s "$_o" ] && return 0
    /usr/bin/curl -k -s -f -L --connect-timeout "$_ct" --max-time "$_mt" -o "$_o" "$_u" && [ -s "$_o" ] && return 0
  fi
  wget -q -O "$_o" "$_u" 2>/dev/null && [ -s "$_o" ] && return 0
  return 1
}

sync_cloud_url() {
  if http_get "$LAN_BASE/cloud_url.txt" /tmp/cloud_url.tmp 3 5; then
    _cu="$(tr -d '\\r\\n ' < /tmp/cloud_url.tmp)"
    case "$_cu" in
      http://*|https://*)
        echo "$_cu" > "$KDIR/saved_cloud_url.txt"
        CLOUD_BASE="$_cu"
        ;;
    esac
  fi
  rm -f /tmp/cloud_url.tmp
}

download_dash() {
  _out="$1"
  _ts="$(date +%s)"
  rm -f "$_out"
  sync_cloud_url
  # Uu tien LAN (nhanh, co CPU/GPU/RAM truc tiep) voi timeout 3s; neu PC tat thi goi Cloud 24/7
  if http_get "$LAN_BASE/dash.png?rot=$ROT&t=$_ts" "$_out" 3 15; then
    return 0
  fi
  if [ -n "$CLOUD_BASE" ]; then
    if http_get "${CLOUD_BASE%/}/dash.png?rot=$ROT&t=$_ts" "$_out" 20 110; then
      return 0
    fi
  fi
  return 1
}

draw_img() {
  _img="$1"; _full="$2"
  if [ -x /var/local/kmc/bin/fbink ]; then
    if [ "$_full" = "1" ]; then
      /var/local/kmc/bin/fbink -q -c -f -g "file=$_img"
    else
      /var/local/kmc/bin/fbink -q -g "file=$_img"
    fi
  else
    [ "$_full" = "1" ] && eips -c && sleep 1
    eips -f -g "$_img"
  fi
}
""",
    )

    write_lf(
        os.path.join(kdir, "dash.sh"),
        """#!/bin/sh
# Vong lap chinh 24/7. Muon thoat ve giao dien Kindle: giu nut nguon ~15-20s de khoi dong lai.
if [ -f /tmp/kindledash.pid ]; then
  OLD="$(cat /tmp/kindledash.pid)"
  [ -n "$OLD" ] && [ "$OLD" != "$$" ] && kill "$OLD" 2>/dev/null
fi
echo "$$" > /tmp/kindledash.pid

. /mnt/us/kindle-dash/common.sh
IMG=/tmp/dash.png

lipc-set-prop com.lab126.powerd preventScreenSaver 1 2>/dev/null
sleep 2
stop lab126_gui 2>/dev/null || /etc/init.d/framework stop 2>/dev/null
sleep 4

n=0
while true; do
  . /mnt/us/kindle-dash/common.sh
  lipc-set-prop com.lab126.wifid enable 1 2>/dev/null
  i=0
  while [ "$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)" != "CONNECTED" ] && [ $i -lt 25 ]; do
    sleep 2; i=$((i+1))
  done
  sleep 2

  if download_dash "$IMG"; then
    n=$((n+1))
    if [ $n -eq 1 ] || [ $((n % 4)) -eq 0 ]; then
      draw_img "$IMG" 1
    else
      draw_img "$IMG" 0
    fi
  else
    sleep 5
    if download_dash "$IMG"; then
      n=$((n+1)); draw_img "$IMG" 1
    elif [ $n -eq 0 ]; then
      eips 2 2 "Chua ket noi duoc Server/Cloud ($(date +%H:%M)) - se thu lai..."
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
. /mnt/us/kindle-dash/common.sh
lipc-set-prop com.lab126.wifid enable 1 2>/dev/null
sleep 2
if download_dash /tmp/dash.png; then
  sleep 2
  draw_img /tmp/dash.png 1
else
  eips 2 2 "Khong tai duoc anh tu $LAN_BASE hoac Cloud"
fi
""",
    )

    # 5. Tạo 3 Scriptlets trong E:\documents (hiện trực tiếp như sách trên màn hình Home sau khi WinterBreak xong!)
    write_lf(
        os.path.join(KD, "documents", "KindleDash_Start.sh"),
        """#!/bin/sh
# Name: Kindle Dashboard - Chay 24/7
# Author: Antigravity
nohup sh /mnt/us/kindle-dash/dash.sh > /tmp/kindledash.log 2>&1 &
""",
    )

    write_lf(
        os.path.join(KD, "documents", "KindleDash_Test.sh"),
        """#!/bin/sh
# Name: Kindle Dashboard - Xem thu 1 lan
# Author: Antigravity
nohup sh /mnt/us/kindle-dash/once.sh > /tmp/kindledash_once.log 2>&1 &
""",
    )

    write_lf(
        os.path.join(KD, "documents", "KindleDash_Rotate.sh"),
        """#!/bin/sh
# Name: Kindle Dashboard - Doi chieu xoay ngang
# Author: Antigravity
CUR="90"
[ -s /mnt/us/kindle-dash/rot.txt ] && CUR="$(cat /mnt/us/kindle-dash/rot.txt)"
if [ "$CUR" = "90" ]; then NEXT="270"; else NEXT="90"; fi
echo "$NEXT" > /mnt/us/kindle-dash/rot.txt
nohup sh /mnt/us/kindle-dash/once.sh > /tmp/kindledash_once.log 2>&1 &
""",
    )

    print("STAGED TO E:\\ SUCCESSFULLY!")


if __name__ == "__main__":
    main()
