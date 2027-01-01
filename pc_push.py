# -*- coding: utf-8 -*-
"""
Script chạy nền độc lập trên PC Windows:
1. Đẩy CPU/GPU/RAM/Net + Antigravity usage lên Render Cloud mỗi 2 phút (timeout 90s để đánh thức Render nếu ngủ).
2. Mỗi 15 phút lưu bản chụp Antigravity quota (không chứa khoá bí mật) lên nhánh `state` của GitHub
   để kể cả khi tắt PC qua đêm & Render khởi động lại, Kindle vẫn hiện đúng % Antigravity và đếm ngược giờ reset!
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime
import requests
import server

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(BASE_DIR, "pc_push.log")
PUSH_TOKEN = os.environ.get("PUSH_TOKEN", "kindle-ey21")
REPO_URL = "https://github.com/mikeyyy1111/kindle-dash.git"
NO_WIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def log(msg):
    line = f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {msg}\n"
    try:
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > 60000:
            with open(LOG_FILE, "rb") as f:
                tail = f.read()[-25000:]
            with open(LOG_FILE, "wb") as f:
                f.write(tail)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass


def acquire_single_instance():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", 48081))
        s.listen(1)
        return s
    except OSError:
        return None


def _get_cloud_api():
    env_url = os.environ.get("CLOUD_URL", "").strip()
    if env_url:
        return env_url if env_url.endswith("/api/pc") else env_url.rstrip("/") + "/api/pc"
    cf = os.path.join(BASE_DIR, "cloud_url.txt")
    if os.path.exists(cf):
        base = open(cf, encoding="utf-8").read().strip()
        if base:
            return base.rstrip("/") + "/api/pc"
    return ""


def sync_state_branch(agy_data):
    """Lưu snapshot agy + pc_ts lên nhánh độc lập `state` (1 commit duy nhất, không kích hoạt Render rebuild main)."""
    if not agy_data or "error" in agy_data:
        return
    tmp = os.path.join(tempfile.gettempdir(), "kindle_dash_state_sync")
    os.makedirs(tmp, exist_ok=True)
    snap_path = os.path.join(tmp, "last_agy.json")
    with open(snap_path, "w", encoding="utf-8") as f:
        json.dump({"pc_ts": time.time(), "agy": agy_data}, f, ensure_ascii=False)
    cmds = [
        ["git", "init"],
        ["git", "config", "user.name", "KindleDash"],
        ["git", "config", "user.email", "kindledash@users.noreply.github.com"],
        ["git", "checkout", "--orphan", "state"],
        ["git", "add", "last_agy.json"],
        ["git", "commit", "-m", "Update Antigravity quota snapshot"],
        ["git", "push", "-f", REPO_URL, "HEAD:refs/heads/state"],
    ]
    # Xoá .git tạm cũ để luôn chỉ có đúng 1 commit nhẹ (~500 bytes)
    git_dir = os.path.join(tmp, ".git")
    if os.path.exists(git_dir):
        import shutil
        shutil.rmtree(git_dir, ignore_errors=True)
    for c in cmds:
        p = subprocess.run(c, cwd=tmp, capture_output=True, text=True, timeout=45, creationflags=NO_WIN)
        if p.returncode != 0 and c[1] not in ("checkout",):
            log(f"State git {' '.join(c[:2])} err: {p.stderr.strip()[:120]}")
            return
    log("Synced last_agy.json to origin/state")


if __name__ == "__main__":
    lock_sock = acquire_single_instance()
    if lock_sock is None:
        sys.exit(0)

    log("pc_push daemon started")
    time.sleep(2)
    last_state_sync = 0.0
    last_agy_str = ""

    while True:
        url = _get_cloud_api()
        agy = server.cached("agy", 180, server.get_agy)
        if url:
            payload = {
                "sys": server.sys_stats(),
                "net": server.net_stats(),
                "agy": agy,
            }
            pushed = False
            for attempt in range(2):
                try:
                    r = requests.post(url, json=payload, headers={"X-Token": PUSH_TOKEN}, timeout=90)
                    log(f"Pushed {r.status_code} -> {url}")
                    pushed = (r.status_code == 200)
                    if pushed:
                        break
                except Exception as e:
                    log(f"Push attempt {attempt + 1} error: {e}")
                    time.sleep(5)

        now = time.time()
        agy_str = json.dumps(agy, sort_keys=True) if isinstance(agy, dict) else ""
        if "groups" in agy and (now - last_state_sync >= 900) and (agy_str != last_agy_str or now - last_state_sync >= 3600):
            try:
                sync_state_branch(agy)
                last_state_sync = now
                last_agy_str = agy_str
            except Exception as e:
                log(f"State sync error: {e}")

        time.sleep(120)
