import argparse
import getpass
import re
from app.auth import hasher
from app.db import engine,tables,audit


def create(username,password,role="admin",full_name=None,email=None,faculty_id=None):
    if not re.fullmatch(r"[\w.@-]{1,80}",username) or not 12<=len(password)<=256:
        raise ValueError("Use a username of 1–80 characters and a password of 12–256 characters.")
    if role not in ("admin","hod","faculty"):
        raise ValueError("Role must be admin, hod, or faculty.")
    with engine.begin() as conn:
        conn.execute(tables()["users"].insert().values(
            id=username,password_hash=hasher.hash(password),role=role,
            full_name=full_name,email=email,faculty_id=faculty_id,status="Active"))
        audit(conn,username,f"{role} account created")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--role",choices=["admin","hod","faculty"],default="admin")
    parser.add_argument("--username")
    parser.add_argument("--name")
    parser.add_argument("--email")
    parser.add_argument("--faculty-id")
    args=parser.parse_args()
    name=(args.username or input(f"{args.role.upper()} username or email: ")).strip()
    password=getpass.getpass("New password: ")
    if password!=getpass.getpass("Confirm new password: "):
        raise SystemExit("Passwords differ.")
    create(name,password,args.role,args.name,args.email,args.faculty_id)
    print(f"Created {args.role} account.")
