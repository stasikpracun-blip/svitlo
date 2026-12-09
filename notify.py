"""Одна перевірка і повідомлення через вебхук. Для GitHub Actions."""
import json
import os
import urllib.request
from datetime import date
from pathlib import Path

import config
import schedule

STATE_FILE = Path(__file__).with_name("seen.json")
GROUPS = getattr(config, "GROUPS", "all")  # "all" або список, напр. ["1.1", "1.2"]


def send(text):
    request = urllib.request.Request(
        os.environ["WEBHOOK_URL"], data=json.dumps({"content": text[:2000]}).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "svitlo-bot"})
    urllib.request.urlopen(request, timeout=20).close()


def keep_recent(seen):
    result = {}
    for key, value in seen.items():
        try:
            if date.fromisoformat(key) >= schedule.today():
                result[key] = value
        except ValueError:
            pass  # старий формат запису
    return result


def main():
    seen = keep_recent(json.loads(STATE_FILE.read_text("utf-8")) if STATE_FILE.exists() else {})
    data = schedule.fetch(config.DATA_URL)
    for day in (schedule.today(), schedule.tomorrow()):
        found = data.get(day.isoformat())
        if not found:
            continue
        names = found["groups"] if GROUPS == "all" else GROUPS
        current = {n: found["groups"].get(n) for n in names}
        old = seen.get(day.isoformat())
        if old == current:
            continue
        changed = [n for n in current if old is not None and old.get(n) != current[n]]
        title = "🔄 Графік змінився" if old is not None else "🆕 З'явився графік"
        send(f"{title}\n{schedule.message_all(data, day, GROUPS, changed)}")
        seen[day.isoformat()] = current
        STATE_FILE.write_text(json.dumps(seen), "utf-8")


if __name__ == "__main__":
    main()
