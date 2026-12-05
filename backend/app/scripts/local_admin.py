"""Create a random development-only administrator and private local credential file."""
import os
import secrets
from app.db import ROOT,engine,tables
from app.scripts.create_admin import create
from sqlalchemy import select

if __name__=="__main__":
    if os.getenv("APP_ENV")!="development" or os.getenv("POSTGRES_HOST")!="127.0.0.1":
        raise SystemExit("This command requires a loopback development database.")
    path=ROOT/".runtime"/"local-admin.txt"
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        raise SystemExit("Local credentials already exist.")
    password=secrets.token_urlsafe(24)
    create("local-admin",password)
    with path.open("x",encoding="utf-8") as f:
        f.write("local-admin\n"+password+"\n")
    print("Created local administrator. Credentials are in the ignored .runtime/local-admin.txt.")
