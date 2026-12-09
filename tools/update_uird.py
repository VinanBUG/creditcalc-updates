"""
Оновлює UIRD у products.json за даними Мінфіну:
https://index.minfin.com.ua/ua/banks/deposit/index/

    python tools/update_uird.py [шлях до products.json]

Бере гривневий UIRD 3M і 12M на останню дату, записує їх у "uird", "uird12", "uirdDate"
і перераховує в текстах умов підказки на кшталт «UIRD 3M + 4% ≈ 17,1%».
Якщо нічого не змінилося, файл не чіпає. Код виходу 0, коли все гаразд (зі змінами чи без).
Щодня запускається на GitHub (.github/workflows/uird.yml у репозиторії creditcalc-updates).
"""
import html
import json
import os
import re
import sys
import urllib.request

URL = "https://index.minfin.com.ua/ua/banks/deposit/index/"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def fetch():
    req = urllib.request.Request(URL, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36",
        "Accept-Language": "uk-UA,uk;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def parse(page):
    """Повертає (дата ISO, UIRD 3M, UIRD 12M) з першої таблиці сторінки."""
    i = page.find("<table")
    if i < 0:
        raise ValueError("на сторінці немає таблиці")
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page[i:i + 8000])))
    d = re.search(r"на (\d{1,2})\.(\d{1,2})\.(\d{4})", text)
    m3 = re.search(r"3 місяці (\d+[,.]\d+)", text)
    m12 = re.search(r"12 місяців (\d+[,.]\d+)", text)
    if not (d and m3 and m12):
        raise ValueError("не вдалося знайти дату або ставки UIRD")
    num = lambda s: float(s.replace(",", "."))
    u3, u12 = num(m3.group(1)), num(m12.group(1))
    if not (0 < u3 < 100 and 0 < u12 < 100):
        raise ValueError(f"дивні значення UIRD: {u3}, {u12}")
    date = f"{d.group(3)}-{int(d.group(2)):02d}-{int(d.group(1)):02d}"
    return date, u3, u12


def pct(v):
    """17.1 -> '17,1', 18.0 -> '18'."""
    return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def num(s):
    return float(s.replace(",", "."))


def rewrite(text, u3, u12):
    text = re.sub(r"UIRD 3M ≈ [\d,]+%", f"UIRD 3M ≈ {pct(u3)}%", text)
    text = re.sub(r"UIRD 3M \+ ([\d,]+)% ≈ [\d,]+%",
                  lambda m: f"UIRD 3M + {m.group(1)}% ≈ {pct(u3 + num(m.group(1)))}%", text)
    text = re.sub(r"UIRD 12M \+ ([\d,]+)% \(≈ [\d,]+%\)",
                  lambda m: f"UIRD 12M + {m.group(1)}% (≈ {pct(u12 + num(m.group(1)))}%)", text)
    return text


def apply(data, date, u3, u12):
    """Записує UIRD у словник products.json. Повертає True, якщо щось змінилося."""
    before = json.dumps(data, ensure_ascii=False, sort_keys=True)
    data["uird"] = u3
    data["uird12"] = u12
    data["uirdDate"] = date
    if isinstance(data.get("note"), str):
        data["note"] = rewrite(data["note"], u3, u12)
    for p in data.get("products", []):
        for key in ("subtitle", "title"):
            if isinstance(p.get(key), str):
                p[key] = rewrite(p[key], u3, u12)
        if isinstance(p.get("conditions"), list):
            p["conditions"] = [rewrite(c, u3, u12) if isinstance(c, str) else c for c in p["conditions"]]
    return json.dumps(data, ensure_ascii=False, sort_keys=True) != before


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "updates", "products.json")
    date, u3, u12 = parse(fetch())
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    old = data.get("uirdDate")
    if old and old > date:
        print(f"У файлі новіші дані ({old}), ніж на сайті ({date}) — нічого не змінюю.")
        return
    if not apply(data, date, u3, u12):
        print(f"UIRD без змін: 3M {pct(u3)}%, 12M {pct(u12)}% на {date}.")
        return
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"UIRD оновлено: 3M {pct(u3)}%, 12M {pct(u12)}% на {date}.")


if __name__ == "__main__":
    main()
