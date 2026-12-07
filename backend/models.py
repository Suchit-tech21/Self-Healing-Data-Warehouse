from datetime import datetime

from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
    ForeignKey,
    Text,
    JSON
)

from sqlalchemy.orm import relationship

from backend.database import Base


# =========================================================
# DATA SOURCE
# =========================================================

class DataSource(Base):

    __tablename__ = "data_sources"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    name = Column(
        String(100),
        nullable=False
    )

    source_type = Column(
        String(50),
        nullable=False
    )

    status = Column(
        String(30),
        default="active"
    )

    last_sync = Column(
        DateTime,
        nullable=True
    )

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )

    ingestion_batches = relationship(
        "IngestionBatch",
        back_populates="source"
    )


# =========================================================
# INGESTION BATCH
# =========================================================

class IngestionBatch(Base):

    __tablename__ = "ingestion_batches"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    source_id = Column(
        Integer,
        ForeignKey("data_sources.id"),
        nullable=False
    )

    file_name = Column(
        String(255),
        nullable=True
    )

    file_hash = Column(
        String(128),
        nullable=True
    )

    record_count = Column(
        Integer,
        default=0
    )

    status = Column(
        String(50),
        default="INGESTED"
    )

    started_at = Column(
        DateTime,
        default=datetime.utcnow
    )

    completed_at = Column(
        DateTime,
        nullable=True
    )

    source = relationship(
        "DataSource",
        back_populates="ingestion_batches"
    )


# =========================================================
# WAREHOUSE DATA
# =========================================================

class WarehouseData(Base):

    __tablename__ = "warehouse_data"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    source_id = Column(
        Integer,
        ForeignKey("data_sources.id"),
        nullable=True
    )

    ingestion_batch_id = Column(
        Integer,
        ForeignKey("ingestion_batches.id"),
        nullable=True
    )

    record_name = Column(
        String(255),
        nullable=True
    )

    # Existing PostgreSQL database uses VARCHAR
    value = Column(
        String(255),
        nullable=True
    )

    # Complete original/healed record
    payload = Column(
        JSON,
        nullable=True
    )

    record_hash = Column(
        String(128),
        nullable=True
    )

    status = Column(
        String(50),
        default="VALID"
    )

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )


# =========================================================
# PIPELINE JOB
# =========================================================

class PipelineJob(Base):

    __tablename__ = "pipeline_jobs"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    job_name = Column(
        String(255),
        nullable=False
    )

    status = Column(
        String(50),
        default="RUNNING"
    )

    started_at = Column(
        DateTime,
        default=datetime.utcnow
    )

    completed_at = Column(
        DateTime,
        nullable=True
    )

    error_message = Column(
        Text,
        nullable=True
    )


# =========================================================
# DATA QUALITY RULE
# =========================================================

class DataQualityRule(Base):

    __tablename__ = "data_quality_rules"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    rule_name = Column(
        String(255),
        nullable=False
    )

    rule_type = Column(
        String(100),
        nullable=False
    )

    column_name = Column(
        String(255),
        nullable=True
    )

    threshold = Column(
        Float,
        nullable=True
    )

    severity = Column(
        String(50),
        default="MEDIUM"
    )

    enabled = Column(
        String(10),
        default="true"
    )


# =========================================================
# QUALITY ISSUE
# =========================================================

class QualityIssue(Base):

    __tablename__ = "quality_issues"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    batch_id = Column(
        Integer,
        ForeignKey("ingestion_batches.id"),
        nullable=True
    )

    issue_type = Column(
        String(100),
        nullable=False
    )

    column_name = Column(
        String(255),
        nullable=True
    )

    message = Column(
        Text,
        nullable=False
    )

    severity = Column(
        String(50),
        default="MEDIUM"
    )

    status = Column(
        String(50),
        default="OPEN"
    )

    detected_at = Column(
        DateTime,
        default=datetime.utcnow
    )


# =========================================================
# INCIDENT
# =========================================================

class Incident(Base):

    __tablename__ = "incidents"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    incident_type = Column(
        String(100),
        nullable=False
    )

    severity = Column(
        String(50),
        default="MEDIUM"
    )

    source_id = Column(
        Integer,
        nullable=True
    )

    pipeline_id = Column(
        Integer,
        nullable=True
    )

    root_cause = Column(
        Text,
        nullable=True
    )

    status = Column(
        String(50),
        default="OPEN"
    )

    detected_at = Column(
        DateTime,
        default=datetime.utcnow
    )

    resolved_at = Column(
        DateTime,
        nullable=True
    )


# =========================================================
# HEALING ACTION
# =========================================================

class HealingAction(Base):

    __tablename__ = "healing_actions"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    incident_id = Column(
        Integer,
        ForeignKey("incidents.id"),
        nullable=False
    )

    action_type = Column(
        String(100),
        nullable=False
    )

    description = Column(
        Text,
        nullable=True
    )

    confidence = Column(
        Float,
        nullable=True
    )

    status = Column(
        String(50),
        default="PENDING"
    )

    started_at = Column(
        DateTime,
        default=datetime.utcnow
    )

    completed_at = Column(
        DateTime,
        nullable=True
    )


# =========================================================
# DATA LINEAGE
# =========================================================

class DataLineage(Base):

    __tablename__ = "data_lineage"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    source_name = Column(
        String(255),
        nullable=False
    )

    source_column = Column(
        String(255),
        nullable=True
    )

    target_table = Column(
        String(255),
        nullable=False
    )

    target_column = Column(
        String(255),
        nullable=True
    )

    transformation = Column(
        Text,
        nullable=True
    )

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )