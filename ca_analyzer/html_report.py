"""One self-contained HTML report for a plan result. No network requests."""
from __future__ import annotations
from html import escape
from .kpi import Run, _seconds
from .testplan import Check, Objective, PlanResult

_CSS = """
:root{--bg:#f8fafc;--panel:#fff;--line:#cbd5e1;--fg:#0f172a;--mute:#475569;--ok:#047857;--ok-bg:#d1fae5;--bad:#b91c1c;--bad-bg:#fee2e2;--now:#0e7490;--base:#64748b}
@media (prefers-color-scheme:dark){:root{--bg:#070d1a;--panel:#0d1526;--line:#2a3a5c;--fg:#e8eefc;--mute:#9fb0cc;--ok:#34d399;--ok-bg:#06382b;--bad:#fca5a5;--bad-bg:#3b1212;--now:#22d3ee;--base:#7c8db0}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main,header,footer{max-width:960px;margin:0 auto;padding:16px}
a{color:var(--now)}
a:focus-visible,.scroll:focus-visible{outline:2px solid var(--now);outline-offset:2px}
h1{font-size:clamp(26px,5vw,40px);line-height:1.15;margin:12px 0 4px}
h2{font-size:20px;margin:0}
h3{font-size:13px;text-transform:uppercase;letter-spacing:.05em;color:var(--mute);margin:18px 0 6px}
.note{border-left:4px solid #d97706;padding:8px 12px;background:var(--panel)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px}
.tile,section{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px}
.tile b{display:block;font-size:28px}
section{margin:16px 0;animation:rise .5s ease-out both}
.head{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.tag{white-space:nowrap;font-weight:700;font-size:12px;border-radius:6px;padding:2px 9px}
.pass{background:var(--ok-bg);color:var(--ok)}
.fail{background:var(--bad-bg);color:var(--bad)}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line)}
.bar{display:grid;grid-template-columns:minmax(0,11em) minmax(0,1fr) 5em;gap:8px;align-items:center;font-size:13px;margin:4px 0}
.bar span:first-child{overflow-wrap:anywhere}
.bar i{display:block;height:9px;border-radius:9px;background:var(--now);transform-origin:left;animation:grow .9s ease-out both}
.bar.base i{background:var(--base)}
svg{display:block;width:100%;height:auto}
svg path{fill:none;stroke:var(--now);stroke-width:2.5;stroke-dasharray:1;animation:draw 1.4s ease-out both}
svg text{fill:var(--mute);font-size:11px}
@media (max-width:520px){table{font-size:12px}th,td{padding:6px 3px;overflow-wrap:anywhere}svg text{font-size:18px}}
@keyframes rise{from{opacity:0;transform:translateY(14px)}}
@keyframes grow{from{transform:scaleX(0)}}
@keyframes draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}svg path{stroke-dasharray:none}}
"""


def _fmt(v: float | None) -> str:
    return 'no data' if v is None else f'{v:g}'


def _tag(ok: bool) -> str:
    return f'<span class="tag {"pass" if ok else "fail"}">{"PASS" if ok else "FAIL"}</span>'


def _limit(c: Check) -> str:
    if c.tolerance_pct is not None:
        return f'baseline {_fmt(c.baseline)}, {c.tolerance_pct:g}% drift'
    parts = []
    if c.minimum is not None:
        parts.append(f'min {c.minimum:g}')
    if c.maximum is not None:
        parts.append(f'max {c.maximum:g}')
    return ', '.join(parts)


def _chart(run: Run) -> str:
    """Step line of component carrier count over log time, RLF as dashed markers."""
    if len(run.events) < 2:
        return ''
    t0 = _seconds(run.events[0].timestamp)
    span = max(_seconds(run.events[-1].timestamp) - t0, 0.001)
    top = max(3, *(e.cc_count for e in run.events))

    def x(e):
        return round(34 + (_seconds(e.timestamp) - t0) / span * 590, 1)

    def y(cc):
        return round(100 - cc / top * 84, 1)

    d = f'M{x(run.events[0])} {y(run.events[0].cc_count)}'
    for e in run.events[1:]:
        d += f'H{x(e)}V{y(e.cc_count)}'
    marks = ''.join(
        f'<line x1="{x(e)}" x2="{x(e)}" y1="8" y2="100" stroke="#ef4444" stroke-dasharray="3 3"/>'
        for e in run.events if e.kind == 'RLF'
    )
    label = f'Carrier count over time, peak {run.kpis["peak_cc"]}, {run.kpis["rlf_count"]} radio link failures'
    return (
        f'<h3>Carriers over time</h3><svg viewBox="0 0 640 122" role="img" aria-label="{label}">'
        f'<path d="{d}" pathLength="1"/>{marks}'
        f'<text x="4" y="{y(top) + 4}">{top}CC</text><text x="4" y="104">0</text>'
        f'<text x="34" y="118">{escape(run.events[0].timestamp)}</text>'
        f'<text x="624" y="118" text-anchor="end">{escape(run.events[-1].timestamp)}</text></svg>'
    )


def _bars(o: Objective) -> str:
    out = ''
    for key, label in (('avg_dl_mbps', 'Average DL Mbps'), ('bler_pct', 'BLER %'), ('ca_time_pct', 'Time in CA %')):
        rows = [('this run', o.run.kpis[key], '')]
        if o.baseline:
            rows.append(('baseline', o.baseline.kpis[key], ' base'))
        peak = max((v or 0 for _, v, _ in rows), default=0) or 1
        for name, v, cls in rows:
            out += (f'<div class="bar{cls}"><span>{label}, {name}</span>'
                    f'<span><i style="width:{(v or 0) / peak * 100:.1f}%"></i></span><span>{_fmt(v)}</span></div>')
    return f'<h3>Post-processing</h3>{out}'


def _section(o: Objective) -> str:
    rows = ''.join(
        f'<tr><td>{escape(c.kpi)}</td><td>{_fmt(c.value)}</td><td>{_limit(c)}</td><td>{_tag(c.passed)}</td></tr>'
        for c in o.checks
    )
    return (
        f'<section aria-labelledby="{escape(o.id)}"><div class="head">{_tag(o.passed)}'
        f'<h2 id="{escape(o.id)}">{escape(o.id)}: {escape(o.title)}</h2></div>'
        f'<p>Synthetic log <code>{escape(o.log)}</code></p>'
        f'<div class="scroll" tabindex="0" role="region" aria-label="{escape(o.id)} checks"><table>'
        f'<thead><tr><th scope="col">KPI</th><th scope="col">Value</th><th scope="col">Limit</th>'
        f'<th scope="col">Result</th></tr></thead><tbody>{rows}</tbody></table></div>'
        f'{_bars(o)}{_chart(o.run)}</section>'
    )


def render_html(result: PlanResult) -> str:
    passed = sum(o.passed for o in result.objectives)
    checks = [c for o in result.objectives for c in o.checks]
    tiles = (
        (f'{passed}/{len(result.objectives)}', 'objectives passed'),
        (f'{sum(c.passed for c in checks)}/{len(checks)}', 'checks passed'),
        (str(sum(not c.passed and c.tolerance_pct is not None for c in checks)), 'regressions'),
    )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{escape(result.name)}: test report</title><link rel="icon" href="data:,">'
        f'<style>{_CSS}</style></head><body>'
        '<header><a href="https://github.com/gerardrecinto/nr-ca-analyzer">nr-ca-analyzer</a>'
        f'<h1>{escape(result.name)}</h1>'
        '<p class="note">Every log in this report is synthetic and written by hand. '
        'No over-the-air, lab or device testing is behind these numbers.</p></header><main>'
        '<div class="tiles">' + ''.join(f'<div class="tile"><b>{v}</b>{k}</div>' for v, k in tiles) + '</div>'
        + ''.join(_section(o) for o in result.objectives)
        + '</main><footer><p>Generated by <code>nr-ca-analyzer run</code>.</p></footer></body></html>\n'
    )
