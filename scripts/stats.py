"""Обновление карточек профиля. Используется только стандартная библиотека Python."""
import json
import os
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree

USER = "vasyusha"
ASSETS = Path(__file__).resolve().parents[1] / "assets"
COLORS = ["#9D8BFF", "#56D6D1", "#679FFA", "#FFB867", "#F28CB9", "#A9B6D0"]


def get(path, **params):
    headers = {"User-Agent": "vasyusha-profile", "Accept": "application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    request = Request("https://api.github.com" + path + "?" + urlencode(params), headers=headers)
    for attempt in range(3):
        try:
            with urlopen(request, timeout=25) as response:
                return json.load(response)
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def pages(path, **params):
    for page in range(1, 10001):
        rows = get(path, page=page, per_page=100, **params)
        yield from rows
        if len(rows) < 100:
            return


def collect():
    # Только собственные публичные репозитории. Форки и служебные коммиты бота исключены.
    repos = [r for r in pages(f"/users/{USER}/repos", type="owner")
             if not r["private"] and not r["fork"] and r["owner"]["login"].lower() == USER]
    if not repos:
        raise ValueError("Нет данных о репозиториях")
    since = (datetime.now(timezone.utc) - timedelta(days=365)).isoformat(timespec="seconds")
    languages = Counter()
    commits = set()
    for repo in repos:
        path = "/repos/" + repo["full_name"]
        languages.update(get(path + "/languages"))
        if repo["size"] or repo["pushed_at"]:
            try:
                for commit in pages(path + "/commits", author=USER, since=since):
                    commits.add(commit["sha"])
            except OSError as error:
                if getattr(error, "code", None) != 409 or repo["size"]:
                    raise
    return [len(repos), len(commits), sum(r["stargazers_count"] for r in repos)], languages


def card(title, number, content):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="480" height="232" viewBox="0 0 480 232">
<title>{title}</title>
<rect x=".75" y=".75" width="478.5" height="230.5" rx="19" fill="#171827" stroke="#38384F" stroke-width="1.5"/>
<g font-family="Segoe UI,Arial,sans-serif" fill="#F6F5FF">
<text x="26" y="40" font-weight="700" font-size="21">{title}</text>
<text x="451" y="39" text-anchor="end" font-family="monospace" font-size="13" fill="#A99BFF">/ {number}</text>
<path d="M26 57H454" stroke="#38384F"/>
{content}
</g></svg>
"""


def overview(values):
    rows = []
    labels = ["Публичные репозитории", "Коммиты за 365 дней", "Звёзды репозиториев"]
    icons = ["M3 2h14v16H3z M7 2v16 M10 7h4", "M0 10h5m10 0h5 M15 10a5 5 0 1 1-10 0a5 5 0 1 1 10 0", "M10 1l3 6 6 1-4.5 4.5 1 6-5.5-3-5.5 3 1-6L1 8l6-1z"]
    for i, (label, value, icon) in enumerate(zip(labels, values, icons)):
        y = 92 + i * 51
        rows.append(f"""<g transform="translate(0 {y})">
<rect x="26" y="-17" width="34" height="34" rx="10" fill="#2C2949"/>
<path transform="translate(33 -10)" d="{icon}" stroke="#B6A9FF" fill="none" stroke-width="1.7" stroke-linejoin="round"/>
<text x="75" y="6" fill="#D6D8E9" font-size="17">{label}</text>
<text x="452" y="8" text-anchor="end" font-weight="700" font-size="25">{value}</text></g>""")
    return card("Активность на GitHub", "01", "".join(rows))


def breakdown(languages):
    from html import escape
    total = sum(languages.values())
    if not total:
        raise ValueError("Нет данных о языках")
    items = sorted(languages.items(), key=lambda item: (-item[1], item[0]))
    if len(items) > 6:
        items = items[:5] + [("Другие", sum(n for _, n in items[5:]))]
    offset = 0
    rows = ['<g transform="translate(99 144)">']
    for i, (label, count) in enumerate(items):
        share = count / total * 100
        color = COLORS[i]
        y = (i - (len(items) - 1) / 2) * 24
        percent = f"{share:.1f}".replace(".", ",") + "%" if share >= .05 else "&lt;0,1%"
        rows.append(f"""<circle r="60" fill="none" stroke="{color}" stroke-width="17" pathLength="100" stroke-dasharray="{share:.6f} 100" stroke-dashoffset="{-offset:.6f}" transform="rotate(-90)"/>
<circle cx="105" cy="{y}" r="5" fill="{color}"/>
<text x="119" y="{y+5}" font-size="16" fill="#D6D8E9">{escape(label[:17])}</text>
<text x="353" y="{y+5}" font-size="16" text-anchor="end" font-weight="600">{percent}</text>""")
        offset += share
    rows.append(f'<text text-anchor="middle" y="9" font-size="25" font-weight="700">{escape(items[0][0][:6])}</text></g>')
    return card("Языки по объёму кода", "02", "".join(rows))


if __name__ == "__main__":
    values, languages = collect()
    outputs = {"github.svg": overview(values), "languages.svg": breakdown(languages)}
    for image in outputs.values():
        ElementTree.fromstring(image)
    for name, image in outputs.items():
        (ASSETS / name).write_text(image, encoding="utf-8")
    print(values, languages)
