"""Run pending knowledge indexing jobs on a PostgreSQL/pgvector backend."""

import argparse
import time

from app.db import SessionLocal, engine
from app.services.mas.rag_index_worker import process_one
from app.services.mas.rag_rebuild import process_rebuild


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="Process at most one job and exit")
    args = parser.parse_args()
    if engine.dialect.name != "postgresql":
        raise RuntimeError("Knowledge indexing worker requires PostgreSQL")
    while True:
        with SessionLocal() as db:
            job_id = process_one(db) or process_rebuild(db)
        if args.once:
            print(job_id or "No queued job")
            return
        if job_id is None:
            time.sleep(2)


if __name__ == "__main__":
    main()
