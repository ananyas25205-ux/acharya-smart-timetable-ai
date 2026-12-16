import hashlib
import os
from pathlib import Path
import shutil
import subprocess
from datetime import datetime,timezone,timedelta
from fastapi import APIRouter,Depends,HTTPException
from app.db import engine,audit,ROOT,identifier
from app.auth import require_roles

api=APIRouter(prefix="/backups",dependencies=[Depends(require_roles("admin"))])


def binary(name):
    found=shutil.which(name)
    local=ROOT/".runtime"/"pg-client"/(name+".exe")
    return found or (str(local) if local.is_file() else None)


def folder():
    return Path(os.getenv("BACKUP_DIR","/var/backups/acharya")).resolve()


def environment(target=None):
    url=engine.url
    return os.environ|{"PGHOST":url.host or "localhost","PGPORT":str(url.port or 5432),"PGDATABASE":target or url.database,
                       "PGUSER":url.username or "","PGPASSWORD":url.password or ""}


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def create_backup(dest):
    dest.mkdir(mode=0o700,parents=True,exist_ok=True)
    final=dest/("acharya-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+identifier()[:8]+".dump")
    temp=final.with_suffix(".partial")
    if not binary("pg_dump") or not binary("pg_restore"):
        raise ValueError("Install PostgreSQL client tools matching the database major version.")
    try:
        subprocess.run([binary("pg_dump"),"--format=custom","--no-owner","--file",str(temp)],env=environment(),check=True,timeout=1800)
        subprocess.run([binary("pg_restore"),"--list",str(temp)],stdout=subprocess.DEVNULL,check=True,timeout=120)
        digest=checksum(temp)
        temp.replace(final)
        final.with_suffix(".sha256").write_text(digest,encoding="ascii")
    finally:
        temp.unlink(missing_ok=True)
    retention=int(os.getenv("BACKUP_RETENTION_DAYS","30"))
    if retention>0:
        cutoff=(datetime.now(timezone.utc)-timedelta(days=retention)).timestamp()
        for old in dest.glob("acharya-*.dump"):
            if old.is_file() and old.stat().st_mtime<cutoff:
                old.unlink()
                old.with_suffix(".sha256").unlink(missing_ok=True)
    return {"name":final.name,"bytes":final.stat().st_size,"sha256":digest}


@api.get("")
def list_backups():
    enabled=os.getenv("BACKUP_ENABLED","false").lower()=="true"
    return {"enabled":enabled,"files":[{"name":p.name,"bytes":p.stat().st_size} for p in sorted(folder().glob("acharya-*.dump"),reverse=True)] if enabled else []}


@api.post("")
def backup(user=Depends(require_roles("admin"))):
    if os.getenv("BACKUP_ENABLED","false").lower()!="true":
        raise HTTPException(409,"Configure a private backup directory and enable backups on the server.")
    record=create_backup(folder())
    with engine.begin() as c:
        audit(c,user["username"],"database backup",record["name"])
    return record


if __name__=="__main__":
    print(create_backup(folder())["name"])
