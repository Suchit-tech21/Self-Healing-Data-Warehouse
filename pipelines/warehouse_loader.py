import os
import sys
import hashlib
import json

# ---------------------------------------------------------
# PROJECT ROOT
# ---------------------------------------------------------

sys.path.insert(
    0,
    os.path.dirname(
        os.path.dirname(
            os.path.abspath(__file__)
        )
    )
)

# ---------------------------------------------------------
# IMPORTS
# ---------------------------------------------------------

from datetime import datetime

from backend.database import SessionLocal
from backend.models import WarehouseData


# ---------------------------------------------------------
# RECORD HASH
# ---------------------------------------------------------

def generate_record_hash(record):

    record_string = json.dumps(
        record,
        sort_keys=True,
        default=str
    )

    return hashlib.sha256(
        record_string.encode("utf-8")
    ).hexdigest()


# ---------------------------------------------------------
# LOAD DATA INTO WAREHOUSE
# ---------------------------------------------------------

def load_to_warehouse(
    df,
    source_id,
    batch_id
):

    db = SessionLocal()

    try:

        loaded_count = 0
        skipped_count = 0

        print("\n")
        print("=" * 60)
        print("             WAREHOUSE LOADING")
        print("=" * 60)

        for row_index, row in df.iterrows():

            # ---------------------------------------------
            # Convert dataframe row to dictionary
            # ---------------------------------------------

            record = row.to_dict()

            # Convert NaN to None
            for key, value in record.items():

                try:

                    if value != value:
                        record[key] = None

                except Exception:
                    pass

            # ---------------------------------------------
            # Generate unique record hash
            # ---------------------------------------------

            record_hash = generate_record_hash(
                record
            )

            # ---------------------------------------------
            # DUPLICATE PROTECTION
            # ---------------------------------------------

            existing_record = (
                db.query(WarehouseData)
                .filter(
                    WarehouseData.record_hash
                    == record_hash
                )
                .first()
            )

            if existing_record:

                skipped_count += 1

                continue

            # ---------------------------------------------
            # RECORD NAME
            # ---------------------------------------------

            if record.get("customer_name"):

                record_name = str(
                    record["customer_name"]
                )

            else:

                record_name = (
                    f"Record-{row_index}"
                )

            # ---------------------------------------------
            # VALUE
            # ---------------------------------------------

            if "price" in record:

                value = str(
                    record["price"]
                )

            else:

                value = None

            # ---------------------------------------------
            # CREATE WAREHOUSE RECORD
            # ---------------------------------------------

            warehouse_record = WarehouseData(

                source_id=source_id,

                ingestion_batch_id=batch_id,

                record_name=record_name,

                value=value,

                payload=record,

                record_hash=record_hash,

                status="VALID",

                created_at=datetime.utcnow()
            )

            db.add(
                warehouse_record
            )

            loaded_count += 1

        db.commit()

        # -------------------------------------------------
        # RESULT
        # -------------------------------------------------

        print(
            f"Records received : {len(df)}"
        )

        print(
            f"Records loaded   : {loaded_count}"
        )

        print(
            f"Records skipped  : {skipped_count}"
        )

        print(
            "Status           : SUCCESS"
        )

        print("=" * 60)

        return {
            "status": "SUCCESS",
            "received": len(df),
            "loaded": loaded_count,
            "skipped": skipped_count
        }

    except Exception as e:

        db.rollback()

        print("\n")
        print("=" * 60)
        print("✗ WAREHOUSE LOADING FAILED")
        print("=" * 60)

        print(
            f"Error: {e}"
        )

        raise

    finally:

        db.close()


# ---------------------------------------------------------
# TEST
# ---------------------------------------------------------

if __name__ == "__main__":

    import pandas as pd

    df = pd.read_csv(
        "data/sample_sales.csv"
    )

    result = load_to_warehouse(
        df=df,
        source_id=1,
        batch_id=1
    )

    print("\nResult:")
    print(result)