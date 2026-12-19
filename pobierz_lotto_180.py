import json
import os
import random
import re
import time
from datetime import datetime, timedelta
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

URLS = [
    "https://www.multipasko.pl/wyniki-lotto/duzy-lotek/",
    "https://www.multipasko.pl/wyniki-lotto/",
]
OUTPUT_FILE = "wyniki_duzy_lotek_180dni.json"
ALLOWED_WEEKDAYS = {1, 3, 5}  # 1=wtorek, 3=czwartek, 5=sobota

DATE_RE = re.compile(r"\b(\d{2}[.\-/]\d{2}[.\-/]\d{4})\b")
DRAW_NO_RE = re.compile(r"\b(\d{4,6})\b")
GOLD_HINT_RE = re.compile(r"(gold|yellow|ball|kula|kulka|num|wynik|circle|lotto)", re.I)


class LottoTableParser(HTMLParser):
    """Parsuje wiersze <tr> i zbiera liczby wyłącznie ze złotych kółek w danym wierszu."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self._in_tr = False
        self._tr_text = []
        self._gold_stack = []  # stos głębokości tagów traktowanych jako "złote kółko"
        self._gold_buffers = []
        self._row_gold_numbers = []

    def _is_gold_element(self, tag, attrs):
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        combined = " ".join([
            tag.lower(),
            attr_map.get("class", ""),
            attr_map.get("style", ""),
            attr_map.get("data-color", ""),
            attr_map.get("alt", ""),
        ])
        if re.search(r"(gold|yellow|amber|faf082|ffd700|facc15|fde047|zolte|zlote)", combined, re.I):
            return True
        if tag.lower() in ("span", "div", "li", "td") and GOLD_HINT_RE.search(attr_map.get("class", "")):
            return True
        return False

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "tr":
            self._in_tr = True
            self._tr_text = []
            self._gold_stack = []
            self._gold_buffers = []
            self._row_gold_numbers = []
            return

        if not self._in_tr:
            return

        if self._gold_stack or self._is_gold_element(tag, attrs):
            self._gold_stack.append(tag.lower())
            self._gold_buffers.append([])

    def handle_endtag(self, tag):
        if not self._in_tr:
            return

        t = tag.lower()
        if self._gold_stack:
            self._gold_stack.pop()
            buf = "".join(self._gold_buffers.pop()).strip()
            if not self._gold_stack:
                m = re.fullmatch(r"0?([1-9]|[1-4][0-9])", buf)
                if m:
                    val = int(m.group(1))
                    if val not in self._row_gold_numbers:
                        self._row_gold_numbers.append(val)

        if t == "tr":
            self._in_tr = False
            row_text = " ".join(self._tr_text)
            date_match = DATE_RE.search(row_text)
            if date_match and len(self._row_gold_numbers) >= 6:
                nums = self._row_gold_numbers[:6]
                draw_no = None
                for cand in DRAW_NO_RE.findall(row_text):
                    if cand not in date_match.group(1):
                        draw_no = int(cand)
                        break
                self.rows.append({
                    "draw_no": draw_no,
                    "date_raw": date_match.group(1),
                    "numbers": nums,
                })

    def handle_data(self, data):
        if not self._in_tr:
            return
        text = data.strip()
        if not text:
            return
        self._tr_text.append(text)
        if self._gold_buffers:
            self._gold_buffers[-1].append(text)


def fetch_html_with_retry(url: str, retries: int = 4) -> str:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "pl-PL,pl;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": "https://www.multipasko.pl/",
        "Connection": "keep-alive",
    }

    for attempt in range(1, retries + 1):
        req = Request(url, headers=headers)
        try:
            with urlopen(req, timeout=25) as resp:
                return resp.read().decode("utf-8", errors="ignore")
        except HTTPError as err:
            if err.code in (429, 500, 502, 503, 504) and attempt < retries:
                sleep_s = (2 ** attempt) * 3 + random.uniform(1.0, 4.0)
                print(f"HTTP {err.code} dla {url} (próba {attempt}/{retries}) — czekam {sleep_s:.1f}s...")
                time.sleep(sleep_s)
                continue
            raise
        except URLError:
            if attempt < retries:
                sleep_s = (2 ** attempt) * 2 + random.uniform(0.5, 2.5)
                print(f"Błąd sieci dla {url} (próba {attempt}/{retries}) — czekam {sleep_s:.1f}s...")
                time.sleep(sleep_s)
                continue
            raise
    return ""


def parse_draws_from_gold_balls(html: str):
    parser = LottoTableParser()
    parser.feed(html)

    cutoff = (datetime.now() - timedelta(days=180)).date()
    by_date = {}

    for row in parser.rows:
        d_norm = row["date_raw"].replace("/", ".").replace("-", ".")
        try:
            dt = datetime.strptime(d_norm, "%d.%m.%Y").date()
        except ValueError:
            continue

        if dt < cutoff or dt.weekday() not in ALLOWED_WEEKDAYS:
            continue

        nums = row["numbers"]
        if len(nums) != 6 or len(set(nums)) != 6:
            continue

        iso = dt.isoformat()
        by_date[iso] = {
            "id": f"{iso}-22:00-{row['draw_no'] or 'lotto'}",
            "drawNo": row["draw_no"],
            "date": iso,
            "time": "22:00",
            "status": "published",
            "numbers": sorted(nums),
        }

    return sorted(by_date.values(), key=lambda x: x["date"], reverse=True)


def load_existing_draws():
    if not os.path.exists(OUTPUT_FILE):
        return []
    try:
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def main():
    html = ""
    last_err = None

    for url in URLS:
        try:
            html = fetch_html_with_retry(url)
            if html:
                break
        except HTTPError as err:
            last_err = err
            print(f"Nie udało się pobrać {url}: HTTP {err.code}")

    if not html:
        if os.path.exists(OUTPUT_FILE):
            print("Brak odpowiedzi z serwera — zachowano istniejący plik JSON.")
            return
        if last_err is not None:
            raise last_err
        raise RuntimeError("Nie udało się pobrać HTML z żadnego źródła.")

    fresh_draws = parse_draws_from_gold_balls(html)
    if not fresh_draws:
        print("Parser nie znalazł złotych kółek w HTML (sprawdź klasy CSS na stronie) — zachowano istniejący plik.")
        return

    # Scal z istniejącym plikiem po dacie, żeby nie gubić starszych losowań z 180 dni,
    # jeśli strona zwraca tylko np. ostatnie kilkanaście/kilkadziesiąt wierszy.
    cutoff = (datetime.now() - timedelta(days=180)).date().isoformat()
    merged = {}
    for item in load_existing_draws():
        if isinstance(item, dict) and item.get("date") and item["date"] >= cutoff:
            merged[item["date"]] = item
    for item in fresh_draws:
        merged[item["date"]] = item

    result = sorted(merged.values(), key=lambda x: x["date"], reverse=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"Zapisano {len(result)} losowań Lotto (nowych/zaktualizowanych: {len(fresh_draws)}) do {OUTPUT_FILE}.")


if __name__ == "__main__":
    main()
