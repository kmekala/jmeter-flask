# Werfen Diagnostic Device API — JMeter.AI Enhanced Performance Testing

AI-enhanced performance testing suite for Werfen diagnostic medical devices (ACL TOP, GEM Premier), powered by [JMeter.AI](https://jmeter.ai/) tools and patterns.

## Features (JMeter.AI Inspired)

| JMeter.AI Tool | How It's Used Here |
|---|---|
| **Feather Wand** | AI-generated test plans with OAuth2 auth flow, JSON assertions, CSV parameterization, transaction controllers, think times |
| **Perftractor** | Built-in performance calculators — Little's Law validation, percentile analysis, SLA gate checks |
| **Prism** | Multiple test plans (load test + legacy smoke test) runnable independently |
| **Prompt Library** | Test patterns follow JMeter.AI best practices for REST API testing, CI/CD gates, and result analysis |

## Quick Start

```bash
# Build and run the enhanced load test
docker-compose up --build

# Run with custom parameters
THREADS=50 RAMPUP=20 LOOPS=10 docker-compose up --build

# Run the legacy (original) test plan
docker-compose --profile legacy up --build jmeter-legacy
```

## Project Structure

```
.
├── Dockerfile                     # JMeter 5.6.3 + Feather Wand AI plugin
├── docker-compose.yml             # Flask mock + JMeter orchestration
├── entrypoint.sh                  # Test runner with Perftractor analysis
├── app/
│   ├── app.py                     # Enhanced Flask mock API (15+ endpoints)
│   └── requirements.txt
├── tests/
│   ├── werfen_load_test.jmx       # AI-enhanced load test (main)
│   ├── poct_test_plan.jmx         # Legacy test plan
│   └── testdata/
│       └── devices.csv            # Parameterized device data
├── scripts/
│   ├── perftractor.py             # Performance calculator + JTL analyzer
│   └── quality_gate.sh            # CI/CD SLA gate check
└── reports/                       # Generated HTML reports + JTL results
```

## API Endpoints

### v2 API (Authenticated — Bearer Token)

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v2/auth/token` | Get Bearer token |
| GET | `/api/v2/hemostasis/device/{id}/results` | Hemostasis test results |
| POST | `/api/v2/hemostasis/device/{id}/qc` | Run hemostasis QC |
| GET | `/api/v2/poct/device/{id}/results` | POCT blood gas results |
| POST | `/api/v2/poct/device/{id}/calibration` | Calibrate POCT device |
| POST | `/api/v2/poct/device/{id}/qc` | Run POCT QC |
| GET | `/api/v2/devices` | List device fleet |
| GET | `/api/v2/devices/{id}/status` | Device status |
| POST | `/api/v2/reports/generate` | Generate report (slow) |
| GET | `/api/v2/simulate/error/{code}` | Simulate HTTP errors |

### Public Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| GET | `/api/v2/info` | API documentation |

## Test Plan Features

The enhanced `werfen_load_test.jmx` includes:

- **setUp Thread Group** — Authenticates and stores Bearer token as a JMeter property
- **CSV Data Set Config** — Parameterized device IDs from `devices.csv`
- **Transaction Controllers** — Proper grouping for metrics
- **JSON Path Assertions** — Validates response structure
- **Duration Assertions** — SLA enforcement (< 5s per request)
- **Gaussian Random Timer** — Realistic think times (500–1500ms)
- **HTTP Request Defaults** — Centralized host/port config
- **Configurable via properties** — `threads`, `rampup`, `loops`, `host`, `port`

## Perftractor Analysis

After each test run, the Perftractor analyzer automatically:

1. Parses the JTL results
2. Calculates p50/p90/p95/p99 percentiles per transaction
3. Validates Little's Law (N = TPS × Response Time)
4. Checks SLA gates (p95 < 2000ms, error rate < 1%)
5. Outputs a formatted report + JSON file

Run standalone:
```bash
python3 scripts/perftractor.py reports/<timestamp>/combined-report.jtl
```

## CI/CD Integration

```bash
# Quality gate check (exits 1 if SLA breached)
bash scripts/quality_gate.sh reports/<timestamp>/combined-report.jtl 2000 1.0
```
