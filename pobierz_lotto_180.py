import json
import re
from datetime import datetime, timedelta
from urllib.request import Request, urlopen

URL = "https://www.multipasko.pl/wyniki-lotto/duzy-lotek/"
OUTPUT_FILE = "wyniki_duzy_lotek_180dni.json"
ALLOWED_WEEKDAYS = {1, 3, 5}  # 1=wtorek, 3=czwartek, 5=sobota

def fetch_html(url: str) -> str:
    req = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        },
    )
    with urlopen(req, timeout=25) as resp:
        return resp.read().decode("utf-8", errors="ignore")

def parse_draws(html: str):
    # Wyszukuje datę (DD.MM.YYYY lub DD-MM-YYYY) oraz 6 liczb z zakresu 1-49 w okolicy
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
    html = fetch_html(URL)
    draws = parse_draws(html)
    if not draws:
        print("Nie znaleziono nowych wyników — zachowano istniejący plik.")
        return

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(draws, f, ensure_ascii=False, indent=2)
    print(f"Zapisano {len(draws)} losowań Lotto (ostatnie 180 dni) do {OUTPUT_FILE}.")

if __name__ == "__main__":
    main()
