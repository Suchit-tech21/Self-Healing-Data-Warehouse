import os
import sys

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

from sqlalchemy import text

from backend.database import engine


# ---------------------------------------------------------
# UPDATE WAREHOUSE TABLE
# ---------------------------------------------------------

def update_warehouse_schema():

    print("\n")
    print("=" * 65)
    print("        WAREHOUSE DATABASE SCHEMA UPDATE")
    print("=" * 65)

    try:

        with engine.begin() as connection:

            # -------------------------------------------------
            # 1. ingestion_batch_id
            # -------------------------------------------------

            result = connection.execute(
                text("""
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_name = 'warehouse_data'
                    AND column_name = 'ingestion_batch_id'
                """)
            )

            if result.fetchone() is None:

                connection.execute(
                    text("""
                        ALTER TABLE warehouse_data
                        ADD COLUMN ingestion_batch_id INTEGER
                    """)
                )

                print(
                    "[ADDED] ingestion_batch_id"
                )

            else:

                print(
                    "[EXISTS] ingestion_batch_id"
                )

            # -------------------------------------------------
            # 2. payload
            # -------------------------------------------------

            result = connection.execute(
                text("""
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_name = 'warehouse_data'
                    AND column_name = 'payload'
                """)
            )

            if result.fetchone() is None:

                connection.execute(
                    text("""
                        ALTER TABLE warehouse_data
                        ADD COLUMN payload JSON
                    """)
                )

                print(
                    "[ADDED] payload"
                )

            else:

                print(
                    "[EXISTS] payload"
                )

            # -------------------------------------------------
            # 3. record_hash
            # -------------------------------------------------

            result = connection.execute(
                text("""
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_name = 'warehouse_data'
                    AND column_name = 'record_hash'
                """)
            )

            if result.fetchone() is None:

                connection.execute(
                    text("""
                        ALTER TABLE warehouse_data
                        ADD COLUMN record_hash VARCHAR(128)
                    """)
                )

                print(
                    "[ADDED] record_hash"
                )

            else:

                print(
                    "[EXISTS] record_hash"
                )

            # -------------------------------------------------
            # 4. status
            # -------------------------------------------------

            result = connection.execute(
                text("""
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_name = 'warehouse_data'
                    AND column_name = 'status'
                """)
            )

            if result.fetchone() is None:

                connection.execute(
                    text("""
                        ALTER TABLE warehouse_data
                        ADD COLUMN status VARCHAR(50)
                        DEFAULT 'VALID'
                    """)
                )

                print(
                    "[ADDED] status"
                )

            else:

                print(
                    "[EXISTS] status"
                )

            # -------------------------------------------------
            # 5. created_at
            # -------------------------------------------------

            result = connection.execute(
                text("""
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_name = 'warehouse_data'
                    AND column_name = 'created_at'
                """)
            )

            if result.fetchone() is None:

                connection.execute(
                    text("""
                        ALTER TABLE warehouse_data
                        ADD COLUMN created_at TIMESTAMP
                        DEFAULT CURRENT_TIMESTAMP
                    """)
                )

                print(
                    "[ADDED] created_at"
                )

            else:

                print(
                    "[EXISTS] created_at"
                )

        print("\n")
        print("=" * 65)
        print("✓ WAREHOUSE SCHEMA UPDATE COMPLETED")
        print("=" * 65)

    except Exception as e:

        print("\n")
        print("=" * 65)
        print("✗ SCHEMA UPDATE FAILED")
        print("=" * 65)

        print(
            f"Error: {e}"
        )

        raise


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

if __name__ == "__main__":

    update_warehouse_schema()