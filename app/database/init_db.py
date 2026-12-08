from sqlalchemy import text

from app.database.connection import engine
from app.database.base import Base

from app.models.user import User
from app.models.dataset_request import DatasetRequest
from app.models.schema_field import SchemaField
from app.models.dataset import Dataset
from app.models.dataset_access import DatasetAccess
from app.models.contribution import Contribution
from app.models.contribution_validation import ContributionValidation
from app.models.entry_decision import EntryDecision


def init_db():
    Base.metadata.create_all(bind=engine)

    # Columns added after a table first existed. ADD COLUMN IF NOT EXISTS
    # is safe to run on every start and never changes existing data.
    with engine.begin() as connection:
        connection.execute(text(
            "ALTER TABLE dataset_requests "
            "ADD COLUMN IF NOT EXISTS category VARCHAR(50)"
        ))