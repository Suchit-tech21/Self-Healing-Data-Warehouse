import os
import hashlib
import pandas as pd
from datetime import datetime


from backend.database import SessionLocal
from backend.models import DataSource, IngestionBatch


def calculate_file_hash(file_path):
    """Generate SHA256 hash for the input file."""
    sha256 = hashlib.sha256()

    with open(file_path, "rb") as f:
        while chunk := f.read(8192):
            sha256.update(chunk)

    return sha256.hexdigest()


def ingest_csv(file_path, source_name="CSV Source"):
    """
    Read CSV and create an ingestion batch.
    """

    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    df = pd.read_csv(file_path)

    file_hash = calculate_file_hash(file_path)

    db = SessionLocal()

    try:
        # Find existing source
        source = (
            db.query(DataSource)
            .filter(DataSource.name == source_name)
            .first()
        )

        # Create source if it doesn't exist
        if not source:
            source = DataSource(
                name=source_name,
                source_type="CSV",
                status="active",
                last_sync=datetime.utcnow()
            )

            db.add(source)
            db.commit()
            db.refresh(source)

        # Create ingestion batch
        batch = IngestionBatch(
            source_id=source.id,
            file_name=os.path.basename(file_path),
            file_hash=file_hash,
            record_count=len(df),
            status="INGESTED",
            started_at=datetime.utcnow(),
            completed_at=datetime.utcnow()
        )

        db.add(batch)
        db.commit()
        db.refresh(batch)

        print("\n===================================")
        print("       DATA INGESTION SUCCESS")
        print("===================================")
        print(f"Source       : {source.name}")
        print(f"File         : {file_path}")
        print(f"Records      : {len(df)}")
        print(f"Batch ID     : {batch.id}")
        print(f"File Hash    : {file_hash}")
        print("Status       : INGESTED")
        print("===================================\n")

        return df, batch.id

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":

    df, batch_id = ingest_csv(
        "data/sample_sales.csv"
    )

    print(df.head())