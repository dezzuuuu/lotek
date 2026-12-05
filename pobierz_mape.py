import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

MAP_URL = "https://www.multipasko.pl/mapy/multi-lotek/"
FALLBACK_URL = "https://www.multipasko.pl/wyniki-lotto/multi-lotek/"
OUTPUT_FILE = Path("mapa_multipasko.json")
MAX_ENTRIES = 120

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def get_poland_now() -> datetime:
    utc_now = datetime.now(timezone.utc)
    year = utc_now.year
    march_last = datetime(year, 3, 31, 1, 0, tzinfo=timezone.utc)
    march_last -= timedelta(days=(march_last.weekday() + 1) % 7)
    oct_last = datetime(year, 10, 31, 1, 0, tzinfo=timezone.utc)
    oct_last -= timedelta(days=(oct_last.weekday() + 1) % 7)
    offset = timedelta(hours=2) if march_last <= utc_now < oct_last else timedelta(hours=1)
    return utc_now + offset


def is_future_draw(iso_date: str, draw_time: str, now_pl: datetime) -> bool:
    try:
        hh, mm = map(int, draw_time.split(":"))
        draw_dt = datetime.strptime(iso_date, "%Y-%m-%d").replace(
            hour=hh, minute=mm, tzinfo=now_pl.tzinfo
        )
        return draw_dt > now_pl
    except Exception:
        return False


def fetch_html(url: str, retries: int = 3) -> str:
    for attempt in range(1, retries + 1):
        try:
            req = Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "pl-PL,pl;q=0.9,en;q=0.8",
                    "Referer": "https://www.multipasko.pl/",
                },
            )
            with urlopen(req, timeout=20) as resp:
                raw = resp.read()
                for enc in ("utf-8", "windows-1250", "iso-8859-2", "latin-1"):
                    try:
                        return raw.decode(enc)
                    except UnicodeDecodeError:
                        continue
                return raw.decode("utf-8", errors="ignore")
        except Exception as exc:
            if attempt == retries:
                print(f"[WARN] Nie udało się pobrać {url}: {exc}")
                return ""
            time.sleep(1.0 * attempt)
    return ""


def parse_map_html(html: str, now_pl: datetime) -> list[dict]:
    if not html:
        return []

    clean_text = re.sub(r"<script\b[^>]*>.*?</script>", " ", html, flags=re.S | re.I)
    clean_text = re.sub(r"<style\b[^>]*>.*?</style>", " ", clean_text, flags=re.S | re.I)
    clean_text = re.sub(r"<[^>]+>", " ", clean_text)
    clean_text = re.sub(r"&nbsp;|&#160;", " ", clean_text)
    clean_text = re.sub(r"\s+", " ", clean_text)

    date_pattern = re.compile(r"\b(\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2})\b")
    matches = list(date_pattern.finditer(clean_text))
    raw_items = []

    for idx, m in enumerate(matches):
        raw_date = m.group(1)
        chunk = clean_text[m.end():matches[idx + 1].start() if idx + 1 < len(matches) else len(clean_text)]
        prefix = clean_text[max(0, m.start() - 40):m.start()]

        if "." in raw_date:
            dd, mm, yyyy = raw_date.split(".")
            iso_date = f"{yyyy}-{mm}-{dd}"
        else:
            iso_date = raw_date

        t_match = re.search(r"\b(14:00|22:00)\b", chunk) or re.search(r"\b(14:00|22:00)\b", prefix)
        explicit_time = t_match.group(1) if t_match else None

        no_time_chunk = re.sub(r"\b(?:14:00|22:00)\b", " ", chunk)
        nums = []
        for tok in re.findall(r"\b\d{1,2}\b", no_time_chunk):
            val = int(tok)
            if 1 <= val <= 80 and val not in nums:
                nums.append(val)
            if len(nums) == 20:
                break

        if len(nums) == 20:
            raw_items.append({
                "date": iso_date,
                "explicit_time": explicit_time,
                "numbers": sorted(nums),
            })

    by_date: dict[str, list[dict]] = {}
    for item in raw_items:
        by_date.setdefault(item["date"], []).append(item)

    dzis_str = now_pl.strftime("%Y-%m-%d")
    records = []

    for iso_date, items in by_date.items():
        unique_items = []
        seen = set()
        for it in items:
            sig = tuple(it["numbers"])
            if sig not in seen:
                seen.add(sig)
                unique_items.append(it)

        if len(unique_items) >= 2:
            for i, it in enumerate(unique_items[:2]):
                assigned_time = it["explicit_time"] or ("22:00" if i == 0 else "14:00")
                if not is_future_draw(iso_date, assigned_time, now_pl):
                    records.append({
                        "date": iso_date,
                        "time": assigned_time,
                        "numbers": it["numbers"],
                    })
        elif len(unique_items) == 1:
            it = unique_items[0]
            if it["explicit_time"]:
                assigned_time = it["explicit_time"]
            elif iso_date == dzis_str:
                assigned_time = "22:00" if now_pl.hour >= 22 else "14:00"
            else:
                assigned_time = "22:00" if iso_date < "2012-06-11" else "14:00"

            if not is_future_draw(iso_date, assigned_time, now_pl):
                records.append({
                    "date": iso_date,
                    "time": assigned_time,
                    "numbers": it["numbers"],
                })

    records.sort(key=lambda r: f"{r['date']} {r['time']}", reverse=True)
    return records[:MAX_ENTRIES]


def main():
    now_pl = get_poland_now()
    html = fetch_html(MAP_URL)
    records = parse_map_html(html, now_pl)

    if not records:
        print("[INFO] Próba pobrania zapasowego źródła mapy...")
        fallback_html = fetch_html(FALLBACK_URL)
        records = parse_map_html(fallback_html, now_pl)

    if records:
        OUTPUT_FILE.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Zapisano {OUTPUT_FILE} ({len(records)} wpisów mapy, najnowsze: {records[0]['date']} {records[0]['time']}).")
    else:
        print("[WARN] Nie udało się wyodrębnić nowych danych mapy — zachowano istniejący plik (jeśli istnieje).")


if __name__ == "__main__":
    main()
