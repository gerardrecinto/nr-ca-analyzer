"""Declarative test plans: objectives, KPI thresholds and baseline regression."""
from __future__ import annotations
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from .kpi import KPIS, Run, analyze_log


class PlanError(Exception):
    pass


@dataclass(slots=True)
class Check:
    kpi: str
    value: float | None
    minimum: float | None = None
    maximum: float | None = None
    baseline: float | None = None
    tolerance_pct: float | None = None
    passed: bool = True
    reason: str = ''


@dataclass(slots=True)
class Objective:
    id: str
    title: str
    log: str
    run: Run
    baseline: Run | None
    checks: list[Check]

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)


@dataclass(slots=True)
class PlanResult:
    name: str
    objectives: list[Objective]

    @property
    def passed(self) -> bool:
        return all(o.passed for o in self.objectives)


def _known(kpi: str) -> None:
    if kpi not in KPIS:
        raise PlanError(f"unknown KPI '{kpi}', expected one of: {', '.join(KPIS)}")


def _number(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PlanError(f'{where} must be a number')
    return value


def _threshold(kpi: str, rule: Any, value: float | None) -> Check:
    _known(kpi)
    if not isinstance(rule, dict) or not rule or set(rule) - {'min', 'max'}:
        raise PlanError(f"KPI '{kpi}' needs min and/or max")
    lo = _number(rule['min'], f'{kpi}.min') if 'min' in rule else None
    hi = _number(rule['max'], f'{kpi}.max') if 'max' in rule else None
    check = Check(kpi, value, minimum=lo, maximum=hi)
    if value is None:
        check.passed, check.reason = False, 'no data in log'
    elif lo is not None and value < lo:
        check.passed, check.reason = False, f'{value} below min {lo}'
    elif hi is not None and value > hi:
        check.passed, check.reason = False, f'{value} above max {hi}'
    return check


def _regression(kpi: str, tolerance: Any, value: float | None, base: float | None) -> Check:
    _known(kpi)
    tol = _number(tolerance, f'regression.{kpi}')
    check = Check(kpi, value, baseline=base, tolerance_pct=tol)
    if value is None or base is None:
        check.passed, check.reason = False, 'no data to compare'
        return check
    worse = base - value if KPIS[kpi] else value - base
    # tolerance is relative to the baseline; from a zero baseline any change for the worse fails
    if worse > abs(base) * tol / 100:
        check.passed = False
        check.reason = f'{value} vs baseline {base}, worse by more than {tol}%'
    return check


def _log_path(root: Path, name: str) -> Path:
    path = root / name
    if not path.is_file():
        raise PlanError(f'log not found: {path}')
    return path


def run_plan(plan_path: Path) -> PlanResult:
    try:
        with plan_path.open('rb') as fh:
            plan = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise PlanError(f'cannot read plan: {exc}') from exc

    root = plan_path.parent
    objectives: list[Objective] = []
    for i, raw in enumerate(plan.get('objective', []), 1):
        missing = [k for k in ('id', 'title', 'log') if k not in raw]
        if missing:
            raise PlanError(f"objective {i} is missing: {', '.join(missing)}")
        rules, regress = raw.get('kpi', {}), raw.get('regression', {})
        if not rules and not regress:
            raise PlanError(f"objective {raw['id']} has no checks")
        if regress and 'baseline' not in raw:
            raise PlanError(f"objective {raw['id']} has regression rules but no baseline")
        run = analyze_log(_log_path(root, raw['log']))
        base = analyze_log(_log_path(root, raw['baseline'])) if 'baseline' in raw else None
        checks = [_threshold(k, r, run.kpis.get(k)) for k, r in rules.items()]
        checks += [_regression(k, t, run.kpis.get(k), base.kpis.get(k)) for k, t in regress.items()]
        objectives.append(Objective(raw['id'], raw['title'], Path(raw['log']).name, run, base, checks))
    if not objectives:
        raise PlanError('plan has no [[objective]] entries')
    return PlanResult(plan.get('name', plan_path.stem), objectives)


def to_dict(result: PlanResult) -> dict[str, Any]:
    return {
        'name': result.name,
        'passed': result.passed,
        'objectives': [
            {
                'id': o.id, 'title': o.title, 'log': o.log, 'passed': o.passed,
                'kpis': o.run.kpis,
                'baseline_kpis': o.baseline.kpis if o.baseline else None,
                'checks': [asdict(c) for c in o.checks],
            }
            for o in result.objectives
        ],
    }
