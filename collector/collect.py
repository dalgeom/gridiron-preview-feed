"""nflverse 원본 3종 → data/nfl_feed.json. 하나라도 실패하면 기존 피드를 그대로 둔다."""
import json
import os
import sys
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

from collector import elo, injuries, sources, teamstats
from collector.sources import is_played, sort_key, to_int

FEED_VERSION = 1
ELO_LOOKBACK = 2
OUT = Path(__file__).resolve().parent.parent / "data" / "nfl_feed.json"
# 코드가 실제로 읽는 열. 이름이 바뀌면 .get()이 조용히 0/빈 값을 내므로 수집 단계에서 막는다.
GAMES_COLS = ("season", "week", "game_id", "game_type", "gameday", "gametime", "home_team", "away_team",
              "home_score", "away_score", "location", "away_rest", "home_rest",
              "away_qb_name", "home_qb_name", "roof", "temp", "wind")
STATS_COLS = ("team", "opponent_team", "passing_epa", "rushing_epa", "attempts", "sacks_suffered", "carries")
INJURY_COLS = ("season", "week", "team", "position", "full_name", "report_status")
# 경기를 아직 안 치른 팀: 0경기 기록, EPA는 0.0(리그 평균 근처)으로 두고 순위는 전체 표에서 매긴다.
ZERO_RECORD = {"games": 0, "record": "0-0", "pf_pg": 0.0, "pa_pg": 0.0, "last5_margin": 0.0}


def current_season(games):
    """아직 안 치른 경기가 남은 가장 이른 시즌, 없으면 결과가 있는 마지막 시즌.
    결과가 있는 마지막 시즌보다 이른 미진행 경기(취소 경기 등)는 무시한다."""
    played = [to_int(r["season"]) for r in games if is_played(r)]
    floor = max(played, default=0)
    pending = [to_int(r["season"]) for r in games if not is_played(r) and to_int(r["season"]) >= floor]
    if not pending and not played:
        raise ValueError("no games in games.csv")
    return min(pending) if pending else floor


def _check_columns(name, rows, cols):
    missing = [c for c in cols if c not in rows[0]] if rows else []
    if missing:
        raise ValueError(f"{name} missing columns: {missing}")


def _download_optional(download, url, allow_404):
    """개막 전(allow_404) 아직 공개되지 않은 파일(404)은 빈 CSV로 본다. 다른 경우는 그대로 실패."""
    try:
        return download(url)
    except urllib.error.HTTPError as err:
        if err.code == 404 and allow_404:
            return ""
        raise


def through_week(games, season):
    """미진행 경기가 하나도 남지 않은 주차 중 최댓값, 없으면 0."""
    weeks = {to_int(r["week"]) for r in games if to_int(r["season"]) == season}
    pending = {to_int(r["week"]) for r in games if to_int(r["season"]) == season and not is_played(r)}
    return max(weeks - pending, default=0)


def _upcoming(games, season, injury_rows):
    out = []
    for r in sorted(games, key=sort_key):
        if to_int(r["season"]) != season or is_played(r):
            continue
        week = to_int(r["week"])
        out.append({
            "game_id": r["game_id"], "game_type": r["game_type"], "week": week,
            "gameday": r["gameday"], "gametime": r["gametime"],
            "away": r["away_team"], "home": r["home_team"],
            "location": r.get("location") or "Home",
            "away_rest": to_int(r.get("away_rest")), "home_rest": to_int(r.get("home_rest")),
            "away_qb_name": r.get("away_qb_name") or None, "home_qb_name": r.get("home_qb_name") or None,
            "roof": r.get("roof") or None, "temp": to_int(r.get("temp")), "wind": to_int(r.get("wind")),
            "injuries": {
                "away": injuries.select(injury_rows, season, week, r["away_team"]),
                "home": injuries.select(injury_rows, season, week, r["home_team"]),
            },
        })
    return out


def build_feed(games, injury_rows, stats_rows, now, source_files):
    season = current_season(games)
    ratings = elo.run(games, season - ELO_LOOKBACK, season)
    recs = teamstats.records(games, season)
    epa = teamstats.epa(stats_rows)
    schedule = sorted({r[side] for r in games if to_int(r["season"]) == season
                       for side in ("home_team", "away_team")})
    table = {team: epa.get(team, dict.fromkeys(teamstats.RANK_KEYS, 0.0)) for team in schedule}
    rk = teamstats.ranks(table)
    qbs = teamstats.primary_qbs(games, season)
    teams = {}
    for team in schedule:
        teams[team] = {"elo": round(ratings.get(team, elo.MEAN), 1), **recs.get(team, ZERO_RECORD),
                       **table[team], "ranks": rk[team], "primary_qb": qbs.get(team)}
    return {
        "meta": {"generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "season": season,
                 "through_week": through_week(games, season), "source_files": list(source_files),
                 "feed_version": FEED_VERSION},
        "teams": teams,
        "upcoming": _upcoming(games, season, injury_rows),
    }


def main(out=OUT, download=sources.download, now=None):
    try:
        games = sources.strip_betting(sources.parse_csv(download(sources.GAMES_URL)))
        if not games:
            raise ValueError("games.csv has no rows")
        _check_columns("games", games, GAMES_COLS)
        season = current_season(games)
        urls = [sources.GAMES_URL, sources.injuries_url(season), sources.stats_url(season)]
        preseason = not any(to_int(r["season"]) == season and is_played(r) for r in games)
        injury_rows = sources.parse_csv(_download_optional(download, urls[1], preseason))
        stats_rows = sources.parse_csv(_download_optional(download, urls[2], preseason))
        _check_columns("injuries", injury_rows, INJURY_COLS)
        _check_columns("stats", stats_rows, STATS_COLS)
        feed = build_feed(games, injury_rows, stats_rows, now or datetime.now(timezone.utc), urls)
    except Exception as err:  # 부분 갱신 금지: 어떤 실패든 기존 피드 유지
        print(f"collect failed, keeping previous feed: {err!r}", file=sys.stderr)
        return 1
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(feed, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, out)
    print(f"wrote {out} ({len(feed['teams'])} teams, {len(feed['upcoming'])} upcoming)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
