#!/bin/bash
set -euo pipefail

log() {
    echo "[$(date +"%Y-%m-%d %H:%M:%S")] $1"
}

if [ -n "${TZ:-}" ]; then
    log "Setting timezone to $TZ"
    ln -snf /usr/share/zoneinfo/$TZ /etc/localtime
    echo "$TZ" > /etc/timezone
fi

log "Starting Flask mock API..."
python3 /opt/flask/app.py &
FLASK_PID=$!

log "Waiting for Flask to be ready..."
for i in $(seq 1 30); do
    if curl -sf http://localhost:5000/health >/dev/null 2>&1; then
        log "Flask is up and healthy."
        break
    fi
    sleep 1
done

TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
RESULTS_DIR="${RESULTS_DIR:-/opt/jmeter/results/$TIMESTAMP}"
HTML_REPORT_DIR="$RESULTS_DIR/html-report"
TMP_JTL_DIR="$RESULTS_DIR/tmp-jtl"
mkdir -p "$RESULTS_DIR" "$HTML_REPORT_DIR" "$TMP_JTL_DIR"

log "Results directory: $RESULTS_DIR"

JMETER_COMMON_OPTS="-Jjmeter.save.saveservice.timestamp_format=ms \
    -Jjmeter.save.saveservice.output_format=csv \
    -Jjmeter.save.saveservice.assertion_results=all \
    -Jjmeter.save.saveservice.successful=true \
    -Jjmeter.save.saveservice.label=true \
    -Jjmeter.save.saveservice.response_code=true \
    -Jjmeter.save.saveservice.response_message=true \
    -Jjmeter.save.saveservice.thread_name=true \
    -Jjmeter.save.saveservice.bytes=true \
    -Jjmeter.save.saveservice.sent_bytes=true \
    -Jjmeter.save.saveservice.latency=true \
    -Jjmeter.save.saveservice.idleTime=true \
    -Jjmeter.save.saveservice.connectTime=true \
    -Duser.timezone=${TZ:-UTC}"

TEST_PLAN="${TEST_PLAN:-/opt/jmeter/tests/diagnostic_load_test.jmx}"
THREADS="${THREADS:-20}"
RAMPUP="${RAMPUP:-10}"
LOOPS="${LOOPS:-5}"

JTL_FILE_LIST="$RESULTS_DIR/jtl_file_list.txt"
touch "$JTL_FILE_LIST"

run_test() {
    local TEST=$1
    local NAME=$(basename "$TEST" .jmx)
    local JTL="$TMP_JTL_DIR/${NAME}.jtl"

    log "Running: $NAME (threads=$THREADS, rampup=$RAMPUP, loops=$LOOPS)"
    jmeter $JMETER_COMMON_OPTS -n -t "$TEST" -l "$JTL" \
        -Jhost=localhost -Jport=5000 \
        -Jthreads=$THREADS -Jrampup=$RAMPUP -Jloops=$LOOPS

    if [ $? -eq 0 ]; then
        log "$NAME completed. Results: $JTL"
    else
        log "[ERROR] $NAME failed."
        return 1
    fi

    local REPORT="$HTML_REPORT_DIR/${NAME}-report"
    jmeter -g "$JTL" -o "$REPORT" 2>/dev/null && \
        log "HTML report: $REPORT" || \
        log "[WARN] HTML report generation failed for $NAME"

    echo "$JTL" >> "$JTL_FILE_LIST"
}

export -f run_test log
export TMP_JTL_DIR HTML_REPORT_DIR JTL_FILE_LIST JMETER_COMMON_OPTS THREADS RAMPUP LOOPS

if [ -n "${SPECIFIC_TEST:-}" ] && [ -f "$SPECIFIC_TEST" ]; then
    run_test "$SPECIFIC_TEST"
elif [ -f "$TEST_PLAN" ]; then
    run_test "$TEST_PLAN"
else
    log "Running all .jmx tests..."
    for plan in /opt/jmeter/tests/*.jmx; do
        [ -f "$plan" ] && run_test "$plan"
    done
fi

COMBINED_JTL="$RESULTS_DIR/combined-report.jtl"
FIRST=true
while read -r JTL; do
    if [ "$FIRST" = true ]; then
        cat "$JTL" > "$COMBINED_JTL"
        FIRST=false
    else
        tail -n +2 "$JTL" >> "$COMBINED_JTL"
    fi
done < "$JTL_FILE_LIST"

if [ -f "$COMBINED_JTL" ] && [ -s "$COMBINED_JTL" ]; then
    log "Generating combined HTML report..."
    jmeter -g "$COMBINED_JTL" -o "$HTML_REPORT_DIR/combined-report" 2>/dev/null && \
        log "Combined report: $HTML_REPORT_DIR/combined-report" || \
        log "[WARN] Combined report generation failed"

    log "Running Perftractor analysis..."
    python3 /opt/jmeter/scripts/perftractor.py "$COMBINED_JTL" 2000 1.0 || true
fi

FINAL_DIR="/opt/jmeter/reports/$TIMESTAMP"
mkdir -p "$FINAL_DIR"
cp -r "$RESULTS_DIR"/* "$FINAL_DIR/" 2>/dev/null || true

rm -rf "$TMP_JTL_DIR" "$JTL_FILE_LIST" 2>/dev/null || true

log "All tests completed. Reports in: $FINAL_DIR"
log "HTML reports available at: $FINAL_DIR/html-report/"

kill $FLASK_PID 2>/dev/null || true
