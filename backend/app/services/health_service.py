from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.logging import logger


def check_database_connection(db: Session) -> bool:
    """Execute a lightweight SELECT 1 probe against the configured database."""
    try:
        db.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError as exc:
        logger.warning("Database health probe failed: %s", exc)
        return False
