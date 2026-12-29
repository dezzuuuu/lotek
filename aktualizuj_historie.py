import json
import os
import math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

HISTORY_FILE = "historia_trafien.json"
ENGINE_VERSION = "v3"

GAMES = {
    "multi": {
        "file": "wyniki_lotto_30dni.json",
        "max_num": 80,
        "draw_count": 20,
        "rep1": 0.12,
        "rep2": 0.05,
    },
    "lotto": {
        "file": "wyniki_duzy_lotek_180dni.json",
        "max_num": 49,
        "draw_count": 6,
        "rep1": 1.15,
        "rep2": 0.42,
    },
}


def load_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_next_target(draws, game_id):
    if not draws:
        now = datetime.now(ZoneInfo("Europe/Warsaw")).date()
        return now.isoformat(), "22:00"
    latest = draws[0]
    dt = datetime.strptime(latest["date"], "%Y-%m-%d").date()
    if game_id == "multi":
        if latest.get("time") == "14:00":
            return dt.isoformat(), "22:00"
        return (dt + timedelta(days=1)).isoformat(), "14:00"
    else:
        for _ in range(7):
            dt += timedelta(days=1)
            if dt.weekday() in (1, 3, 5):  # wt, czw, sob
                return dt.isoformat(), "22:00"
        return dt.isoformat(), "22:00"


def z_norm(scores, max_n):
    vals = scores[1 : max_n + 1]
    mean = sum(vals) / max_n
    var = sum((v - mean) ** 2 for v in vals) / max_n
    std = math.sqrt(var) or 1.0
    return [0.0] + [(scores[n] - mean) / std for n in range(1, max_n + 1)]


def top_k(scores, k, max_n):
    return [n for n, _ in sorted(((n, scores[n]) for n in range(1, max_n + 1)), key=lambda x: (-x[1], x[0]))[:k]]


def compute_predictions(draws_desc, cfg):
    draws = list(reversed(draws_desc))
    total = len(draws)
    max_n = cfg["max_num"]
    p_base = cfg["draw_count"] / max_n

    freq = [0] * (max_n + 1)
    w_freq = [0.0] * (max_n + 1)
    last_seen = [-1] * (max_n + 1)
    prev1 = set(draws[-1]["numbers"])
    prev2 = set(draws[-2]["numbers"]) if total >= 2 else set()
    w_sum = 0.0

    for t, d in enumerate(draws):
        w = math.exp(-1.7 * (total - 1 - t) / max(total, 1))
        w_sum += w
        s = set(d["numbers"])
        for n in range(1, max_n + 1):
            if n in s:
                freq[n] += 1
                w_freq[n] += w
                last_seen[n] = t

    mean_gap = 1.0 / p_base
    rep_pen = [0.0] * (max_n + 1)
    for n in range(1, max_n + 1):
        if n in prev1:
            rep_pen[n] -= cfg["rep1"]
        if n in prev2:
            rep_pen[n] -= cfg["rep2"]

    s_hazard = [0.0] * (max_n + 1)
    s_bayes = [0.0] * (max_n + 1)
    prior_k = max(12, round(total * 0.25))
    for n in range(1, max_n + 1):
        gap = total if last_seen[n] == -1 else (total - 1 - last_seen[n])
        hazard = math.tanh(((gap / mean_gap) - 0.85) * 1.15)
        z_f = (freq[n] - total * p_base) / math.sqrt(total * p_base * (1 - p_base) + 1)
        s_hazard[n] = 0.70 * hazard - 0.35 * z_f + rep_pen[n]
        post = (w_freq[n] + prior_k * p_base) / (w_sum + prior_k)
        s_bayes[n] = (post - p_base) / math.sqrt(p_base * (1 - p_base) / max(10, total)) + 0.65 * rep_pen[n]

    s_pairs = [0.0] * (max_n + 1)
    follow_hits = [0.0] * (max_n + 1)
    follow_w = 0.0
    for t in range(total - 1):
        w = math.exp(-1.4 * (total - 1 - t) / total)
        overlap = sum(1 for x in draws[t]["numbers"] if x in prev1)
        if overlap == 0:
            continue
        follow_w += w * overlap
        for n in draws[t + 1]["numbers"]:
            follow_hits[n] += w * overlap
    for n in range(1, max_n + 1):
        obs = follow_hits[n] / follow_w if follow_w > 0 else p_base
        base = max(0.02, (freq[n] + 1) / (total + max_n * p_base))
        s_pairs[n] = (obs - base) / math.sqrt(base * (1 - base) + 0.01) + 0.55 * rep_pen[n]

    z_h = z_norm(s_hazard, max_n)
    z_b = z_norm(s_bayes, max_n)
    z_p = z_norm(s_pairs, max_n)

    borda = [0.0] * (max_n + 1)
    models = {
        "hazard": ("Hazard & Rewersja (Anti-Repeat)", s_hazard, 1.20),
        "bayes": ("Bayes Beta-Binomial (Lag)", s_bayes, 1.05),
        "pairs": ("Lagged Lift Par (t → t+1)", s_pairs, 1.10),
        "consensus_base": ("Złota 6 (Konsensus)", [0.0] + [0.40 * z_h[n] + 0.30 * z_b[n] + 0.30 * z_p[n] + 0.5 * rep_pen[n] for n in range(1, max_n + 1)], 1.25),
    }

    out = []
    for mid, (mname, sc, w) in models.items():
        if mid != "consensus_base":
            t12 = top_k(sc, 12, max_n)
            for idx, num in enumerate(t12):
                borda[num] += w * (12 - idx)
            out.append((mid, mname, sorted(t12[:6])))

    if cfg["max_num"] == 49:
        for n in prev1:
            borda[n] *= 0.80
    out.insert(0, ("consensus", "Złota 6 (Konsensus)", sorted(top_k(borda, 6, max_n))))
    return out


def main():
    history = load_json(HISTORY_FILE, [])
    by_key = {row["key"]: row for row in history if isinstance(row, dict) and row.get("key")}
    now_date = datetime.now(ZoneInfo("Europe/Warsaw")).date()
    added = 0
    updated = 0

    for game_id, cfg in GAMES.items():
        all_draws = load_json(cfg["file"], [])
        pub_all = [d for d in all_draws if d.get("status") == "published" and len(d.get("numbers", [])) == cfg["draw_count"]]
        pub_all.sort(key=lambda x: (x["date"], x.get("time", "22:00")), reverse=True)
        if not pub_all:
            continue

        published_keys = {(d["date"], d.get("time", "22:00")) for d in pub_all}
        target_date, target_time = get_next_target(pub_all, game_id)

        for win in (180, 90):
            cutoff = (now_date - timedelta(days=win)).isoformat()
            win_draws = [d for d in pub_all if d["date"] >= cutoff]
            if len(win_draws) < 10:
                continue

            preds = compute_predictions(win_draws, cfg)
            for model_id, model_name, nums in preds:
                key = f"{game_id}|{win}|{target_date}|{target_time}|{model_id}"
                existing = by_key.get(key)
                if existing:
                    if (target_date, target_time) in published_keys:
                        continue
                    if existing.get("drawCount") != len(win_draws) or existing.get("engineVersion") != ENGINE_VERSION:
                        if existing.get("numbers") != nums:
                            existing["numbers"] = nums
                            existing["drawCount"] = len(win_draws)
                            existing["engineVersion"] = ENGINE_VERSION
                            existing["updatedAt"] = datetime.now(ZoneInfo("Europe/Warsaw")).isoformat()
                            updated += 1
                    continue

                by_key[key] = {
                    "key": key,
                    "game": game_id,
                    "windowDays": win,
                    "date": target_date,
                    "time": target_time,
                    "modelId": model_id,
                    "modelName": model_name,
                    "numbers": nums,
                    "drawCount": len(win_draws),
                    "engineVersion": ENGINE_VERSION,
                    "lockedOnDay": True,
                    "createdAt": datetime.now(ZoneInfo("Europe/Warsaw")).isoformat(),
                }
                added += 1

    merged = sorted(by_key.values(), key=lambda x: (x["date"], x["time"], x["modelName"]), reverse=True)
    save_json(HISTORY_FILE, merged)
    print(f"Zaktualizowano {HISTORY_FILE}: +{added} nowych, {updated} zaktualizowanych (łącznie: {len(merged)}).")


if __name__ == "__main__":
    main()
