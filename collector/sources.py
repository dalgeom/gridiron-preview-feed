"""nflverse 원본 URL, CSV 파싱, 공용 변환 함수."""
import csv
import io
import time
import urllib.error
import urllib.request

GAMES_URL = "https://github.com/nflverse/nflverse-data/releases/download/schedules/games.csv"
RELEASE = "https://github.com/nflverse/nflverse-data/releases/download"
BETTING_COLS = ("away_moneyline", "home_moneyline", "spread_line", "away_spread_odds",
                "home_spread_odds", "total_line", "under_odds", "over_odds")
USER_AGENT = "gridiron-preview-feed/1.0"


def injuries_url(season):
    return f"{RELEASE}/injuries/injuries_{season}.csv"


def stats_url(season):
    return f"{RELEASE}/stats_team/stats_team_week_{season}.csv"


def parse_csv(text):
    return list(csv.DictReader(io.StringIO(text)))


def strip_betting(rows):
    return [{k: v for k, v in r.items() if k not in BETTING_COLS} for r in rows]


def to_int(value):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def is_played(row):
    return to_int(row.get("home_score")) is not None and to_int(row.get("away_score")) is not None


def sort_key(row):
    return (to_int(row["season"]), to_int(row["week"]), row["gameday"], row["gametime"], row["game_id"])


def download(url, timeout=60, attempts=3, sleep=time.sleep):
    """일시 오류(URLError, HTTP 5xx)만 최대 attempts회까지 재시도한다. 404 등 4xx는 바로 실패."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for i in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8-sig")
        except urllib.error.HTTPError as err:
            if err.code < 500 or i == attempts:
                raise
        except urllib.error.URLError:
            if i == attempts:
                raise
        sleep(2 * i)
