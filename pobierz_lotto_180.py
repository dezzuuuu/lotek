import json
import os
import random
import re
import time
from datetime import datetime, timedelta
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

BASE_URL = "https://www.multipasko.pl/wyniki-lotto/duzy-lotek/"
OUTPUT_FILE = "wyniki_duzy_lotek_180dni.json"
ALLOWED_WEEKDAYS = {1, 3, 5}  # 1=wtorek, 3=czwartek, 5=sobota
DATE_RE = re.compile(r"\b(\d{2}[.\-/]\d{2}[.\-/]\d{4})\b")
HREF_RE = re.compile(r'href=["\']([^"\']+)["\']', re.IGNORECASE)
MAX_ARCHIVE_PAGES = 8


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
        is_gold = any(
            k in attrs_str
            for k in ("gold", "yellow", "amber", "faf082", "ffd700", "facc15", "ball", "kula")
        )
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
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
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


def extract_archive_urls(html: str) -> list[str]:
    seen = set()
    id_urls = []
    other_urls = []

    for href in HREF_RE.findall(html):
        href = href.strip()
        if "/wyniki-lotto/duzy-lotek/" not in href:
            continue
        full_url = urljoin(BASE_URL, href)
        if full_url == BASE_URL:
            continue
        m = re.search(r"/wyniki-lotto/duzy-lotek/(?:[^/]+/)?(\d+)/?$", full_url)
        if m:
            id_urls.append((int(m.group(1)), full_url))
        elif re.search(r"(?:strona|page|archiwum|\d{4})", href, re.IGNORECASE):
            other_urls.append(full_url)

    id_urls.sort(key=lambda x: x[0], reverse=True)
    result = []
    for _, u in id_urls:
        if u not in seen:
            seen.add(u)
            result.append(u)

    if id_urls:
        max_id = id_urls[0][0]
        for step in range(1, MAX_ARCHIVE_PAGES + 1):
            cand_id = max_id - (step * 50)
            if cand_id > 0:
                cand_url = f"{BASE_URL}niesortowane/{cand_id}/"
                if cand_url not in seen:
                    seen.add(cand_url)
                    result.append(cand_url)

    for u in other_urls:
        if u not in seen:
            seen.add(u)
            result.append(u)

    return result[:MAX_ARCHIVE_PAGES]


def parse_page(html: str, cutoff_date):
    parser = RowParser()
    parser.feed(html)
    found = []
    oldest_seen = None

    for raw_text, gold_nums in parser.trs:
        m = DATE_RE.search(raw_text)
        if not m:
            continue
        d_norm = m.group(1).replace("/", ".").replace("-", ".")
        try:
            dt = datetime.strptime(d_norm, "%d.%m.%Y").date()
        except ValueError:
            continue

        if dt.weekday() not in ALLOWED_WEEKDAYS:
            continue

        nums = gold_nums[:6] if len(gold_nums) >= 6 else []
        if len(nums) < 6:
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
            if oldest_seen is None or dt < oldest_seen:
                oldest_seen = dt
            if dt >= cutoff_date:
                found.append({
                    "date": dt.isoformat(),
                    "time": "22:00",
                    "status": "published",
                    "numbers": sorted(nums),
                })

    return found, oldest_seen, parser.trs[:1]


def main():
    cutoff_date = (datetime.now() - timedelta(days=180)).date()
    cutoff_iso = cutoff_date.isoformat()

    merged = {}
    if os.path.exists(OUTPUT_FILE):
        try:
            with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
                for row in json.load(f):
                    if isinstance(row, dict) and row.get("date") and row["date"] >= cutoff_iso:
                        merged[row["date"]] = row
        except Exception:
            pass

    print(f"Start: w bazie jest {len(merged)} losowań (cutoff >= {cutoff_iso}).")

    html_main = fetch_html(BASE_URL)
    if html_main:
        draws, oldest_seen, sample = parse_page(html_main, cutoff_date)
        if sample:
            print("DEBUG sample TR:", sample[0][0][:160], "| gold:", sample[0][1])
        before = len(merged)
        for d in draws:
            merged[d["date"]] = d
        print(f"Strona główna: +{len(merged) - before} nowych (najstarsza poprawna data: {oldest_seen}).")

        min_in_merged = min(merged.keys()) if merged else None
        if min_in_merged is None or min_in_merged > cutoff_iso:
            archive_urls = extract_archive_urls(html_main)
            print(f"Znaleziono {len(archive_urls)} linków archiwum.")
            print(f"DEBUG archive_urls: {archive_urls}")
            for idx, arch_url in enumerate(archive_urls, start=1):
                time.sleep(random.uniform(0.5, 1.2))
                html_arch = fetch_html(arch_url)
                if not html_arch:
                    print(f"Archiwum #{idx} ({arch_url}): brak odpowiedzi")
                    continue
                draws_a, oldest_a, _ = parse_page(html_arch, cutoff_date)
                before_a = len(merged)
                for d in draws_a:
                    merged[d["date"]] = d
                print(
                    f"Archiwum #{idx} ({arch_url}): +{len(merged) - before_a} nowych "
                    f"(łącznie: {len(merged)}, najstarsza na stronie: {oldest_a})"
                )
                if min(merged.keys(), default="9999-99-99") <= cutoff_iso:
                    break

    result = sorted(merged.values(), key=lambda x: x["date"], reverse=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    if result:
        print(
            f"Zapisano {len(result)} losowań do {OUTPUT_FILE} "
            f"(zakres: {result[-1]['date']} -> {result[0]['date']})."
        )
    else:
        print(f"Uwaga: zapisano 0 losowań do {OUTPUT_FILE}.")


if __name__ == "__main__":
    main()
