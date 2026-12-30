import json
from pathlib import Path
import pytest
from ca_analyzer.cli import main
from ca_analyzer.html_report import render_html
from ca_analyzer.kpi import analyze_log
from ca_analyzer.parser import NR5GLogParser
from ca_analyzer.parser_str import NR5GStrParser
from ca_analyzer.testplan import PlanError, run_plan

ROOT = Path(__file__).parent.parent
PLAN = ROOT / 'plans' / 'demo_plan.toml'


@pytest.mark.parametrize('log', sorted((ROOT / 'fixtures').rglob('*.log')), ids=lambda p: p.name)
def test_parsers_agree(log):
    fields = lambda p: [(e.timestamp, e.event_type, e.fields) for e in p.parse(log)]
    assert fields(NR5GLogParser()) == fields(NR5GStrParser())


def test_kpis_from_rampup_log():
    k = analyze_log(ROOT / 'fixtures/plan/rampup.log').kpis
    assert k['peak_cc'] == 3
    assert k['bler_pct'] == 7.5            # (140 + 160) / 4000
    assert k['avg_dl_mbps'] == 960         # (850 + 1010 + 1020) / 3
    assert k['scell_act_success_pct'] == 100
    assert k['scell_act_delay_ms'] == 22   # (20 + 24) / 2


def test_demo_plan_verdicts():
    result = run_plan(PLAN)
    assert [o.passed for o in result.objectives] == [True, True, False]
    failed = {(c.kpi, c.tolerance_pct is not None) for c in result.objectives[2].checks if not c.passed}
    assert ('rlf_count', False) in failed
    assert ('avg_dl_mbps', True) in failed


def _plan(tmp_path, body, log='[10:00:00.000] [NR5G-RRC] PCell ESTABLISH: band=n77 pci=1 arfcn=646666 rsrp=-80 rsrq=-9\n'):
    (tmp_path / 'a.log').write_text(log)
    plan = tmp_path / 'p.toml'
    plan.write_text('[[objective]]\nid="T"\ntitle="<b>t</b>"\nlog="a.log"\n' + body)
    return plan


def test_missing_data_fails(tmp_path):
    check = run_plan(_plan(tmp_path, '[objective.kpi]\nbler_pct={max=10}\n')).objectives[0].checks[0]
    assert not check.passed and check.reason == 'no data in log'


@pytest.mark.parametrize('body', [
    '[objective.kpi]\nnope={min=1}\n',
    '[objective.kpi]\npeak_cc={}\n',
    '[objective.kpi]\npeak_cc={min="1"}\n',
    '[objective.regression]\npeak_cc=5\n',
    '',
])
def test_bad_plan_is_rejected(tmp_path, body):
    with pytest.raises(PlanError):
        run_plan(_plan(tmp_path, body))


def test_report_escapes_and_is_self_contained(tmp_path):
    html = render_html(run_plan(_plan(tmp_path, '[objective.kpi]\npeak_cc={min=0}\n')))
    assert '<b>t</b>' not in html and '&lt;b&gt;t' in html
    assert '<script' not in html and 'prefers-reduced-motion' in html


def test_cli_exit_codes_and_outputs(tmp_path, capsys):
    out, js = tmp_path / 'r.html', tmp_path / 'r.json'
    assert main(['run', str(PLAN), '--html', str(out), '--json', str(js)]) == 1
    assert 'synthetic' in out.read_text()
    assert json.loads(js.read_text())['passed'] is False
    assert main(['run', str(_plan(tmp_path, '[objective.kpi]\nrlf_count={max=0}\n'))]) == 0
    assert main(['run', str(tmp_path / 'missing.toml')]) == 2
    assert '2/3 objectives passed' in capsys.readouterr().out
