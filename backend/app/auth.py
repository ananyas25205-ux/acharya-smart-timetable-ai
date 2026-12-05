import hashlib
import hmac
import os
import secrets
import time

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from app.db import audit, engine, serialize_writes, tables

api=APIRouter(prefix="/auth")
hasher=PasswordHasher()
dummy=hasher.hash(secrets.token_urlsafe(32))
COOKIE="acharya_session"


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def verify(stored, password):
    try:
        return hasher.verify(stored,password)
    except VerificationError:
        return False


class Login(BaseModel):
    username:str=Field(min_length=1,max_length=80)
    password:str=Field(min_length=1,max_length=256)


class PasswordChange(BaseModel):
    current_password:str=Field(max_length=256)
    new_password:str=Field(min_length=12,max_length=256)


def identity(req:Request):
    s=tables()["sessions"]
    with engine.connect() as conn:
        row=conn.execute(select(s).where(s.c.digest==digest(req.cookies.get(COOKIE,"")),
                                          s.c.expires>int(time.time()))).mappings().first()
    if not row:
        raise HTTPException(401,"Sign in to continue.")
    if req.method not in ("GET","HEAD","OPTIONS") and not hmac.compare_digest(req.headers.get("x-csrf-token",""),row["csrf"]):
        raise HTTPException(403,"Refresh the page and retry.")
    return {"username":row["user_id"],"csrf":row["csrf"]}


@api.post("/login")
def login(data:Login,req:Request,res:Response):
    u,s,b=(tables()[n] for n in ("users","sessions","login_attempts"))
    now=int(time.time())
    with engine.begin() as conn:
        serialize_writes(conn)
        keys=[digest("user:"+data.username.casefold()),digest("ip:"+req.client.host)]
        conn.execute(b.delete().where(b.c.reset_at<=now))
        buckets=[conn.execute(select(b).where(b.c.bucket==key)).mappings().first() for key in keys]
        if any(row and row["count"]>=10 for row in buckets):
            raise HTTPException(429,"Too many sign-in attempts. Retry after 15 minutes.")
        stored=conn.scalar(select(u.c.password_hash).where(u.c.id==data.username))
        ok=verify(stored or dummy,data.password) and stored is not None
        if ok:
            token=secrets.token_urlsafe(40)
            csrf=secrets.token_urlsafe(32)
            conn.execute(s.delete().where(s.c.expires<=now))
            conn.execute(s.insert().values(digest=digest(token),user_id=data.username,csrf=csrf,expires=now+8*3600))
            conn.execute(b.delete().where(b.c.bucket==keys[0]))
            audit(conn,data.username,"sign-in")
        else:
            for key,row in zip(keys,buckets):
                if row:
                    conn.execute(b.update().where(b.c.bucket==key).values(count=b.c.count+1))
                else:
                    conn.execute(b.insert().values(bucket=key,count=1,reset_at=now+900))
    if not ok:
        raise HTTPException(401,"Incorrect username or password.")
    res.set_cookie(COOKIE,token,max_age=8*3600,httponly=True,secure=os.getenv("APP_ENV")=="production",samesite="lax",path="/")
    return {"username":data.username,"csrf":csrf}


@api.get("/me")
def me(user=Depends(identity)):
    return user


@api.post("/logout")
def logout(req:Request,res:Response,user=Depends(identity)):
    s=tables()["sessions"]
    with engine.begin() as conn:
        conn.execute(s.delete().where(s.c.digest==digest(req.cookies[COOKIE])))
        audit(conn,user["username"],"sign-out")
    res.delete_cookie(COOKIE,path="/")
    return {"ok":True}


@api.post("/change-password")
def change(data:PasswordChange,res:Response,user=Depends(identity)):
    u,s=tables()["users"],tables()["sessions"]
    with engine.begin() as conn:
        serialize_writes(conn)
        if not verify(conn.scalar(select(u.c.password_hash).where(u.c.id==user["username"])),data.current_password):
            raise HTTPException(403,"Current password is incorrect.")
        conn.execute(u.update().where(u.c.id==user["username"]).values(password_hash=hasher.hash(data.new_password)))
        conn.execute(s.delete().where(s.c.user_id==user["username"]))
        audit(conn,user["username"],"password changed")
    res.delete_cookie(COOKIE,path="/")
    return {"ok":True}
