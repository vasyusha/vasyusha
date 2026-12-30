"""Обновление статистики профиля. Используется только стандартная библиотека Python."""
import json
import os
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

USER = "vasyusha"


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


README = Path(__file__).resolve().parents[1] / "README.md"
START = "<!-- stats:start -->"
END = "<!-- stats:end -->"


def render(values, languages):
    total = sum(languages.values())
    if not total:
        raise ValueError("Нет данных о языках")
    items = sorted(languages.items(), key=lambda item: (-item[1], item[0]))
    if len(items) > 6:
        items = items[:5] + [("Другие", sum(n for _, n in items[5:]))]
    rows = [
        "| Публичные репозитории | Коммиты за 365 дней | Звёзды |",
        "| ---: | ---: | ---: |",
        f"| **{values[0]}** | **{values[1]}** | **{values[2]}** |",
        "",
        "| Язык | Доля по объёму кода |",
        "| --- | ---: |",
    ]
    for name, count in items:
        share = count / total * 100
        label = f"{share:.1f}".replace(".", ",") + "%" if share >= .05 else "&lt;0,1%"
        rows.append(f"| {name} | {label} |")
    date = datetime.now(timezone.utc).strftime("%d.%m.%Y")
    rows.extend(["", f"<sub>Обновлено {date} UTC · Публичные репозитории без форков. Мои коммиты в основных ветках.</sub>"])
    return "\n".join(rows)


def replace_stats(text, block):
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) >= text.index(END):
        raise ValueError("Проверьте границы блока статистики")
    return text.split(START)[0] + START + "\n\n" + block + "\n\n" + END + text.split(END)[1]


if __name__ == "__main__":
    text = README.read_text(encoding="utf-8")
    README.write_text(replace_stats(text, render(*collect())), encoding="utf-8")
