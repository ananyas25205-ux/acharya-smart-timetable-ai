"""Restore only into a separate empty database, preserving the live service."""
import argparse
from pathlib import Path
import subprocess
from sqlalchemy import create_engine,text
from app.db import engine
from app.backups import checksum,environment,binary


def restore(archive,target):
    if target==engine.url.database or target in ("postgres","template0","template1"):
        raise ValueError("Choose a separate, empty target database.")
    if checksum(archive)!=archive.with_suffix(".sha256").read_text(encoding="ascii").strip():
        raise ValueError("Backup checksum mismatch.")
    dest=create_engine(engine.url.set(database=target))
    with dest.connect() as conn:
        exists=conn.scalar(text("select count(*) from pg_class c join pg_namespace n on c.relnamespace=n.oid where n.nspname not like 'pg_%' and n.nspname!='information_schema' and c.relkind in ('r','v','m','S','p')"))
        if exists:
            raise ValueError("The target database contains existing objects.")
    dest.dispose()
    subprocess.run([binary("pg_restore"),"--exit-on-error","--single-transaction","--no-owner","--no-privileges","--dbname",target,str(archive)],
                   env=environment(target),check=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("archive",type=Path)
    parser.add_argument("target_database")
    args=parser.parse_args()
    restore(args.archive,args.target_database)
