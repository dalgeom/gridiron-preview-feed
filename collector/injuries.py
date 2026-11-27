"""경기 주차 부상 목록. Out·Doubtful 전원, Questionable은 QB만."""
from collector.sources import to_int

ORDER = {"Out": 0, "Doubtful": 1, "Questionable": 2}


def select(rows, season, week, team):
    out = []
    for r in rows:
        if to_int(r.get("season")) != season or to_int(r.get("week")) != week or r.get("team") != team:
            continue
        status = r.get("report_status") or ""
        if status in ("Out", "Doubtful") or (status == "Questionable" and r.get("position") == "QB"):
            out.append({"name": r.get("full_name", ""), "position": r.get("position", ""), "status": status})
    return sorted(out, key=lambda x: (ORDER[x["status"]], x["name"]))
