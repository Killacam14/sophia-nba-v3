from pathlib import Path
import shutil
from datetime import datetime

p = Path("index.html")
html = p.read_text(encoding="utf-8")

stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
Path("backups").mkdir(exist_ok=True)
shutil.copy2(p, Path("backups") / f"index.html.v31_p2_{stamp}.bak")

# 1. Mega Lotto max-2-legs-per-team guard inside addSlipObj
old_add = "function addSlipObj(category, scope, title, built, isSmart) {"
new_add = """function addSlipObj(category, scope, title, built, isSmart) {
                if (category === 'Mega Lotto' && built && Array.isArray(built.legs)) {
                    const teamCounts = {};
                    const capped = [];
                    for (const leg of built.legs) {
                        const tm = leg.teamCode || leg.team || '';
                        const cnt = teamCounts[tm] || 0;
                        if (!tm || cnt < 2) {
                            teamCounts[tm] = cnt + 1;
                            capped.push(leg);
                        }
                    }
                    if (capped.length >= 2) built.legs = capped;
                }"""
if old_add in html and "teamCounts = {}" not in html:
    html = html.replace(old_add, new_add, 1)

# 2. Quick Play Min 28+ Sim Min toggle in header bar
qp_anchor = '<button type="button" data-qp-cat="Mega Lotto"'
toggle_html = """<label class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 text-[11px] font-bold text-slate-300 cursor-pointer">
                            <input id="qpMin28Toggle" type="checkbox" class="accent-emerald-400">
                            <span>Min 28+ Sim Min</span>
                        </label>
                        """ + qp_anchor
if qp_anchor in html and 'id="qpMin28Toggle"' not in html:
    html = html.replace(qp_anchor, toggle_html, 1)

# 3. Apply Min 28+ filter inside renderQuickPlay()
rq_anchor = "function renderQuickPlay() {\n            const built = buildQuickPlaySlips();"
rq_patch = """function renderQuickPlay() {
            const min28 = !!document.getElementById('qpMin28Toggle')?.checked;
            const rawBuilt = buildQuickPlaySlips();
            const built = min28 && Array.isArray(rawBuilt)
                ? rawBuilt.filter(s => Array.isArray(s.legs) && s.legs.every(l => Number(l.simMin ?? l.sim_min ?? l.minutes ?? 30) >= 28))
                : rawBuilt;"""
if rq_anchor in html and "qpMin28Toggle" not in html.split("function renderQuickPlay()")[1][:400]:
    html = html.replace(rq_anchor, rq_patch, 1)

# 4. Compact L5/L10/Szn + HOT/COLD badge helper on Player Lookup cards
pl_anchor = "document.getElementById('playerLookupGrid').innerHTML = players.map(p => {"
pl_helper = """document.getElementById('playerLookupGrid').innerHTML = players.map(p => {
                const l5 = p.l5Hits ?? p.l5_hits ?? '—';
                const l10 = p.l10Hits ?? p.l10_hits ?? '—';
                const szn = p.seasonPct ?? p.season_pct ?? '—';
                const delta = Number(p.l10Avg ?? p.l10_avg ?? 0) - Number(p.seasonAvg ?? p.season_avg ?? 0);
                const formTag = delta >= 1.2 ? '<span class="px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 text-[10px] font-mono">HOT</span>'
                    : delta <= -1.2 ? '<span class="px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-300 text-[10px] font-mono">COLD</span>' : '';"""
if pl_anchor in html and "formTag" not in html:
    html = html.replace(pl_anchor, pl_helper, 1)

p.write_text(html, encoding="utf-8")
print("Applied v3.1 part 2 patches to index.html")
