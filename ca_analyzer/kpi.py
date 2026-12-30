"""KPIs computed from a classified event stream."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from .classifier import CAEvent, CAEventClassifier
from .parser import NR5GLogParser
from .stats import compute_stats

# KPI name -> True if a higher value is better
KPIS: dict[str, bool] = {
    'avg_dl_mbps': True,
    'peak_dl_mbps': True,
    'min_dl_mbps': True,
    'bler_pct': False,
    'ca_time_pct': True,
    'peak_cc': True,
    'scell_act_success_pct': True,
    'scell_act_delay_ms': False,
    'rlf_count': False,
}


@dataclass(slots=True)
class Run:
    events: list[CAEvent]
    kpis: dict[str, float | None]


def _seconds(ts: str) -> float:
    h, m, s = ts.split(':')
    return int(h) * 3600 + int(m) * 60 + float(s)


def _activations(events: list[CAEvent]) -> tuple[int, list[float]]:
    """Count SCell adds and the add-to-activation delay in ms for those that activated."""
    pending: dict[int, float] = {}
    adds, delays = 0, []
    for e in events:
        if e.kind == 'SCEL_ADD':
            adds += 1
            pending[e.pci] = _seconds(e.timestamp)
        elif e.kind == 'SCEL_ACT' and e.pci in pending:
            delays.append((_seconds(e.timestamp) - pending.pop(e.pci)) * 1000)
        elif e.kind == 'RLF':
            pending.clear()
    return adds, delays


def analyze_log(path: Path) -> Run:
    events = list(CAEventClassifier().classify(NR5GLogParser().parse(path)))
    stats = compute_stats(events)
    tput = stats.throughput_samples
    tb = sum(e.tb_total for e in events)
    errors = sum(e.tb_errors for e in events)
    adds, delays = _activations(events)
    ca_seconds = sum(v for cc, v in stats.cc_duration.items() if cc >= 2)
    kpis: dict[str, float | None] = {
        'avg_dl_mbps': sum(tput) / len(tput) if tput else None,
        'peak_dl_mbps': max(tput) if tput else None,
        'min_dl_mbps': min(tput) if tput else None,
        'bler_pct': errors / tb * 100 if tb else None,
        'ca_time_pct': ca_seconds / stats.total_seconds * 100 if stats.total_seconds else None,
        'peak_cc': stats.peak_cc if events else None,
        'scell_act_success_pct': len(delays) / adds * 100 if adds else None,
        'scell_act_delay_ms': sum(delays) / len(delays) if delays else None,
        'rlf_count': stats.rlf_count if events else None,
    }
    return Run(events, {k: None if v is None else round(v, 2) for k, v in kpis.items()})
