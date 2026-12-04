from logging.config import fileConfig
from alembic import context
from app.config import settings
from app.database import Base, engine
from app import models

config = context.config
# Keep loggers created before migrations (tests run Alembic in-process;
# the default silenced app.simulator executor errors).
fileConfig(config.config_file_name, disable_existing_loggers=False)
target_metadata = Base.metadata

if context.is_offline_mode():
    context.configure(
        url=settings.database_url, target_metadata=target_metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            render_as_batch=engine.dialect.name == "sqlite",
        )
        with context.begin_transaction():
            context.run_migrations()
