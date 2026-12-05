import json
import re
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

FULL_DB_FILE = Path("wyniki_lotto_pelna_baza.json")
RECENT_DB_FILE = Path("wyniki_lotto_30dni.json")
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

ARCHIVE_URLS = [
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/17188/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/17158/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/17058/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16958/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/57/",
]


def get_poland_now() -> datetime:
    # Czas polski: CET (UTC+1) lub CEST (UTC+2)
    utc_now = datetime.now(timezone.utc)
    year = utc_now.year
    # Ostatnia niedziela marca i października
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


def parse_draws_from_html(html: str) -> list[dict]:
    if not html:
        return []

    clean_text = re.sub(r"<[^>]+>", " ", html)
    clean_text = re.sub(r"&nbsp;|&#160;", " ", clean_text)
    clean_text = re.sub(r"\s+", " ", clean_text)

    raw_entries: list[dict] = []
    date_pattern = re.compile(r"\b(\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2})\b")
    matches = list(date_pattern.finditer(clean_text))

    for idx, match in enumerate(matches):
        raw_date = match.group(1)
        start_pos = match.end()
        end_pos = matches[idx + 1].start() if idx + 1 < len(matches) else len(clean_text)
        chunk = clean_text[start_pos:end_pos]
        prefix_ctx = clean_text[max(0, match.start() - 45):match.start()]

        if "." in raw_date:
            dd, mm, yyyy = raw_date.split(".")
            iso_date = f"{yyyy}-{mm}-{dd}"
        else:
            iso_date = raw_date

        # Szukamy jawnej godziny 14:00 lub 22:00 (w kontekście przed lub po dacie)
        time_match = re.search(r"\b(14:00|22:00)\b", chunk) or re.search(r"\b(14:00|22:00)\b", prefix_ctx)
        explicit_time = time_match.group(1) if time_match else None

        # Numer losowania (np. 17188) w otoczeniu daty
        draw_no_match = re.search(r"\b(\d{3,6})\b", prefix_ctx) or re.search(r"\b(\d{3,6})\b", chunk[:35])
        draw_no = int(draw_no_match.group(1)) if draw_no_match else None

        # Wyciągamy dokładnie 20 unikalnych wylosowanych liczb z zakresu 1..80
        chunk_no_time = re.sub(r"\b(?:14:00|22:00)\b", " ", chunk)
        nums: list[int] = []
        for tok in re.findall(r"\b\d{1,2}\b", chunk_no_time):
            val = int(tok)
            if 1 <= val <= 80 and val not in nums:
                nums.append(val)
            if len(nums) == 20:
                break

        if len(nums) == 20:
            raw_entries.append({
                "drawNo": draw_no,
                "date": iso_date,
                "explicit_time": explicit_time,
                "numbers": sorted(nums),
            })

    # Grupujemy po dacie, aby jednoznacznie przypisać 14:00 i 22:00 (strony Multipasko są sortowane od najnowszego)
    by_date: dict[str, list[dict]] = {}
    for entry in raw_entries:
        by_date.setdefault(entry["date"], []).append(entry)

    records: list[dict] = []
    for iso_date, day_items in by_date.items():
        # Usuwamy duplikaty identycznych zestawów liczb tego samego dnia
        unique_day: list[dict] = []
        seen_sigs: set[tuple[int, ...]] = set()
        for it in day_items:
            sig = tuple(it["numbers"])
            if sig not in seen_sigs:
                seen_sigs.add(sig)
                unique_day.append(it)

        if len(unique_day) >= 2:
            # Sortujemy malejąco po drawNo jeśli jest znany; przy braku drawNo na stronie najnowszy (22:00) jest pierwszy
            if all(x["drawNo"] is not None for x in unique_day):
                unique_day.sort(key=lambda x: x["drawNo"], reverse=True)
            for idx_item, it in enumerate(unique_day[:2]):
                assigned_time = it["explicit_time"] or ("22:00" if idx_item == 0 else "14:00")
                records.append({
                    "id": f"{iso_date}-{assigned_time}",
                    "drawNo": it["drawNo"],
                    "date": iso_date,
                    "time": assigned_time,
                    "status": "published",
                    "numbers": it["numbers"],
                })
        elif len(unique_day) == 1:
            it = unique_day[0]
            # Przed 2012-06-11 było tylko jedno losowanie dziennie (22:00); po tej dacie pierwsze losowanie dnia to 14:00
            if it["explicit_time"]:
                assigned_time = it["explicit_time"]
            elif iso_date < "2012-06-11":
                assigned_time = "22:00"
            else:
                assigned_time = "14:00"
            records.append({
                "id": f"{iso_date}-{assigned_time}",
                "drawNo": it["drawNo"],
                "date": iso_date,
                "time": assigned_time,
                "status": "published",
                "numbers": it["numbers"],
            })

    return records


def load_json_list(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def merge_draws(base_rows: list[dict], incoming_rows: list[dict], now_pl: datetime) -> list[dict]:
    by_key: dict[str, dict] = {}

    for source_list in (base_rows, incoming_rows):
        for item in source_list:
            if not isinstance(item, dict):
                continue
            if item.get("status") not in (None, "published"):
                continue
            nums = item.get("numbers")
            if not isinstance(nums, list) or len(nums) < 6:
                continue

            d = str(item.get("date", "")).strip()
            t = "14:00" if str(item.get("time", "")).strip() == "14:00" else "22:00"
            if not d or is_future_draw(d, t, now_pl):
                continue

            cleaned = sorted(set(int(n) for n in nums if 1 <= int(n) <= 80))[:20]
            if len(cleaned) < 6:
                continue

            key = f"{d}-{t}"
            prev = by_key.get(key, {})
            by_key[key] = {
                "id": item.get("id") or prev.get("id") or key,
                "drawNo": item.get("drawNo") or prev.get("drawNo"),
                "date": d,
                "time": t,
                "status": "published",
                "numbers": cleaned,
            }

    return sorted(by_key.values(), key=lambda x: f"{x['date']} {x['time']}", reverse=True)


def main():
    now_pl = get_poland_now()
    existing_full = load_json_list(FULL_DB_FILE)
    recent_rows = load_json_list(RECENT_DB_FILE)

    scraped_rows: list[dict] = []
    # Pobieramy pełne archiwum z 173 URL-i, jeśli nie istnieje jeszcze pełna baza (>15000 rekordów)
    if len(existing_full) < 15000:
        for idx, url in enumerate(ARCHIVE_URLS, start=1):
            html = fetch_html(url)
            parsed = parse_draws_from_html(html)
            scraped_rows.extend(parsed)
            if idx % 25 == 0 or idx == len(ARCHIVE_URLS):
                print(f"[INFO] Przetworzono {idx}/{len(ARCHIVE_URLS)} stron (dotąd {len(scraped_rows)} losowań).")
            time.sleep(0.2)
    else:
        # Przy kolejnych uruchomieniach dociągamy też 2 najnowsze strony archiwum Multipasko + scraper
        for url in ARCHIVE_URLS[:2]:
            scraped_rows.extend(parse_draws_from_html(fetch_html(url)))

    base = scraped_rows if len(scraped_rows) >= len(existing_full) else existing_full
    merged = merge_draws(base, recent_rows, now_pl)

    if merged:
        FULL_DB_FILE.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Gotowe: zapisano {FULL_DB_FILE} ({len(merged)} prawdziwych losowań, najnowsze: {merged[0]['date']} {merged[0]['time']}).")
    else:
        print("[WARN] Nie pobrano żadnych prawdziwych losowań ze strony.")


if __name__ == "__main__":
    main()
