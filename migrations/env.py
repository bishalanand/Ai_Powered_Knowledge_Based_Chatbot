
from logging.config import fileConfig

from alembic import context

from src.database.connection import engine
from src.database.base import Base
from src.database import models  # Registers all database models
from src.core.logging_config import get_logger


logger = get_logger(__name__)

config = context.config

# Import model metadata for autogeneration
target_metadata = Base.metadata


def run_migrations_offline():

    url = engine.url.render_as_string(hide_password=False)

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():

    try:
        logger.info("Starting database migration")

        with engine.connect() as connection:

            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
            )

            with context.begin_transaction():
                context.run_migrations()

        logger.info("Database migration completed successfully")

    except Exception:
        logger.exception("Database migration failed")
        raise


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
