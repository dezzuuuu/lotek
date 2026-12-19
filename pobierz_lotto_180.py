import json
import os
import random
import re
import time
from datetime import datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

URLS = [
    "https://www.multipasko.pl/wyniki-lotto/duzy-lotek/",
    "https://www.multipasko.pl/wyniki-lotto/",
]
OUTPUT_FILE = "wyniki_duzy_lotek_180dni.json"
ALLOWED_WEEKDAYS = {1, 3, 5}  # 1=wtorek, 3=czwartek, 5=sobota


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


def parse_draws(html: str):
    pattern = re.compile(
        r"(\d{2}[.\-/]\d{2}[.\-/]\d{4}).{0,350}?((?:\b(?:[1-9]|[1-4]\d)\b[\s,;|<>/a-zA-Z=\"'\-]*){6})",
        re.DOTALL,
    )
    cutoff = (datetime.now() - timedelta(days=180)).date()
    by_date = {}

    for date_raw, nums_block in pattern.findall(html):
        d_norm = date_raw.replace("/", ".").replace("-", ".")
        try:
            dt = datetime.strptime(d_norm, "%d.%m.%Y").date()
        except ValueError:
            continue

        if dt < cutoff or dt.weekday() not in ALLOWED_WEEKDAYS:
            continue

        clean_nums = []
        for token in re.findall(r"\b\d{1,2}\b", nums_block):
            val = int(token)
            if 1 <= val <= 49 and val not in clean_nums:
                clean_nums.append(val)
            if len(clean_nums) == 6:
                break

        if len(clean_nums) == 6:
            iso = dt.isoformat()
            by_date[iso] = {
                "date": iso,
                "time": "22:00",
                "status": "published",
                "numbers": sorted(clean_nums),
            }

    return sorted(by_date.values(), key=lambda x: x["date"], reverse=True)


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
            print("Blokada/limit po stronie serwera — zachowano istniejący plik JSON.")
            return
        if last_err is not None:
            raise last_err
        raise RuntimeError("Nie udało się pobrać HTML z żadnego źródła.")

    draws = parse_draws(html)
    if not draws:
        print("Nie znaleziono nowych wyników w HTML — zachowano istniejący plik.")
        return

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(draws, f, ensure_ascii=False, indent=2)
    print(f"Zapisano {len(draws)} losowań Lotto (ostatnie 180 dni) do {OUTPUT_FILE}.")


if __name__ == "__main__":
    main()
