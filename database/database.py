import os
from datetime import datetime

from dotenv import load_dotenv

from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    DateTime,
    text
)

from sqlalchemy.orm import declarative_base, sessionmaker


# =========================================================
# LOAD ENVIRONMENT VARIABLES
# =========================================================

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is not set in .env")


# =========================================================
# SQLALCHEMY BASE
# =========================================================

Base = declarative_base()


# =========================================================
# CREATE DATABASE ENGINE
# =========================================================

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True
)


# =========================================================
# DATABASE SESSION
# =========================================================

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


# =========================================================
# DATABASE CONNECTION TEST
# =========================================================

def test_database_connection():

    try:

        with engine.connect() as connection:

            connection.execute(text("SELECT 1"))

        print("Database connection successful.")

        return True

    except Exception as e:

        print(f"Database connection failed: {e}")

        return False


# =========================================================
# WAREHOUSE DATA TABLE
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
        nullable=False
    )

    record_name = Column(
        String(100),
        nullable=False
    )

    value = Column(
        String(255),
        nullable=True
    )

    status = Column(
        String(30),
        default="valid"
    )

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )