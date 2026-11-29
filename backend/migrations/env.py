"""Alembic environment. The URL and connection come from the application, never from a checked-in ini file."""
from alembic import context

from app import models  # noqa: F401  (register all tables)
from app.db.session import Base, get_engine


def _run(connection) -> None:  # noqa: ANN001
    context.configure(connection=connection, target_metadata=Base.metadata,
                      render_as_batch=connection.dialect.name == "sqlite")
    with context.begin_transaction():
        context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is not None:
    _run(connection)
else:
    with get_engine().connect() as conn:
        _run(conn)
        conn.commit()
