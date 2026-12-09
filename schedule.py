"""Графік Львівобленерго: завантаження і розбір. Тут немає нічого про Discord."""
import html
import json
import re
import urllib.request
from datetime import datetime, timedelta

DATE = r"(\d{2}\.\d{2}\.\d{4})"


def fetch(url):
    request = urllib.request.Request(url, headers={
        "User-Agent": "svitlo-bot", "Accept": "application/ld+json"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return parse(json.load(response))


def parse(response):
    """{"2026-12-08": {"update": "...", "groups": {"1.1": [["02:00","05:30"]]}}}"""
    members = response.get("hydra:member") or response.get("member")
    if not members:
        raise ValueError("сайт повернув відповідь невідомого формату")
    days, mentions_groups = {}, False
    for item in members[0].get("menuItems", []):
        raw = item.get("rawHtml") or item.get("rawMobileHtml") or ""
        text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", raw)
        text = html.unescape(re.sub(r"<[^>]+>", "", text)).replace("\xa0", " ")
        mentions_groups |= "Група" in text
        date = re.search(r"відключень на\s+" + DATE, text)
        if not date:
            continue
        key = datetime.strptime(date[1], "%d.%m.%Y").date().isoformat()
        stamp = re.search(r"станом на\s+(\d{2}:\d{2})\s+" + DATE, text)
        update = f"{stamp[2]} {stamp[1]}" if stamp else "невідомо"
        groups = {}
        for group, rest in re.findall(r"Група\s+(\d\.\d)\.?\s*([^\n]*)", text):
            times = re.findall(r"з\s+(\d{1,2}:\d{2})\s+до\s+(\d{1,2}:\d{2})", rest)
            if times:
                groups[group] = [list(t) for t in times]
            elif re.search(r"Електроенергія є", rest):
                groups[group] = []
            else:
                groups[group] = rest.strip()  # незнайомий текст показуємо як є
        if groups:
            days[key] = {"update": update, "groups": groups}
    if mentions_groups and not days:
        raise ValueError("не вдалося розібрати текст графіка, мабуть сайт його змінив")
    return days


def day(data, group, date):
    """Список відключень, рядок із сайту або None, якщо графіка ще немає."""
    return data.get(date.isoformat(), {}).get("groups", {}).get(group)


def minutes(clock):
    hours, mins = clock.split(":")
    return int(hours) * 60 + int(mins)


def describe(value):
    if value is None:
        return "Графіка ще немає."
    if isinstance(value, str):
        return value or "Не вдалося розібрати, глянь на сайті."
    if not value:
        return "🟢 Відключень не заплановано."
    lines = [f"🔴 немає світла: {start}–{end}" for start, end in value]
    total = sum((minutes(end) - minutes(start)) % 1440 for start, end in value)
    return "\n".join(lines) + f"\nРазом без світла: {total / 60:g} год"


def message(data, group, date):
    update = data.get(date.isoformat(), {}).get("update", "невідомо")
    return (f"**Група {group}, {date:%d.%m}**\n{describe(day(data, group, date))}"
            f"\n-# Станом на: {update}")


def today():
    return datetime.now().date()  # час має бути київський


def tomorrow():
    return today() + timedelta(days=1)


def short(value):
    if value is None:
        return "—"
    if isinstance(value, str):
        return "❓ " + (value[:80] or "не вдалося розібрати")
    if not value:
        return "🟢 без відключень"
    times = ", ".join(f"{start}–{end}" for start, end in value)
    total = sum((minutes(end) - minutes(start)) % 1440 for start, end in value)
    return f"🔴 {times} ({total / 60:g} год)"


def order(name):
    return [int(part) if part.isdigit() else 0 for part in name.split(".")]


def message_all(data, date, groups="all", changed=()):
    """Усі групи на день одним повідомленням; змінені позначені ✏️."""
    found = data.get(date.isoformat())
    if not found:
        return f"**{date:%d.%m}**\nГрафіка ще немає."
    names = sorted(found["groups"] if groups == "all" else groups, key=order)
    lines = [f"**Графік на {date:%d.%m}**"]
    for name in names:
        mark = "✏️ " if name in changed else ""
        lines.append(f"{mark}**{name}**: {short(found['groups'].get(name))}")
    lines.append(f"-# Станом на: {found['update']}")
    return "\n".join(lines)
