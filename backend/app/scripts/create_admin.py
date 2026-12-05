import getpass
import re
from app.auth import hasher
from app.db import engine,tables,audit


def create(username,password):
    if not re.fullmatch(r"[\w.@-]{1,80}",username) or not 12<=len(password)<=256:
        raise ValueError("Use a username of 1–80 characters and a password of 12–256 characters.")
    with engine.begin() as conn:
        conn.execute(tables()["users"].insert().values(id=username,password_hash=hasher.hash(password),role="admin"))
        audit(conn,username,"administrator created")


if __name__=="__main__":
    name=input("Administrator username or email: ").strip()
    password=getpass.getpass("New password: ")
    if password!=getpass.getpass("Confirm new password: "):
        raise SystemExit("Passwords differ.")
    create(name,password)
    print("Administrator created.")
