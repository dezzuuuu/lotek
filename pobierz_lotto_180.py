import json
import os
import random
import re
import time
from datetime import datetime, timedelta
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE_URLS = [
    "https://www.multipasko.pl/wyniki-lotto/duzy-lotek/",
    "https://www.multipasko.pl/wyniki-lotto/",
]
OUTPUT_FILE = "wyniki_duzy_lotek_180dni.json"
ALLOWED_WEEKDAYS = {1, 3, 5}  # 1=wtorek, 3=czwartek, 5=sobota
DATE_RE = re.compile(r"\b(\d{2}[.\-/]\d{2}[.\-/]\d{4})\b")


class RowParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.trs = []
        self._in_tr = False
        self._buf = []
        self._gold_buf = []
        self._in_gold = False
        self._gold_depth = 0
        self._row_gold = []

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if t == "tr":
            self._in_tr = True
            self._buf = []
            self._row_gold = []
            self._in_gold = False
            self._gold_depth = 0
            return
        if not self._in_tr:
            return
        attrs_str = " ".join(f"{k}={v or ''}" for k, v in attrs).lower()
        is_gold = any(k in attrs_str for k in ("gold", "yellow", "amber", "faf082", "ffd700", "facc15", "ball", "kula"))
        if self._in_gold:
            self._gold_depth += 1
        elif is_gold and t in ("span", "div", "li", "td", "b", "strong"):
            self._in_gold = True
            self._gold_depth = 1
            self._gold_buf = []

    def handle_endtag(self, tag):
        if not self._in_tr:
            return
        t = tag.lower()
        if self._in_gold:
            self._gold_depth -= 1
            if self._gold_depth <= 0:
                txt = "".join(self._gold_buf).strip()
                if re.fullmatch(r"0?([1-9]|[1-4][0-9])", txt):
                    self._row_gold.append(int(txt))
                self._in_gold = False
                self._gold_buf = []
        if t == "tr":
            self._in_tr = False
            raw_text = " ".join(self._buf)
            if DATE_RE.search(raw_text):
                self.trs.append((raw_text, list(self._row_gold)))

    def handle_data(self, data):
        if not self._in_tr:
            return
        s = data.strip()
        if not s:
            return
        self._buf.append(s)
        if self._in_gold:
            self._gold_buf.append(s)


def fetch_html(url: str, retries: int = 3) -> str:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "pl-PL,pl;q=0.9",
        "Referer": "https://www.multipasko.pl/",
    }
    for attempt in range(1, retries + 1):
        try:
            with urlopen(Request(url, headers=headers), timeout=25) as resp:
                return resp.read().decode("utf-8", errors="ignore")
        except HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep((2 ** attempt) * 2 + random.uniform(0.5, 2.0))
                continue
            return ""
        except URLError:
            if attempt < retries:
                time.sleep(2)
                continue
            return ""
    return ""


def parse_page(html: str):
    parser = RowParser()
    parser.feed(html)
    cutoff = (datetime.now() - timedelta(days=180)).date()
    found = []

    for raw_text, gold_nums in parser.trs:
        m = DATE_RE.search(raw_text)
        if not m:
            continue
        d_norm = m.group(1).replace("/", ".").replace("-", ".")
        try:
            dt = datetime.strptime(d_norm, "%d.%m.%Y").date()
        except ValueError:
            continue
        if dt < cutoff or dt.weekday() not in ALLOWED_WEEKDAYS:
            continue

        nums = gold_nums[:6] if len(gold_nums) >= 6 else []
        if len(nums) < 6:
            # Fallback: weź pierwsze 6 liczb 1..49 po dacie (bez roku)
            tail = raw_text[m.end():]
            cand = []
            for tok in re.findall(r"\b\d{1,2}\b", tail):
                v = int(tok)
                if 1 <= v <= 49 and v not in cand:
                    cand.append(v)
                if len(cand) == 6:
                    break
            nums = cand

        if len(nums) == 6:
            found.append({
                "date": dt.isoformat(),
                "time": "22:00",
                "status": "published",
                "numbers": sorted(nums),
            })

    return found, parser.trs[:2]


def main():
    merged = {}
    if os.path.exists(OUTPUT_FILE):
        try:
            with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
                for row in json.load(f):
                    if isinstance(row, dict) and row.get("date"):
                        merged[row["date"]] = row
        except Exception:
            pass

    cutoff = (datetime.now() - timedelta(days=180)).date().isoformat()
    merged = {k: v for k, v in merged.items() if k >= cutoff}

    total_parsed = 0
    for base in BASE_URLS:
        for page in (1, 2, 3, 4, 5):
            url = base if page == 1 else f"{base}?page={page}"
            html = fetch_html(url)
            if not html:
                break
            draws, sample_trs = parse_page(html)
            if page == 1 and sample_trs:
                print(f"DEBUG {base} sample TR:", sample_trs[0][0][:180], "| gold:", sample_trs[0][1])
            if not draws:
                break
            before = len(merged)
            for d in draws:
                merged[d["date"]] = d
                total_parsed += 1
            if len(merged) == before and page > 1:
                break
        if total_parsed > 0:
            break

    result = sorted(merged.values(), key=lambda x: x["date"], reverse=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"Zapisano {len(result)} losowań do {OUTPUT_FILE}.")


if __name__ == "__main__":
    main()
