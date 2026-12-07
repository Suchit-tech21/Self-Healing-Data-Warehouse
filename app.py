import os
import json
import sqlite3
import hashlib
import re
import shutil
import traceback
import time
import threading
from datetime import datetime, timedelta

import pandas as pd
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from email.parser import BytesParser
from email.policy import default

from pipelines.validation import validate_dataframe
from pipelines.anomaly_detection import AnomalyDetectionEngine
from pipelines.root_cause import RootCauseAnalyzer
from pipelines.decision_engine import HealingDecisionEngine
from marksheet_intelligence import extract_text as extract_marksheet_text, parse_marksheet, parse_marksheets, configure_tesseract

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
DB_PATH = os.getenv("SHDW_DB_PATH", os.path.join(BASE_DIR, "shdw_app.db"))

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)

MAX_UPLOAD = 50 * 1024 * 1024
STARTED_MONOTONIC = time.monotonic()
SCHEDULER_STOP = threading.Event()
SCHEDULER_THREAD = None

PIPELINE_STAGES = [
    ("ingestion", "Data Ingestion"),
    ("validation", "Quality Validation"),
    ("anomaly", "ML Anomaly Detection"),
    ("root_cause", "Root Cause Analysis"),
    ("decision", "Healing Decision Engine"),
    ("healing", "Self-Healing"),
    ("post_validation", "Post-Healing Validation"),
    ("warehouse", "Warehouse Loading"),
]


def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    con = db()
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_name TEXT,
            started_at TEXT,
            completed_at TEXT,
            status TEXT,
            records_before INTEGER DEFAULT 0,
            records_after INTEGER DEFAULT 0,
            quality_before REAL DEFAULT 0,
            quality_after REAL DEFAULT 0,
            issues INTEGER DEFAULT 0,
            errors INTEGER DEFAULT 0,
            warnings INTEGER DEFAULT 0,
            anomalies INTEGER DEFAULT 0,
            healed INTEGER DEFAULT 0,
            flagged INTEGER DEFAULT 0,
            loaded INTEGER DEFAULT 0,
            summary_json TEXT,
            stages_json TEXT,
            error_message TEXT
        );
        CREATE TABLE IF NOT EXISTS issues (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER,
            issue_type TEXT,
            column_name TEXT,
            severity TEXT,
            message TEXT,
            status TEXT,
            FOREIGN KEY(run_id) REFERENCES runs(id)
        );
        CREATE TABLE IF NOT EXISTS healing_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER,
            issue_type TEXT,
            column_name TEXT,
            action TEXT,
            status TEXT,
            confidence REAL,
            created_at TEXT,
            FOREIGN KEY(run_id) REFERENCES runs(id)
        );
        CREATE TABLE IF NOT EXISTS anomalies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER,
            row_index INTEGER,
            score REAL,
            record_json TEXT,
            decision TEXT,
            FOREIGN KEY(run_id) REFERENCES runs(id)
        );
        CREATE TABLE IF NOT EXISTS warehouse (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER,
            record_hash TEXT UNIQUE,
            record_json TEXT,
            status TEXT,
            loaded_at TEXT,
            FOREIGN KEY(run_id) REFERENCES runs(id)
        );
        CREATE TABLE IF NOT EXISTS schema_baselines (
            dataset_key TEXT PRIMARY KEY, schema_json TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS lineage (
            id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER, record_hash TEXT,
            source_file TEXT, source_row INTEGER, transformations_json TEXT,
            created_at TEXT, FOREIGN KEY(run_id) REFERENCES runs(id)
        );
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER, event TEXT,
            details TEXT, created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS schedules (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, source_path TEXT NOT NULL,
            interval_minutes INTEGER NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
            next_run TEXT NOT NULL, last_run TEXT, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS retry_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER, attempt INTEGER,
            status TEXT, message TEXT, created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS marksheet_batches (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
            file_count INTEGER NOT NULL, status TEXT NOT NULL, notes TEXT
        );
        CREATE TABLE IF NOT EXISTS marksheet_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT, batch_id INTEGER NOT NULL,
            source_file TEXT, extracted_json TEXT NOT NULL, reviewed_json TEXT,
            status TEXT NOT NULL DEFAULT 'NEEDS_REVIEW', created_at TEXT NOT NULL,
            FOREIGN KEY(batch_id) REFERENCES marksheet_batches(id)
        );
        """
    )
    con.commit()
    con.close()


def hash_record(record):
    raw = json.dumps(record, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def json_safe(value):
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass
    return value


def records_from_df(df):
    return [
        {str(k): json_safe(v) for k, v in row.items()}
        for row in df.to_dict(orient="records")
    ]


def repair_dataframe(df):
    """Production-style safe repairs with an audit trail."""
    healed = df.copy()
    actions = []

    # Missing values: median for numeric, mode/UNKNOWN for text.
    for col in healed.columns:
        missing = int(healed[col].isna().sum())
        if not missing:
            continue
        if pd.api.types.is_numeric_dtype(healed[col]):
            replacement = healed[col].median()
            if pd.isna(replacement):
                replacement = 0
            healed[col] = healed[col].fillna(replacement)
            strategy = f"Filled {missing} missing value(s) with numeric median {replacement}."
        else:
            modes = healed[col].mode(dropna=True)
            replacement = modes.iloc[0] if len(modes) else "UNKNOWN"
            healed[col] = healed[col].fillna(replacement)
            strategy = f"Filled {missing} missing value(s) with mode '{replacement}'."
        actions.append({"issue_type": "MISSING_VALUES", "column": col, "action": strategy, "status": "HEALED", "confidence": 0.95})

    # Duplicate rows.
    duplicate_count = int(healed.duplicated().sum())
    if duplicate_count:
        healed = healed.drop_duplicates()
        actions.append({"issue_type": "DUPLICATES", "column": None, "action": f"Removed {duplicate_count} exact duplicate record(s).", "status": "HEALED", "confidence": 0.99})

    # Quantity: coerce text, then repair null/non-positive values.
    if "quantity" in healed.columns:
        original = healed["quantity"].copy()
        numeric = pd.to_numeric(original, errors="coerce")
        invalid_type = int((numeric.isna() & original.notna()).sum())
        if invalid_type:
            actions.append({"issue_type": "INVALID_QUANTITY_TYPE", "column": "quantity", "action": f"Converted {invalid_type} non-numeric quantity value(s) before repair.", "status": "HEALED", "confidence": 0.92})
        valid_positive = numeric[numeric > 0]
        replacement = float(valid_positive.median()) if not valid_positive.empty else 1
        invalid = numeric.isna() | (numeric <= 0)
        count = int(invalid.sum())
        healed["quantity"] = numeric
        if count:
            healed.loc[invalid, "quantity"] = replacement
            healed["quantity"] = healed["quantity"].round().astype(int)
            actions.append({"issue_type": "INVALID_QUANTITY", "column": "quantity", "action": f"Replaced {count} invalid quantity value(s) with validated median {int(round(replacement))}.", "status": "HEALED", "confidence": 0.94})
        else:
            healed["quantity"] = healed["quantity"].round().astype(int)

    # Price: coerce text, then repair null/negative values.
    if "price" in healed.columns:
        original = healed["price"].copy()
        numeric = pd.to_numeric(original, errors="coerce")
        invalid_type = int((numeric.isna() & original.notna()).sum())
        if invalid_type:
            actions.append({"issue_type": "INVALID_PRICE_TYPE", "column": "price", "action": f"Converted {invalid_type} non-numeric price value(s) before repair.", "status": "HEALED", "confidence": 0.92})
        valid_nonnegative = numeric[numeric >= 0]
        replacement = float(valid_nonnegative.median()) if not valid_nonnegative.empty else 0
        invalid = numeric.isna() | (numeric < 0)
        count = int(invalid.sum())
        healed["price"] = numeric
        if count:
            healed.loc[invalid, "price"] = replacement
            actions.append({"issue_type": "INVALID_PRICE", "column": "price", "action": f"Replaced {count} invalid price value(s) with validated median {replacement:.2f}.", "status": "HEALED", "confidence": 0.93})

    # Customer IDs: coerce and create unique positive identifiers for invalid rows.
    if "customer_id" in healed.columns:
        original = healed["customer_id"].copy()
        numeric = pd.to_numeric(original, errors="coerce")
        invalid = numeric.isna() | (numeric <= 0)
        count = int(invalid.sum())
        if count:
            used = {int(x) for x in numeric.dropna() if x > 0 and float(x).is_integer()}
            next_id = max(used or {0}) + 1
            for idx in healed.index[invalid]:
                while next_id in used:
                    next_id += 1
                numeric.loc[idx] = next_id
                used.add(next_id)
                next_id += 1
            healed["customer_id"] = numeric.round().astype(int)
            actions.append({"issue_type": "INVALID_CUSTOMER_ID", "column": "customer_id", "action": f"Replaced {count} invalid customer ID value(s) with unique generated positive IDs.", "status": "HEALED", "confidence": 0.88})
        else:
            healed["customer_id"] = numeric.round().astype(int)

    # Statistical outliers are flagged, never silently deleted.
    numeric_cols = healed.select_dtypes(include=["number"]).columns
    for col in numeric_cols:
        if col.lower() == "id" or col.lower().endswith("_id"):
            continue
        values = healed[col].dropna()
        if len(values) <= 4:
            continue
        q1, q3 = values.quantile(0.25), values.quantile(0.75)
        iqr = q3 - q1
        if iqr == 0:
            continue
        mask = (healed[col] < q1 - 1.5 * iqr) | (healed[col] > q3 + 1.5 * iqr)
        count = int(mask.sum())
        if count:
            actions.append({"issue_type": "OUTLIERS", "column": col, "action": f"Flagged {count} statistical outlier(s) for business review; values preserved.", "status": "FLAGGED", "confidence": 0.90})

    return healed, actions


def run_pipeline(path):
    started = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    file_name = os.path.basename(path)
    stages = {key: {"name": name, "status": "PENDING", "message": "Waiting"} for key, name in PIPELINE_STAGES}

    con = db()
    cur = con.cursor()
    cur.execute("INSERT INTO runs(file_name, started_at, status, stages_json) VALUES(?,?,?,?)", (file_name, started, "RUNNING", json.dumps(stages)))
    run_id = cur.lastrowid
    con.commit()

    try:
        # 1 ingestion
        df = pd.read_csv(path)
        stages["ingestion"] = {"name": "Data Ingestion", "status": "COMPLETED", "message": f"Loaded {len(df):,} records from {file_name}."}

        # 2 validation
        validation = validate_dataframe(df)
        stages["validation"] = {"name": "Quality Validation", "status": "COMPLETED", "message": f"{validation['issue_count']} issue(s), {validation['error_count']} error(s), {validation['warning_count']} warning(s)."}

        # 3 ML
        ml = AnomalyDetectionEngine().detect(df)
        stages["anomaly"] = {"name": "ML Anomaly Detection", "status": "COMPLETED" if ml["status"] == "COMPLETED" else "SKIPPED", "message": f"Detected {ml.get('anomaly_count', 0)} anomaly/anomalies."}

        # 4 root cause
        root_causes = RootCauseAnalyzer(validation, ml).analyze()
        stages["root_cause"] = {"name": "Root Cause Analysis", "status": "COMPLETED", "message": f"Generated {len(root_causes)} root-cause finding(s)."}

        # 5 decisions
        decisions = HealingDecisionEngine(validation, ml).decide()
        stages["decision"] = {"name": "Healing Decision Engine", "status": "COMPLETED", "message": f"Generated {len(decisions)} action decision(s)."}

        # 6 healing
        healed_df, healing_actions = repair_dataframe(df)
        stages["healing"] = {"name": "Self-Healing", "status": "COMPLETED", "message": f"Applied {sum(a['status']=='HEALED' for a in healing_actions)} repair(s); {sum(a['status']=='FLAGGED' for a in healing_actions)} item(s) flagged."}

        # 7 post validation
        post = validate_dataframe(healed_df)
        stages["post_validation"] = {"name": "Post-Healing Validation", "status": "COMPLETED", "message": f"Quality score improved from {validation.get('quality_score', 0)}% to {post.get('quality_score', 0)}%."}

        # 8 prepare a proposal. Warehouse writes are deliberately deferred until approval.
        healed_count = sum(a["status"] == "HEALED" for a in healing_actions)
        flagged_count = sum(a["status"] == "FLAGGED" for a in healing_actions) + sum(d.get("decision") in ("REVIEW", "FLAG") for d in decisions)

        # Compare the incoming schema with the last accepted schema for this dataset.
        dataset_key = os.path.splitext(file_name)[0].lower()
        current_schema = {str(c): str(t) for c, t in df.dtypes.items()}
        baseline_row = cur.execute("SELECT schema_json FROM schema_baselines WHERE dataset_key=?", (dataset_key,)).fetchone()
        baseline = json.loads(baseline_row[0]) if baseline_row else None
        schema_drift = {"baseline_exists": bool(baseline), "new_columns": [], "missing_columns": [], "type_changes": []}
        if baseline:
            schema_drift["new_columns"] = sorted(set(current_schema) - set(baseline))
            schema_drift["missing_columns"] = sorted(set(baseline) - set(current_schema))
            schema_drift["type_changes"] = [{"column": c, "from": baseline[c], "to": current_schema[c]} for c in set(current_schema) & set(baseline) if current_schema[c] != baseline[c]]
        else:
            schema_drift["message"] = "First accepted schema; baseline will be created after approval."

        summary = {
            "run_id": run_id, "file_name": file_name,
            "records_before": len(df), "records_after": len(healed_df),
            "quality_before": validation.get("quality_score", 0),
            "quality_after": post.get("quality_score", 0),
            "issues": validation.get("issue_count", 0), "errors": validation.get("error_count", 0),
            "warnings": validation.get("warning_count", 0), "anomalies": ml.get("anomaly_count", 0),
            "healed": healed_count, "flagged": flagged_count, "loaded": 0, "skipped": 0,
            "remaining_errors": post.get("error_count", 0), "root_causes": root_causes,
            "decisions": decisions, "healing_actions": healing_actions,
            "preview_before": records_from_df(df.head(8)), "preview_after": records_from_df(healed_df.head(8)),
            "columns": list(healed_df.columns), "current_schema": current_schema, "schema_drift": schema_drift,
            "proposed_records": records_from_df(healed_df), "approval_required": True,
            "source_rows": [int(i) for i in healed_df.index]
        }

        # Persist diagnostic findings while the run waits for approval.
        for issue in validation.get("issues", []):
            cur.execute("INSERT INTO issues(run_id,issue_type,column_name,severity,message,status) VALUES(?,?,?,?,?,?)", (run_id, issue["type"], issue.get("column"), issue["severity"], issue["message"], "PENDING_APPROVAL"))
        for anomaly in ml.get("anomalies", []):
            cur.execute("INSERT INTO anomalies(run_id,row_index,score,record_json,decision) VALUES(?,?,?,?,?)", (run_id, anomaly["row_index"], anomaly["anomaly_score"], json.dumps(anomaly["record"], default=str), "REVIEW"))
        completed = datetime.utcnow().isoformat(timespec="seconds") + "Z"
        _src = summary.get("source_rows", [])
        for _i, _rec in enumerate(summary.get("proposed_records", [])):
            cur.execute("INSERT INTO lineage(run_id,record_hash,source_file,source_row,transformations_json,created_at) VALUES(?,?,?,?,?,?)", (run_id, hash_record(_rec), file_name, _src[_i] if _i < len(_src) else _i, json.dumps(healing_actions, default=str), completed))
        for action in healing_actions:
            cur.execute("INSERT INTO healing_actions(run_id,issue_type,column_name,action,status,confidence,created_at) VALUES(?,?,?,?,?,?,?)", (run_id, action["issue_type"], action.get("column"), action["action"], "PROPOSED" if action["status"] == "HEALED" else action["status"], action.get("confidence"), completed))
        stages["healing"] = {"name": "Self-Healing", "status": "AWAITING_APPROVAL", "message": f"Prepared {healed_count} repair action(s); waiting for user approval."}
        stages["warehouse"] = {"name": "Warehouse Loading", "status": "BLOCKED", "message": "No records loaded before approval."}
        cur.execute("UPDATE runs SET completed_at=?,status=?,records_before=?,records_after=?,quality_before=?,quality_after=?,issues=?,errors=?,warnings=?,anomalies=?,healed=?,flagged=?,loaded=0,summary_json=?,stages_json=? WHERE id=?", (completed, "AWAITING_APPROVAL", len(df), len(healed_df), validation.get("quality_score",0), post.get("quality_score",0), validation.get("issue_count",0), validation.get("error_count",0), validation.get("warning_count",0), ml.get("anomaly_count",0), healed_count, flagged_count, json.dumps(summary, default=str), json.dumps(stages), run_id))
        cur.execute("INSERT INTO audit_log(run_id,event,details,created_at) VALUES(?,?,?,?)", (run_id, "PROPOSAL_CREATED", "Prepared healing proposal; no warehouse writes performed.", completed))
        con.commit()
        return summary
    except Exception as exc:
        stages_key = next((k for k,v in stages.items() if v["status"] == "PENDING"), None)
        if stages_key:
            stages[stages_key]["status"] = "FAILED"
            stages[stages_key]["message"] = str(exc)
        cur.execute("UPDATE runs SET completed_at=?,status=?,error_message=?,stages_json=? WHERE id=?", (datetime.utcnow().isoformat(timespec="seconds") + "Z", "FAILED", str(exc), json.dumps(stages), run_id))
        con.commit()
        raise
    finally:
        con.close()


def approve_run(run_id):
    con = db(); cur = con.cursor()
    row = cur.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
    if not row:
        con.close(); raise ValueError("Run not found.")
    if row["status"] != "AWAITING_APPROVAL":
        con.close(); raise ValueError("This run is not awaiting approval.")
    summary = json.loads(row["summary_json"] or "{}")
    now = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    loaded = skipped = 0
    source_rows = summary.get("source_rows", [])
    for idx, record in enumerate(summary.get("proposed_records", [])):
        source_row = source_rows[idx] if idx < len(source_rows) else idx
        h = hash_record(record)
        try:
            cur.execute("INSERT INTO warehouse(run_id,record_hash,record_json,status,loaded_at) VALUES(?,?,?,?,?)", (run_id,h,json.dumps(record,default=str),"VALID",now)); loaded += 1
        except sqlite3.IntegrityError:
            skipped += 1
            cur.execute("DELETE FROM lineage WHERE id=(SELECT MIN(id) FROM lineage WHERE run_id=? AND record_hash=?)", (run_id,h))
    cur.execute("UPDATE healing_actions SET status='HEALED' WHERE run_id=? AND status='PROPOSED'", (run_id,))
    for issue in cur.execute("SELECT id,issue_type FROM issues WHERE run_id=?", (run_id,)).fetchall():
        cur.execute("UPDATE issues SET status=? WHERE id=?", ("RESOLVED" if issue["issue_type"] != "OUTLIERS" and summary.get("remaining_errors",0)==0 else "OPEN", issue["id"]))
    # Store/refresh schema baseline only after explicit approval.
    schema = summary.get("current_schema", {})
    key = os.path.splitext(row["file_name"])[0].lower()
    cur.execute("INSERT INTO schema_baselines(dataset_key,schema_json,updated_at) VALUES(?,?,?) ON CONFLICT(dataset_key) DO UPDATE SET schema_json=excluded.schema_json,updated_at=excluded.updated_at", (key,json.dumps(schema),now))
    summary["loaded"] = loaded; summary["skipped"] = skipped; summary["approval_required"] = False; summary.pop("proposed_records",None)
    stages = json.loads(row["stages_json"] or "{}")
    stages["healing"] = {"name":"Self-Healing","status":"COMPLETED","message":"Approved repairs applied and audited."}
    stages["warehouse"] = {"name":"Warehouse Loading","status":"COMPLETED","message":f"Loaded {loaded} record(s); skipped {skipped} duplicate(s)."}
    cur.execute("UPDATE runs SET status='COMPLETED',loaded=?,summary_json=?,stages_json=? WHERE id=?", (loaded,json.dumps(summary,default=str),json.dumps(stages),run_id))
    cur.execute("INSERT INTO audit_log(run_id,event,details,created_at) VALUES(?,?,?,?)", (run_id,"APPROVED",f"User approved proposal. Loaded={loaded}, duplicates={skipped}.",now))
    con.commit(); con.close(); return summary


def reject_run(run_id, reason="Rejected by user"):
    con=db(); row=con.execute("SELECT status FROM runs WHERE id=?",(run_id,)).fetchone()
    if not row: con.close(); raise ValueError("Run not found.")
    if row["status"] != "AWAITING_APPROVAL": con.close(); raise ValueError("This run is not awaiting approval.")
    now=datetime.utcnow().isoformat(timespec="seconds")+"Z"
    con.execute("UPDATE runs SET status='REJECTED' WHERE id=?",(run_id,))
    con.execute("UPDATE issues SET status='REJECTED' WHERE run_id=?",(run_id,))
    con.execute("DELETE FROM lineage WHERE run_id=?",(run_id,))
    con.execute("UPDATE healing_actions SET status='REJECTED' WHERE run_id=? AND status='PROPOSED'",(run_id,))
    con.execute("INSERT INTO audit_log(run_id,event,details,created_at) VALUES(?,?,?,?)",(run_id,"REJECTED",reason,now))
    con.commit(); con.close(); return {"run_id":run_id,"status":"REJECTED"}


def rollback_run(run_id):
    con=db(); row=con.execute("SELECT status FROM runs WHERE id=?",(run_id,)).fetchone()
    if not row: con.close(); raise ValueError("Run not found.")
    if row["status"] != "COMPLETED": con.close(); raise ValueError("Only completed runs can be rolled back.")
    now=datetime.utcnow().isoformat(timespec="seconds")+"Z"
    removed=con.execute("SELECT COUNT(*) FROM warehouse WHERE run_id=?",(run_id,)).fetchone()[0]
    con.execute("DELETE FROM warehouse WHERE run_id=?",(run_id,)); con.execute("DELETE FROM lineage WHERE run_id=?",(run_id,))
    con.execute("UPDATE runs SET status='ROLLED_BACK',loaded=0 WHERE id=?",(run_id,))
    con.execute("INSERT INTO audit_log(run_id,event,details,created_at) VALUES(?,?,?,?)",(run_id,"ROLLBACK",f"Removed {removed} warehouse record(s) and associated lineage.",now))
    con.commit(); con.close(); return {"run_id":run_id,"status":"ROLLED_BACK","removed":removed}



def scheduler_loop():
    """Lightweight persistent interval scheduler; scheduled runs still require approval."""
    while not SCHEDULER_STOP.wait(15):
        try:
            now = datetime.utcnow()
            con = db()
            due = con.execute("SELECT * FROM schedules WHERE enabled=1 AND next_run<=?", (now.isoformat()+"Z",)).fetchall()
            for job in due:
                try:
                    source = os.path.realpath(os.path.join(BASE_DIR, job["source_path"]))
                    if not source.startswith(os.path.abspath(BASE_DIR) + os.sep) or not os.path.isfile(source):
                        raise ValueError("Scheduled source path is missing or outside the project directory.")
                    result = run_pipeline(source)
                    status = "PROPOSAL_CREATED"
                    message = f"Created approval proposal #{result['run_id']}"
                except Exception as exc:
                    status = "FAILED"; message = str(exc)
                next_run = (now + timedelta(minutes=int(job["interval_minutes"]))).isoformat()+"Z"
                con.execute("UPDATE schedules SET last_run=?,next_run=? WHERE id=?", (now.isoformat()+"Z", next_run, job["id"]))
                con.execute("INSERT INTO audit_log(run_id,event,details,created_at) VALUES(NULL,?,?,?)", ("SCHEDULE_"+status, f"Schedule #{job['id']}: {message}", now.isoformat()+"Z"))
            con.commit(); con.close()
        except Exception:
            traceback.print_exc()


def start_scheduler():
    global SCHEDULER_THREAD
    if SCHEDULER_THREAD and SCHEDULER_THREAD.is_alive():
        return
    SCHEDULER_STOP.clear()
    SCHEDULER_THREAD = threading.Thread(target=scheduler_loop, daemon=True, name="shdw-scheduler")
    SCHEDULER_THREAD.start()


def create_backup():
    backup_dir = os.path.join(BASE_DIR, "backups"); os.makedirs(backup_dir, exist_ok=True)
    target = os.path.join(backup_dir, "shdw_" + datetime.utcnow().strftime("%Y%m%d_%H%M%S") + ".db")
    src = sqlite3.connect(DB_PATH); dst = sqlite3.connect(target)
    with dst: src.backup(dst)
    dst.close(); src.close()
    return target


class SHDWHandler(BaseHTTPRequestHandler):
    server_version = "SHDW/1.0"

    def log_message(self, fmt, *args):
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    def send_json(self, payload, status=200):
        raw = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def send_file(self, path, content_type):
        if not os.path.isfile(path):
            self.send_json({"error": "Not found"}, 404)
            return
        with open(path, "rb") as f:
            raw = f.read()
        self.send_response(200)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            return self.send_file(os.path.join(FRONTEND_DIR, "index.html"), "text/html; charset=utf-8")
        if path.startswith("/static/"):
            name = os.path.basename(path)
            ext = os.path.splitext(name)[1].lower()
            content_type = {".css":"text/css; charset=utf-8", ".js":"application/javascript; charset=utf-8", ".png":"image/png", ".svg":"image/svg+xml"}.get(ext, "application/octet-stream")
            return self.send_file(os.path.join(FRONTEND_DIR, name), content_type)
        try:
            if path == "/api/health":
                return self.send_json({"status":"healthy","service":"Self-Healing Data Warehouse","database":os.path.basename(DB_PATH)})
            if path == "/api/marksheets/status":
                try:
                    import pytesseract
                    py_ocr=True
                except ImportError:
                    py_ocr=False
                tess_path=""
                tess_error=""
                if py_ocr:
                    try: tess_path=configure_tesseract()
                    except Exception as exc: tess_error=str(exc)
                return self.send_json({"python_ocr_package":py_ocr,"tesseract_available":bool(tess_path),"tesseract_path":tess_path,"diagnostic":tess_error,"supported_formats":["PDF","DOCX","JPG","JPEG","PNG","TIFF","BMP"]})
            if path == "/api/marksheets/batches":
                con=db(); rows=con.execute("SELECT b.*, COUNT(r.id) AS records FROM marksheet_batches b LEFT JOIN marksheet_records r ON r.batch_id=b.id GROUP BY b.id ORDER BY b.id DESC LIMIT 30").fetchall(); con.close()
                return self.send_json([dict(x) for x in rows])
            if path == "/api/metrics":
                con=db(); counts={t:con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ["runs","warehouse","issues","audit_log","retry_attempts"]}; con.close()
                return self.send_json({"uptime_seconds":int(time.monotonic()-STARTED_MONOTONIC),"counts":counts,"scheduler_alive":bool(SCHEDULER_THREAD and SCHEDULER_THREAD.is_alive()),"timestamp":datetime.utcnow().isoformat()+"Z"})
            if path == "/api/schedules":
                return self.query_json("SELECT * FROM schedules ORDER BY id DESC")
            if path == "/api/summary":
                return self.api_summary()
            if path == "/api/runs":
                return self.query_json("SELECT id,file_name,started_at,completed_at,status,records_before,records_after,quality_before,quality_after,issues,anomalies,healed,flagged FROM runs ORDER BY id DESC LIMIT 25")
            if path == "/api/issues":
                return self.query_json("SELECT * FROM issues ORDER BY id DESC LIMIT 100")
            if path == "/api/healing":
                return self.query_json("SELECT * FROM healing_actions ORDER BY id DESC LIMIT 100")
            if path == "/api/anomalies":
                con=db(); rows=con.execute("SELECT * FROM anomalies ORDER BY id DESC LIMIT 100").fetchall(); con.close(); out=[]
                for r in rows:
                    d=dict(r); d["record"]=json.loads(d.pop("record_json")); out.append(d)
                return self.send_json(out)
            if path == "/api/pending":
                return self.query_json("SELECT id,file_name,status,records_before,records_after,quality_before,quality_after,started_at FROM runs WHERE status='AWAITING_APPROVAL' ORDER BY id DESC")
            if path == "/api/lineage":
                return self.query_json("SELECT lineage.*, runs.status AS run_status FROM lineage LEFT JOIN runs ON runs.id=lineage.run_id ORDER BY lineage.id DESC LIMIT 200")
            if path == "/api/audit":
                return self.query_json("SELECT * FROM audit_log ORDER BY id DESC LIMIT 200")
            if path == "/api/warehouse":
                con=db(); rows=con.execute("SELECT id,run_id,record_hash,record_json,status,loaded_at FROM warehouse ORDER BY id DESC LIMIT 100").fetchall(); con.close(); out=[]
                for r in rows:
                    d=dict(r); d["record"]=json.loads(d.pop("record_json")); out.append(d)
                return self.send_json(out)
            return self.send_json({"error":"Not found"},404)
        except Exception as exc:
            return self.send_json({"error":str(exc)},500)

    def query_json(self, sql):
        con=db(); rows=con.execute(sql).fetchall(); con.close(); return self.send_json([dict(r) for r in rows])

    def api_summary(self):
        con=db(); row=con.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone(); total=con.execute("SELECT COUNT(*) c FROM runs").fetchone()["c"]; con.close()
        if not row: return self.send_json({"has_run":False,"total_runs":0})
        data=dict(row); data["stages"]=json.loads(data.pop("stages_json") or "{}"); data["summary"]=json.loads(data.pop("summary_json") or "{}"); return self.send_json({"has_run":True,"total_runs":total,**data})

    def do_POST(self):
        path=urlparse(self.path).path
        try:
            if path == "/api/marksheets/extract":
                files = self.parse_marksheet_uploads()
                if not files: return self.send_json({"error":"Select at least one marksheet file (PDF, Word or image)."},400)
                parsed=[]; errors=[]
                for file_path, original_name in files:
                    try:
                        raw_text=extract_marksheet_text(file_path)
                        parsed.extend(parse_marksheets(raw_text, original_name))
                    except Exception as exc:
                        errors.append({"file":original_name,"error":str(exc)})
                if not parsed:
                    return self.send_json({"error":"No marksheets could be processed.","file_errors":errors},422)
                con=db(); cur=con.execute("INSERT INTO marksheet_batches(created_at,file_count,status,notes) VALUES(?,?,?,?)",(datetime.utcnow().isoformat()+"Z",len(files),"NEEDS_REVIEW",json.dumps(errors)))
                batch_id=cur.lastrowid
                for record in parsed:
                    con.execute("INSERT INTO marksheet_records(batch_id,source_file,extracted_json,status,created_at) VALUES(?,?,?,?,?)",(batch_id,record['source_file'],json.dumps(record,ensure_ascii=False),"NEEDS_REVIEW",datetime.utcnow().isoformat()+"Z"))
                con.commit(); con.close()
                return self.send_json({"batch_id":batch_id,"records":parsed,"file_errors":errors,"message":"OCR extraction complete. Review and correct every row before exporting."},201)
            if path == "/api/marksheets/export":
                body=json.loads(self.rfile.read(int(self.headers.get("Content-Length","0")) or 0) or b"{}")
                rows=body.get('records') or []
                if not rows: return self.send_json({"error":"No reviewed student records supplied."},400)
                return self.export_marksheet_excel(rows, body.get('class_name','Student Results'))
            if path == "/api/schedules":
                body=json.loads(self.rfile.read(int(self.headers.get("Content-Length","0")) or 0) or b"{}")
                name=str(body.get("name","Scheduled ingestion")); rel=os.path.normpath(str(body.get("source_path","data/sample_sales.csv")))
                interval=int(body.get("interval_minutes",60))
                source=os.path.realpath(os.path.join(BASE_DIR,rel))
                if interval<5 or interval>10080 or not source.startswith(os.path.abspath(BASE_DIR)+os.sep) or not os.path.isfile(source): return self.send_json({"error":"Use an existing project-relative CSV and interval between 5 and 10080 minutes."},400)
                now=datetime.utcnow(); nxt=(now+timedelta(minutes=interval)).isoformat()+"Z"; con=db(); cur=con.execute("INSERT INTO schedules(name,source_path,interval_minutes,enabled,next_run,created_at) VALUES(?,?,?,?,?,?)",(name,rel,interval,1,nxt,now.isoformat()+"Z")); con.commit(); sid=cur.lastrowid; con.close(); start_scheduler(); return self.send_json({"id":sid,"next_run":nxt,"status":"scheduled"},201)
            if path.startswith("/api/schedules/") and path.endswith("/delete"):
                sid=int(path.split("/")[3]); con=db(); con.execute("DELETE FROM schedules WHERE id=?",(sid,)); con.commit(); con.close(); return self.send_json({"status":"deleted","id":sid})
            if path == "/api/backup":
                return self.send_json({"backup":os.path.relpath(create_backup(),BASE_DIR)})
            if path.startswith("/api/runs/") and path.endswith("/approve"):
                run_id=int(path.split("/")[3]); return self.send_json(approve_run(run_id))
            if path.startswith("/api/runs/") and path.endswith("/reject"):
                run_id=int(path.split("/")[3]); return self.send_json(reject_run(run_id))
            if path.startswith("/api/runs/") and path.endswith("/retry"):
                run_id=int(path.split("/")[3]); con=db(); old=con.execute("SELECT file_name,status FROM runs WHERE id=?",(run_id,)).fetchone()
                if not old: con.close(); return self.send_json({"error":"Run not found"},404)
                if old["status"] != "FAILED": con.close(); return self.send_json({"error":"Only failed runs can be retried."},409)
                candidates=[os.path.join(UPLOAD_DIR,old["file_name"]),os.path.join(DATA_DIR,old["file_name"])]
                source=next((x for x in candidates if os.path.isfile(x)),None)
                if not source: con.close(); return self.send_json({"error":"Original CSV is no longer available for retry."},404)
                con.close(); last_error=None
                for attempt in range(1,4):
                    try:
                        result=run_pipeline(source); con=db(); con.execute("INSERT INTO retry_attempts(run_id,attempt,status,message,created_at) VALUES(?,?,?,?,?)",(run_id,attempt,"SUCCESS",f"Created proposal #{result['run_id']}",datetime.utcnow().isoformat()+"Z")); con.commit(); con.close(); return self.send_json({"retry_attempt":attempt,"result":result})
                    except Exception as exc:
                        last_error=str(exc); con=db(); con.execute("INSERT INTO retry_attempts(run_id,attempt,status,message,created_at) VALUES(?,?,?,?,?)",(run_id,attempt,"FAILED",last_error,datetime.utcnow().isoformat()+"Z")); con.commit(); con.close(); time.sleep(attempt*0.5)
                return self.send_json({"error":"Retry failed after 3 attempts.","details":last_error},500)
            if path.startswith("/api/runs/") and path.endswith("/rollback"):
                run_id=int(path.split("/")[3]); return self.send_json(rollback_run(run_id))
            if path == "/api/reset":
                con=db(); con.executescript("DELETE FROM lineage; DELETE FROM audit_log; DELETE FROM schema_baselines; DELETE FROM warehouse; DELETE FROM anomalies; DELETE FROM healing_actions; DELETE FROM issues; DELETE FROM runs; DELETE FROM retry_attempts;"); con.commit(); con.close(); return self.send_json({"status":"reset"})
            if path == "/api/run":
                path_to_run=self.parse_upload_or_form_file()
                if not path_to_run: return self.send_json({"error":"No CSV file supplied."},400)
                if not os.path.exists(path_to_run): return self.send_json({"error":f"CSV not found: {path_to_run}"},404)
                return self.send_json(run_pipeline(path_to_run))
            return self.send_json({"error":"Not found"},404)
        except Exception as exc:
            traceback.print_exc(); return self.send_json({"error":str(exc)},500)

    def parse_marksheet_uploads(self):
        length=int(self.headers.get("Content-Length","0"))
        if length <= 0 or length > MAX_UPLOAD: raise ValueError("Upload must be between 1 byte and 50 MB.")
        body=self.rfile.read(length); ctype=self.headers.get("Content-Type","")
        if "multipart/form-data" not in ctype: raise ValueError("Use multipart/form-data to upload marksheet files.")
        msg=BytesParser(policy=default).parsebytes((f"Content-Type: {ctype}\r\nMIME-Version: 1.0\r\n\r\n").encode()+body)
        files=[]
        for part in msg.iter_parts():
            field=part.get_param("name",header="content-disposition")
            filename=part.get_filename()
            if field in ("files","file") and filename:
                safe_name=os.path.basename(filename).replace(" ","_")
                ext=os.path.splitext(safe_name)[1].lower()
                if ext not in {".pdf",".docx",".jpg",".jpeg",".png",".tif",".tiff",".bmp"}:
                    raise ValueError(f"Unsupported marksheet format: {safe_name}")
                stamp=datetime.utcnow().strftime("%Y%m%d%H%M%S%f")
                out=os.path.join(UPLOAD_DIR,f"marksheet_{stamp}_{safe_name}")
                with open(out,"wb") as f: f.write(part.get_payload(decode=True) or b"")
                files.append((out, safe_name))
        return files

    def export_marksheet_excel(self, rows, class_name):
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font, PatternFill, Alignment
            from openpyxl.utils import get_column_letter
        except ImportError:
            return self.send_json({"error":"Excel dependency missing. Install openpyxl from requirements.txt."},500)
        normalized=[]
        subject_names=[]
        for row in rows:
            subjects=row.get('subjects') or {}
            if isinstance(subjects,str):
                try: subjects=json.loads(subjects)
                except Exception: subjects={}
            for name in subjects:
                if name not in subject_names: subject_names.append(str(name))
            normalized.append((row,subjects))
        headers=['Roll Number','Student Name','Class','Division']+subject_names+['Total','Percentage','Result','Source File']
        wb=Workbook(); ws=wb.active; ws.title='Student Results'; ws.append(headers)
        for row,subjects in normalized:
            marks=[]
            for subject in subject_names:
                value=subjects.get(subject,'')
                try: marks.append(float(value))
                except (TypeError,ValueError): marks.append(None)
            calculated=sum(v for v in marks if v is not None) if any(v is not None for v in marks) else ''
            total=row.get('total','')
            if total in ('',None) and calculated!='': total=calculated
            percentage=row.get('percentage','')
            if percentage in ('',None) and calculated!='':
                max_total=row.get('maximum_total')
                if max_total:
                    try: percentage=round(calculated/float(max_total)*100,2)
                    except Exception: percentage=''
            ws.append([row.get('roll_number',''),row.get('student_name',''),row.get('class',''),row.get('division',''),*marks,total,percentage,row.get('result',''),row.get('source_file','')])
        ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
        qa=wb.create_sheet('Review Notes'); qa.append(['Roll Number','Student Name','Source File','OCR Confidence','Teacher Review Notes'])
        for row,_subjects in normalized:
            qa.append([row.get('roll_number',''),row.get('student_name',''),row.get('source_file',''),row.get('confidence',''),row.get('review_warning','') or 'Please verify against original marksheet.'])
        for sheet in (ws,qa):
            for cell in sheet[1]:
                cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='176B4D'); cell.alignment=Alignment(horizontal='center')
            for col in sheet.columns:
                width=min(40,max(12,max(len(str(c.value or '')) for c in col)+2))
                sheet.column_dimensions[get_column_letter(col[0].column)].width=width
        os.makedirs(os.path.join(BASE_DIR,'reports'),exist_ok=True)
        stamp=datetime.utcnow().strftime('%Y%m%d_%H%M%S')
        safe=re.sub(r'[^A-Za-z0-9_-]+','_',str(class_name or 'Student_Results'))[:35]
        output=os.path.join(BASE_DIR,'reports',f'{safe}_{stamp}.xlsx'); wb.save(output)
        con=db(); con.execute("INSERT INTO audit_log(event,details,created_at) VALUES(?,?,?)",('MARKSHEET_EXCEL_EXPORTED',json.dumps({'file':os.path.basename(output),'students':len(rows)}),datetime.utcnow().isoformat()+'Z')); con.commit(); con.close()
        return self.send_file_download(output,'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

    def send_file_download(self, path, content_type):
        with open(path,'rb') as f: raw=f.read()
        self.send_response(200); self.send_header('Content-Type',content_type)
        self.send_header('Content-Disposition',f'attachment; filename="{os.path.basename(path)}"')
        self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw)

    def parse_upload_or_form_file(self):
        length=int(self.headers.get("Content-Length","0"))
        if length > MAX_UPLOAD: raise ValueError("Upload exceeds 50 MB limit.")
        body=self.rfile.read(length) if length else b""
        ctype=self.headers.get("Content-Type","")
        if "multipart/form-data" in ctype:
            msg=BytesParser(policy=default).parsebytes((f"Content-Type: {ctype}\r\nMIME-Version: 1.0\r\n\r\n").encode()+body)
            for part in msg.iter_parts():
                if part.get_param("name", header="content-disposition") == "file":
                    filename=part.get_filename()
                    if filename:
                        if not filename.lower().endswith(".csv"): raise ValueError("Only CSV files are supported.")
                        safe_name=os.path.basename(filename).replace(" ","_")
                        out=os.path.join(UPLOAD_DIR,safe_name)
                        with open(out,"wb") as f: f.write(part.get_payload(decode=True) or b"")
                        return out
                    field=(part.get_payload(decode=True) or b"").decode("utf-8",errors="ignore").strip()
                    if field:
                        candidate=field if os.path.isabs(field) else os.path.join(BASE_DIR,field)
                        if os.path.exists(candidate): return candidate
        # urlencoded fallback
        text=body.decode("utf-8",errors="ignore")
        if "data/sample_sales.csv" in text or "sample_sales.csv" in text:
            return os.path.join(DATA_DIR,"sample_sales.csv")
        return os.path.join(DATA_DIR,"sample_sales.csv")


if __name__ == "__main__":
    init_db()
    start_scheduler()
    sample = os.path.join(DATA_DIR, "sample_sales.csv")
    if not os.path.exists(sample):
        pd.DataFrame([
            {"customer_id":1,"customer_name":"Demo Customer","product":"Laptop","quantity":1,"price":55000}
        ]).to_csv(sample, index=False)
    print("\nSelf-Healing Data Warehouse")
    print("Open: http://127.0.0.1:8000")
    server = ThreadingHTTPServer((os.getenv("SHDW_HOST", "127.0.0.1"), int(os.getenv("SHDW_PORT", "8000"))), SHDWHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        server.server_close()
