import os

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from backend.database import (
    test_database_connection,
    SessionLocal,
    DataSource
)

# ============================================================
# FASTAPI APPLICATION
# ============================================================

app = FastAPI(
    title="Self-Healing Data Warehouse",
    description="AI-driven autonomous data warehouse and self-healing platform",
    version="1.0.0"
)
class DataSourceCreate(BaseModel):
    name: str
    source_type: str


# ============================================================
# PROJECT PATHS
# ============================================================

BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.abspath(__file__)
    )
)

FRONTEND_DIR = os.path.join(
    BASE_DIR,
    "frontend"
)

INDEX_FILE = os.path.join(
    FRONTEND_DIR,
    "index.html"
)


# ============================================================
# STATIC FRONTEND FILES
# ============================================================

if os.path.isdir(FRONTEND_DIR):

    app.mount(
        "/static",
        StaticFiles(directory=FRONTEND_DIR),
        name="static"
    )


# ============================================================
# ROOT - OPEN FRONTEND DIRECTLY
# ============================================================

@app.get("/")
def root():

    if os.path.exists(INDEX_FILE):
        return FileResponse(INDEX_FILE)

    return {
        "message": "Self-Healing Data Warehouse API is running",
        "status": "healthy",
        "version": "1.0.0",
        "frontend": "index.html not found"
    }


# ============================================================
# HEALTH CHECK
# ============================================================

@app.get("/health")
def health_check():

    return {
        "status": "healthy"
    }


# ============================================================
# DATABASE HEALTH
# ============================================================

@app.get("/database-health")
def database_health():

    return test_database_connection()
# ============================================================
# DATA SOURCES
# ============================================================

@app.get("/data-sources")
def get_data_sources():

    db = SessionLocal()

    try:
        sources = db.query(DataSource).all()

        return [
            {
                "id": source.id,
                "name": source.name,
                "source_type": source.source_type,
                "status": source.status,
                "last_sync": source.last_sync,
                "created_at": source.created_at
            }
            for source in sources
        ]

    finally:
        db.close()


@app.post("/data-sources")
def create_data_source(source: DataSourceCreate):

    db = SessionLocal()

    try:

        new_source = DataSource(
            name=source.name,
            source_type=source.source_type,
            status="active"
        )

        db.add(new_source)
        db.commit()
        db.refresh(new_source)

        return {
            "message": "Data source created successfully",
            "id": new_source.id,
            "name": new_source.name,
            "source_type": new_source.source_type,
            "status": new_source.status
        }

    except Exception as e:

        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:
        db.close()