"""시즌 득실, EPA/play, 순위, 주전 QB. 순수 함수."""
from collections import defaultdict

from collector.sources import is_played, sort_key, to_float, to_int

# 지표 → 높을수록 좋은가 (수비는 허용 EPA라 낮을수록 좋다)
RANK_KEYS = {
    "off_epa": True, "def_epa": False,
    "pass_off_epa": True, "pass_def_epa": False,
    "rush_off_epa": True, "rush_def_epa": False,
}


def records(games, season, before_week=None):
    acc = defaultdict(lambda: {"w": 0, "l": 0, "t": 0, "pf": 0, "pa": 0, "margins": []})
    for row in sorted(games, key=sort_key):
        if to_int(row["season"]) != season or not is_played(row):
            continue
        if before_week is not None and to_int(row["week"]) >= before_week:
            continue
        hs, aw = to_int(row["home_score"]), to_int(row["away_score"])
        for team, pf, pa in ((row["home_team"], hs, aw), (row["away_team"], aw, hs)):
            a = acc[team]
            a["pf"] += pf
            a["pa"] += pa
            a["margins"].append(pf - pa)
            a["w" if pf > pa else "l" if pf < pa else "t"] += 1
    out = {}
    for team, a in acc.items():
        n = len(a["margins"])
        last5 = a["margins"][-5:]
        out[team] = {
            "games": n,
            "record": f'{a["w"]}-{a["l"]}' + (f'-{a["t"]}' if a["t"] else ""),
            "pf_pg": round(a["pf"] / n, 1),
            "pa_pg": round(a["pa"] / n, 1),
            "last5_margin": round(sum(last5) / len(last5), 1),
        }
    return out


def _div(num, den):
    return round(num / den, 3) if den else 0.0


def epa(stats_rows):
    """공격은 자기 행, 수비는 상대(opponent_team)가 이 팀을 상대로 낸 행을 합산한다."""
    sums = defaultdict(lambda: defaultdict(float))
    for r in stats_rows:
        pe = to_float(r.get("passing_epa")) or 0.0
        re_ = to_float(r.get("rushing_epa")) or 0.0
        pp = (to_float(r.get("attempts")) or 0.0) + (to_float(r.get("sacks_suffered")) or 0.0)
        rp = to_float(r.get("carries")) or 0.0
        for side, team in (("off", r["team"]), ("def", r["opponent_team"])):
            s = sums[team]
            s[f"{side}_pass_epa"] += pe
            s[f"{side}_pass_plays"] += pp
            s[f"{side}_rush_epa"] += re_
            s[f"{side}_rush_plays"] += rp
    out = {}
    for team, s in sums.items():
        row = {}
        for side in ("off", "def"):
            pe, pp = s[f"{side}_pass_epa"], s[f"{side}_pass_plays"]
            re_, rp = s[f"{side}_rush_epa"], s[f"{side}_rush_plays"]
            row[f"{side}_epa"] = _div(pe + re_, pp + rp)
            row[f"pass_{side}_epa"] = _div(pe, pp)
            row[f"rush_{side}_epa"] = _div(re_, rp)
        out[team] = row
    return out


def ranks(table):
    out = {team: {} for team in table}
    for key, higher in RANK_KEYS.items():
        ordered = sorted(table, key=lambda t: (-table[t][key] if higher else table[t][key], t))
        for i, team in enumerate(ordered, 1):
            out[team][key] = i
    return out


def primary_qbs(games, season):
    """시즌 최다 선발 QB. 동률이면 더 최근에 선발한 선수."""
    counts = defaultdict(lambda: defaultdict(int))
    last = defaultdict(dict)
    for i, row in enumerate(sorted(games, key=sort_key)):
        if to_int(row["season"]) != season or not is_played(row):
            continue
        for side in ("home", "away"):
            name = row.get(f"{side}_qb_name") or ""
            if name:
                team = row[f"{side}_team"]
                counts[team][name] += 1
                last[team][name] = i
    return {team: max(c, key=lambda n: (c[n], last[team][n])) for team, c in counts.items()}
