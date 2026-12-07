from logging.config import fileConfig
import os
import sys

from dotenv import load_dotenv

from sqlalchemy import engine_from_config
from sqlalchemy import pool

from alembic import context


# ============================================================
# PROJECT ROOT PATH
# ============================================================

BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.abspath(__file__)
    )
)

if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)


# ============================================================
# LOAD .ENV
# ============================================================

load_dotenv(
    os.path.join(
        BASE_DIR,
        ".env"
    )
)


# ============================================================
# IMPORT DATABASE MODELS
# ============================================================

from backend.database import Base

# Import models so SQLAlchemy registers them
# inside Base.metadata
from backend.database import DataSource
from backend.database import WarehouseData


# ============================================================
# ALEMBIC CONFIGURATION
# ============================================================

config = context.config


# ============================================================
# LOGGING
# ============================================================

if config.config_file_name is not None:
    fileConfig(
        config.config_file_name
    )


# ============================================================
# SQLALCHEMY METADATA
# ============================================================

target_metadata = Base.metadata


# ============================================================
# DATABASE URL
# ============================================================

database_url = os.getenv(
    "DATABASE_URL"
)

if not database_url:
    raise RuntimeError(
        "DATABASE_URL is not set in the .env file"
    )


# ============================================================
# CONFIGURE ALEMBIC DATABASE URL
# ============================================================

# ConfigParser uses % for interpolation.
# Therefore % must be escaped as %%.
config.set_main_option(
    "sqlalchemy.url",
    database_url.replace("%", "%%")
)


# ============================================================
# OFFLINE MIGRATIONS
# ============================================================

def run_migrations_offline() -> None:

    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={
            "paramstyle": "named"
        },
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():

        context.run_migrations()


# ============================================================
# ONLINE MIGRATIONS
# ============================================================

def run_migrations_online() -> None:

    connectable = engine_from_config(
        config.get_section(
            config.config_ini_section,
            {}
        ),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():

            context.run_migrations()


# ============================================================
# RUN MIGRATIONS
# ============================================================

if context.is_offline_mode():

    run_migrations_offline()

else:

    run_migrations_online()