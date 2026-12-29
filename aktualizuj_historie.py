import json
import os
import math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

HISTORY_FILE = "historia_trafien.json"
ENGINE_VERSION = "v3"

GAMES = {
    "multi": {
        "id": "multi",
        "file": "wyniki_lotto_30dni.json",
        "max_num": 80,
        "draw_count": 20,
        "rep1": 0.12,
        "rep2": 0.05,
    },
    "lotto": {
        "id": "lotto",
        "file": "wyniki_duzy_lotek_180dni.json",
        "max_num": 49,
        "draw_count": 6,
        "rep1": 1.15,
        "rep2": 0.42,
    },
}

MODEL_DEFS = [
    ("mlp", "Sieć Neuronowa MLP (OOS)", 1.25),
    ("markov", "Markow II rzędu + Przerwa", 1.15),
    ("hazard", "Hazard & Rewersja (Anti-Repeat)", 1.20),
    ("pairs", "Lagged Lift Par (t → t+1)", 1.10),
    ("bayes", "Bayes Beta-Binomial (Lag)", 1.05),
    ("trees", "Extra Trees Ensemble", 1.05),
    ("knn", "Dni Analogowe (k-NN)", 1.00),
    ("shape", "Kształt, Dekady i Parzystość", 0.95),
]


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


def hash_str(s: str) -> int:
    h = 2166136261
    for ch in s:
        h ^= ord(ch)
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def mulberry32(seed: int):
    a = seed & 0xFFFFFFFF

    def rng():
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = (t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0

    return rng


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
    return [
        n
        for n, _ in sorted(
            ((n, scores[n]) for n in range(1, max_n + 1)), key=lambda x: (-x[1], x[0])
        )[:k]
    ]


def pick_balanced_6(top12, borda, cfg, prev1_set):
    mid = math.ceil(cfg["max_num"] / 2)
    best_combo = top12[:6]
    best_score = -1e9
    ln = min(12, len(top12))

    def score_combo(combo):
        s = 0.0
        even = 0
        low = 0
        rep1 = 0
        dec = {}
        for n in combo:
            s += borda[n]
            if n % 2 == 0:
                even += 1
            if n <= mid:
                low += 1
            if n in prev1_set:
                rep1 += 1
            d = (n - 1) // 10
            dec[d] = dec.get(d, 0) + 1
        if even == 0 or even == 6:
            s -= 6.5
        elif even == 1 or even == 5:
            s -= 2.2
        if low == 0 or low == 6:
            s -= 5.0
        elif low == 1 or low == 5:
            s -= 1.8
        max_in_dec = max(dec.values())
        if max_in_dec >= 4:
            s -= 5.5
        elif max_in_dec == 3:
            s -= 1.4
        if cfg["id"] == "lotto":
            if rep1 >= 2:
                s -= (rep1 - 1) * 7.0
        else:
            if rep1 >= 4:
                s -= (rep1 - 3) * 3.5
        return s

    for a in range(ln - 5):
        for b in range(a + 1, ln - 4):
            for c in range(b + 1, ln - 3):
                for d in range(c + 1, ln - 2):
                    for e in range(d + 1, ln - 1):
                        for f in range(e + 1, ln):
                            combo = [top12[a], top12[b], top12[c], top12[d], top12[e], top12[f]]
                            sc = score_combo(combo)
                            if sc > best_score:
                                best_score = sc
                                best_combo = combo
    return sorted(best_combo)


def compute_model_scores(draws_chrono, cfg, seed_key):
    max_n = cfg["max_num"]
    total = len(draws_chrono)
    p_base = cfg["draw_count"] / max_n

    freq = [0] * (max_n + 1)
    w_freq = [0.0] * (max_n + 1)
    last_seen = [-1] * (max_n + 1)
    prev1_set = set(draws_chrono[-1]["numbers"])
    prev2_set = set(draws_chrono[-2]["numbers"]) if total >= 2 else set()
    w_sum = 0.0

    for t, d in enumerate(draws_chrono):
        w = math.exp(-1.7 * (total - 1 - t) / max(total, 1))
        w_sum += w
        s = set(d["numbers"])
        for n in range(1, max_n + 1):
            if n in s:
                freq[n] += 1
                w_freq[n] += w
                last_seen[n] = t

    gap = [0] * (max_n + 1)
    for n in range(1, max_n + 1):
        gap[n] = total if last_seen[n] == -1 else (total - 1 - last_seen[n])
    mean_gap = 1.0 / p_base

    rep_factor = [0.0] * (max_n + 1)
    for n in range(1, max_n + 1):
        if n in prev1_set:
            rep_factor[n] -= cfg["rep1"]
        if n in prev2_set:
            rep_factor[n] -= cfg["rep2"]

    # 1. Hazard
    s_hazard = [0.0] * (max_n + 1)
    for n in range(1, max_n + 1):
        hazard = math.tanh(((gap[n] / mean_gap) - 0.85) * 1.15)
        z_freq = (freq[n] - total * p_base) / math.sqrt(total * p_base * (1 - p_base) + 1)
        s_hazard[n] = 0.70 * hazard - 0.35 * z_freq + rep_factor[n]

    # 2. Bayes
    s_bayes = [0.0] * (max_n + 1)
    prior_k = max(12, round(total * 0.25))
    for n in range(1, max_n + 1):
        post = (w_freq[n] + prior_k * p_base) / (w_sum + prior_k)
        s_bayes[n] = (post - p_base) / math.sqrt(p_base * (1 - p_base) / max(10, total)) + 0.65 * rep_factor[n]

    # 3. Markow II rzędu
    s_markov = [0.0] * (max_n + 1)
    if total >= 3:
        c1 = [0.0] * (max_n + 1)
        d1 = [0.0] * (max_n + 1)
        c2 = [0.0] * (max_n + 1)
        d2 = [0.0] * (max_n + 1)
        for t in range(2, total):
            w = math.exp(-1.5 * (total - 1 - t) / total)
            cur = set(draws_chrono[t]["numbers"])
            sim1 = sum(1 for x in draws_chrono[t - 1]["numbers"] if x in prev1_set) / cfg["draw_count"]
            sim2 = sum(1 for x in draws_chrono[t - 2]["numbers"] if x in prev2_set) / cfg["draw_count"]
            for n in range(1, max_n + 1):
                y = 1.0 if n in cur else 0.0
                c1[n] += w * sim1 * y
                d1[n] += w * sim1
                c2[n] += w * sim2 * y
                d2[n] += w * sim2
        for n in range(1, max_n + 1):
            m1 = (c1[n] + 2.5 * p_base) / (d1[n] + 2.5)
            m2 = (c2[n] + 2.5 * p_base) / (d2[n] + 2.5)
            s_markov[n] = (0.65 * m1 + 0.35 * m2 - p_base) * 10 + 0.55 * rep_factor[n]

    # 4. Lagged Lift Par (t -> t+1)
    s_pairs = [0.0] * (max_n + 1)
    follow_hits = [0.0] * (max_n + 1)
    follow_w = 0.0
    for t in range(total - 1):
        w = math.exp(-1.4 * (total - 1 - t) / total)
        overlap = sum(1 for x in draws_chrono[t]["numbers"] if x in prev1_set)
        if overlap == 0:
            continue
        follow_w += w * overlap
        for n in draws_chrono[t + 1]["numbers"]:
            follow_hits[n] += w * overlap
    for n in range(1, max_n + 1):
        obs = follow_hits[n] / follow_w if follow_w > 0 else p_base
        base = max(0.02, (freq[n] + 1) / (total + max_n * p_base))
        s_pairs[n] = (obs - base) / math.sqrt(base * (1 - base) + 0.01) + 0.55 * rep_factor[n]

    # 5. k-NN
    s_knn = [0.0] * (max_n + 1)
    sim_list = []
    for t in range(total - 1):
        inter = sum(1 for x in draws_chrono[t]["numbers"] if x in prev1_set)
        union = 2 * cfg["draw_count"] - inter
        sim_list.append((t, inter / union))
    sim_list.sort(key=lambda x: -x[1])
    k_val = min(28, max(10, total // 4))
    sim_sum = 0.0
    for t, sim in sim_list[:k_val]:
        sw = (sim + 0.05) ** 2
        sim_sum += sw
        for n in draws_chrono[t + 1]["numbers"]:
            s_knn[n] += sw
    for n in range(1, max_n + 1):
        rate = s_knn[n] / sim_sum if sim_sum > 0 else p_base
        s_knn[n] = (rate - p_base) * 8 + 0.45 * rep_factor[n]

    # 6. Kształt, Dekady i Parzystość
    s_shape = [0.0] * (max_n + 1)
    recent_slice = draws_chrono[-min(20, total) :]
    even_count = 0
    dec_count = {}
    total_recent = 0
    for d in recent_slice:
        for x in d["numbers"]:
            if x % 2 == 0:
                even_count += 1
            dk = (x - 1) // 10
            dec_count[dk] = dec_count.get(dk, 0) + 1
            total_recent += 1
    even_ratio = even_count / total_recent if total_recent > 0 else 0.5
    parity_boost_even = 0.35 if even_ratio < 0.48 else (-0.35 if even_ratio > 0.52 else 0.0)
    num_dec = math.ceil(max_n / 10)
    exp_per_dec = total_recent / num_dec
    for n in range(1, max_n + 1):
        dk = (n - 1) // 10
        dec_diff = ((exp_per_dec - dec_count.get(dk, 0)) / max(1.0, exp_per_dec)) * 0.8
        parity = parity_boost_even if n % 2 == 0 else -parity_boost_even
        s_shape[n] = dec_diff + parity + 0.85 * rep_factor[n]

    z_h = z_norm(s_hazard, max_n)
    z_b = z_norm(s_bayes, max_n)
    z_m = z_norm(s_markov, max_n)
    z_p = z_norm(s_pairs, max_n)
    z_k = z_norm(s_knn, max_n)
    z_s = z_norm(s_shape, max_n)

    # 7. Extra Trees Ensemble
    s_trees = [0.0] * (max_n + 1)
    rng = mulberry32(hash_str(seed_key + "_trees"))
    n_trees = 40
    for _ in range(n_trees):
        w = [rng() for _ in range(6)]
        ws = sum(w) or 1.0
        for n in range(1, max_n + 1):
            v = (w[0]*z_h[n] + w[1]*z_b[n] + w[2]*z_m[n] + w[3]*z_p[n] + w[4]*z_k[n] + w[5]*z_s[n]) / ws
            s_trees[n] += (v * 1.08 if v > 0 else v * 0.92) / n_trees

    # 8. MLP (OOS)
    mlp_w = [0.22, 0.16, 0.16, 0.16, 0.14, 0.16, -0.35]
    sample_start = max(2, total - 18)
    lr = 0.035
    for t in range(sample_start, total):
        p_set = set(draws_chrono[t - 1]["numbers"])
        y_set = set(draws_chrono[t]["numbers"])
        grad = [0.0] * 7
        for n in range(1, max_n + 1):
            is_prev = 1.0 if n in p_set else 0.0
            f = [
                -0.8 if is_prev else 0.25,
                z_b[n] * 0.4,
                z_m[n] * 0.4,
                z_p[n] * 0.4,
                z_k[n] * 0.4,
                z_s[n] * 0.4,
                is_prev,
            ]
            dot = sum(mlp_w[j] * f[j] for j in range(7))
            pred = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, dot))))
            err = pred - (1.0 if n in y_set else 0.0)
            for j in range(7):
                grad[j] += err * f[j]
        for j in range(7):
            mlp_w[j] -= lr * (grad[j] / max_n)

    s_mlp = [0.0] * (max_n + 1)
    for n in range(1, max_n + 1):
        is_prev = 1.0 if n in prev1_set else 0.0
        f = [z_h[n], z_b[n], z_m[n], z_p[n], z_k[n], z_s[n], is_prev]
        dot = sum(mlp_w[j] * f[j] for j in range(7))
        s_mlp[n] = (1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, dot))))) + 0.55 * rep_factor[n]

    return {
        "mlp": s_mlp,
        "markov": s_markov,
        "hazard": s_hazard,
        "pairs": s_pairs,
        "bayes": s_bayes,
        "trees": s_trees,
        "knn": s_knn,
        "shape": s_shape,
    }


def run_all_models(draws_desc, cfg, window_days, target_key):
    draws_chrono = list(reversed(draws_desc))
    total = len(draws_chrono)
    prev1_set = set(draws_chrono[-1]["numbers"])

    bt_hits = {mid: 0 for mid, _, _ in MODEL_DEFS}
    bt_count = min(10, max(0, total - 16))
    for i in range(total - bt_count, total):
        prefix = draws_chrono[:i]
        actual = set(draws_chrono[i]["numbers"])
        sc = compute_model_scores(prefix, cfg, f"{cfg['id']}_{window_days}_bt_{i}")
        for mid, _, _ in MODEL_DEFS:
            for n in top_k(sc[mid], 6, cfg["max_num"]):
                if n in actual:
                    bt_hits[mid] += 1

    weights = {}
    for mid, _, base_w in MODEL_DEFS:
        avg = (bt_hits[mid] / bt_count) if bt_count > 0 else 0.0
        weights[mid] = max(0.75, min(1.6, base_w * (1.0 + 0.14 * avg)))

    raw_scores = compute_model_scores(draws_chrono, cfg, f"{cfg['id']}_{window_days}_{target_key}")
    borda = [0.0] * (cfg["max_num"] + 1)
    out = []

    for mid, mname, _ in MODEL_DEFS:
        t12 = top_k(raw_scores[mid], 12, cfg["max_num"])
        w = weights[mid]
        for idx, num in enumerate(t12):
            borda[num] += w * (12 - idx)
        out.append((mid, mname, sorted(t12[:6])))

    if cfg["id"] == "lotto":
        for n in prev1_set:
            borda[n] *= 0.80

    pool12 = top_k(borda, 12, cfg["max_num"])
    consensus_top6 = pick_balanced_6(pool12, borda, cfg, prev1_set)
    out.insert(0, ("consensus", "Złota 6 (Konsensus)", consensus_top6))
    return out


def main():
    history = load_json(HISTORY_FILE, [])
    by_key = {row["key"]: row for row in history if isinstance(row, dict) and row.get("key")}
    now_date = datetime.now(ZoneInfo("Europe/Warsaw")).date()
    added = 0
    updated = 0

    for game_id, cfg in GAMES.items():
        all_draws = load_json(cfg["file"], [])
        pub_all = [
            d
            for d in all_draws
            if d.get("status") == "published" and len(d.get("numbers", [])) == cfg["draw_count"]
        ]
        pub_all.sort(key=lambda x: (x["date"], x.get("time", "22:00")), reverse=True)
        if not pub_all:
            continue

        published_keys = {(d["date"], d.get("time", "22:00")) for d in pub_all}
        target_date, target_time = get_next_target(pub_all, game_id)
        target_key = f"{target_date}_{target_time}"

        for win in (180, 90):
            cutoff = (now_date - timedelta(days=win)).isoformat()
            win_draws = [d for d in pub_all if d["date"] >= cutoff]
            if len(win_draws) < 10:
                continue

            preds = run_all_models(win_draws, cfg, win, target_key)
            for model_id, model_name, nums in preds:
                key = f"{game_id}|{win}|{target_date}|{target_time}|{model_id}"
                existing = by_key.get(key)
                if existing:
                    if (target_date, target_time) in published_keys:
                        continue
                    if existing.get("numbers") != nums or existing.get("drawCount") != len(win_draws):
                        existing["numbers"] = nums
                        existing["modelName"] = model_name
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
