import json
import os
import re
import time
from datetime import datetime, timezone, timedelta
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://www.multipasko.pl/wyniki-lotto/multi-lotek/"
DATA_FILE = "wyniki_lotto_30dni.json"
MAX_ARCHIVE_PAGES = 6
MAX_DRAWS = 360
TARGET_BACKFILL_DRAWS = 320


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


def czy_duplikat_w_dniu(baza: dict, iso_date: str, nums: list[int]) -> bool:
    target = set(nums)
    for v in baza.values():
        if v["date"] == iso_date and set(v["numbers"]) == target:
            return True
    return False


def wczytaj_istniejaca_baze():
    if not os.path.exists(DATA_FILE):
        return []
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            dane = json.load(f)
        if not isinstance(dane, list):
            return []

        opublikowane = [
            x for x in dane
            if x.get("status") == "published"
            and isinstance(x.get("numbers"), list)
            and len(x["numbers"]) == 20
        ]

        widziane_w_dniu: dict[str, list[set[int]]] = {}
        oczyszczone = []
        for item in sorted(opublikowane, key=lambda x: (x.get("date", ""), x.get("time", ""))):
            d = item.get("date", "")
            nums = sorted(set(int(n) for n in item["numbers"] if 1 <= int(n) <= 80))
            if len(nums) != 20:
                continue
            nums_set = set(nums)
            poprzednie = widziane_w_dniu.setdefault(d, [])
            if nums_set in poprzednie:
                print(f"Usunięto duplikat liczb w dniu {d} ({item.get('time')}): {nums}")
                continue
            poprzednie.append(nums_set)
            oczyszczone.append({
                "date": d,
                "time": item.get("time", "14:00"),
                "status": "published",
                "numbers": nums,
            })

        return oczyszczone
    except Exception as e:
        print(f"Nie udało się wczytać istniejącego {DATA_FILE}: {e}")
    return []


def clean_row_text(text: str) -> str:
    # Usuń daty i godziny (w tym np. 14:07, 22:00)
    cleaned = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", text)
    cleaned = re.sub(r"\b\d{2}[./-]\d{2}[./-]\d{4}\b", " ", cleaned)
    cleaned = re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?\b", " ", cleaned)
    cleaned = re.sub(r"\b(?:nr|numer|losowanie)\s*#?\s*\d+\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bplus\s*:?\s*\d{1,2}\b", " ", cleaned, flags=re.IGNORECASE)
    # Usuń liczby 3-cyfrowe i większe (np. numery losowań)
    cleaned = re.sub(r"\b\d{3,}\b", " ", cleaned)
    return cleaned


def extract_20_numbers(text: str) -> list[int]:
    """Wyciąga dokładnie 20 unikalnych liczb 1..80 z czystego bloku jednego losowania."""
    cleaned = clean_row_text(text)

    # Najpierw szukaj typowego ciągu 20 liczb rozdzielonych przecinkami (np. 02,03,09,...)
    comma_blocks = re.findall(r"(?:\b\d{1,2}\b\s*,\s*){19}\b\d{1,2}\b", cleaned)
    if comma_blocks:
        nums = []
        for tok in re.findall(r"\b\d{1,2}\b", comma_blocks[0]):
            val = int(tok)
            if 1 <= val <= 80 and val not in nums:
                nums.append(val)
        if len(nums) == 20:
            return sorted(nums)

    # Fallback: zbieraj kolejne liczby 1..80
    nums = []
    for tok in re.findall(r"\b\d{1,2}\b", cleaned):
        val = int(tok)
        if 1 <= val <= 80 and val not in nums:
            nums.append(val)
        if len(nums) == 20:
            break
    return sorted(nums) if len(nums) == 20 else []


def extract_all_20_draws_from_text(text: str) -> list[list[int]]:
    """Wyciąga wszystkie niezależne zestawy 20 liczb z jednego bloku HTML/tekstu."""
    cleaned = clean_row_text(text)

    # 1. Priorytet: ciągi rozdzielone przecinkami (tak formatuje je Multipasko)
    comma_blocks = re.findall(r"(?:\b\d{1,2}\b\s*,\s*){19}\b\d{1,2}\b", cleaned)
    draws = []
    if comma_blocks:
        for block in comma_blocks:
            nums = []
            for tok in re.findall(r"\b\d{1,2}\b", block):
                val = int(tok)
                if 1 <= val <= 80 and val not in nums:
                    nums.append(val)
            if len(nums) == 20:
                s = sorted(nums)
                if s not in draws:
                    draws.append(s)
        if draws:
            return draws

    # 2. Fallback: sekwencyjne dzielenie po 20 unikalnych liczb
    tokens = [int(t) for t in re.findall(r"\b\d{1,2}\b", cleaned) if 1 <= int(t) <= 80]
    idx = 0
    while idx < len(tokens):
        current = []
        while idx < len(tokens) and len(current) < 20:
            val = tokens[idx]
            if val not in current:
                current.append(val)
            idx += 1
        if len(current) == 20:
            s = sorted(current)
            if s not in draws:
                draws.append(s)
    return draws


def normalize_date(raw_date: str) -> str:
    if re.match(r"^\d{2}[./-]\d{2}[./-]\d{4}$", raw_date):
        parts = re.split(r"[./-]", raw_date)
        return f"{parts[2]}-{parts[1]}-{parts[0]}"
    return raw_date


def map_time(raw_time: str | None) -> str | None:
    if not raw_time:
        return None
    hh = int(raw_time.split(":")[0])
    # Na Multipasko losowania mogą mieć realną godzinę publikacji np. 14:07 lub 22:05
    if 13 <= hh <= 16:
        return "14:00"
    if 21 <= hh <= 23:
        return "22:00"
    return None


def scal_wpisy_dnia(surowe_wpisy: list[dict], dzis_str: str, teraz_godz: int) -> list[dict]:
    pogrupowane: dict[str, list[dict]] = {}
    for wpis in surowe_wpisy:
        if len(wpis.get("numbers", [])) != 20:
            continue
        pogrupowane.setdefault(wpis["date"], []).append(wpis)

    wyniki = []
    for d in sorted(pogrupowane.keys(), reverse=True):
        wpisy_dnia = pogrupowane[d]
        wybrane_po_godz: dict[str, dict] = {}
        uzyte_zestawy: list[set[int]] = []

        # 1. Najpierw wpisy z rozpoznaną godziną 14:00 / 22:00
        for w in wpisy_dnia:
            g = w["time"]
            if g not in ("14:00", "22:00"):
                continue
            nums_set = set(w["numbers"])
            if g in wybrane_po_godz or nums_set in uzyte_zestawy:
                continue
            wybrane_po_godz[g] = {
                "date": d,
                "time": g,
                "status": "published",
                "numbers": w["numbers"],
            }
            uzyte_zestawy.append(nums_set)

        # 2. Potem wpisy bez jawnej godziny (ułożone od najnowszego: górny to 22:00, dolny to 14:00)
        bez_godziny = []
        for w in wpisy_dnia:
            if w["time"] in ("14:00", "22:00"):
                continue
            nums_set = set(w["numbers"])
            if nums_set in uzyte_zestawy:
                continue
            if any(set(x["numbers"]) == nums_set for x in bez_godziny):
                continue
            bez_godziny.append(w)

        for w in bez_godziny:
            if len(wybrane_po_godz) >= 2:
                break
            nums_set = set(w["numbers"])
            if len(bez_godziny) == 1 and not wybrane_po_godz and d == dzis_str and teraz_godz < 22:
                slot = "14:00"
            elif "22:00" not in wybrane_po_godz:
                slot = "22:00"
            elif "14:00" not in wybrane_po_godz:
                slot = "14:00"
            else:
                break

            wybrane_po_godz[slot] = {
                "date": d,
                "time": slot,
                "status": "published",
                "numbers": w["numbers"],
            }
            uzyte_zestawy.append(nums_set)

        for g in ("22:00", "14:00"):
            if g in wybrane_po_godz:
                wyniki.append(wybrane_po_godz[g])

    return wyniki


def parsuj_tekst_awaryjnie(html_text: str, dzis_str: str, teraz_godz: int):
    clean_text = re.sub(r"<[^>]+>", " ", html_text)
    clean_text = re.sub(r"&nbsp;|&#160;", " ", clean_text)
    clean_text = re.sub(r"\s+", " ", clean_text)

    date_pattern = re.compile(r"\b(\d{2}[./-]\d{2}[./-]\d{4}|\d{4}-\d{2}-\d{2})\b")
    matches = list(date_pattern.finditer(clean_text))
    surowe = []

    for idx, m in enumerate(matches):
        iso_date = normalize_date(m.group(1))
        start_pos = m.start()
        end_pos = matches[idx + 1].start() if idx + 1 < len(matches) else len(clean_text)
        block = clean_text[start_pos:end_pos]

        time_match = re.search(r"\b(\d{1,2}:\d{2})\b", block)
        mapped_time = map_time(time_match.group(1)) if time_match else None

        draws = extract_all_20_draws_from_text(block)
        for d_nums in draws:
            surowe.append({
                "date": iso_date,
                "time": mapped_time if len(draws) == 1 else None,
                "status": "published",
                "numbers": d_nums,
            })

    return scal_wpisy_dnia(surowe, dzis_str, teraz_godz)


def parsuj_strone(html_text, dzis_str, teraz_godz):
    soup = BeautifulSoup(html_text, "html.parser")
    surowe_wpisy = []
    ostatnia_znana_data = None
    ostatnia_znana_godz = None

    # Wybieraj WYŁĄCZNIE wiersze tabeli, żeby nie parsować podwójnie zagnieżdżonych divów/klas
    rows = soup.select("table tr")
    if not rows:
        rows = soup.select(".wyniki tr, .losowanie")

    for tr in rows:
        # Pomiń wiersze nagłówkowe lub kontenery zawierające inne zagnieżdżone tabele
        if tr.find("table"):
            continue

        text = " ".join(tr.get_text(" ", strip=True).split())
        if not text:
            continue

        data_match = re.search(r"\b(\d{4}-\d{2}-\d{2}|\d{2}[./-]\d{2}[./-]\d{4})\b", text)
        if data_match:
            ostatnia_znana_data = normalize_date(data_match.group(1))
            time_match = re.search(r"\b(\d{1,2}:\d{2})\b", text)
            ostatnia_znana_godz = map_time(time_match.group(1)) if time_match else None

        if not ostatnia_znana_data:
            continue

        godz_matches = re.findall(r"\b(\d{1,2}:\d{2})\b", text)
        mapped_times = []
        for gm in godz_matches:
            mt = map_time(gm)
            if mt and mt not in mapped_times:
                mapped_times.append(mt)

        draws = extract_all_20_draws_from_text(text)
        if not draws:
            continue

        if len(draws) >= 2 and len(mapped_times) >= 2:
            for d_nums, d_time in zip(draws[:2], mapped_times[:2]):
                surowe_wpisy.append({
                    "date": ostatnia_znana_data,
                    "time": d_time,
                    "status": "published",
                    "numbers": d_nums,
                })
        elif len(draws) == 1:
            t = mapped_times[0] if mapped_times else ostatnia_znana_godz
            surowe_wpisy.append({
                "date": ostatnia_znana_data,
                "time": t,
                "status": "published",
                "numbers": draws[0],
            })
            # Po przypisaniu do wiersza wyzeruj godzinę z poprzedniego wiersza
            ostatnia_znana_godz = None
        else:
            for d_nums in draws:
                surowe_wpisy.append({
                    "date": ostatnia_znana_data,
                    "time": None,
                    "status": "published",
                    "numbers": d_nums,
                })
            ostatnia_znana_godz = None

    if not surowe_wpisy:
        return parsuj_tekst_awaryjnie(html_text, dzis_str, teraz_godz)

    return scal_wpisy_dnia(surowe_wpisy, dzis_str, teraz_godz)


def wyciagnij_urle_archiwum(html_text):
    soup = BeautifulSoup(html_text, "html.parser")
    znalezione = []
    widziane = set()
    numery_id = []

    for a in soup.select("a[href]"):
        href = a.get("href", "").strip()
        if "/wyniki-lotto/multi-lotek/" not in href:
            continue
        full_url = urljoin(BASE_URL, href)
        m = re.search(r"/wyniki-lotto/multi-lotek/(?:[^/]+/)?(\d+)/?$", full_url)
        if m:
            draw_id = int(m.group(1))
            numery_id.append((draw_id, full_url))

    numery_id.sort(key=lambda x: x[0], reverse=True)
    for _, u in numery_id:
        if u not in widziane:
            widziane.add(u)
            znalezione.append(u)

    if numery_id:
        max_id = numery_id[0][0]
        for step in range(1, MAX_ARCHIVE_PAGES + 1):
            candidate_id = max_id - (step * 100)
            if candidate_id > 0:
                candidate_url = f"{BASE_URL}niesortowane/{candidate_id}/"
                if candidate_url not in widziane:
                    widziane.add(candidate_url)
                    znalezione.append(candidate_url)

    return znalezione[:MAX_ARCHIVE_PAGES]


def pobierz_wyniki_14_22():
    teraz_pl = get_poland_now()
    dzis_str = teraz_pl.strftime("%Y-%m-%d")

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/126.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "pl-PL,pl;q=0.9,en;q=0.8",
        "Referer": "https://www.multipasko.pl/",
    }

    istniejace = wczytaj_istniejaca_baze()
    unikalne = {}
    for item in istniejace:
        if is_future_draw(item["date"], item["time"], teraz_pl):
            continue
        klucz = f"{item['date']}_{item['time']}"
        unikalne[klucz] = {
            "date": item["date"],
            "time": item["time"],
            "status": "published",
            "numbers": sorted(set(item["numbers"]))[:20]
        }

    print(f"Start: w bazie jest {len(unikalne)} opublikowanych losowań.")

    archive_urls = []
    try:
        resp_main = requests.get(BASE_URL, headers=headers, timeout=20)
        if resp_main.status_code == 200:
            wpisy_main = parsuj_strone(resp_main.text, dzis_str, teraz_pl.hour)
            nowe_main = 0
            for item in wpisy_main:
                if is_future_draw(item["date"], item["time"], teraz_pl):
                    continue
                if len(item.get("numbers", [])) != 20:
                    continue
                klucz = f"{item['date']}_{item['time']}"
                if klucz in unikalne:
                    continue
                if czy_duplikat_w_dniu(unikalne, item["date"], item["numbers"]):
                    print(f"Pominięto duplikat liczb w dniu {item['date']} ({item['time']}): {item['numbers']}")
                    continue
                unikalne[klucz] = item
                nowe_main += 1
            print(f"Strona główna: {len(wpisy_main)} wpisów, +{nowe_main} nowych.")
            archive_urls = wyciagnij_urle_archiwum(resp_main.text)
    except Exception as e:
        print(f"Błąd na stronie głównej: {e}")

    if len(unikalne) < TARGET_BACKFILL_DRAWS:
        for idx, arch_url in enumerate(archive_urls, start=1):
            try:
                resp_arch = requests.get(arch_url, headers=headers, timeout=20)
                if resp_arch.status_code != 200:
                    print(f"Archiwum #{idx} ({arch_url}): status {resp_arch.status_code}")
                    continue

                wpisy_arch = parsuj_strone(resp_arch.text, dzis_str, teraz_pl.hour)
                nowe_arch = 0
                for item in wpisy_arch:
                    if is_future_draw(item["date"], item["time"], teraz_pl):
                        continue
                    if len(item.get("numbers", [])) != 20:
                        continue
                    klucz = f"{item['date']}_{item['time']}"
                    if klucz in unikalne:
                        continue
                    if czy_duplikat_w_dniu(unikalne, item["date"], item["numbers"]):
                        print(f"Pominięto duplikat liczb w dniu {item['date']} ({item['time']}): {item['numbers']}")
                        continue
                    unikalne[klucz] = item
                    nowe_arch += 1

                print(f"Archiwum #{idx} ({arch_url}): {len(wpisy_arch)} wpisów, +{nowe_arch} nowych (łącznie: {len(unikalne)}).")

                if len(unikalne) >= MAX_DRAWS:
                    break
                time.sleep(0.6)
            except Exception as e:
                print(f"Błąd pobierania archiwum {arch_url}: {e}")

    finalne = list(unikalne.values())
    finalne.sort(key=lambda x: (x["date"], x["time"]), reverse=True)
    finalne = finalne[:MAX_DRAWS]

    if finalne:
        najnowsze = finalne[0]
        if najnowsze["time"] == "14:00":
            nastepna_data = najnowsze["date"]
            nastepna_godz = "22:00"
        else:
            dt_ost = datetime.strptime(najnowsze["date"], "%Y-%m-%d")
            nastepna_data = (dt_ost + timedelta(days=1)).strftime("%Y-%m-%d")
            nastepna_godz = "14:00"

        klucz_nastepnego = f"{nastepna_data}_{nastepna_godz}"
        if klucz_nastepnego not in unikalne:
            finalne.insert(0, {
                "date": nastepna_data,
                "time": nastepna_godz,
                "status": "pending",
                "message": "Wyniki wkrótce",
                "numbers": []
            })

    if any(x.get("status") == "published" for x in finalne):
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(finalne, f, ensure_ascii=False, indent=2)
        pub_count = sum(1 for x in finalne if x.get("status") == "published")
        print(f"Zapisano {len(finalne)} wpisów (w tym {pub_count} opublikowanych) do {DATA_FILE}.")


if __name__ == "__main__":
    pobierz_wyniki_14_22()
