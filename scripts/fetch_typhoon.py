#!/usr/bin/env python3
"""
台风数据抓取脚本（浙江省台风网站）
------------------------------------------------
数据源：中央气象台台风网官方接口（typhoon.nmc.cn），权威、免费、免 Key。
仅引用公开发布的台风路径与强度信息，用于信息展示，不作为防灾决策依据。

抓取内容：
    - 当前活跃台风列表（status=start）
    - 每个台风的完整路径（历史实况 + 中央气象台预报）
    - 无活跃台风时，自动选取最近一个历史台风作为展示主体，并标记 active=false

输出：data/typhoon.json —— 前端 index.html 读取的结构。

用法：
    python scripts/fetch_typhoon.py
"""

import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

BEIJING_TZ = timezone(timedelta(hours=8))
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(BASE_DIR, "data", "typhoon.json")

NMC_LIST = "http://typhoon.nmc.cn/weatherservice/typhoon/jsons/list_default"
NMC_VIEW = "http://typhoon.nmc.cn/weatherservice/typhoon/jsons/view_%s"

# 台风等级代码 -> (中文, 强度级别 0-5 用于配色)
LEVEL_MAP = {
    "TD": ("热带低压", 1), "TS": ("热带风暴", 2), "STS": ("强热带风暴", 3),
    "TY": ("台风", 4), "STY": ("强台风", 5), "SuperTY": ("超强台风", 5),
}


def http_get(url, retries=3, timeout=25):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; ZJ-Typhoon-Bot/1.0)"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", "ignore")
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("请求失败 %s : %s" % (url, last))


def parse_jsonp(text):
    """兼容 callback(({...})) 双括号与 callback({...}) 单括号两种 JSONP 格式。"""
    m = re.search(r"\(\((\{.*\})\)\)", text, re.S) or re.search(r"\((\{.*\})\)", text, re.S)
    if not m:
        m = re.search(r"(\{.*\})", text, re.S)
    if not m:
        raise RuntimeError("无法解析 JSONP 响应")
    return json.loads(m.group(1))


def fetch_list():
    """获取台风列表。返回 [(id, en, cn, no, status, desc), ...]"""
    url = "%s?t=%d&callback=typhoon_jsons_list_default" % (NMC_LIST, int(time.time() * 1000))
    items = parse_jsonp(http_get(url)).get("typhoonList", [])
    result = []
    for v in items:
        # [id, en, cn, no, no2, fullNo, desc, status]
        if not isinstance(v, list) or len(v) < 8:
            continue
        result.append({
            "id": str(v[0]),
            "en": v[1] or "",
            "cn": v[2] or "无名",
            "no": str(v[3] or v[4] or ""),
            "desc": (v[6] or "").strip(),
            "status": v[7] or "stop",
        })
    return result


def parse_point(p):
    """解析单个路径点数组为结构化字典。"""
    # [id, time, ts, level, lng, lat, pressure, wind, dir, move, circles, forecast, extra]
    try:
        level = p[3] or "TD"
        wind = int(p[7] or 0)          # m/s
        pressure = int(p[6] or 0)      # hPa
        move_dir = p[8] or ""
        move_speed = int(p[9] or 0)    # km/h
        lng = float(p[4]); lat = float(p[5])
        time_str = str(p[1] or "")
        if len(time_str) == 12:
            time_str = "%s-%s-%s %s:%s" % (time_str[0:4], time_str[4:6], time_str[6:8], time_str[8:10], time_str[10:12])
        cn, scale = LEVEL_MAP.get(level, (level, 2))

        # 预报：取中央气象台 BABJ
        forecasts = []
        if len(p) > 11 and isinstance(p[11], dict):
            babj = p[11].get("BABJ", []) or []
            for f in babj:
                # [hour, basetime, lng, lat, pressure, wind, org, level]
                if not isinstance(f, list) or len(f) < 8:
                    continue
                fl = f[7] or "TD"
                fcn, fscale = LEVEL_MAP.get(fl, (fl, 2))
                forecasts.append({
                    "hour": int(f[0] or 0),
                    "lng": float(f[2]), "lat": float(f[3]),
                    "pressure": int(f[4] or 0), "wind": int(f[5] or 0),
                    "level": fl, "level_cn": fcn, "scale": fscale,
                })
        return {
            "time": time_str,
            "lng": lng, "lat": lat,
            "level": level, "level_cn": cn, "scale": scale,
            "pressure": pressure, "wind": wind,
            "move_dir": move_dir, "move_speed": move_speed,
            "forecasts": forecasts,
        }
    except (ValueError, TypeError, IndexError) as exc:
        print("[WARN] 跳过异常路径点: %s" % exc, file=sys.stderr)
        return None


def fetch_detail(typhoon):
    """抓取单个台风的完整路径。"""
    tid = typhoon["id"]
    url = "%s?t=%d&callback=typhoon_jsons_view_%s" % (NMC_VIEW % tid, int(time.time() * 1000), tid)
    data = parse_jsonp(http_get(url)).get("typhoon", [])
    if not isinstance(data, list) or len(data) < 9 or not isinstance(data[8], list):
        raise RuntimeError("台风 %s 详情数据异常" % tid)

    points = []
    for raw in data[8]:
        if not isinstance(raw, list):
            continue
        pt = parse_point(raw)
        if pt:
            points.append(pt)

    # 按时间排序，确保历史路径连贯
    points.sort(key=lambda x: x["time"])
    if not points:
        raise RuntimeError("台风 %s 无有效路径点" % tid)

    last = points[-1]
    return {
        "id": tid,
        "name": typhoon["cn"],
        "name_en": typhoon["en"],
        "no": typhoon["no"],
        "status": typhoon["status"],
        "active": typhoon["status"] == "start",
        "desc": typhoon["desc"],
        "level": last["level"],
        "level_cn": last["level_cn"],
        "scale": last["scale"],
        "lat": last["lat"], "lng": last["lng"],
        "pressure": last["pressure"], "wind": last["wind"],
        "move_dir": last["move_dir"], "move_speed": last["move_speed"],
        "last_time": last["time"],
        "points": points,
        "forecast": last["forecasts"],
    }


def main():
    listing = fetch_list()
    active = [t for t in listing if t["status"] == "start"]
    # 无活跃台风时，取最近的历史台风（列表按时间倒序，取第一条）
    display = active if active else (listing[:1] if listing else [])
    print("[OK] 台风列表 %d 个，活跃 %d 个，展示 %d 个" % (len(listing), len(active), len(display)))

    typhoons = []
    for t in display[:6]:  # 最多展示 6 个
        try:
            detail = fetch_detail(t)
            typhoons.append(detail)
            print("[OK] %s %s 路径点 %d 预报 %d" % (
                detail["no"], detail["name"], len(detail["points"]), len(detail["forecast"])))
        except Exception as exc:  # noqa: BLE001
            print("[WARN] 抓取 %s 详情失败: %s" % (t["cn"], exc), file=sys.stderr)

    if not typhoons:
        raise RuntimeError("未抓取到任何台风数据")

    output = {
        "updated_at": datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "source": "中央气象台台风网 (typhoon.nmc.cn)",
        "has_active": bool(active),
        "active_count": len(active),
        "typhoons": typhoons,
    }
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(output, fh, ensure_ascii=False, indent=2)
    print("[OK] 已写入 %s" % OUT_PATH)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print("[ERROR] %s" % exc, file=sys.stderr)
        sys.exit(1)
