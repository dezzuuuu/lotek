import json
import os
import re
import time
from datetime import datetime, timezone, timedelta
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://www.multipasko.pl/wyniki-lotto/multi-lotek/"
DATA_FILE = "wyniki_lotto_30dni.json"
MAX_PAGES_BACKFILL = 30
MAX_PAGES_INCREMENTAL = 3
MAX_DRAWS = 360
TARGET_BACKFILL_DRAWS = 300


def wczytaj_istniejaca_baze():
    if not os.path.exists(DATA_FILE):
        return []
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            dane = json.load(f)
        if isinstance(dane, list):
            return [
                x for x in dane
                if x.get("status") == "published"
                and isinstance(x.get("numbers"), list)
                and len(x["numbers"]) >= 6
            ]
    except Exception as e:
        print(f"Nie udało się wczytać istniejącego {DATA_FILE}: {e}")
    return []


def parsuj_strone(html_text, dzis_str, teraz_godz):
    soup = BeautifulSoup(html_text, "html.parser")
    surowe_wpisy = []
    ostatnia_znana_data = None

    for tr in soup.select("table tr, .wyniki tr, .losowanie"):
        text = " ".join(tr.get_text(" ", strip=True).split())
        if not text:
            continue

        data_match = re.search(r"\b(\d{4}-\d{2}-\d{2}|\d{2}[./-]\d{2}[./-]\d{4})\b", text)
        if data_match:
            raw_date = data_match.group(1)
            if re.match(r"\d{2}[./-]\d{2}[./-]\d{4}", raw_date):
                parts = re.split(r"[./-]", raw_date)
                ostatnia_znana_data = f"{parts[2]}-{parts[1]}-{parts[0]}"
            else:
                ostatnia_znana_data = raw_date

        if not ostatnia_znana_data:
            continue

        godz_match = re.search(r"\b(14:00|22:00)\b", text)
        cleaned = re.sub(r"\b(\d{4}-\d{2}-\d{2}|\d{2}[./-]\d{2}[./-]\d{4})\b", " ", text)
        cleaned = re.sub(r"\b\d{1,2}:\d{2}\b", " ", cleaned)

        nums = [
            int(n) for n in re.findall(r"\b\d{1,2}\b", cleaned)
            if 1 <= int(n) <= 80
        ]

        if len(nums) >= 10:
            if len(nums) >= 38:
                surowe_wpisy.append({
                    "date": ostatnia_znana_data,
                    "time": "22:00",
                    "status": "published",
                    "numbers": sorted(nums[:20])
                })
                surowe_wpisy.append({
                    "date": ostatnia_znana_data,
                    "time": "14:00",
                    "status": "published",
                    "numbers": sorted(nums[20:40])
                })
            else:
                surowe_wpisy.append({
                    "date": ostatnia_znana_data,
                    "time": godz_match.group(1) if godz_match else None,
                    "status": "published",
                    "numbers": sorted(nums[:20])
                })

    pogrupowane = {}
    for wpis in surowe_wpisy:
        pogrupowane.setdefault(wpis["date"], []).append(wpis)

    wyniki_strony = []
    for d in sorted(pogrupowane.keys(), reverse=True):
        wpisy_dnia = pogrupowane[d]
        if len(wpisy_dnia) >= 2:
            if not wpisy_dnia[0]["time"]:
                wpisy_dnia[0]["time"] = "22:00"
            if not wpisy_dnia[1]["time"]:
                wpisy_dnia[1]["time"] = "14:00"
            wyniki_strony.extend(wpisy_dnia[:2])
        else:
            jedyny = wpisy_dnia[0]
            if not jedyny["time"]:
                jedyny["time"] = "14:00" if (d == dzis_str and teraz_godz < 22) else "22:00"
            wyniki_strony.append(jedyny)

    return wyniki_strony


def pobierz_wyniki_14_22():
    pl_tz = timezone(timedelta(hours=1))
    teraz_pl = datetime.now(pl_tz)
    dzis_str = teraz_pl.strftime("%Y-%m-%d")

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "pl-PL,pl;q=0.9,en;q=0.8",
        "Referer": "https://www.multipasko.pl/",
    }

    istniejace = wczytaj_istniejaca_baze()
    unikalne = {}
    for item in istniejace:
        klucz = f"{item['date']}_{item['time']}"
        unikalne[klucz] = {
            "date": item["date"],
            "time": item["time"],
            "status": "published",
            "numbers": sorted(item["numbers"])[:20]
        }

    # Jeśli mamy mało danych historycznych, dociągamy głębiej z archiwum (do 180 dni)
    need_backfill = len(unikalne) < TARGET_BACKFILL_DRAWS
    max_pages = MAX_PAGES_BACKFILL if need_backfill else MAX_PAGES_INCREMENTAL

    for page in range(1, max_pages + 1):
        url = BASE_URL if page == 1 else f"{BASE_URL}?strona={page}"
        try:
            resp = requests.get(url, headers=headers, timeout=20)
            if resp.status_code != 200:
                break

            wpisy = parsuj_strone(resp.text, dzis_str, teraz_pl.hour)
            if not wpisy:
                break

            nowe_na_stronie = 0
            for item in wpisy:
                klucz = f"{item['date']}_{item['time']}"
                if klucz not in unikalne:
                    unikalne[klucz] = item
                    nowe_na_stronie += 1

            # W trybie przyrostowym (gdy baza ma już dużo historii), jeśli na stronie nie ma nic nowego, kończymy
            if not need_backfill and page >= 2 and nowe_na_stronie == 0:
                break

            if len(unikalne) >= MAX_DRAWS:
                break

            time.sleep(0.5)
        except Exception as e:
            print(f"Błąd na stronie {page}: {e}")
            break

    finalne = list(unikalne.values())
    finalne.sort(key=lambda x: (x["date"], x["time"]), reverse=True)
    finalne = finalne[:MAX_DRAWS]

    # Dopisanie najbliższego nadchodzącego losowania ("Wyniki wkrótce")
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
