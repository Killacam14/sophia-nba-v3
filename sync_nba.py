from __future__ import annotations
from typing import Optional
import concurrent.futures
import datetime as dt
import json
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo
def _parse_3pm_safe(val) -> float:
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if not s or s in ("-", "--", "N/A", "None", "null"):
        return 0.0
    if "-" in s:
        try:
            return float(s.split("-", 1)[0].strip())
        except ValueError:
            return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0

def _parse_made_att_pair(val):
    """Return (made, attempted) floats from 'M-A' string or numeric value."""
    if val is None:
        return (0.0, 0.0)
    if isinstance(val, (int, float)):
        return (float(val), 0.0)
    s = str(val).strip()
    if not s or s in ("-", "--", "N/A", "None", "null"):
        return (0.0, 0.0)
    if "-" in s:
        a, b = s.split("-", 1)
        try:
            made = float(a.strip())
        except ValueError:
            made = 0.0
        try:
            att = float(b.strip())
        except ValueError:
            att = 0.0
        return (made, att)
    try:
        return (float(s), 0.0)
    except ValueError:
        return (0.0, 0.0)

def _extract_3pm(val) -> float:
    return _parse_made_att_pair(val)[0]

def _parse_made_part(val) -> float:
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if not s or s in ("-", "--", "N/A", "null", "None"):
        return 0.0
    if "-" in s:
        try:
            return float(s.split("-", 1)[0].strip())
        except ValueError:
            return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0

def _parse_3pm_val(val) -> float:
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if not s:
        return 0.0
    if "-" in s:
        try:
            return float(s.split("-", 1)[0].strip())
        except ValueError:
            return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0

def _parse_made_attempted(val, part_idx: int = 0) -> float:
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val) if part_idx == 0 else 0.0
    s = str(val).strip()
    if not s:
        return 0.0
    if "-" in s:
        parts = s.split("-", 1)
        try:
            return float(parts[part_idx].strip())
        except (ValueError, IndexError):
            return 0.0
    try:
        return float(s) if part_idx == 0 else 0.0
    except ValueError:
        return 0.0


ROOT = Path(__file__).resolve().parent
SNAPSHOT_PATH = ROOT / "nba_snapshot.json"
ET = ZoneInfo("America/New_York")

BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
COMMON_V3 = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba"
HEADERS = {"User-Agent": "Mozilla/5.0"}


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def normalize_status(raw_status: str, detail: str = "") -> str:
    combined = f"{raw_status or ''} {detail or ''}".strip().lower()
    if any(
        k in combined
        for k in (
            "out",
            "suspend",
            "ineligible",
            "injured reserve",
            "g league",
            "g-league",
            "two-way",
            "will not play",
            "ruled out",
            "surgery",
            "torn",
            "fracture",
            "shutdown",
        )
    ):
        return "OUT"
    if any(
        k in combined
        for k in (
            "day-to-day",
            "day to day",
            "questionable",
            "doubtful",
            "gtd",
            "game-time",
            "game time",
            "probable",
        )
    ):
        return "GTD"
    return "ACT"


def extract_season_year(scoreboard: dict, teams_payload: dict) -> int:
    leagues = scoreboard.get("leagues") or []
    candidates = [
        (leagues[0].get("season") or {}).get("year") if leagues else None,
        (scoreboard.get("season") or {}).get("year"),
        ((teams_payload.get("sports") or [{}])[0].get("leagues") or [{}])[0]
        .get("season", {})
        .get("year"),
    ]
    for val in candidates:
        if val is not None:
            try:
                year = int(val)
                if year > 0:
                    return year
            except (TypeError, ValueError):
                continue
    return 0


def parse_float(val, default: float = 0.0) -> float:
    if val is None:
        return default
    try:
        s = str(val).replace(",", "").strip()
        if "-" in s and not s.startswith("-"):
            s = s.split("-")[0]
        return float(s)
    except (TypeError, ValueError):
        return default


def _parse_stat_row(names: list, vals: list) -> Optional[dict]:
    if not names or len(vals) != len(names):
        return None
    row = {str(k).lower(): v for k, v in zip(names, vals)}
    gp = int(round(parse_float(row.get("gp") or row.get("gamesplayed"), 0)))
    pts = parse_float(
        row.get("pts") or row.get("avgpoints") or row.get("points"), 0.0
    )
    reb = parse_float(
        row.get("reb") or row.get("avgrebounds") or row.get("rebounds") or row.get("totalrebounds"),
        0.0,
    )
    ast = parse_float(
        row.get("ast") or row.get("avgassists") or row.get("assists"), 0.0
    )
    raw_3pt = (
        row.get("avgthreepointfieldgoalsmade-avgthreepointfieldgoalsattempted")
        or row.get("threepointfieldgoalsmade-threepointfieldgoalsattempted")
        or row.get("3pt")
        or row.get("3pm")
        or row.get("avgthreepointfieldgoalsmade")
        or row.get("avgthreeptmade")
        or row.get("threepointfieldgoalsmade")
        or row.get("3ptm")
    )
    tpm = parse_float(raw_3pt, 0.0)
    tpa = 0.0
    if raw_3pt is not None and "-" in str(raw_3pt):
        parts = str(raw_3pt).split("-", 1)
        tpa = parse_float(parts[1], 0.0)
    tp_pct = parse_float(
        row.get("threepointfieldgoalpct") or row.get("threepointpct") or row.get("3p%"),
        0.0,
    )
    raw_fg = (
        row.get("avgfieldgoalsmade-avgfieldgoalsattempted")
        or row.get("fieldgoalsmade-fieldgoalsattempted")
        or row.get("fg")
    )
    fgm = parse_float(raw_fg, 0.0)
    fga = parse_float(str(raw_fg).split("-", 1)[1], 0.0) if (raw_fg is not None and "-" in str(raw_fg)) else 0.0
    fg_pct = parse_float(row.get("fieldgoalpct") or row.get("fg%"), 0.0)
    raw_ft = (
        row.get("avgfreethrowsmade-avgfreethrowsattempted")
        or row.get("freethrowsmade-freethrowsattempted")
        or row.get("ft")
    )
    ftm = parse_float(raw_ft, 0.0)
    fta = parse_float(str(raw_ft).split("-", 1)[1], 0.0) if (raw_ft is not None and "-" in str(raw_ft)) else 0.0
    tov = parse_float(row.get("avgturnovers") or row.get("turnovers") or row.get("to"), 0.0)
    stl = parse_float(
        row.get("stl") or row.get("avgsteals") or row.get("steals"), 0.0
    )
    blk = parse_float(
        row.get("blk") or row.get("avgblocks") or row.get("blocks"), 0.0
    )
    mins = parse_float(
        row.get("min") or row.get("avgminutes") or row.get("minutes"), 0.0
    )

    if gp > 1 and pts > 95:
        pts = round(pts / gp, 1)
        reb = round(reb / gp, 1)
        ast = round(ast / gp, 1)
        tpm = round(tpm / gp, 1)
        stl = round(stl / gp, 1)
        blk = round(blk / gp, 1)
        mins = round(mins / gp, 1)

    if pts > 0 or reb > 0 or ast > 0 or gp > 0:
        return {
            "gp": gp,
            "min": round(mins, 1),
            "pts": round(pts, 1),
            "reb": round(reb, 1),
            "ast": round(ast, 1),
            "tpm": round(tpm, 1),
            "tpa": round(tpa, 1),
            "tp_pct": round(tp_pct, 1),
            "fgm": round(fgm, 1),
            "fga": round(fga, 1),
            "fg_pct": round(fg_pct, 1),
            "ftm": round(ftm, 1),
            "fta": round(fta, 1),
            "tov": round(tov, 1),
            "stl": round(stl, 1),
            "blk": round(blk, 1),
        }
    return None


def _parse_made_attempted(val) -> float:
    if val is None:
        return 0.0
    s = str(val).strip()
    if "-" in s:
        left = s.split("-", 1)[0].strip()
        try:
            return float(left)
        except ValueError:
            return 0.0
    try:
        return float(s)
    except (ValueError, TypeError):
        return 0.0

def fetch_nba_stats_enrichment() -> dict:
    """Optional bulk stats.nba.com enrichment (team pace/def rating) with safe fallback."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
        "Referer": "https://www.nba.com/",
        "Origin": "https://www.nba.com",
        "Accept": "application/json, text/plain, */*",
    }
    url = (
        "https://stats.nba.com/stats/leaguedashteamstats"
        "?Conference=&DateFrom=&DateTo=&Division=&GameScope=&GameSegment=&Height="
        "&ISTRound=&LastNGames=0&LeagueID=00&Location=&MeasureType=Advanced&Month=0"
        "&OpponentTeamID=0&Outcome=&PORound=0&PaceAdjust=N&PerMode=PerGame&Period=0"
        "&PlayerExperience=&PlayerPosition=&PlusMinus=N&Rank=N&Season=2026-27"
        "&SeasonSegment=&SeasonType=Regular%20Season&ShotClockRange=&StarterBench="
        "&TeamID=0&TwoWay=&VsConference=&VsDivision="
    )
    out = {}
    try:
        import urllib.request, json
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        rs = (payload.get("resultSets") or [{}])[0]
        cols = rs.get("headers") or []
        rows = rs.get("rowSet") or []
        idx_abbr = cols.index("TEAM_ABBREVIATION") if "TEAM_ABBREVIATION" in cols else None
        idx_pace = cols.index("PACE") if "PACE" in cols else None
        idx_defrtg = cols.index("DEF_RATING") if "DEF_RATING" in cols else None
        if idx_abbr is not None:
            for r in rows:
                abbr = str(r[idx_abbr] or "").upper()
                if abbr:
                    out[abbr] = {
                        "pace": float(r[idx_pace]) if idx_pace is not None and r[idx_pace] is not None else None,
                        "def_rating": float(r[idx_defrtg]) if idx_defrtg is not None and r[idx_defrtg] is not None else None,
                    }
    except Exception:
        return {}
    return out

def fetch_athlete_season_stats(athlete_id: str) -> dict:
    fallback = {"gp": 0, "min": 0.0, "pts": 0.0, "reb": 0.0, "ast": 0.0, "tpm": 0.0, "stl": 0.0, "blk": 0.0}
    try:
        data = fetch_json(f"{COMMON_V3}/athletes/{athlete_id}/stats?season=2027&seasontype=2")
    except Exception:
        return fallback

    # 1. ESPN labels the 2026-27 regular season as season=2027, seasontype=2
    for cat in data.get("categories") or []:
        cat_name = str(cat.get("name") or "").lower()
        if "total" in cat_name:
            continue
        names = cat.get("names") or cat.get("labels") or []
        stat_blocks = sorted(
            cat.get("statistics") or [],
            key=lambda b: int((b.get("season") or {}).get("year") or 0),
            reverse=True,
        )
        for stat_block in stat_blocks:
            season_yr = (stat_block.get("season") or {}).get("year")
            if season_yr == 2027:
                parsed = _parse_stat_row(names, stat_block.get("stats") or [])
                if parsed:
                    return parsed

    # 2. Fallback to 2026-27 regular-season gamelog averages (season=2027, seasontype=2)
    try:
        glog = fetch_json(f"{COMMON_V3}/athletes/{athlete_id}/gamelog?season=2027&seasontype=2")
        names = glog.get("names") or glog.get("labels") or []
        events_stats = []
        for st in glog.get("seasonTypes") or []:
            for cat in st.get("categories") or []:
                for ev in cat.get("events") or []:
                    if ev.get("stats"):
                        events_stats.append(ev["stats"])
        if names and events_stats:
            gp = len(events_stats)
            totals = [0.0] * len(names)
            for row_vals in events_stats:
                for i, v in enumerate(row_vals):
                    if i < len(totals):
                        totals[i] += parse_float(v, 0.0)
            avgs = [round(t / gp, 1) for t in totals]
            parsed = _parse_stat_row(names, avgs)
            if parsed:
                parsed["gp"] = gp
                return parsed
    except Exception:
        pass

    return fallback



def _summarize_game_rows(rows: list[dict]) -> Optional[dict]:
    if not rows:
        return None
    active = [r for r in rows if float(r.get("min") or 0.0) > 0.0]
    pool = active if active else rows
    n = len(pool)
    def avg(key: str) -> float:
        return round(sum(float(r.get(key) or 0.0) for r in pool) / n, 1)
    pts = avg("pts")
    reb = avg("reb")
    ast = avg("ast")
    return {
        "gp": n,
        "min": avg("min"),
        "pts": pts,
        "reb": reb,
        "ast": ast,
        "pra": round(pts + reb + ast, 1),
    }


def fetch_athlete_recent_splits(athlete_id: str) -> dict:
    """Pull ESPN 2026-27 regular-season gamelog and compute L5 / L10 summaries."""
    empty = {"l5": None, "l10": None}
    if not athlete_id:
        return empty
    try:
        glog = fetch_json(f"{COMMON_V3}/athletes/{athlete_id}/gamelog?season=2027&seasontype=2")
        names = glog.get("names") or glog.get("labels") or []
        parsed_rows = []
        for st in glog.get("seasonTypes") or []:
            for cat in st.get("categories") or []:
                for ev in cat.get("events") or []:
                    raw_stats = ev.get("stats")
                    if raw_stats and names:
                        row = _parse_stat_row(names, raw_stats)
                        if row:
                            parsed_rows.append(row)
        if not parsed_rows:
            return empty
        # ESPN gamelogs are typically newest-first; keep order if already descending
        return {
            "l5": _summarize_game_rows(parsed_rows[:5]),
            "l10": _summarize_game_rows(parsed_rows[:10]),
        }
    except Exception:
        return empty


def fetch_athlete_vs_opp(athlete_id: str, opp_abbr: str) -> Optional[dict]:
    """Fetch career splits vs opponent abbreviation from ESPN common/v3 splits."""
    if not opp_abbr:
        return None
    opp_target = opp_abbr.strip().upper()
    try:
        data = fetch_json(f"{COMMON_V3}/athletes/{athlete_id}/splits")
    except Exception:
        return None

    for cat in data.get("categories") or []:
        cat_name = str(cat.get("name") or cat.get("displayName") or "").lower()
        if "opponent" not in cat_name and "team" not in cat_name:
            continue
        names = cat.get("names") or cat.get("labels") or []
        for split in cat.get("splits") or []:
            abbr = str(split.get("abbreviation") or split.get("team", {}).get("abbreviation") or "").upper()
            disp = str(split.get("displayName") or "").upper()
            if abbr == opp_target or disp.endswith(f" {opp_target}") or disp == opp_target:
                parsed = _parse_stat_row(names, split.get("stats") or [])
                if parsed:
                    return parsed
    return None


def main() -> None:
    now_et = dt.datetime.now(ET)
    date_str = now_et.strftime("%Y%m%d")

    scoreboard = fetch_json(f"{BASE}/scoreboard?dates={date_str}")
    teams_raw = fetch_json(f"{BASE}/teams?limit=30")
    injuries_raw = fetch_json(f"{BASE}/injuries")

    season_year = extract_season_year(scoreboard, teams_raw)
    if season_year not in (2026, 2027):
        raise RuntimeError(
            f"Unexpected season_year={season_year} for date={date_str}; aborting without touching snapshot."
        )

    injury_by_athlete = {}
    for team_block in injuries_raw.get("injuries", []):
        for item in team_block.get("injuries", []):
            athlete = item.get("athlete") or {}
            aid = str(athlete.get("id", "")).strip()
            if aid:
                status_name = (
                    item.get("status")
                    or (item.get("type") or {}).get("description")
                    or ""
                )
                detail = item.get("shortComment") or item.get("longComment") or ""
                injury_by_athlete[aid] = {
                    "status": normalize_status(status_name, detail),
                    "raw_status": status_name,
                    "detail": detail,
                }

    raw_team_items = (
        ((teams_raw.get("sports") or [{}])[0].get("leagues") or [{}])[0].get("teams")
        or teams_raw.get("teams")
        or []
    )

    teams = []
    raw_players = []
    for entry in raw_team_items:
        team_info = entry.get("team") or entry
        tid = str(team_info.get("id", "")).strip()
        if not tid:
            continue
        abbr = team_info.get("abbreviation", "")
        teams.append({
            "id": tid,
            "abbr": abbr,
            "name": team_info.get("displayName", ""),
        })

        roster_data = fetch_json(f"{BASE}/teams/{tid}/roster")
        for ath in roster_data.get("athletes") or []:
            aid = str(ath.get("id", "")).strip()
            if not aid:
                continue

            ath_inj = ath.get("injuries") or []
            ath_inj_text = ""
            ath_status_raw = ""
            if ath_inj:
                first_inj = ath_inj[0] if isinstance(ath_inj[0], dict) else {}
                ath_status_raw = first_inj.get("status") or (first_inj.get("type") or {}).get("description") or ""
                ath_inj_text = first_inj.get("shortComment") or first_inj.get("longComment") or ""

            inj = injury_by_athlete.get(aid)
            if inj:
                status = inj["status"]
                detail = inj["detail"]
            elif ath_inj:
                status = normalize_status(ath_status_raw, ath_inj_text)
                detail = ath_inj_text or ath_status_raw
            else:
                status = "ACT"
                detail = ""

            raw_players.append({
                "id": aid,
                "name": ath.get("displayName", ""),
                "team_id": tid,
                "team_abbr": abbr,
                "position": (ath.get("position") or {}).get("abbreviation", ""),
                "status": status,
                "injury_detail": detail,
            })

    opp_by_abbr = {}
    for ev in scoreboard.get("events") or []:
        comp = (ev.get("competitions") or [{}])[0]
        comps = comp.get("competitors") or []
        if len(comps) == 2:
            a0 = str((comps[0].get("team") or {}).get("abbreviation", "")).upper()
            a1 = str((comps[1].get("team") or {}).get("abbreviation", "")).upper()
            if a0 and a1:
                opp_by_abbr[a0] = a1
                opp_by_abbr[a1] = a0

    # Fetch all 530 player stats + scheduled opponent career splits concurrently
    def attach_stats(p: dict) -> dict:
        p["stats"] = fetch_athlete_season_stats(p["id"])
        opp_code = opp_by_abbr.get(str(p.get("team_abbr", "")).upper(), "")
        if opp_code and p.get("status") != "OUT":
            p["vs_opp"] = fetch_athlete_vs_opp(p["id"], opp_code)
            p["vs_opp_abbr"] = opp_code
        return p

    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
        players = list(pool.map(attach_stats, raw_players))

    games = []
    for ev in scoreboard.get("events") or []:
        comp = (ev.get("competitions") or [{}])[0]
        competitors = comp.get("competitors") or []
        games.append({
            "event_id": str(ev.get("id", "")),
            "date": ev.get("date", ""),
            "name": ev.get("name", ""),
            "status": ((comp.get("status") or {}).get("type") or {}).get("name", ""),
            "competitors": [
                {
                    "team_id": str((c.get("team") or {}).get("id", "")),
                    "abbr": (c.get("team") or {}).get("abbreviation", ""),
                    "home_away": c.get("homeAway", ""),
                    "score": c.get("score", ""),
                }
                for c in competitors
            ],
        })

    if len(teams) != 30 or len(players) < 400:
        raise RuntimeError(
            f"Validation failed: teams={len(teams)} (expected 30), players={len(players)}; snapshot not overwritten."
        )

    payload = {
        "season": "2026-27",
        "espn_season_year": season_year,
        "slate_date_et": now_et.strftime("%Y-%m-%d"),
        "synced_at_et": now_et.isoformat(),
        "teams": teams,
        "players": players,
        "games": games,
    }

    temp_path = SNAPSHOT_PATH.with_suffix(".json.tmp")
    temp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    temp_path.replace(SNAPSHOT_PATH)
    out_cnt = sum(1 for p in players if p["status"] == "OUT")
    gtd_cnt = sum(1 for p in players if p["status"] == "GTD")
    with_stats = sum(1 for p in players if (p.get("stats") or {}).get("pts", 0) > 0)
    print(f"Synced {len(teams)} teams, {len(players)} players ({with_stats} with stats, {out_cnt} OUT, {gtd_cnt} GTD), {len(games)} games at {now_et.isoformat()}")


if __name__ == "__main__":
    main()

def grade_ledger_from_boxscores(ledger_path="ledger.json", snapshot_path="nba_snapshot.json"):
    """Non-destructive morning grading hook for SIM prop-money tickets."""
    lp = Path(ledger_path)
    sp = Path(snapshot_path)
    if not lp.exists() or not sp.exists():
        return {"graded": 0, "skipped": "missing ledger or snapshot"}
    try:
        ledger = json.loads(lp.read_text(encoding="utf-8"))
        snap = json.loads(sp.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"graded": 0, "error": str(exc)}
    box = snap.get("boxscores") or snap.get("player_boxscores") or {}
    if not box or not isinstance(ledger, list):
        return {"graded": 0, "skipped": "no boxscores or list ledger"}
    graded = 0
    for entry in ledger:
        if entry.get("status") in ("won", "lost", "push"):
            continue
        legs = entry.get("legs") or []
        if not legs:
            continue
        outcomes = []
        for leg in legs:
            p_stats = box.get(leg.get("player", ""))
            if not p_stats:
                outcomes.append(None)
                continue
            stat_key = (leg.get("stat") or "pts").lower()
            val = p_stats.get(stat_key)
            line = leg.get("line")
            if val is None or line is None:
                outcomes.append(None)
            else:
                outcomes.append(float(val) >= float(line))
        if outcomes and all(x is True for x in outcomes):
            entry["status"] = "won"
            graded += 1
        elif any(x is False for x in outcomes):
            entry["status"] = "lost"
            graded += 1
    if graded:
        lp.write_text(json.dumps(ledger, indent=2), encoding="utf-8")
    return {"graded": graded}


# --- SOPHIA V3.1 GUARDRAILS ---
def dampen_multiplier(mult: float, damp: float = 0.55) -> float:
    if mult <= 1.0:
        return mult
    return 1.0 + (mult - 1.0) * damp

def cap_projected_mean(stat: str, season_avg: float, raw_proj: float, is_starter_jump: bool = False) -> float:
    stat = (stat or "").upper()
    if stat == "PTS" and season_avg >= 25.0:
        return min(raw_proj, min(season_avg * 1.12, season_avg + 4.0))
    if stat in {"REB", "AST"} and not is_starter_jump:
        return min(raw_proj, season_avg + 1.5)
    return raw_proj

def realistic_ev(sim_hit_prob: float, book_implied_prob: float, decimal_odds: float) -> dict:
    gap = abs(sim_hit_prob - book_implied_prob)
    blended = (0.65 * sim_hit_prob + 0.35 * book_implied_prob) if gap > 0.08 else sim_hit_prob
    ev = (blended * decimal_odds) - 1.0
    return {"blended_prob": blended, "ev": ev, "outlier_flag": gap > 0.08 and ev > 0.10}
