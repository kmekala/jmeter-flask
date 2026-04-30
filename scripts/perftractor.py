#!/usr/bin/env python3
"""
Perftractor — Performance calculators and JTL analysis tool.
Inspired by https://jmeter.ai/ Perftractor calculators.

Reads JMeter .jtl CSV results and produces a summary report with:
  - Little's Law validation
  - Percentile analysis (p50/p90/p95/p99)
  - Throughput and error rate
  - SLA pass/fail checks
  - Load generator sizing estimate
"""

import csv
import json
import math
import os
import sys
from collections import defaultdict
from datetime import datetime


# --------------- Calculators (Perftractor) ---------------

def littles_law(tps, avg_response_sec, think_time_sec=0.0):
    return tps * (avg_response_sec + think_time_sec)


def pacing_calculator(transactions_per_hour, num_vusers):
    if num_vusers == 0:
        return float("inf")
    return (num_vusers * 3600.0) / transactions_per_hour


def test_data_records(num_vusers, vuser_duration_min, test_duration_hours):
    iterations_per_vuser = (test_duration_hours * 60) / vuser_duration_min if vuser_duration_min else 0
    return int(num_vusers * iterations_per_vuser)


def load_generator_vusers(total_ram_mb, first_vu_mb, each_additional_mb, os_ram_mb=750):
    available = total_ram_mb - os_ram_mb - first_vu_mb
    if available <= 0 or each_additional_mb <= 0:
        return 1
    return 1 + int(available / each_additional_mb)


def network_bandwidth_mbps(concurrent_users, tps_per_user, avg_req_kb, avg_resp_kb, overhead_pct=10):
    total_tps = concurrent_users * tps_per_user
    bytes_per_sec = total_tps * (avg_req_kb + avg_resp_kb) * 1024
    with_overhead = bytes_per_sec * (1 + overhead_pct / 100.0)
    return with_overhead * 8 / 1_000_000  # bits -> Mbps


# --------------- JTL Analysis ---------------

def percentile(sorted_data, pct):
    if not sorted_data:
        return 0
    k = (len(sorted_data) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return sorted_data[int(k)]
    return sorted_data[f] * (c - k) + sorted_data[c] * (k - f)


def analyze_jtl(jtl_path, sla_p95_ms=2000, sla_error_pct=1.0):
    if not os.path.isfile(jtl_path):
        print(f"[ERROR] JTL file not found: {jtl_path}")
        return None

    by_label = defaultdict(lambda: {"elapsed": [], "success": 0, "fail": 0, "bytes": 0, "connect": [], "latency": []})
    total_rows = 0
    min_ts = float("inf")
    max_ts = 0

    with open(jtl_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_rows += 1
            label = row.get("label", "unknown")
            elapsed = int(row.get("elapsed", 0))
            success = row.get("success", "true").lower() == "true"
            ts = int(row.get("timeStamp", 0))
            resp_bytes = int(row.get("bytes", 0))
            connect = int(row.get("connect", 0)) if "connect" in row else 0
            lat = int(row.get("Latency", row.get("latency", 0)))

            entry = by_label[label]
            entry["elapsed"].append(elapsed)
            entry["connect"].append(connect)
            entry["latency"].append(lat)
            entry["bytes"] += resp_bytes
            if success:
                entry["success"] += 1
            else:
                entry["fail"] += 1
            if ts < min_ts:
                min_ts = ts
            if ts > max_ts:
                max_ts = ts

    if total_rows == 0:
        print("[WARN] JTL file is empty.")
        return None

    duration_sec = max((max_ts - min_ts) / 1000.0, 0.001)
    overall_tps = total_rows / duration_sec

    results = {
        "file": jtl_path,
        "total_samples": total_rows,
        "duration_sec": round(duration_sec, 2),
        "overall_tps": round(overall_tps, 2),
        "sla_p95_ms": sla_p95_ms,
        "sla_error_pct": sla_error_pct,
        "transactions": [],
    }

    all_elapsed = []
    total_success = 0
    total_fail = 0

    for label, data in sorted(by_label.items()):
        samples = len(data["elapsed"])
        sorted_e = sorted(data["elapsed"])
        all_elapsed.extend(sorted_e)
        total_success += data["success"]
        total_fail += data["fail"]
        error_pct = round((data["fail"] / samples) * 100, 2) if samples else 0
        p50 = percentile(sorted_e, 50)
        p90 = percentile(sorted_e, 90)
        p95 = percentile(sorted_e, 95)
        p99 = percentile(sorted_e, 99)

        sla_pass = p95 <= sla_p95_ms and error_pct <= sla_error_pct

        txn = {
            "label": label,
            "samples": samples,
            "avg_ms": round(sum(sorted_e) / samples, 2),
            "min_ms": sorted_e[0],
            "max_ms": sorted_e[-1],
            "p50_ms": round(p50, 2),
            "p90_ms": round(p90, 2),
            "p95_ms": round(p95, 2),
            "p99_ms": round(p99, 2),
            "error_pct": error_pct,
            "tps": round(samples / duration_sec, 2),
            "avg_bytes": round(data["bytes"] / samples),
            "sla_pass": sla_pass,
        }
        results["transactions"].append(txn)

    all_sorted = sorted(all_elapsed)
    overall_error_pct = round((total_fail / total_rows) * 100, 2) if total_rows else 0
    overall_p95 = percentile(all_sorted, 95)
    overall_sla = overall_p95 <= sla_p95_ms and overall_error_pct <= sla_error_pct

    results["overall"] = {
        "avg_ms": round(sum(all_sorted) / len(all_sorted), 2),
        "p50_ms": round(percentile(all_sorted, 50), 2),
        "p90_ms": round(percentile(all_sorted, 90), 2),
        "p95_ms": round(percentile(all_sorted, 95), 2),
        "p99_ms": round(percentile(all_sorted, 99), 2),
        "max_ms": all_sorted[-1],
        "error_pct": overall_error_pct,
        "sla_pass": overall_sla,
    }

    # Little's Law validation
    avg_resp_sec = results["overall"]["avg_ms"] / 1000.0
    estimated_vusers = littles_law(overall_tps, avg_resp_sec)
    results["littles_law"] = {
        "observed_tps": round(overall_tps, 2),
        "avg_response_sec": round(avg_resp_sec, 4),
        "estimated_concurrent_users": round(estimated_vusers, 1),
    }

    return results


def print_report(results):
    if not results:
        return

    print("\n" + "=" * 80)
    print("  PERFTRACTOR — Performance Analysis Report")
    print("  Inspired by https://jmeter.ai/")
    print("=" * 80)
    print(f"  File:       {results['file']}")
    print(f"  Samples:    {results['total_samples']}")
    print(f"  Duration:   {results['duration_sec']}s")
    print(f"  Throughput: {results['overall_tps']} req/s")
    print(f"  SLA:        p95 < {results['sla_p95_ms']}ms, error < {results['sla_error_pct']}%")
    print("-" * 80)

    hdr = f"{'Transaction':<45} {'Samples':>7} {'Avg':>7} {'p95':>7} {'p99':>7} {'Err%':>6} {'TPS':>7} {'SLA':>5}"
    print(hdr)
    print("-" * 80)
    for txn in results["transactions"]:
        sla_icon = "PASS" if txn["sla_pass"] else "FAIL"
        print(f"{txn['label']:<45} {txn['samples']:>7} {txn['avg_ms']:>7.1f} {txn['p95_ms']:>7.1f} {txn['p99_ms']:>7.1f} {txn['error_pct']:>5.1f}% {txn['tps']:>7.1f} {sla_icon:>5}")

    print("-" * 80)
    o = results["overall"]
    sla_overall = "PASS" if o["sla_pass"] else "FAIL"
    print(f"{'OVERALL':<45} {results['total_samples']:>7} {o['avg_ms']:>7.1f} {o['p95_ms']:>7.1f} {o['p99_ms']:>7.1f} {o['error_pct']:>5.1f}% {results['overall_tps']:>7.1f} {sla_overall:>5}")

    ll = results["littles_law"]
    print("\n  Little's Law Analysis:")
    print(f"    N = TPS x Avg Response Time = {ll['observed_tps']} x {ll['avg_response_sec']}s = ~{ll['estimated_concurrent_users']} concurrent users")

    print("\n" + "=" * 80)
    verdict = "PASS — All SLAs met." if o["sla_pass"] else "FAIL — SLA breach detected!"
    print(f"  VERDICT: {verdict}")
    print("=" * 80 + "\n")


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 perftractor.py <path-to-jtl> [sla_p95_ms] [sla_error_pct]")
        print("\nPerftractor Calculators:")
        print(f"  Little's Law (10 TPS, 2s resp, 1s think): {littles_law(10, 2, 1)} VUs")
        print(f"  Pacing (3600 txn/hr, 50 VUs): {pacing_calculator(3600, 50):.2f}s")
        print(f"  Test Data (50 VUs, 3min each, 1hr test): {test_data_records(50, 3, 1)} records")
        print(f"  Load Gen VUs (8192MB, 50MB first, 15MB each): {load_generator_vusers(8192, 50, 15)} VUs")
        print(f"  Network BW (100 users, 2 TPS, 5KB req, 20KB resp): {network_bandwidth_mbps(100, 2, 5, 20):.2f} Mbps")
        sys.exit(0)

    jtl_path = sys.argv[1]
    sla_p95 = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
    sla_err = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0

    results = analyze_jtl(jtl_path, sla_p95, sla_err)
    if results:
        print_report(results)

        json_path = jtl_path.replace(".jtl", "-analysis.json")
        with open(json_path, "w") as f:
            json.dump(results, f, indent=2)
        print(f"  JSON report saved: {json_path}")


if __name__ == "__main__":
    main()
