"""Self-contained, dependency-free HTML dashboard for a pytest run (reports/report.html)."""
import base64
import json
import os
import platform
import time
from pathlib import Path

TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NexaCart test report</title>
<style>
:root{--bg:#f4f6fb;--card:#fff;--ink:#16213a;--muted:#5a6783;--line:#e1e6f0;--pass:#1b9e63;--fail:#d6402c;--skip:#e0a21b;--brand:#1f5eff;--soft:#eef2fb;--code:#f6f8fc}
@media(prefers-color-scheme:dark){:root{--bg:#0e1424;--card:#161e33;--ink:#e6ebf7;--muted:#9aa7c4;--line:#27324b;--pass:#4cd08f;--fail:#ff7a68;--skip:#f0b44c;--brand:#7ea3ff;--soft:#1d2742;--code:#101828}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 Inter,system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:1200px;margin:0 auto;padding:24px 16px 60px}
header{display:flex;flex-wrap:wrap;gap:8px 24px;align-items:baseline;justify-content:space-between;margin-bottom:18px}
h1{margin:0;font-size:1.6rem;letter-spacing:-.4px}h2{font-size:1rem;margin:0 0 12px}
.meta{color:var(--muted);font-size:.85rem}.meta b{color:var(--ink);font-weight:600}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:16px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.kpi .v{font-size:1.9rem;font-weight:800;letter-spacing:-1px;line-height:1.1}.kpi .l{color:var(--muted);font-size:.8rem;text-transform:uppercase;letter-spacing:.5px}
.pass{color:var(--pass)}.fail{color:var(--fail)}.skipped{color:var(--skip)}
.panel{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:16px}
.bar{display:flex;height:14px;border-radius:7px;overflow:hidden;background:var(--soft)}.bar i{display:block;height:100%}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:16px}
.row{display:grid;grid-template-columns:minmax(120px,190px) 1fr 70px;gap:10px;align-items:center;margin:7px 0;font-size:.85rem}
.row .n{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.row .c{text-align:right;color:var(--muted);font-variant-numeric:tabular-nums}
.slow{display:grid;grid-template-columns:1fr auto;gap:4px 12px;font-size:.85rem}.slow span:nth-child(even){color:var(--muted);font-variant-numeric:tabular-nums}
.tools{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px;align-items:center}
.chip{border:1px solid var(--line);background:var(--card);color:var(--ink);padding:5px 12px;border-radius:16px;font:inherit;cursor:pointer}
.chip[aria-pressed=true]{background:var(--brand);border-color:var(--brand);color:#fff}
input[type=search]{flex:1;min-width:200px;padding:7px 12px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink);font:inherit}
table{width:100%;border-collapse:collapse}th,td{padding:9px 10px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:.75rem;text-transform:uppercase;letter-spacing:.5px;color:var(--muted);background:var(--soft)}
tr.t{cursor:pointer}tr.t:hover td{background:var(--soft)}
.badge{display:inline-block;padding:1px 9px;border-radius:10px;font-size:.75rem;font-weight:700;color:#fff}
.b-passed{background:var(--pass)}.b-failed{background:var(--fail)}.b-skipped{background:var(--skip)}
.tag{display:inline-block;background:var(--soft);color:var(--muted);padding:0 7px;border-radius:8px;font-size:.72rem;margin:0 3px 2px 0}
.detail td{background:var(--code)}pre{margin:0;white-space:pre-wrap;word-break:break-word;font:12px/1.5 ui-monospace,Menlo,Consolas,monospace}
.shot{max-width:100%;border:1px solid var(--line);border-radius:8px;margin-top:10px}
.tw{overflow-x:auto}.empty{color:var(--muted);padding:18px;text-align:center}
</style></head><body><div class="wrap">
<header><h1>NexaCart test report</h1><div class="meta" id="meta"></div></header>
<section class="kpis" id="kpis"></section>
<div class="panel"><h2>Status</h2><div class="bar" id="statusbar"></div></div>
<div class="grid2">
  <div class="panel"><h2>By test file</h2><div id="byfile"></div></div>
  <div class="panel"><h2>By marker</h2><div id="bymarker"></div></div>
</div>
<div class="panel"><h2>Slowest tests</h2><div class="slow" id="slow"></div></div>
<div class="panel"><div class="tools" id="tools"></div><div class="tw"><table><thead><tr><th>Test</th><th>Markers</th><th>Result</th><th>Time</th></tr></thead><tbody id="rows"></tbody></table></div></div>
</div>
<script>
const D=%DATA%;
const $=s=>document.querySelector(s),esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const R=D.results,cnt=o=>R.filter(r=>r.outcome===o).length,P=cnt('passed'),F=cnt('failed'),S=cnt('skipped'),T=R.length;
const rate=P+F?Math.round(1000*P/(P+F))/10:0;
$('#meta').innerHTML=`<b>${esc(D.when)}</b> &middot; ${esc(D.url||'n/a')} &middot; browser <b>${esc(D.browser)}</b> &middot; ${esc(D.duration)}s &middot; Python ${esc(D.python)}, pytest ${esc(D.pytest)}`;
$('#kpis').innerHTML=[['Total',T,''],['Passed',P,'pass'],['Failed',F,'fail'],['Skipped',S,'skipped'],['Pass rate',rate+'%',F?'fail':'pass'],['Duration',D.duration+'s','']]
 .map(k=>`<div class="kpi"><div class="v ${k[2]}">${k[1]}</div><div class="l">${k[0]}</div></div>`).join('');
const seg=(n,c)=>n?`<i style="width:${100*n/T}%;background:var(--${c})" title="${n}"></i>`:'';
$('#statusbar').innerHTML=seg(P,'pass')+seg(F,'fail')+seg(S,'skip');
function bars(el,groups){const keys=Object.keys(groups).sort();$(el).innerHTML=keys.map(k=>{const g=groups[k],n=g.p+g.f+g.s;
 return `<div class="row"><span class="n" title="${esc(k)}">${esc(k)}</span><div class="bar"><i style="width:${100*g.p/n}%;background:var(--pass)"></i><i style="width:${100*g.f/n}%;background:var(--fail)"></i><i style="width:${100*g.s/n}%;background:var(--skip)"></i></div><span class="c">${g.p}/${n}</span></div>`}).join('')||'<div class="empty">No data</div>'}
const add=(m,k,o)=>{m[k]=m[k]||{p:0,f:0,s:0};m[k][o==='passed'?'p':o==='failed'?'f':'s']++};
const byf={},bym={};R.forEach(r=>{add(byf,r.file,r.outcome);r.markers.forEach(m=>add(bym,m,r.outcome))});bars('#byfile',byf);bars('#bymarker',bym);
$('#slow').innerHTML=[...R].sort((a,b)=>b.duration-a.duration).slice(0,8).map(r=>`<span>${esc(r.name.split('::').pop())}</span><span>${r.duration.toFixed(2)}s</span>`).join('');
let filter=F?'failed':'all',q='';
function draw(){const list=R.filter(r=>(filter==='all'||r.outcome===filter)&&r.name.toLowerCase().includes(q));
 $('#rows').innerHTML=list.map((r,i)=>`<tr class="t" data-i="${i}"><td>${esc(r.name)}</td><td>${r.markers.map(m=>`<span class="tag">${esc(m)}</span>`).join('')}</td><td><span class="badge b-${r.outcome}">${r.outcome.toUpperCase()}</span></td><td>${r.duration.toFixed(2)}s</td></tr>`
 +(r.outcome==='failed'?`<tr class="detail" hidden><td colspan="4"><pre>${esc(r.error)}</pre>${r.screenshot?`<img class="shot" alt="Failure screenshot" src="${r.screenshot}">`:''}${r.trace?`<p>Trace: <code>playwright show-trace ${esc(r.trace)}</code></p>`:''}</td></tr>`:'')).join('')||'<tr><td colspan="4" class="empty">No tests match.</td></tr>'}
$('#tools').innerHTML=['all','failed','passed','skipped'].map(f=>`<button class="chip" data-f="${f}" aria-pressed="${f===filter}">${f[0].toUpperCase()+f.slice(1)}${f==='all'?'':' ('+({failed:F,passed:P,skipped:S}[f])+')'}</button>`).join('')+'<input type="search" id="q" placeholder="Filter tests by name">';
$('#tools').addEventListener('click',e=>{const b=e.target.closest('[data-f]');if(!b)return;filter=b.dataset.f;document.querySelectorAll('[data-f]').forEach(x=>x.setAttribute('aria-pressed',x===b));draw()});
$('#q').addEventListener('input',e=>{q=e.target.value.toLowerCase();draw()});
$('#rows').addEventListener('click',e=>{const tr=e.target.closest('tr.t');if(!tr)return;const d=tr.nextElementSibling;if(d&&d.classList.contains('detail'))d.hidden=!d.hidden});
draw();
</script></body></html>"""


def _data_uri(path):
    return "data:image/png;base64," + base64.b64encode(Path(path).read_bytes()).decode()


def write_report(results, out_path, meta, report_dir):
    import pytest
    shots, traces = Path(report_dir) / "screenshots", Path(report_dir) / "traces"
    rows = []
    for r in results:
        safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in r.get("item_name", ""))[:90]
        row = {"name": r["name"], "file": os.path.basename(r["name"].split("::")[0]), "outcome": r["outcome"],
               "duration": round(r["duration"], 3), "markers": r["markers"], "error": r["error"]}
        if r["outcome"] == "failed":
            shot, trace = shots / f"{safe}.png", traces / f"{safe}.zip"
            if shot.exists() and shot.stat().st_mtime >= meta["started"] - 5:
                row["screenshot"] = _data_uri(shot)
            if trace.exists() and trace.stat().st_mtime >= meta["started"] - 5:
                row["trace"] = f"reports/traces/{trace.name}"
        rows.append(row)
    data = {"results": rows, "when": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(meta["started"])),
            "url": meta.get("url", ""), "browser": meta.get("browser", ""), "duration": round(meta["duration"], 1),
            "python": platform.python_version(), "pytest": pytest.__version__}
    blob = json.dumps(data).replace("</", "<\\/")
    Path(out_path).write_text(TEMPLATE.replace("%DATA%", blob), encoding="utf-8")
