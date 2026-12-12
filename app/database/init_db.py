import logging

from sqlalchemy import inspect, text

from app.database.connection import engine
from app.database.base import Base

# Import every model so Base.metadata knows about all tables.
from app.models.user import User  # noqa: F401
from app.models.dataset_request import DatasetRequest  # noqa: F401
from app.models.schema_field import SchemaField  # noqa: F401
from app.models.dataset import Dataset  # noqa: F401
from app.models.dataset_access import DatasetAccess  # noqa: F401
from app.models.contribution import Contribution  # noqa: F401


logger = logging.getLogger(__name__)


def _add_missing_columns():
    """
    Lightweight, idempotent schema upgrade.

    `create_all` creates missing tables but never adds new columns to tables
    that already exist. Teammates who already have a local database would
    otherwise hit "column does not exist" errors after pulling new code, so
    any column that is declared on a model but missing in the database is
    added here. New columns are always nullable, so this is safe to run on
    every startup.
    """
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    with engine.begin() as connection:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue

            existing_columns = {
                column["name"]
                for column in inspector.get_columns(table.name)
            }

            for column in table.columns:
                if column.name in existing_columns:
                    continue

                column_type = column.type.compile(dialect=engine.dialect)

                logger.info(
                    "Adding missing column %s.%s", table.name, column.name
                )

                connection.execute(text(
                    f'ALTER TABLE {table.name} '
                    f'ADD COLUMN {column.name} {column_type}'
                ))

        # Backfill dataset owners for rows created before owner_id existed.
        connection.execute(text(
            "UPDATE datasets SET owner_id = ("
            "  SELECT user_id FROM dataset_requests"
            "  WHERE dataset_requests.id = datasets.request_id"
            ") "
            "WHERE owner_id IS NULL AND request_id IS NOT NULL"
        ))


def init_db():
    Base.metadata.create_all(bind=engine)
    _add_missing_columns()
