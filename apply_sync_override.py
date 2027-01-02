from pathlib import Path
import shutil
from datetime import datetime

wf_path = Path(".github/workflows/sync.yml")
if wf_path.exists():
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    Path("backups").mkdir(exist_ok=True)
    shutil.copy2(wf_path, Path("backups") / f"sync.yml.{stamp}.bak")
    txt = wf_path.read_text(encoding="utf-8")
    if "workflow_dispatch:" not in txt:
        txt = txt.replace("on:\n", "on:\n  workflow_dispatch:\n", 1)
    if "0 11 * * *" not in txt and "schedule:" in txt:
        txt = txt.replace("schedule:\n", "schedule:\n    - cron: '0 11 * * *'\n", 1)
    wf_path.write_text(txt, encoding="utf-8")
    print("Updated .github/workflows/sync.yml")

html_path = Path("index.html")
html = html_path.read_text(encoding="utf-8")
reload_btn = 'id="reloadSnapshotBtn"'
sync_btn = """<button id="forceSyncBtn" type="button" class="px-3 py-1.5 rounded-xl bg-amber-500/15 hover:bg-amber-500/25 border border-amber-400/40 text-xs font-bold text-amber-200 transition">Sync Now</button>"""
if 'id="forceSyncBtn"' not in html:
    if reload_btn in html:
        idx = html.find(reload_btn)
        end = html.find("</button>", idx)
        if end != -1:
            html = html[:end + 9] + "\n                    " + sync_btn + html[end + 9:]
    marker = "function renderBetslip()"
    handler = """
        function triggerManualSyncOverride() {
            const btn = document.getElementById('forceSyncBtn');
            if (btn) { btn.textContent = 'Syncing…'; btn.disabled = true; }
            const url = `nba_snapshot.json?cb=${Date.now()}`;
            fetch(url, { cache: 'no-store' })
                .then(r => r.ok ? r.json() : null)
                .then(snap => {
                    if (snap && typeof applySnapshot === 'function') applySnapshot(snap);
                    else if (typeof loadSnapshot === 'function') loadSnapshot(true);
                    else location.reload();
                })
                .catch(() => location.reload())
                .finally(() => {
                    if (btn) { btn.textContent = 'Sync Now'; btn.disabled = false; }
                });
        }
        document.addEventListener('DOMContentLoaded', () => {
            document.getElementById('forceSyncBtn')?.addEventListener('click', triggerManualSyncOverride);
        });
"""
    if marker in html and "triggerManualSyncOverride" not in html:
        html = html.replace(marker, handler + "\n        " + marker, 1)
    html_path.write_text(html, encoding="utf-8")
    print("Added Sync Now override button to index.html")
