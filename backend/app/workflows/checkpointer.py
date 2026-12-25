from contextlib import contextmanager

from langgraph.checkpoint.sqlite import SqliteSaver


@contextmanager
def checkpoint_saver(settings):
    if settings.checkpoint_url:
        from langgraph.checkpoint.postgres import PostgresSaver

        url = settings.checkpoint_url
        for driver in ("psycopg", "psycopg2"):
            url = url.replace(f"postgresql+{driver}://", "postgresql://", 1)
        with PostgresSaver.from_conn_string(url) as saver:
            saver.setup()
            yield saver
    else:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        with SqliteSaver.from_conn_string(
            str(settings.data_dir / "checkpoints.db")
        ) as saver:
            saver.conn.execute("PRAGMA journal_mode=WAL")
            saver.setup()
            yield saver


def thread(thread_id):
    return {"configurable": {"thread_id": thread_id}}
