# nr-ca-analyzer

**Live site:** [https://gerardrecinto.github.io/nr-ca-analyzer/](https://gerardrecinto.github.io/nr-ca-analyzer/)

> The NR 5G CA analyzer helps turn raw modem logs into evidence about user experience, network quality, and carrier aggregation performance.

Python 3.11+ CLI for parsing and classifying 5G NR Carrier Aggregation events from simulated diagnostic logs. Rule-based classifier with 8 compiled NR5G regex patterns, streaming generator-based parser, stateful CA tracker, and three output reporters.

![Python](https://img.shields.io/badge/Python-3.11%2B-blue?logo=python&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-30%20passed-brightgreen)
![License](https://img.shields.io/badge/License-MIT-lightgrey)
![Platform](https://img.shields.io/badge/Platform-macOS%20%7C%20Linux-lightgrey)

---

## What it looks like in practice

Terminal output:

```
$ nr-ca-analyzer analyze fixtures/sample_events.log

────────────────────────────────────────────────────────────
  nr-ca-analyzer
────────────────────────────────────────────────────────────
  09:15:30.001  [PCELL_ESTABLISH]     PCell established: n77 PCI=456 RSRP=-82 dBm
  09:15:33.412  [SCEL_ADD]            SCell added: n41 PCI=127 RSRP=-91 dBm → 2CC active
  09:15:33.415  [CA_STATE_CHANGE]     CA state UP: 1CC → 2CC
  09:15:40.334  [THROUGHPUT]          DL CC[PCell-n77]=450Mbps  CC[SCell0-n41]=280Mbps  total=730Mbps
  09:16:12.556  [SCEL_DEACT]         SCell deactivated: n41 PCI=127 RSRP=-105 dBm reason=LOW_RSRP
  09:16:45.889  [SCEL_ADD]            SCell added: n78 PCI=789 RSRP=-84 dBm → 2CC active
  09:17:45.001  [SCEL_ADD]            SCell added: n41 PCI=127 RSRP=-88 dBm → 3CC active
  09:17:45.004  [CA_STATE_CHANGE]     CA state UP: 2CC → 3CC
  09:18:10.556  [THROUGHPUT]          DL CC[PCell-n77]=380Mbps  CC[SCell0-n78]=410Mbps  CC[SCell1-n41]=270Mbps  total=1060Mbps
────────────────────────────────────────────────────────────
  Peak CCs:         3
  Peak Throughput:  1060 Mbps
  RLF count:        0
  Final PCell:      n77 PCI=456
  Active SCells:    n78, n41
────────────────────────────────────────────────────────────
```

RLF scenario with JSON output:

```
$ nr-ca-analyzer analyze fixtures/sample_rlf.log --format json
```

```json
{
  "events": [
    { "timestamp": "09:20:26.445", "kind": "SCEL_DEACT", "details": "SCell deactivated: n78 PCI=789 RSRP=-118 dBm reason=WEAK_SIGNAL" },
    { "timestamp": "09:20:26.448", "kind": "SCEL_DEACT", "details": "SCell deactivated: n41 PCI=127 RSRP=-121 dBm reason=WEAK_SIGNAL" },
    { "timestamp": "09:20:27.003", "kind": "RLF",        "details": "RLF on n77 PCI=456 reason=T310_EXPIRY cause=BEAM_FAILURE", "rlf_reason": "T310_EXPIRY" }
  ],
  "summary": {
    "peak_cc": 3,
    "peak_throughput_mbps": 780,
    "rlf_count": 1,
    "final_pcell_band": "n77"
  }
}
```

CA efficiency stats:

```
$ nr-ca-analyzer stats fixtures/sample_events.log

----------------------------------------
CA Efficiency Report
----------------------------------------
Duration:  2m 40.6s

CC breakdown:
  1CC  36.7s  (22.9%)
  2CC  98.3s  (61.2%)
  3CC  25.6s  (15.9%)

Band combinations:
  n77+n78              59.1s  (36.8%)
  n77+n41              39.1s  (24.4%)
  n77                  36.7s  (22.9%)
  n77+n78+n41          25.6s  (15.9%)

Peak CCs:        3
Peak throughput: 1060 Mbps
Avg throughput:  860 Mbps
RLF events:      0
----------------------------------------
```

---

## Architecture

> Open `docs/architecture.drawio` in [diagrams.net](https://diagrams.net) for the interactive diagram.

```
5G NR diagnostic log
            │
            ▼
┌─────────────────────────────────────────────────────────┐
│                    nr-ca-analyzer                        │
│                                                          │
│  ┌──────────────────────────────────────────────────┐   │
│  │     NR5GLogParser (LogParser Protocol)             │   │
│  │     8 compiled NR5G regex patterns                │   │
│  │     Streaming line-by-line via generator          │   │
│  └────────────────────┬─────────────────────────────┘   │
│                       │ Iterator[LogEntry]               │
│                       ▼                                  │
│  ┌──────────────────────────────────────────────────┐   │
│  │     CAEventClassifier                             │   │
│  │     match/case dispatch, 8 event kinds            │   │
│  │     CAState: pcell, scells, peak_cc, rlf_count    │   │
│  └────────────────────┬─────────────────────────────┘   │
│                       │ Iterator[CAEvent]                │
│                       ▼                                  │
│  ┌──────────────────────────────────────────────────┐   │
│  │     Reporter Protocol                             │   │
│  │     TerminalReporter: ANSI color, summary footer  │   │
│  │     JSONReporter: events + summary dict           │   │
│  │     CSVReporter: spreadsheet rows                 │   │
│  └────────────────────┬─────────────────────────────┘   │
│                       │                                  │
│         ┌─────────────┼─────────┬────────┐           │
│         ▼             ▼          ▼                    │
│      Terminal        JSON        CSV                     │
└─────────────────────────────────────────────────────────┘
```

---

## Event Types

| Kind | Trigger | Key Fields |
|---|---|---|
| `PCELL_ESTABLISH` | PCell connection established | band, pci, arfcn, rsrp, rsrq |
| `SCEL_ADD` | MAC CE SCell add command | band, pci, arfcn, rsrp, rsrq |
| `SCEL_DEACT` | MAC CE SCell deactivation | band, pci, reason, rsrp |
| `CA_STATE_CHANGE` | CA bitmask CC count changes | old_mask, new_mask, cc_count delta |
| `MEAS_REPORT` | RRC A3/B1 measurement report | event, serving_rsrp, neighbor_rsrp, band |
| `RLF` | Radio Link Failure (T310 expiry) | cell, pci, reason, rlf_cause |
| `THROUGHPUT` | PHY PDSCH throughput sample | per-CC Mbps, total Mbps |
| `REESTABLISHMENT` | RRC reestablishment attempt | target_cell, pci, arfcn |

---

## Log Format

The parser expects newline-delimited text in this generic diagnostic structure:

```
[HH:MM:SS.mmm] [NR5G-SUBSYS] <event text>
```

| Subsystem tag | Source layer |
|---|---|
| `NR5G-RRC` | Radio Resource Control (connection, measurement, RLF) |
| `NR5G-MAC` | Medium Access Control (SCell add/deact, CA state bitmap) |
| `NR5G-PHY` | Physical layer (PDSCH throughput, SINR samples) |

See `fixtures/` for annotated sample logs covering a CA ramp-up and an RLF scenario. All fixture logs are synthetic examples created for this project; they are not captured field logs, customer data, or internal system output.

---

## Two Parser Implementations

Both satisfy the `LogParser` Protocol and produce identical output.

**`NR5GLogParser`** (`parser.py`): 8 module-level compiled `re.Pattern` constants. Fast on large files; patterns compiled once at import.

**`NR5GStrParser`** (`parser_str.py`): no regex. Uses Python string methods only.

```python
from ca_analyzer.parser_str import NR5GStrParser

entries = list(NR5GStrParser().parse(Path('fixtures/sample_events.log')))
```

String methods used in `parser_str.py`:

| Task | Method |
|---|---|
| Event type detection | `'keyword' in line` |
| Key=value extraction | `token.partition('=')` in `_kv()` |
| Timestamp bounds | `line.find(']')` |
| Subsystem bounds | `line.find('[NR5G-')`, `line.find(']', start)` |
| CA state hex values | `rest.split()` then `int(parts[0], 16)` |
| MeasReport event code | `line[mr_start:].split()[1].rstrip(':')` |
| PDSCH CC bracket walk | `line.index('CC[')`, `line.index(']', s)`, `line.index('=', e)` |

Cross-validated in `TestNR5GStrParser`: both parsers run against the same fixtures and compared event-by-event.

---

## Python 3.11+ Concepts Demonstrated

**`@dataclass(slots=True, frozen=True)` for immutable value objects**
- `CellRecord`: PCI, ARFCN, RSRP, RSRQ per cell; hashable, used in `tuple[CellRecord, ...]` snapshots on `CAEvent`
- `CAEvent`: per-event immutable record; `scells: tuple[CellRecord, ...]` guarantees no mutation after classification

**`@dataclass(slots=True)` for mutable running state**
- `CAState`: tracks live pcell, scells list, peak_cc, peak_throughput, rlf_count across the log stream
- `CAStats`: per-run efficiency stats (cc_duration, band_combos, throughput samples)

**`match/case` for event dispatch**
- `CAEventClassifier._dispatch()`: matches on `event_type` string; each arm calls a dedicated `_handle_*` method
- `cli.main()`: dispatches analyze vs stats subcommand

**Module-level compiled `re.Pattern` constants**
- 8 patterns compiled once at import time in `parser.py`; avoids per-line recompilation on multi-MB field logs

**`Protocol` for structural subtyping**
- `LogParser`: both `NR5GLogParser` and `NR5GStrParser` satisfy it without inheritance
- `Reporter`: `TerminalReporter`, `JSONReporter`, `CSVReporter` are structurally compatible

**Generator-based streaming**
- Both parsers yield `LogEntry` objects one at a time via `Iterator[LogEntry]`; no full-log load into memory

**`from __future__ import annotations`**
- All modules use deferred annotation evaluation; enables `CellRecord | None` and `tuple[CellRecord, ...]` syntax cleanly

---

## Jenkinsfile

```groovy
pipeline {
    agent { label 'python311' }

    options {
        timestamps()
        timeout(time: 10, unit: 'MINUTES')
    }

    environment {
        PYTHONDONTWRITEBYTECODE = '1'
        PYTHONUNBUFFERED = '1'
    }

    stages {
        stage('Validate') {
            steps {
                sh 'python -m py_compile ca_analyzer/*.py tests/*.py'
            }
        }
        stage('Test') {
            steps {
                sh 'python -m pytest tests/ -v --tb=short --junit-xml=test-results/results.xml'
            }
            post {
                always {
                    junit 'test-results/results.xml'
                }
            }
        }
        stage('Smoke') {
            steps {
                sh '''
                    python -m ca_analyzer.cli analyze fixtures/sample_events.log
                    python -m ca_analyzer.cli analyze fixtures/sample_rlf.log --format json | python -m json.tool
                    python -m ca_analyzer.cli stats fixtures/sample_events.log
                    python -m ca_analyzer.cli analyze fixtures/sample_events.log --filter-kind SCEL_ADD,RLF
                    python -m ca_analyzer.cli analyze fixtures/sample_events.log --band n41
                '''
            }
        }
    }
}
```

---

## Install

```bash
git clone https://github.com/gerardrecinto/nr-ca-analyzer.git
cd nr-ca-analyzer
pip install -e .
```

Or run directly without install:

```bash
python -m ca_analyzer.cli analyze fixtures/sample_events.log
```

---

## Usage

```bash
# Terminal output (default)
nr-ca-analyzer analyze path/to/nr5g.log

# JSON output
nr-ca-analyzer analyze path/to/nr5g.log --format json | jq '.summary'

# CSV output
nr-ca-analyzer analyze path/to/nr5g.log --format csv > ca_events.csv

# Hide throughput lines
nr-ca-analyzer analyze path/to/nr5g.log --no-throughput

# Filter by event kind
nr-ca-analyzer analyze path/to/nr5g.log --filter-kind SCEL_ADD,SCEL_DEACT,RLF

# Filter by NR band
nr-ca-analyzer analyze path/to/nr5g.log --band n41,n78

# Time window
nr-ca-analyzer analyze path/to/nr5g.log --since 09:16:00 --until 09:18:00

# CA efficiency stats
nr-ca-analyzer stats path/to/nr5g.log
```

---

## Tests

```bash
python -m pytest tests/ -v
python -m pytest tests/ --tb=short
```

---

## CodeRabbit

`.coderabbit.yaml` is included. Install the [CodeRabbit GitHub App](https://github.com/apps/coderabbit-ai) on this repo and it will auto-review any PR against `main`.

---
