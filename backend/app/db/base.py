from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


def database(settings):
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    url = settings.database_url or f"sqlite:///{settings.data_dir / 'ledger.db'}"
    sqlite = url.startswith("sqlite")
    pool = (
        {"poolclass": StaticPool}
        if sqlite and (url.endswith((":memory:", "://")))
        else {}
    )
    engine = create_engine(
        url.replace("postgresql://", "postgresql+psycopg://", 1),
        pool_pre_ping=True,
        **pool,
        connect_args={"check_same_thread": False, "timeout": 20} if sqlite else {},
    )
    if sqlite:

        @event.listens_for(engine, "connect")
        def configure(conn, _):
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    return engine, sessionmaker(engine, expire_on_commit=False)
