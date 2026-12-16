"""Apply migrations and copy all local PostgreSQL data into a cloud PostgreSQL (Supabase) database."""
import os
import subprocess
import sys
from pathlib import Path
from sqlalchemy import MetaData, create_engine, select, text
from app.db import _normalize_db_url, engine as local_engine


def main():
    raw_target = sys.argv[1] if len(sys.argv) > 1 else os.getenv("TARGET_DATABASE_URL", "")
    target_url = _normalize_db_url(raw_target.strip())
    if not target_url:
        raise SystemExit('Usage: python -m app.scripts.migrate_local_to_cloud "<SUPABASE_POSTGRES_URL>"')

    backend_dir = Path(__file__).resolve().parents[2]
    env = os.environ | {"DATABASE_URL": target_url}
    print("Applying Alembic migrations to cloud database...")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend_dir, env=env, check=True)

    target_engine = create_engine(target_url, pool_pre_ping=True)
    with target_engine.connect() as tc:
        rev = tc.scalar(text("SELECT version_num FROM alembic_version"))
        print(f"Cloud database migration version: {rev}")

    src_meta = MetaData()
    src_meta.reflect(bind=local_engine)
    dst_meta = MetaData()
    dst_meta.reflect(bind=target_engine)

    skip = {"alembic_version"}
    ordered_names = [t.name for t in src_meta.sorted_tables if t.name not in skip and t.name in dst_meta.tables]

    with local_engine.connect() as sc, target_engine.begin() as dc:
        for name in reversed(ordered_names):
            dc.execute(dst_meta.tables[name].delete())
        for name in ordered_names:
            rows = [dict(r) for r in sc.execute(select(src_meta.tables[name])).mappings()]
            if rows:
                dc.execute(dst_meta.tables[name].insert(), rows)
            print(f"Copied {len(rows):4d} row(s) -> {name}")
        for name in ordered_names:
            for col in dst_meta.tables[name].columns:
                seq = dc.scalar(text("SELECT pg_get_serial_sequence(:t, :c)"), {"t": name, "c": col.name})
                if seq:
                    dc.execute(text(f'SELECT setval(:seq, COALESCE((SELECT MAX("{col.name}") FROM "{name}"), 1))'), {"seq": seq})
    print("Cloud database sync complete.")


if __name__ == "__main__":
    main()
