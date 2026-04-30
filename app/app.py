import time
import random
import uuid
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, jsonify, request, g

app = Flask(__name__)

API_TOKENS = {"werfen-test-token-2026", "jmeter-ai-demo-token"}


def require_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer ") or auth.split(" ", 1)[1] not in API_TOKENS:
            return jsonify({"error": "Unauthorized", "message": "Valid Bearer token required"}), 401
        return f(*args, **kwargs)
    return decorated


@app.before_request
def start_timer():
    g.start_time = time.time()


@app.after_request
def add_perf_headers(response):
    elapsed = time.time() - g.start_time
    response.headers["X-Response-Time-Ms"] = f"{elapsed * 1000:.2f}"
    response.headers["X-Request-Id"] = str(uuid.uuid4())
    return response


# ---------- Health / Meta ----------

@app.route("/health", methods=["GET"])
def health_check():
    return jsonify({
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "version": "2.0.0",
        "uptime_seconds": time.time() - APP_START,
    }), 200


@app.route("/api/v2/info", methods=["GET"])
def api_info():
    return jsonify({
        "api": "Werfen Diagnostic Device Mock API",
        "version": "2.0.0",
        "endpoints": [
            "/health",
            "/api/v2/auth/token",
            "/api/v2/hemostasis/device/<id>/results",
            "/api/v2/hemostasis/device/<id>/qc",
            "/api/v2/poct/device/<id>/results",
            "/api/v2/poct/device/<id>/calibration",
            "/api/v2/poct/device/<id>/qc",
            "/api/v2/devices",
            "/api/v2/devices/<id>/status",
        ],
    }), 200


# ---------- Auth ----------

@app.route("/api/v2/auth/token", methods=["POST"])
def get_auth_token():
    body = request.get_json(silent=True) or {}
    client_id = body.get("client_id", "")
    client_secret = body.get("client_secret", "")
    if client_id == "werfen-client" and client_secret == "werfen-secret":
        return jsonify({
            "access_token": "werfen-test-token-2026",
            "token_type": "Bearer",
            "expires_in": 3600,
        }), 200
    return jsonify({"error": "invalid_credentials"}), 401


# ---------- Hemostasis (ACL TOP Family) ----------

HEMOSTASIS_TESTS = {
    "D-Dimer": {"unit": "mg/L FEU", "range": [0.0, 0.5]},
    "Fibrinogen": {"unit": "g/L", "range": [2.0, 4.0]},
    "PT_INR": {"unit": "INR", "range": [0.8, 1.2]},
    "aPTT": {"unit": "seconds", "range": [25.0, 35.0]},
    "Antithrombin": {"unit": "%", "range": [80.0, 120.0]},
    "Protein_C": {"unit": "%", "range": [70.0, 140.0]},
}


def _random_hemostasis_result():
    results = {}
    for test, meta in HEMOSTASIS_TESTS.items():
        lo, hi = meta["range"]
        value = round(random.uniform(lo * 0.8, hi * 1.2), 2)
        results[test] = {
            "value": value,
            "unit": meta["unit"],
            "reference_range": f"{lo}-{hi}",
            "flag": "N" if lo <= value <= hi else ("H" if value > hi else "L"),
        }
    return results


@app.route("/hemostasis/device/<device_id>/results", methods=["GET"])
def get_hemostasis_results_legacy(device_id):
    return jsonify({
        "device": "ACL TOP Family",
        "device_id": device_id,
        "tests": {"D-Dimer": 0.35, "Fibrinogen": 3.2, "PT/INR": 1.1},
        "status": "completed",
    }), 200


@app.route("/api/v2/hemostasis/device/<device_id>/results", methods=["GET"])
@require_auth
def get_hemostasis_results_v2(device_id):
    return jsonify({
        "device": "ACL TOP Family",
        "device_id": device_id,
        "sample_id": f"S-{uuid.uuid4().hex[:8].upper()}",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "tests": _random_hemostasis_result(),
        "status": "completed",
        "qc_passed": True,
    }), 200


@app.route("/api/v2/hemostasis/device/<device_id>/qc", methods=["POST"])
@require_auth
def run_hemostasis_qc(device_id):
    qc_id = f"QC-{uuid.uuid4().hex[:8].upper()}"
    return jsonify({
        "device_id": device_id,
        "qc_id": qc_id,
        "qc_status": "passed",
        "qc_level": request.json.get("level", "normal") if request.is_json else "normal",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "results": {
            "D-Dimer": {"value": 0.25, "expected_range": "0.20-0.30", "status": "pass"},
            "Fibrinogen": {"value": 3.1, "expected_range": "2.90-3.30", "status": "pass"},
        },
    }), 200


# ---------- POCT (GEM Premier) ----------

POCT_TESTS = {
    "pH": {"unit": "", "range": [7.35, 7.45]},
    "pCO2": {"unit": "mmHg", "range": [35.0, 45.0]},
    "pO2": {"unit": "mmHg", "range": [80.0, 100.0]},
    "Lactate": {"unit": "mmol/L", "range": [0.5, 2.2]},
    "Glucose": {"unit": "mg/dL", "range": [70.0, 110.0]},
    "Na": {"unit": "mmol/L", "range": [136.0, 145.0]},
    "K": {"unit": "mmol/L", "range": [3.5, 5.1]},
    "Ca_ionized": {"unit": "mmol/L", "range": [1.12, 1.32]},
    "Hematocrit": {"unit": "%", "range": [36.0, 48.0]},
    "tHb": {"unit": "g/dL", "range": [12.0, 16.0]},
}


def _random_poct_result():
    results = {}
    for test, meta in POCT_TESTS.items():
        lo, hi = meta["range"]
        value = round(random.uniform(lo * 0.9, hi * 1.1), 2)
        results[test] = {
            "value": value,
            "unit": meta["unit"],
            "reference_range": f"{lo}-{hi}",
            "flag": "N" if lo <= value <= hi else ("H" if value > hi else "L"),
        }
    return results


@app.route("/poct/device/<device_id>/results", methods=["GET"])
def get_poct_results_legacy(device_id):
    return jsonify({
        "device": "GEM Premier 5000",
        "device_id": device_id,
        "tests": {"Blood Gas": 7.4, "Lactate": 1.8},
        "status": "completed",
    }), 200


@app.route("/poct/device/<device_id>/calibration", methods=["POST"])
def calibrate_poct_device_legacy(device_id):
    return jsonify({
        "device_id": device_id,
        "calibration_status": "success",
        "message": "Device has been calibrated successfully",
    }), 200


@app.route("/api/v2/poct/device/<device_id>/results", methods=["GET"])
@require_auth
def get_poct_results_v2(device_id):
    return jsonify({
        "device": "GEM Premier 5000",
        "device_id": device_id,
        "sample_id": f"S-{uuid.uuid4().hex[:8].upper()}",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "tests": _random_poct_result(),
        "status": "completed",
        "cartridge_remaining": random.randint(20, 300),
    }), 200


@app.route("/api/v2/poct/device/<device_id>/calibration", methods=["POST"])
@require_auth
def calibrate_poct_v2(device_id):
    cal_id = f"CAL-{uuid.uuid4().hex[:8].upper()}"
    time.sleep(random.uniform(0.05, 0.15))
    return jsonify({
        "device_id": device_id,
        "calibration_id": cal_id,
        "calibration_status": "success",
        "message": "Device calibrated successfully",
        "next_calibration_due": (datetime.utcnow() + timedelta(hours=8)).isoformat() + "Z",
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }), 200


@app.route("/api/v2/poct/device/<device_id>/qc", methods=["POST"])
@require_auth
def run_poct_qc(device_id):
    return jsonify({
        "device_id": device_id,
        "qc_id": f"QC-{uuid.uuid4().hex[:8].upper()}",
        "qc_status": "passed",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "results": {
            "pH": {"value": 7.40, "expected_range": "7.38-7.42", "status": "pass"},
            "pCO2": {"value": 40.1, "expected_range": "39.0-41.0", "status": "pass"},
        },
    }), 200


# ---------- Device Fleet ----------

DEVICE_FLEET = [
    {"id": "ACL_TOP_001", "type": "hemostasis", "model": "ACL TOP 750", "location": "Lab A", "status": "online"},
    {"id": "ACL_TOP_002", "type": "hemostasis", "model": "ACL TOP 550", "location": "Lab B", "status": "online"},
    {"id": "GEM_5000_001", "type": "poct", "model": "GEM Premier 5000", "location": "ICU-1", "status": "online"},
    {"id": "GEM_5000_002", "type": "poct", "model": "GEM Premier 5000", "location": "ICU-2", "status": "maintenance"},
    {"id": "GEM_5000_003", "type": "poct", "model": "GEM Premier ChemSTAT", "location": "ER", "status": "online"},
    {"id": "ACL_TOP_003", "type": "hemostasis", "model": "ACL TOP 300", "location": "Lab C", "status": "offline"},
]


@app.route("/api/v2/devices", methods=["GET"])
@require_auth
def list_devices():
    device_type = request.args.get("type")
    status = request.args.get("status")
    devices = DEVICE_FLEET
    if device_type:
        devices = [d for d in devices if d["type"] == device_type]
    if status:
        devices = [d for d in devices if d["status"] == status]
    return jsonify({"devices": devices, "total": len(devices)}), 200


@app.route("/api/v2/devices/<device_id>/status", methods=["GET"])
@require_auth
def device_status(device_id):
    device = next((d for d in DEVICE_FLEET if d["id"] == device_id), None)
    if not device:
        return jsonify({"error": "Device not found", "device_id": device_id}), 404
    return jsonify({
        **device,
        "uptime_hours": random.randint(10, 5000),
        "last_qc": (datetime.utcnow() - timedelta(hours=random.randint(1, 12))).isoformat() + "Z",
        "firmware_version": "4.2.1",
        "connectivity": "connected",
    }), 200


# ---------- Slow endpoint for stress testing ----------

@app.route("/api/v2/reports/generate", methods=["POST"])
@require_auth
def generate_report():
    delay = random.uniform(0.5, 2.0)
    time.sleep(delay)
    return jsonify({
        "report_id": f"RPT-{uuid.uuid4().hex[:8].upper()}",
        "status": "generated",
        "processing_time_ms": round(delay * 1000, 2),
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }), 200


# ---------- Error simulation ----------

@app.route("/api/v2/simulate/error/<int:code>", methods=["GET"])
def simulate_error(code):
    messages = {
        400: "Bad Request",
        403: "Forbidden",
        404: "Not Found",
        500: "Internal Server Error",
        502: "Bad Gateway",
        503: "Service Unavailable",
    }
    return jsonify({"error": messages.get(code, "Unknown"), "code": code}), code


APP_START = time.time()

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
