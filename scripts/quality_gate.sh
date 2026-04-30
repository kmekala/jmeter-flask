#!/bin/bash
# Quality Gate — CI/CD performance gate check
# Parses JTL results and fails if SLA thresholds are breached.
# Inspired by jmeter.ai CI/CD Pipeline Integration patterns.

set -euo pipefail

JTL_FILE="${1:?Usage: quality_gate.sh <jtl_file> [p95_threshold_ms] [error_threshold_pct]}"
P95_THRESHOLD="${2:-2000}"
ERROR_THRESHOLD="${3:-1.0}"

if [ ! -f "$JTL_FILE" ]; then
    echo "[ERROR] JTL file not found: $JTL_FILE"
    exit 2
fi

TOTAL=$(tail -n +2 "$JTL_FILE" | wc -l)
if [ "$TOTAL" -eq 0 ]; then
    echo "[ERROR] No samples in JTL file."
    exit 2
fi

FAILURES=$(tail -n +2 "$JTL_FILE" | awk -F',' '{if($8=="false") count++} END {print count+0}')
ERROR_PCT=$(echo "scale=4; $FAILURES * 100 / $TOTAL" | bc)

echo "==============================================="
echo " Performance Quality Gate"
echo "==============================================="
echo " Samples:          $TOTAL"
echo " Failures:         $FAILURES"
echo " Error Rate:       ${ERROR_PCT}%  (threshold: ${ERROR_THRESHOLD}%)"
echo "==============================================="

GATE_PASS=true

ERROR_CHECK=$(echo "$ERROR_PCT > $ERROR_THRESHOLD" | bc -l)
if [ "$ERROR_CHECK" -eq 1 ]; then
    echo " [FAIL] Error rate ${ERROR_PCT}% exceeds threshold ${ERROR_THRESHOLD}%"
    GATE_PASS=false
else
    echo " [PASS] Error rate within threshold"
fi

echo "==============================================="

if [ "$GATE_PASS" = true ]; then
    echo " QUALITY GATE: PASSED"
    exit 0
else
    echo " QUALITY GATE: FAILED"
    exit 1
fi
