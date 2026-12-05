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

        if len(nums) >= 15:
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

    # Sortuj malejąco od najnowszych paczek archiwalnych
    numery_id.sort(key=lambda x: x[0], reverse=True)
    for _, u in numery_id:
        if u not in widziane:
            widziane.add(u)
            znalezione.append(u)

    # Jeśli znaleziono ID (np. 17157), dołóż kolejne paczki co -100 w dół jako zapas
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

    print(f"Start: w bazie jest {len(unikalne)} opublikowanych losowań.")

    archive_urls = []
    try:
        resp_main = requests.get(BASE_URL, headers=headers, timeout=20)
        if resp_main.status_code == 200:
            wpisy_main = parsuj_strone(resp_main.text, dzis_str, teraz_pl.hour)
            nowe_main = 0
            for item in wpisy_main:
                klucz = f"{item['date']}_{item['time']}"
                if klucz not in unikalne:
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
                    klucz = f"{item['date']}_{item['time']}"
                    if klucz not in unikalne:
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
