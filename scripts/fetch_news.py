#!/usr/bin/env python3
"""
天气新闻增量更新脚本
------------------------------------------------
只更新 data/weather.json 中的 news 字段，不触碰天气数据（districts / updated_at 等）。
复用 fetch_weather.py 的 fetch_news()，保证两条工作流抓到的新闻结构一致。

用法：
    python scripts/fetch_news.py

行为：
    - 抓取失败（无结果）时保留原有新闻，不写文件
    - 新闻与上次完全相同时不写文件（避免无意义的提交）
    - 有变化时才原子写入，并记录 news_updated_at
"""

import json
import os
import sys
import tempfile
from datetime import datetime

from fetch_weather import BEIJING_TZ, fetch_news

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(BASE_DIR, "data", "weather.json")


def main():
    if not os.path.exists(DATA_PATH):
        raise RuntimeError("数据文件不存在：%s（请先运行 fetch_weather.py）" % DATA_PATH)

    with open(DATA_PATH, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    old_news = data.get("news", [])
    new_news = fetch_news(limit=12)

    if not new_news:
        print("[SKIP] 新闻抓取失败，保留原有 %d 条新闻" % len(old_news))
        return

    if new_news == old_news:
        print("[SKIP] 新闻无变化，保持原有 %d 条" % len(old_news))
        return

    data["news"] = new_news
    data["news_updated_at"] = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S")

    # 原子写入：先写临时文件再替换，避免并发读时出现半截 JSON
    directory = os.path.dirname(DATA_PATH)
    fd, tmp = tempfile.mkstemp(prefix="weather-", suffix=".json", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, DATA_PATH)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

    print("[OK] 新闻已更新：%d 条，时间 %s" % (len(new_news), data["news_updated_at"]))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print("[ERROR] %s" % exc, file=sys.stderr)
        sys.exit(1)
