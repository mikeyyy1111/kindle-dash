# -*- coding: utf-8 -*-
"""
Script nhẹ chạy trên PC khi bạn dùng chế độ Cloud 24/7:
Đẩy CPU/GPU/RAM/Net + Antigravity usage từ PC lên Cloud server mỗi 3 phút.
Khi PC tắt, Cloud server vẫn tự cập nhật BTC, Vàng, VN-Index, Lịch kinh tế cho Kindle qua WiFi.
"""
import os
import time
import requests
import server

def _get_cloud_api():
    env_url = os.environ.get("CLOUD_URL", "").strip()
    if env_url:
        return env_url if env_url.endswith("/api/pc") else env_url.rstrip("/") + "/api/pc"
    cf = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cloud_url.txt")
    if os.path.exists(cf):
        base = open(cf, encoding="utf-8").read().strip()
        if base:
            return base.rstrip("/") + "/api/pc"
    return ""

PUSH_TOKEN = os.environ.get("PUSH_TOKEN", "kindle-ey21")

if __name__ == "__main__":
    time.sleep(3)
    while True:
        url = _get_cloud_api()
        if url:
            try:
                payload = {
                    "sys": server.sys_stats(),
                    "net": server.net_stats(),
                    "agy": server.cached("agy", 300, server.get_agy),
                }
                r = requests.post(url, json=payload, headers={"X-Token": PUSH_TOKEN}, timeout=30)
                print("Pushed:", r.status_code, url)
            except Exception as e:
                print("Push error:", e)
        time.sleep(180)
