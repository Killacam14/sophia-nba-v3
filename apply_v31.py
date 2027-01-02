from pathlib import Path
import shutil
from datetime import datetime

stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup_dir = Path("backups")
backup_dir.mkdir(exist_ok=True)

for fname in ("sync_nba.py", "index.html"):
    p = Path(fname)
    if p.exists():
        shutil.copy2(p, backup_dir / f"{fname}.v31_{stamp}.bak")

# 1. sync_nba.py guardrails
sync_path = Path("sync_nba.py")
if sync_path.exists():
    src = sync_path.read_text(encoding="utf-8")
    marker = "# --- SOPHIA V3.1 GUARDRAILS ---"
    if marker not in src:
        addition = f"""

{marker}
def dampen_multiplier(mult: float, damp: float = 0.55) -> float:
    if mult <= 1.0:
        return mult
    return 1.0 + (mult - 1.0) * damp

def cap_projected_mean(stat: str, season_avg: float, raw_proj: float, is_starter_jump: bool = False) -> float:
    stat = (stat or "").upper()
    if stat == "PTS" and season_avg >= 25.0:
        return min(raw_proj, min(season_avg * 1.12, season_avg + 4.0))
    if stat in {{"REB", "AST"}} and not is_starter_jump:
        return min(raw_proj, season_avg + 1.5)
    return raw_proj

def realistic_ev(sim_hit_prob: float, book_implied_prob: float, decimal_odds: float) -> dict:
    gap = abs(sim_hit_prob - book_implied_prob)
    blended = (0.65 * sim_hit_prob + 0.35 * book_implied_prob) if gap > 0.08 else sim_hit_prob
    ev = (blended * decimal_odds) - 1.0
    return {{"blended_prob": blended, "ev": ev, "outlier_flag": gap > 0.08 and ev > 0.10}}
"""
        sync_path.write_text(src + addition, encoding="utf-8")
        print("Patched sync_nba.py")
    else:
        print("sync_nba.py already has v3.1 guardrails")

# 2. index.html ticket score helper + safe marker
html_path = Path("index.html")
if html_path.exists():
    html = html_path.read_text(encoding="utf-8")
    js_marker = "/* SOPHIA_V31_TICKET_SCORE */"
    if js_marker not in html and "function renderBetslip()" in html:
        helper = f"""
        {js_marker}
        function computeTicketSophiaScore(legs = []) {{
            if (!Array.isArray(legs) || !legs.length) return null;
            const scores = legs.map(l => Number(l.sophiaScore ?? l.sophia_score ?? 6.5));
            const avg = scores.reduce((a, b) => a + b, 0) / scores.length;
            const games = legs.map(l => l.gameId || l.game || "").filter(Boolean);
            const sgpPenalty = (games.length - new Set(games).size) * 0.35;
            const legPenalty = Math.max(0, legs.length - 3) * 0.25;
            return Math.max(0, Math.min(10, avg - sgpPenalty - legPenalty)).toFixed(1);
        }}
"""
        html = html.replace("function renderBetslip()", helper + "\n        function renderBetslip()", 1)
        html_path.write_text(html, encoding="utf-8")
        print("Added computeTicketSophiaScore to index.html")
    else:
        print("index.html already patched or renderBetslip() not matched")
