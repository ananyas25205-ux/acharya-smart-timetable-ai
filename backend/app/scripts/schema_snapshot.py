"""Export the migrated schema and generate SQL inserts from the fictional fixture only."""
import subprocess
from psycopg import sql
from psycopg.types.json import Jsonb
from app.db import ROOT,CATALOG,engine
from app.backups import binary,environment
from app.scripts.seed_demo import dataset

if __name__=="__main__":
    dest=ROOT/"database"
    dest.mkdir(exist_ok=True)
    subprocess.run([binary("pg_dump"),"--schema-only","--no-owner","--no-acl","--file",str(dest/"schema.sql")],env=environment(),check=True)
    lines=["-- Synthetic academic data. Use on a fresh migrated database.","BEGIN;"]
    with engine.connect() as c:
        conn=c.connection.driver_connection
        for resource,records in dataset().items():
            for r in records:
                row=[Jsonb(v) if isinstance(v,list) else v for v in r.values()]
                query=sql.SQL("INSERT INTO {} ({}) VALUES ({});").format(sql.Identifier(CATALOG[resource]["table"]),
                    sql.SQL(", ").join(map(sql.Identifier,r)),sql.SQL(", ").join(map(sql.Literal,row)))
                lines.append(query.as_string(conn))
    (dest/"seed_demo_data.sql").write_text("\n".join(lines+["COMMIT;",""]),encoding="utf-8")
