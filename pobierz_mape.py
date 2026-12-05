import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

MAP_URL = "https://www.multipasko.pl/mapy/multi-lotek/17188/pozioma"
FALLBACK_URLS = [
    "https://www.multipasko.pl/mapy/multi-lotek/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/",
]
OUTPUT_FILE = Path("mapa_multipasko.json")
MAX_ENTRIES = 250

# Punkt odniesienia dla numerów losowań Multi Multi (17188 = 2026-12-05 14:00)
ANCHOR_DRAW_NO = 17188
ANCHOR_DT_PL = datetime(2026, 12, 5, 14, 0)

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


def draw_no_to_date_time(draw_no: int) -> tuple[str, str]:
    # W Multi Multi (od 2012-06-11) są 2 losowania dziennie: 14:00 (nieparzyste/parzyste względem kotwicy) i 22:00
    anchor_half_steps = (ANCHOR_DT_PL.year * 366 * 2)
    diff = draw_no - ANCHOR_DRAW_NO

    # Krok po losowaniach (każde losowanie to -8h lub -16h względem kolejnego, lub -0.5 dnia)
    # Bezpieczniejsze wyznaczenie z krokiem 12h: 14:00 -> 22:00 (+8h), 22:00 -> 14:00 następnego dnia (+16h)
    dt = ANCHOR_DT_PL
    if diff > 0:
        for _ in range(diff):
            dt = dt.replace(hour=22) if dt.hour == 14 else (dt + timedelta(days=1)).replace(hour=14)
    elif diff < 0:
        for _ in range(abs(diff)):
            dt = dt.replace(hour=14) if dt.hour == 22 else (dt - timedelta(days=1)).replace(hour=22)

    return dt.strftime("%Y-%m-%d"), f"{dt.hour:02d}:00"


def fetch_html(url: str, retries: int = 3) -> str:
    for attempt in range(1, retries + 1):
        try:
            req = Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "pl-PL,pl;q=0.9,en;q=0.8",
                    "Referer": "https://www.multipasko.pl/mapy/multi-lotek/",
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

    # Szukamy bloków rozpoczynających się od daty lub 5-cyfrowego numeru losowania (np. 17188)
    marker_pattern = re.compile(r"\b(\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2}|1[5-9]\d{3})\b")
    matches = list(marker_pattern.finditer(clean_text))

    by_key: dict[str, dict] = {}
    dzis_str = now_pl.strftime("%Y-%m-%d")

    for idx, m in enumerate(matches):
        token = m.group(1)
        chunk = clean_text[m.end():matches[idx + 1].start() if idx + 1 < len(matches) else len(clean_text)]
        prefix = clean_text[max(0, m.start() - 35):m.start()]

        iso_date = None
        assigned_time = None

        if "." in token:
            dd, mm, yyyy = token.split(".")
            iso_date = f"{yyyy}-{mm}-{dd}"
        elif "-" in token:
            iso_date = token
        else:
            draw_no = int(token)
            iso_date, assigned_time = draw_no_to_date_time(draw_no)

        t_match = re.search(r"\b(14:00|22:00)\b", chunk) or re.search(r"\b(14:00|22:00)\b", prefix)
        if t_match:
            assigned_time = t_match.group(1)

        # Na mapie poziomej liczby mogą występować wielokrotnie (np. w kolumnach/rzędach),
        # ale pojedyncze losowanie Multi Multi ma 20 unikalnych liczb z zakresu 1..80
        no_time_chunk = re.sub(r"\b(?:14:00|22:00)\b", " ", chunk)
        nums = []
        for tok in re.findall(r"\b\d{1,2}\b", no_time_chunk):
            val = int(tok)
            if 1 <= val <= 80 and val not in nums:
                nums.append(val)
            if len(nums) == 20:
                break

        if len(nums) == 20 and iso_date:
            if not assigned_time:
                assigned_time = "22:00" if (iso_date == dzis_str and now_pl.hour >= 22) else "14:00"

            if is_future_draw(iso_date, assigned_time, now_pl):
                continue

            key = f"{iso_date}-{assigned_time}"
            if key not in by_key:
                by_key[key] = {
                    "date": iso_date,
                    "time": assigned_time,
                    "numbers": sorted(nums),
                }

    records = sorted(by_key.values(), key=lambda r: f"{r['date']} {r['time']}", reverse=True)
    return records[:MAX_ENTRIES]


def main():
    now_pl = get_poland_now()
    html = fetch_html(MAP_URL)
    records = parse_map_html(html, now_pl)

    if not records:
        for fb_url in FALLBACK_URLS:
            print(f"[INFO] Próba pobrania źródła: {fb_url}")
            records = parse_map_html(fetch_html(fb_url), now_pl)
            if records:
                break

    if records:
        OUTPUT_FILE.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Zapisano {OUTPUT_FILE} ({len(records)} wpisów mapy, najnowsze: {records[0]['date']} {records[0]['time']}).")
    else:
        print("[WARN] Nie udało się wyodrębnić nowych danych mapy — zachowano istniejący plik (jeśli istnieje).")


if __name__ == "__main__":
    main()
