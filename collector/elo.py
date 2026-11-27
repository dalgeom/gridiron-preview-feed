"""538식 NFL Elo. 순수 함수."""
import math

from collector.sources import is_played, sort_key, to_int

MEAN = 1505.0
K = 20.0
HFA = 48.0
REVERT = 1 / 3


def expected(diff):
    return 1 / (1 + 10 ** (-diff / 400))


def mov_multiplier(mov, winner_diff):
    return math.log(abs(mov) + 1) * 2.2 / (winner_diff * 0.001 + 2.2)


def run(games, first_season, last_season, on_game=None):
    """first_season~last_season 경기를 순서대로 반영한 최종 Elo. on_game(row, 홈 사전 Elo, 원정 사전 Elo)."""
    rows = [g for g in games if first_season <= to_int(g["season"]) <= last_season]
    ratings = {}
    current = None
    for row in sorted(rows, key=sort_key):
        season = to_int(row["season"])
        if season != current:
            if current is not None:
                for team in ratings:
                    ratings[team] += (MEAN - ratings[team]) * REVERT
            current = season
        if not is_played(row):
            continue
        home, away = row["home_team"], row["away_team"]
        rh = ratings.setdefault(home, MEAN)
        ra = ratings.setdefault(away, MEAN)
        if on_game:
            on_game(row, rh, ra)
        diff = rh - ra + (0.0 if row.get("location") == "Neutral" else HFA)
        mov = to_int(row["home_score"]) - to_int(row["away_score"])
        result = 1.0 if mov > 0 else 0.0 if mov < 0 else 0.5
        winner_diff = diff if mov >= 0 else -diff
        shift = K * mov_multiplier(mov, winner_diff) * (result - expected(diff))
        ratings[home] = rh + shift
        ratings[away] = ra - shift
    return ratings
