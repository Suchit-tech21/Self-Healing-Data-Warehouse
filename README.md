# Advanced Self-Healing Data Warehouse

A local-first data engineering platform for controlled CSV ingestion, data quality validation, ML anomaly detection, explainable root-cause analysis, approval-based healing, schema drift detection, data lineage, warehouse rollback, recurring ingestion, monitoring and database backups.

> **Current development mode:** Authentication and user/password management are intentionally disabled while the core platform is being completed. The local dashboard and API are open without sign-in. This is suitable for local development/demo use only. Do not expose the service to a public network. Authentication and role-based access will be added in the final hardening phase.

## 1. Quick start — Windows

1. Extract the ZIP.
2. Double-click `start_project.bat`.
3. Wait for Python dependencies to install.
4. Open http://127.0.0.1:8000.

Manual setup:

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python app.py
```

Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

The application binds to localhost by default. Configure `SHDW_HOST`, `SHDW_PORT`, and optionally `SHDW_DB_PATH` if needed.

## 2. Main workflow

1. Upload a CSV or run the bundled sample.
2. The pipeline performs ingestion, validation, Isolation Forest anomaly detection, root-cause analysis and repair proposal generation.
3. Review the original and proposed data, schema drift and repair actions.
4. Explicitly approve or reject the proposal.
5. Approved records are loaded into the warehouse and lineage/audit events are recorded.
6. Completed loads can be rolled back. Backups can be created from Operations & Monitoring.

Scheduled jobs create proposals only. They do not bypass human approval or load records automatically.

## 3. Advanced capabilities

- Rule-based data validation and quality scoring
- Isolation Forest anomaly detection and root-cause recommendations
- Approval-first healing with before/after preview
- Schema baseline comparison: new columns, missing columns and datatype changes
- SHA-256 deduplication, lineage and audit history
- Warehouse rollback and retry with up to three recorded attempts
- Persistent interval scheduler for project-local CSV sources
- Operational metrics: uptime, run counts, warehouse rows, audit events and retry attempts
- SQLite online backup API

## 4. Operations & Monitoring

- Review live service metrics.
- Create recurring CSV ingestion jobs (5 minutes to 7 days).
- View and delete scheduled jobs.
- Create a SQLite database backup.

Scheduled CSV sources must be existing paths inside the project directory. The scheduler checks for due jobs every 15 seconds. The first execution occurs after the configured interval.

## 5. API reference

All API routes are currently open in local development mode. Authentication is intentionally deferred until the final security phase.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Service health |
| GET | `/api/metrics` | Operational metrics |
| GET | `/api/summary`, `/api/runs` | Dashboard and run history |
| GET | `/api/issues`, `/api/healing`, `/api/anomalies` | Quality and ML findings |
| GET | `/api/pending`, `/api/warehouse` | Pending proposals and loaded data |
| GET | `/api/lineage`, `/api/audit` | Traceability and audit events |
| GET/POST | `/api/schedules` | List/create interval jobs |
| POST | `/api/schedules/{id}/delete` | Delete a schedule |
| POST | `/api/backup` | Create a SQLite backup |
| POST | `/api/run` | Upload and analyze CSV; creates a proposal |
| POST | `/api/runs/{id}/approve` | Approve and load proposal |
| POST | `/api/runs/{id}/reject` | Reject proposal |
| POST | `/api/runs/{id}/rollback` | Roll back completed run |
| POST | `/api/runs/{id}/retry` | Retry a failed run, maximum three attempts |
| POST | `/api/reset` | Reset demo data |

## 6. Tests

```bash
python -m unittest discover -s tests -v
```

The tests cover approval gating, warehouse loading, rejection, rollback, operational schema creation and SQLite backups.

## 7. Important limitations and security note

This is an advanced academic/demo implementation, not a hardened production data platform. **There is no authentication or authorization in this development build.** Keep it bound to localhost and do not deploy it publicly until authentication, role-based permissions, CSRF protection, HTTPS, rate limiting and production server/database configuration are implemented. The scheduler is a lightweight single-process interval scheduler (not a distributed orchestrator); SQLite is intended for local/small-team usage; audit logs are append-oriented but not cryptographically tamper-proof; and no third-party data sources or notification providers are configured.

## Project structure

- `app.py` — HTTP API, pipeline orchestration, scheduler and monitoring
- `pipelines/` — validation, anomaly, root-cause and decision engines
- `frontend/` — dashboard and operations UI
- `data/`, `uploads/` — sample and user CSV files
- `tests/` — automated workflow tests
- `Dockerfile`, `docker-compose.yml` — container deployment
- `backups/` — generated database backups

## SmartMark AI — Marksheet to Excel (new)

The dashboard now includes a **SmartMark AI** module for batch extraction from printed marksheet photographs. It accepts PDF, Word (.docx), JPG/JPEG, PNG, TIFF and BMP files (digital PDF/Word text is read directly; scanned PDFs, photos and images embedded in Word are OCR'd), preprocesses images locally, runs Tesseract OCR, applies conservative field/subject-mark parsing, and presents editable results for teacher review before Excel export.

### Setup for OCR

1. Install the Python dependencies with `pip install -r requirements.txt`.
2. Install the **Tesseract OCR** application separately on the computer running the server.
   - Windows: install the Tesseract OCR Windows build and add its installation folder to the system `PATH`.
   - Linux: install the `tesseract-ocr` system package using your distribution's package manager.
3. Restart the SHDW application after installing Tesseract.
4. Open **SmartMark AI**, upload multiple clear, upright marksheet photos, and select **Extract student data**.
5. Review and correct every extracted field, especially names, roll numbers, subject marks and totals. Edit the subject marks field as JSON, for example `{"Mathematics": 85, "Science": 92}`.
6. Select **Review & download Excel** to generate the `.xlsx` workbook in `reports/` and download it from the browser.

### Accuracy and privacy notes

- OCR extraction is a draft, not an authoritative result. The UI requires teacher review before export; it does not silently certify or correct uncertain marks.
- The current parser is designed for common printed labels and subject/mark line patterns. Unusual layouts, tables, handwriting, low-quality photos and regional-language documents may need manual correction or later layout-model support.
- Handwritten recognition, PDF input, configurable school templates, maximum-mark/range policies and direct student-information-system connectors are future enhancements.
- Uploaded images are processed locally by this application and retained in the local `uploads/` folder. Handle student records as confidential educational data and remove files when no longer needed.
- Tesseract is a separate system dependency; installing the Python `pytesseract` package alone does not install the OCR engine.


## SmartMark AI OCR troubleshooting (Windows)

SmartMark AI requires both the Python packages (`Pillow`, `pytesseract`) and the separate Tesseract OCR application. Installing `pytesseract` alone is not enough. Install Tesseract OCR, restart the terminal/project, and confirm `tesseract --version` works. If it is installed but not on PATH, set `TESSERACT_CMD` in `.env` to the full executable path, for example `TESSERACT_CMD=C:\\Program Files\\Tesseract-OCR\\tesseract.exe`. The SmartMark AI status badge displays the detected executable path or a setup diagnostic. Upload clear, upright JPG/PNG images; PDF upload is not currently supported by this OCR endpoint.
