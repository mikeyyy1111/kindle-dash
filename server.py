# -*- coding: utf-8 -*-
"""
Kindle Dashboard server — Kindle Paperwhite 1 (EY21 / Serial B01B, 758x1024, FW 5.6.1.1).
Hỗ trợ 2 chế độ:
  1. Chạy nội bộ trên PC (LAN): http://192.168.36.100:8080/kindle (trình duyệt) hoặc /dash.png (jailbreak eips)
  2. Chạy trên Cloud miễn phí (Render/Fly/VPS): tự cập nhật BTC, Vàng, VNI, Lịch kinh tế 24/7 qua WiFi
     kể cả khi tắt PC; khi PC bật thì pc_push.py đẩy CPU/GPU/RAM/Net + Antigravity usage lên.
"""
import io
import json
import os
import random
import re
import shutil
import subprocess
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

import psutil
import requests
from PIL import Image, ImageDraw, ImageFont

# ----------------------------- CẤU HÌNH -----------------------------
PORT = int(os.environ.get("PORT", "8080"))
W, H = 1024, 758               # khung ngang chuẩn Kindle PW1 EY21 (xoay dọc = 758x1024)
DEFAULT_ROT = 90               # 90 hoặc 270 - đổi nếu hình bị ngược
CLOUD_MODE = os.environ.get("CLOUD_MODE", "0") == "1"
PUSH_TOKEN = os.environ.get("PUSH_TOKEN", "kindle-ey21")
VN_TZ = timezone(timedelta(hours=7))
AGY_CMD = os.environ.get("AGY_CMD", "agy")   # đường dẫn tới Antigravity CLI
EVENT_COUNTRIES = {"USD", "EUR", "CNY", "JPY", "GBP", "VND"}  # lọc lịch kinh tế
EVENT_IMPACTS = {"High", "Medium"}
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

FONT_DIR = r"C:\Windows\Fonts"
def _font(names, size):
    for d in (FONT_DIR, "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/liberation"):
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default()
F = lambda s: _font(["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"], s)
FB = lambda s: _font(["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"], s)

PC_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pushed_pc.json")
CLOUD_URL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cloud_url.txt")

STATE_RAW_URL = os.environ.get(
    "STATE_RAW_URL",
    "https://raw.githubusercontent.com/mikeyyy1111/kindle-dash/state/last_agy.json",
)

def _load_pushed_pc():
    if os.path.exists(PC_STATE_FILE):
        try:
            with open(PC_STATE_FILE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    if CLOUD_MODE and STATE_RAW_URL:
        try:
            r = requests.get(f"{STATE_RAW_URL}?t={int(time.time())}", headers=UA, timeout=6)
            if r.ok:
                return r.json()
        except Exception:
            pass
    return {}

_pushed_pc = _load_pushed_pc()   # dữ liệu do PC đẩy lên khi server chạy trên Cloud

# ----------------------------- CACHE -----------------------------
_cache = {}
def cached(key, ttl, fn):
    now = time.time()
    if key in _cache and now - _cache[key][0] < ttl:
        return _cache[key][1]
    try:
        val = fn()
    except Exception as e:
        val = {"error": str(e)[:80]}
        if key in _cache and "error" not in (_cache[key][1] or {}):
            return _cache[key][1]          # giữ dữ liệu cũ nếu lỗi
        _cache[key] = (now - ttl + 180, val)   # lỗi: thử lại sau 3 phút
        return val
    _cache[key] = (now, val)
    return val

# ----------------------------- MẠNG (sampling nền) -----------------------------
_net = deque(maxlen=1000)   # (t, bytes_recv, bytes_sent)
def _net_sampler():
    psutil.cpu_percent(None)
    while True:
        c = psutil.net_io_counters()
        _net.append((time.time(), c.bytes_recv, c.bytes_sent))
        time.sleep(2)
threading.Thread(target=_net_sampler, daemon=True).start()

def net_stats():
    s = list(_net)
    if len(s) < 2:
        return 0, 0, 0, 0
    def rate(a, b):
        dt = b[0] - a[0] or 1
        return (b[1] - a[1]) / dt, (b[2] - a[2]) / dt
    now_d, now_u = rate(s[-min(len(s), 4)], s[-1])          # ~6s gần nhất
    peak_d = peak_u = 0
    cutoff = time.time() - 900
    for a, b in zip(s, s[1:]):
        if b[0] >= cutoff:
            d, u = rate(a, b)
            peak_d, peak_u = max(peak_d, d), max(peak_u, u)
    return now_d, now_u, peak_d, peak_u

TOEIC_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "toeic600.json")
with open(TOEIC_FILE, encoding="utf-8") as _f:
    TOEIC_WORDS = json.load(_f)

def hourly_toeic(now):
    """Mỗi giờ (HH) chọn 1 từ ngẫu nhiên cố định trong bộ TOEIC 600."""
    rng = random.Random(f"toeic-{now.strftime('%Y-%m-%d-%H')}")
    return rng.choice(TOEIC_WORDS)

def wrap_lines(d, text, font, max_w, max_lines=2):
    words, lines, cur = text.split(), [], ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if d.textlength(cand, font=font) <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
            if len(lines) >= max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines

def fmt_rate(bps):
    bits = bps * 8
    if bits >= 1e6:
        return f"{bits/1e6:.1f} Mbps"
    return f"{bits/1e3:.0f} Kbps"

# ----------------------------- HỆ THỐNG -----------------------------
def sys_stats():
    vm = psutil.virtual_memory()
    d = {"cpu": psutil.cpu_percent(interval=1), "ram": vm.percent,
         "ram_used": vm.used / 2**30, "ram_total": vm.total / 2**30}
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
             "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip().splitlines()[0]
        name, util, mu, mt, temp = [x.strip() for x in out.split(",")]
        d.update(gpu=float(util), gpu_name=name.replace("NVIDIA GeForce ", ""),
                 vram=float(mu) / 1024, vram_total=float(mt) / 1024, gpu_temp=float(temp))
    except Exception:
        d["gpu"] = None
    return d

# ----------------------------- THỊ TRƯỜNG -----------------------------
def get_btc():
    # 1. Coinbase Exchange (US-friendly, không chặn IP Cloud Mỹ)
    try:
        st = requests.get("https://api.exchange.coinbase.com/products/BTC-USD/stats", headers=UA, timeout=8).json()
        p, op = float(st["last"]), float(st["open"])
        return {"price": p, "chg": (p - op) / op * 100.0}
    except Exception:
        pass
    # 2. Kraken (US-friendly)
    try:
        k = requests.get("https://api.kraken.com/0/public/Ticker?pair=XBTUSD", headers=UA, timeout=8).json()["result"]["XXBTZUSD"]
        p, op = float(k["c"][0]), float(k["o"])
        return {"price": p, "chg": (p - op) / op * 100.0}
    except Exception:
        pass
    # 3. Yahoo Finance
    try:
        m = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/BTC-USD?range=5d&interval=1d",
                         headers=UA, timeout=8).json()["chart"]["result"][0]
        p = float(m["meta"]["regularMarketPrice"])
        closes = [c for c in (m.get("indicators", {}).get("quote", [{}])[0].get("close") or []) if c]
        prev = closes[-2] if len(closes) >= 2 else float(m["meta"].get("chartPreviousClose") or p)
        return {"price": p, "chg": (p - prev) / prev * 100.0}
    except Exception:
        pass
    # 4. Binance / CoinGecko
    for url in (
        "https://data-api.binance.vision/api/v3/ticker/24hr?symbol=BTCUSDT",
        "https://api.binance.com/api/v3/ticker/24hr?symbol=BTCUSDT",
    ):
        try:
            r = requests.get(url, headers=UA, timeout=8)
            if r.ok and "lastPrice" in r.json():
                j = r.json()
                return {"price": float(j["lastPrice"]), "chg": float(j["priceChangePercent"])}
        except Exception:
            pass
    j = requests.get(
        "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd&include_24hr_change=true",
        headers=UA, timeout=10,
    ).json()["bitcoin"]
    return {"price": float(j["usd"]), "chg": float(j.get("usd_24h_change", 0.0))}

def get_vni():
    try:
        r = requests.get("https://iboard-query.ssi.com.vn/exchange-index/VNINDEX?hasHistory=false",
                         headers={**UA, "Referer": "https://iboard.ssi.com.vn/"}, timeout=10).json()["data"]
        return {"price": r["indexValue"], "chg": r["changePercent"], "diff": r["change"]}
    except Exception:
        m = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/%5EVNINDEX.VN?range=5d&interval=1d",
                         headers=UA, timeout=10).json()["chart"]["result"][0]["meta"]
        p, prev = m["regularMarketPrice"], m.get("chartPreviousClose") or m["regularMarketPrice"]
        return {"price": p, "chg": (p - prev) / prev * 100, "diff": p - prev}

FNG_VI = {
    "extreme fear": "Sợ hãi tột độ",
    "fear": "Sợ hãi",
    "neutral": "Trung lập",
    "greed": "Tham lam",
    "extreme greed": "Tham lam tột độ",
}

def get_fng():
    now_ts = int(time.time())
    r = requests.get(
        "https://api.coinmarketcap.com/data-api/v3/fear-greed/chart",
        params={"start": now_ts - 86400 * 3, "end": now_ts},
        headers=UA, timeout=10,
    ).json()["data"]
    hv = r["historicalValues"]["now"]
    yest = r["historicalValues"].get("yesterday", {})
    score = int(hv["score"])
    name = hv.get("name", "")
    return {
        "score": score,
        "label": FNG_VI.get(name.lower(), name),
        "yest": int(yest["score"]) if "score" in yest else None,
    }

def get_gold():
    d = {}
    try:
        m = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/GC=F?range=5d&interval=1d",
                         headers=UA, timeout=10).json()["chart"]["result"][0]
        p = m["meta"]["regularMarketPrice"]
        closes = [c for c in (m.get("indicators", {}).get("quote", [{}])[0].get("close") or []) if c]
        prev = closes[-2] if len(closes) >= 2 else (m["meta"].get("chartPreviousClose") or p)
        d["xau"], d["xau_chg"] = p, (p - prev) / prev * 100
    except Exception:
        try:
            x = requests.get("https://www.vang.today/api/prices", headers=UA, timeout=10).json()["prices"]["XAUUSD"]
            d["xau"], d["xau_chg"] = x["sell"], x["change_sell"] / (x["sell"] - x["change_sell"]) * 100
        except Exception:
            pass
    try:
        r = requests.get("https://edge-api.pnj.io/ecom-frontend/v1/get-gold-price?zone=00", headers=UA, timeout=10)
        for it in r.json()["data"]:
            if it["masp"] == "SJC":
                d["sjc_buy"], d["sjc_sell"] = it["giamua"] / 100, it["giaban"] / 100   # triệu/lượng
    except Exception:
        pass
    if not d:
        raise RuntimeError("no gold data")
    return d

# ----------------------------- LỊCH KINH TẾ -----------------------------
VI_COUNTRY = {"USD": "Mỹ", "EUR": "EU", "CNY": "TQ", "JPY": "Nhật", "GBP": "Anh", "VND": "VN"}
FF_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ff_cache.json")

def _load_ff():
    """ForexFactory giới hạn số lần tải (lỗi 429) -> lưu cache ra đĩa, chỉ tải lại mỗi 2 giờ."""
    old = None
    if os.path.exists(FF_CACHE):
        with open(FF_CACHE, encoding="utf-8") as f:
            old = json.load(f)
        if time.time() - os.path.getmtime(FF_CACHE) < 7200:
            return old
    evs, ok = [], False
    for url in ("https://nfs.faireconomy.media/ff_calendar_thisweek.json",
                "https://nfs.faireconomy.media/ff_calendar_nextweek.json"):
        try:
            r = requests.get(url, headers=UA, timeout=10)
            if r.ok:
                evs += r.json(); ok = True
        except Exception:
            pass
    if ok:
        with open(FF_CACHE, "w", encoding="utf-8") as f:
            json.dump(evs, f)
        return evs
    if old is not None:
        return old
    raise RuntimeError("Không tải được lịch kinh tế")

def _load_tv():
    """Lịch kinh tế TradingView (7 ngày tới), chỉ lấy sự kiện quan trọng."""
    now = datetime.now(timezone.utc)
    fr = (now - timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    to = (now + timedelta(days=8)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    r = requests.get("https://economic-calendar.tradingview.com/events",
                     params={"from": fr, "to": to, "countries": "US,EU,CN,JP,GB,VN"},
                     headers={**UA, "Origin": "https://www.tradingview.com"}, timeout=15)
    r.raise_for_status()
    cmap = {"US": "USD", "EU": "EUR", "CN": "CNY", "JP": "JPY", "GB": "GBP", "VN": "VND"}
    out = []
    for e in r.json().get("result", []):
        imp = e.get("importance", -1)
        if imp < 1 and not (imp == 0 and e.get("country") == "VN"):
            continue
        fc = e.get("forecast")
        unit = e.get("unit") or ""
        out.append({"title": e["title"], "country": cmap.get(e["country"], e["country"]),
                    "date": e["date"].replace("Z", "+00:00"),
                    "impact": "High" if imp >= 1 else "Medium",
                    "forecast": "" if fc is None else f"{fc:g}{unit}", "previous": ""})
    return out

def get_events():
    try:
        evs = _load_tv()
    except Exception:
        evs = _load_ff()
    now = datetime.now(VN_TZ) - timedelta(hours=1)
    out = []
    for e in evs:
        if e.get("country") not in EVENT_COUNTRIES or e.get("impact") not in EVENT_IMPACTS:
            continue
        t = datetime.fromisoformat(e["date"]).astimezone(VN_TZ)
        out.append({"t": t, "title": e["title"], "c": e["country"], "imp": e["impact"],
                    "fc": e.get("forecast", ""), "prev": e.get("previous", ""), "past": t < now})
    out.sort(key=lambda x: x["t"])
    seen, uniq = set(), []
    for e in out:
        k = (e["t"], e["title"], e["c"])
        if k not in seen:
            seen.add(k); uniq.append(e)
    upcoming = [e for e in uniq if not e["past"]]
    if len(upcoming) < 4:                      # tuần ít sự kiện: hiện thêm vài sự kiện vừa qua
        upcoming = [e for e in uniq if e["past"]][-(6 - len(upcoming)):] + upcoming
    return {"list": upcoming}

# ----------------------------- ANTIGRAVITY USAGE -----------------------------
def _find_agy():
    p = shutil.which(AGY_CMD)
    if p:
        return p
    for c in [os.path.expandvars(r"%LOCALAPPDATA%\agy\bin\agy.exe"),
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\Antigravity CLI\agy.exe"),
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\antigravity-cli\agy.exe"),
              os.path.expanduser(r"~\.local\bin\agy.exe")]:
        if os.path.exists(c):
            return c
    return None

def _num(v):
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        m = re.search(r"-?\d+(\.\d+)?", v)
        if m:
            return float(m.group())
    return None

def _parse_usage(data):
    """Đọc cấu trúc JSON chính thức của `agy usage --json` (command.data.groups)."""
    groups = {}
    cmd_groups = (data.get("command", {}).get("data", {}).get("groups")
                  if isinstance(data, dict) else None)
    if isinstance(cmd_groups, list) and cmd_groups:
        for grp in cmd_groups:
            gname = grp.get("name") or "?"
            g = groups.setdefault(gname, {})
            for b in grp.get("buckets", []):
                rem = float(b.get("remaining_fraction", 0)) * 100.0
                used = max(0.0, min(100.0, 100.0 - rem))
                win = str(b.get("window", "")).lower()
                kind = "week" if ("week" in win or "7" in win) else "short"
                g[kind] = {
                    "group": gname,
                    "limit": win,
                    "used": used,
                    "rem": rem,
                    "reset": b.get("reset_time", ""),
                }
        if groups:
            return groups

    # Dự phòng cho định dạng JSON khác
    rows = []
    def walk(o, parent_name=None):
        if isinstance(o, dict):
            keys = {k.lower(): k for k in o}
            rem_key = next((keys[k] for k in keys if ("remain" in k or "left" in k) and _num(o[keys[k]]) is not None), None)
            used_key = next((keys[k] for k in keys if ("used" in k or "usage" in k) and "percent" in k), None)
            is_leaf = bool(rem_key or used_key)
            name = parent_name if is_leaf and parent_name else next(
                (o[keys[k]] for k in ("group", "modelgroup", "model_group", "model", "name", "label", "displayname")
                 if k in keys and isinstance(o[keys[k]], str)), parent_name)
            if is_leaf:
                lim = " ".join(str(o[keys[k]]) for k in keys
                               if any(s in k for s in ("limit", "window", "period", "type", "interval")) and isinstance(o[keys[k]], (str, int)))
                if rem_key:
                    v = _num(o[rem_key])
                    if v is not None and v <= 1 and ("fraction" in rem_key.lower() or isinstance(o[rem_key], float)):
                        v *= 100
                    used = 100 - v
                else:
                    used = _num(o[used_key])
                    used = used * 100 if used is not None and used <= 1 else used
                reset = next((str(o[keys[k]]) for k in keys if "reset" in k), "")
                rows.append({"group": name or "?", "limit": lim.lower(), "used": max(0, min(100, used or 0)), "reset": reset})
            for k, v in o.items():
                walk(v, name)
        elif isinstance(o, list):
            for v in o:
                walk(v, parent_name)
    walk(data)
    for r in rows:
        g = groups.setdefault(r["group"], {})
        kind = "week" if ("week" in r["limit"] or "7" in r["limit"]) else "short"
        g[kind] = r
    return groups

def get_agy():
    mock = os.environ.get("AGY_MOCK")
    if mock:
        with open(mock, encoding="utf-8") as f:
            return {"groups": _parse_usage(json.load(f))}
    exe = _find_agy()
    if not exe:
        return {"error": "Chưa cài Antigravity CLI (agy)"}
    p = subprocess.run([exe, "usage", "--json"], capture_output=True, text=True, timeout=90,
                       encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    txt = p.stdout.strip()
    with open(os.path.join(os.path.dirname(__file__), "agy_usage_last.json"), "w", encoding="utf-8") as f:
        f.write(txt or p.stderr)
    start = min([i for i in (txt.find("{"), txt.find("[")) if i >= 0], default=-1)
    if start < 0:
        return {"error": "agy usage: " + (p.stderr.strip() or "không có dữ liệu")[:60]}
    groups = _parse_usage(json.loads(txt[start:]))
    if not groups:
        return {"error": "Không đọc được JSON của agy usage"}
    return {"groups": groups}

def _parse_reset_dt(s):
    if not s:
        return None
    try:
        if re.fullmatch(r"\d{10,13}", s):
            return datetime.fromtimestamp(int(s[:10]), VN_TZ)
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(VN_TZ)
    except Exception:
        return None

def _effective_rem(bucket, now):
    if not bucket:
        return None
    dt = _parse_reset_dt(bucket.get("reset", ""))
    if dt is not None and now >= dt:
        return 100.0
    return bucket.get("rem", 100.0 - bucket.get("used", 0.0))

def fmt_reset(s):
    if not s:
        return ""
    dt = _parse_reset_dt(s)
    if dt is None:
        return "reset " + s[:20]
    delta = dt - datetime.now(VN_TZ)
    if delta.total_seconds() <= 0:
        return "đã làm mới 100%"
    h = int(delta.total_seconds() // 3600)
    if h >= 24:
        wd = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"][dt.weekday()]
        return f"reset {wd} {dt.strftime('%d/%m %H:%M')}"
    return f"reset sau {h}h{int(delta.total_seconds() % 3600 // 60):02d}"

# ----------------------------- VẼ -----------------------------
BLACK, DARK, MID, LIGHT, WHITE = 0, 70, 140, 215, 255

def bar(d, x, y, w, h, pct, label_in=True, alert_low=False):
    d.rectangle([x, y, x + w, y + h], outline=BLACK, width=2, fill=WHITE)
    if pct is not None:
        fw = int((w - 4) * max(0, min(100, pct)) / 100)
        if fw > 0:
            is_alert = (pct <= 15) if alert_low else (pct >= 85)
            d.rectangle([x + 2, y + 2, x + 2 + fw, y + h - 2], fill=BLACK if is_alert else DARK)
        if label_in:
            txt = f"{pct:.0f}%"
            f = FB(max(13, int(h * 0.60)))
            tw = d.textlength(txt, font=f)
            tx = x + w - tw - 8
            col = WHITE if x + 2 + fw > tx else BLACK
            d.text((tx, y + h / 2), txt, font=f, fill=col, anchor="lm")

def section_title(d, x, y, w, text):
    d.text((x, y), text, font=FB(21), fill=BLACK)
    d.line([x, y + 29, x + w, y + 29], fill=BLACK, width=2)

def arrow(chg):
    return "▲" if chg >= 0 else "▼"

def render(rot=DEFAULT_ROT, scale=1.0, bat=None, chg=None):
    img = Image.new("L", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    now = datetime.now(VN_TZ)
    M = 20

    # Header (cao 50px)
    d.rectangle([0, 0, W, 50], fill=BLACK)
    thu = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"][now.weekday()]
    d.text((M, 25), f"{thu}, {now.strftime('%d/%m/%Y')}", font=FB(25), fill=WHITE, anchor="lm")
    d.text((W - M, 25), f"Cập nhật lúc {now.strftime('%H:%M')}", font=FB(22), fill=WHITE, anchor="rm")

    colL, colR = M, 536
    wL, wR = 492, W - colR - M

    # ---- 1. Antigravity usage ----
    y = 64
    section_title(d, colL, y, wL, "ANTIGRAVITY (CÒN LẠI)")
    y += 40
    if CLOUD_MODE:
        if not _pushed_pc.get("agy"):
            _pushed_pc.update(_load_pushed_pc())
        agy = _pushed_pc.get("agy") or {"error": "Chờ máy tính bật để đồng bộ Antigravity"}
    else:
        agy = cached("agy", 300, get_agy)
    if "error" in agy:
        d.text((colL, y + 8), agy["error"], font=F(19), fill=BLACK)
        d.text((colL, y + 36), "Cài agy & đăng nhập, xem README", font=F(16), fill=MID)
        y += 235
    else:
        groups = list(agy["groups"].items())[:2]
        for name, g in groups:
            nm = name if len(name) < 28 else name[:26] + "…"
            d.text((colL, y), nm, font=FB(20), fill=BLACK)
            wk = g.get("week")
            d.text((colL + wL, y + 4), fmt_reset(wk["reset"]) if wk else "", font=F(14), fill=MID, anchor="ra")
            y += 27
            d.text((colL, y + 20), "Tuần", font=F(16), fill=DARK, anchor="lm")
            wk_rem = _effective_rem(wk, now)
            bar(d, colL + 56, y, wL - 56, 40, wk_rem, alert_low=True)
            y += 46
            sh = g.get("short")
            d.text((colL, y + 12), "5 giờ", font=F(15), fill=DARK, anchor="lm")
            sh_rem = _effective_rem(sh, now)
            bar(d, colL + 56, y, wL - 56, 24, sh_rem, alert_low=True)
            if sh:
                d.text((colL + wL, y + 28), fmt_reset(sh["reset"]), font=F(13), fill=MID, anchor="ra")
            y += 50
        y = max(y, 104 + 235)

    # ---- 3. System ----
    y += 4
    section_title(d, colL, y, wL, "MÁY TÍNH")
    y += 42
    pc_online = True
    if CLOUD_MODE:
        ts = _pushed_pc.get("ts", 0)
        pc_online = (time.time() - ts) < 960
        s = _pushed_pc.get("sys", {})
        nd, nu, pd, pu = _pushed_pc.get("net", (0, 0, 0, 0))
    else:
        s = cached("sys", 20, sys_stats)
        nd, nu, pd, pu = net_stats()

    if not pc_online:
        ts_val = _pushed_pc.get("pc_ts") or _pushed_pc.get("ts")
        last_str = datetime.fromtimestamp(ts_val, VN_TZ).strftime("%H:%M %d/%m") if ts_val else "chưa kết nối"
        d.text((colL, y + 10), "Máy tính đang tắt / ngoại tuyến", font=FB(20), fill=DARK)
        d.text((colL, y + 40), f"Hoạt động lần cuối: {last_str}", font=F(17), fill=MID)
    else:
        rows = [("CPU", s.get("cpu"), ""),
                ("GPU", s.get("gpu"), f"{s.get('gpu_name','')} {s.get('gpu_temp',0):.0f}°C" if s.get("gpu") is not None else "N/A"),
                ("RAM", s.get("ram"), f"{s.get('ram_used',0):.1f}/{s.get('ram_total',0):.0f} GB")]
        for lbl, v, extra in rows:
            d.text((colL, y + 19), lbl, font=FB(19), fill=BLACK, anchor="lm")
            bar(d, colL + 56, y, 265, 38, v)
            d.text((colL + 332, y + 19), extra, font=F(17), fill=DARK, anchor="lm")
            y += 50
        y += 4
        d.text((colL, y + 14), "NET", font=FB(19), fill=BLACK, anchor="lm")
        d.text((colL + 56, y + 14), f"↓ {fmt_rate(nd)}   ↑ {fmt_rate(nu)}", font=FB(24), fill=BLACK, anchor="lm")
        d.text((colL + 56, y + 43), f"đỉnh 15 phút: ↓ {fmt_rate(pd)}  ↑ {fmt_rate(pu)}", font=F(15), fill=MID, anchor="lm")

    # ---- 5. Từ vựng TOEIC 600 (đổi mỗi giờ) & Pin Kindle ----
    cy = 610
    d.line([colL, cy, colL + wL, cy], fill=LIGHT, width=2)
    d.text((colL, cy + 16), "TỪ VỰNG TOEIC 600 · ĐỔI MỖI GIỜ", font=FB(15), fill=MID, anchor="lm")

    # Pin Kindle nhỏ gọn ở góc phải dòng tiêu đề
    bw, bh = 32, 16
    bx = colL + wL - bw - 6
    by = cy + 8
    bat_txt = f"{bat:.0f}%" + (" (Sạc)" if chg else "") if bat is not None else "--%"
    d.text((bx - 8, cy + 16), f"Pin: {bat_txt}", font=FB(15), fill=DARK, anchor="rm")
    d.rectangle([bx, by, bx + bw, by + bh], outline=BLACK, width=2, fill=WHITE)
    d.rectangle([bx + bw, by + 4, bx + bw + 4, by + bh - 4], fill=BLACK)
    if bat is not None:
        bfw = int((bw - 6) * max(0, min(100, bat)) / 100)
        if bfw > 0:
            d.rectangle([bx + 3, by + 3, bx + 3 + bfw, by + bh - 3], fill=BLACK if bat <= 20 else DARK)

    word, pos, meaning = hourly_toeic(now)
    wf = FB(36) if len(word) <= 16 else FB(30)
    d.text((colL, cy + 54), word, font=wf, fill=BLACK, anchor="lm")
    ww = d.textlength(word, font=wf)
    d.text((colL + ww + 12, cy + 58), f"({pos})", font=F(20), fill=MID, anchor="lm")

    mf = F(22)
    mlines = wrap_lines(d, meaning, mf, wL, max_lines=2)
    my = cy + 86
    for ln in mlines:
        d.text((colL, my), ln, font=mf, fill=DARK)
        my += 26

    # ---- 2. Markets ----
    y = 64
    section_title(d, colR, y, wR, "THỊ TRƯỜNG")
    y += 36
    btc = cached("btc", 120, get_btc)
    gold = cached("gold", 300, get_gold)
    vni = cached("vni", 120, get_vni)
    fng = cached("fng", 600, get_fng)

    def mrow(y, label, main, chg, sub=""):
        d.text((colR, y), label, font=F(15), fill=DARK)
        d.text((colR, y + 18), main, font=FB(28), fill=BLACK)
        if chg is not None:
            # Lùi phần trăm tăng giảm sang cạnh giá (cột giữa)
            d.text((colR + 185, y + 23), f"{arrow(chg)} {chg:+.2f}%", font=FB(20), fill=BLACK)
        if sub:
            d.text((colR + wR, y + 24), sub, font=F(15), fill=MID, anchor="ra")
        d.line([colR, y + 53, colR + wR, y + 53], fill=LIGHT, width=1)
        return y + 59

    y = mrow(y, "Bitcoin (USD)", f"${btc['price']:,.0f}" if "price" in btc else "—", btc.get("chg"), "24h")
    if "error" not in gold:
        sjc = f"SJC {gold['sjc_buy']:.1f}/{gold['sjc_sell']:.1f} tr" if "sjc_sell" in gold else ""
        y = mrow(y, "Vàng thế giới (USD/oz)", f"${gold['xau']:,.0f}" if "xau" in gold else "—", gold.get("xau_chg"), sjc)
    else:
        y = mrow(y, "Vàng", "—", None)
    y = mrow(y, "VN-Index", f"{vni['price']:,.2f}" if "price" in vni else "—", vni.get("chg"),
             f"{vni['diff']:+.2f} điểm" if "diff" in vni else "")

    # Chỉ số Tham lam & Sợ hãi (CoinMarketCap)
    d.text((colR, y), "Tham lam & Sợ hãi (CoinMarketCap)", font=F(15), fill=DARK)
    if "score" in fng:
        sc_val = fng["score"]
        d.text((colR, y + 18), f"{sc_val}/100", font=FB(27), fill=BLACK)
        d.text((colR + 120, y + 23), fng["label"], font=FB(19), fill=BLACK)
        bar(d, colR + 305, y + 22, wR - 305, 22, sc_val, label_in=False)
        if fng.get("yest") is not None:
            d.text((colR + wR, y), f"Hôm qua: {fng['yest']}", font=F(14), fill=MID, anchor="ra")
    else:
        d.text((colR, y + 18), "—", font=FB(27), fill=BLACK)
    d.line([colR, y + 53, colR + wR, y + 53], fill=LIGHT, width=1)
    y += 59

    # ---- 4. Events ----
    y += 4
    section_title(d, colR, y, wR, "LỊCH KINH TẾ SẮP TỚI")
    y += 38
    ev = cached("events", 1800, get_events)
    items = ev.get("list", [])
    if not items:
        d.text((colR, y), ev.get("error", "Không có sự kiện quan trọng"), font=F(17), fill=DARK)
    last_day = None
    for e in items:
        if y > H - 32:
            break
        day = e["t"].strftime("%d/%m")
        if day != last_day:
            wd = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"][e["t"].weekday()]
            d.text((colR, y), f"{wd} {day}" + ("  (đã qua)" if e["past"] else ""), font=FB(16), fill=MID)
            y += 22
            last_day = day
        if y > H - 26:
            break
        star = "●" if e["imp"] == "High" else "○"
        d.text((colR, y), f"{e['t'].strftime('%H:%M')}", font=FB(17), fill=BLACK)
        d.text((colR + 60, y), star, font=F(16), fill=BLACK)
        title = f"{VI_COUNTRY.get(e['c'], e['c'])}: {e['title']}"
        ft = F(17)
        maxw = wR - 82 - (96 if e["fc"] else 0)
        while d.textlength(title, font=ft) > maxw and len(title) > 5:
            title = title[:-2]
        if d.textlength(title, font=ft) > maxw or title != f"{VI_COUNTRY.get(e['c'], e['c'])}: {e['title']}":
            title = title.rstrip() + "…"
        d.text((colR + 80, y), title, font=ft, fill=MID if e["past"] else BLACK)
        if e["fc"]:
            d.text((colR + wR, y + 2), f"dự {e['fc']}", font=F(14), fill=MID, anchor="ra")
        y += 25

    # divider dọc
    d.line([colR - 18, 64, colR - 18, H - 14], fill=LIGHT, width=2)

    if scale != 1.0:
        img = img.resize((int(W * scale), int(H * scale)), Image.Resampling.LANCZOS)
    if rot:
        img = img.rotate(rot, expand=True)
    return img

# ----------------------------- HTTP -----------------------------
class H_(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path in ("/dash.png", "/preview.png"):
                rot = 0 if u.path == "/preview.png" else int(q.get("rot", [DEFAULT_ROT])[0])
                sc = float(q.get("scale", ["1"])[0])
                bat_s = q.get("bat", [""])[0]
                bat = float(bat_s) if bat_s.replace(".", "", 1).isdigit() else None
                chg = q.get("chg", ["0"])[0] == "1"
                buf = io.BytesIO()
                render(rot, sc, bat=bat, chg=chg).save(buf, "PNG")
                self._send(200, "image/png", buf.getvalue())
            elif u.path == "/kindle":
                # Trang tối giản cho Experimental Browser của Kindle 5.6.1.1 (chạm ảnh để xoay chiều)
                rot = int(q.get("rot", ["90"])[0])
                nxt = {90: 270, 270: 0, 0: 90}.get(rot, 90)
                html = (
                    '<!DOCTYPE html><html><head><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">'
                    '<meta http-equiv="refresh" content="900">'
                    '<title>Kindle Dash</title></head>'
                    '<body style="margin:0;padding:0;background:#fff;overflow:hidden;text-align:center">'
                    f'<a href="/kindle?rot={nxt}" style="display:block;border:0;text-decoration:none">'
                    f'<img id="d" src="/dash.png?rot={rot}&t={int(time.time())}" style="width:100%;height:auto;border:0;display:block">'
                    '</a>'
                    '<script type="text/javascript">'
                    f'setInterval(function(){{var i=document.getElementById("d");if(i)i.src="/dash.png?rot={rot}&t="+(new Date().getTime());}},900000);'
                    '</script></body></html>'
                )
                self._send(200, "text/html; charset=utf-8", html.encode())
            elif u.path == "/cloud_url.txt":
                txt = ""
                if os.path.exists(CLOUD_URL_FILE):
                    with open(CLOUD_URL_FILE, encoding="utf-8") as f:
                        txt = f.read().strip()
                self._send(200, "text/plain; charset=utf-8", txt.encode("utf-8"))
            elif u.path == "/":
                html = ('<html><meta http-equiv="refresh" content="900"><body style="background:#888;margin:20px">'
                        '<img src="/preview.png" style="max-width:100%;box-shadow:0 0 20px #000"></body></html>')
                self._send(200, "text/html; charset=utf-8", html.encode())
            else:
                self._send(404, "text/plain", b"not found")
        except Exception as e:
            self._send(500, "text/plain; charset=utf-8", f"error: {e}".encode())

    def do_POST(self):
        u = urlparse(self.path)
        if u.path == "/api/pc":
            if self.headers.get("X-Token") != PUSH_TOKEN:
                return self._send(403, "text/plain", b"forbidden")
            ln = int(self.headers.get("Content-Length", "0"))
            data = json.loads(self.rfile.read(ln).decode("utf-8"))
            _pushed_pc.update(data, ts=time.time(), pc_ts=time.time())
            try:
                with open(PC_STATE_FILE, "w", encoding="utf-8") as f:
                    json.dump(_pushed_pc, f)
            except Exception:
                pass
            return self._send(200, "text/plain", b"ok")
        self._send(404, "text/plain", b"not found")

    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *a):
        try:
            print(datetime.now().strftime("%H:%M:%S"), self.client_address[0], fmt % a)
        except Exception:
            pass

if __name__ == "__main__":
    try:
        srv = ThreadingHTTPServer(("0.0.0.0", PORT), H_)
    except OSError:
        raise SystemExit(0)
    print(f"Kindle dashboard: http://localhost:{PORT}/  (Kindle: /dash.png)")
    srv.serve_forever()
