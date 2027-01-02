from pathlib import Path
import shutil
from datetime import datetime

p = Path("index.html")
html = p.read_text(encoding="utf-8")

marker = "/* SOPHIA_V31_DIVERSITY_GUARD */"
if marker in html:
    print("index.html already has v31 diversity guard")
    raise SystemExit(0)

stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
Path("backups").mkdir(exist_ok=True)
shutil.copy2(p, Path("backups") / f"index.html.v31_div_{stamp}.bak")

target_fn = "function buildQuickPlaySlips() {"
if target_fn not in html:
    raise SystemExit("Could not find buildQuickPlaySlips() in index.html")

guard_code = f"""{marker}
        function sophiaLegMinutes(leg) {{
            const raw = leg?.simMin ?? leg?.sim_min ?? leg?.projMin ?? leg?.proj_min ?? leg?.minutes ?? leg?.avgMin ?? leg?.avg_min;
            const n = Number(raw);
            return Number.isFinite(n) && n > 0 ? n : null;
        }}
        function sophiaLegKey(leg) {{
            return String(leg?.playerName || leg?.player || '').trim().toLowerCase();
        }}
        function sophiaLegTeam(leg) {{
            return String(leg?.teamCode || leg?.team || '').trim().toUpperCase();
        }}
        function sophiaFilterRotationLegs(legs, minFloor = 24) {{
            if (!Array.isArray(legs) || !legs.length) return [];
            const core = legs.filter(l => {{
                const mins = sophiaLegMinutes(l);
                return mins === null || mins >= minFloor;
            }});
            return core.length >= 2 ? core : legs;
        }}
        function sophiaEnforceTeamCap(legs, maxPerTeam = 2, minKeep = 2) {{
            if (!Array.isArray(legs)) return [];
            const counts = {{}};
            const kept = [];
            for (const leg of legs) {{
                const tm = sophiaLegTeam(leg);
                const c = counts[tm] || 0;
                if (!tm || c < maxPerTeam) {{
                    counts[tm] = c + 1;
                    kept.push(leg);
                }}
            }}
            return kept.length >= minKeep ? kept : legs;
        }}
        const __origBuildQuickPlaySlips = function() {{"""

html = html.replace(target_fn, guard_code, 1)

# Close __origBuildQuickPlaySlips right before function renderQuickPlay()
rq_marker = "        function renderQuickPlay() {"
if rq_marker not in html:
    raise SystemExit("Could not find renderQuickPlay() in index.html")

# Find the closing brace of buildQuickPlaySlips() just before renderQuickPlay()
idx_rq = html.index(rq_marker)
segment = html[:idx_rq]
last_brace = segment.rfind("}")
if last_brace == -1:
    raise SystemExit("Could not locate end of buildQuickPlaySlips()")

wrapper = """}
        function buildQuickPlaySlips() {
            const rawSlips = __origBuildQuickPlaySlips();
            if (!Array.isArray(rawSlips)) return rawSlips;
            const usedPlayers = new Set();
            const seenSignatures = new Set();
            const output = [];

            for (const slip of rawSlips) {
                if (!slip || !Array.isArray(slip.legs)) continue;
                const isLotto = String(slip.category || '').toLowerCase().includes('lotto');
                let legs = sophiaFilterRotationLegs(slip.legs, isLotto ? 22 : 24);
                if (isLotto) {
                    legs = sophiaEnforceTeamCap(legs, 2, Math.min(4, slip.legs.length));
                }

                // Prefer unseen players across Core/Sniper cards; fall back if pool starves
                const fresh = [];
                const repeats = [];
                for (const leg of legs) {
                    const key = sophiaLegKey(leg);
                    if (key && !usedPlayers.has(key)) fresh.push(leg);
                    else repeats.push(leg);
                }
                const needed = Math.min(legs.length, Math.max(2, fresh.length));
                const picked = fresh.length >= Math.min(3, legs.length)
                    ? fresh.slice(0, legs.length)
                    : fresh.concat(repeats).slice(0, legs.length);

                const sig = picked.map(l => `${sophiaLegKey(l)}:${l.stat || l.market || ''}`).sort().join('|');
                if (!isLotto && seenSignatures.has(sig) && output.length > 0) {
                    continue;
                }
                seenSignatures.add(sig);

                if (!isLotto) {
                    picked.forEach(l => {
                        const k = sophiaLegKey(l);
                        if (k) usedPlayers.add(k);
                    });
                }
                output.push({ ...slip, legs: picked });
            }
            return output;
        }
"""

html = html[:last_brace] + wrapper + "\n" + html[idx_rq:]
p.write_text(html, encoding="utf-8")
print("Applied v3.1 diversity & rotation guard to index.html")
