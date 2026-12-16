import hashlib
import hmac
import os
import re
import secrets
import time
from typing import Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from app.db import audit, engine, serialize_writes, tables

api=APIRouter(prefix="/auth")
users_api=APIRouter(prefix="/users")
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


class UserCreate(BaseModel):
    username:str=Field(min_length=2,max_length=80)
    password:str=Field(min_length=12,max_length=256)
    role:Literal["admin","hod","faculty"]="hod"
    full_name:str|None=Field(None,max_length=160)
    email:str|None=Field(None,max_length=320)
    faculty_id:str|None=Field(None,max_length=80)


class UserUpdate(BaseModel):
    role:Literal["admin","hod","faculty"]|None=None
    full_name:str|None=Field(None,max_length=160)
    email:str|None=Field(None,max_length=320)
    faculty_id:str|None=Field(None,max_length=80)
    status:Literal["Active","Archived"]|None=None
    password:str|None=Field(None,min_length=12,max_length=256)


def identity(req:Request):
    s=tables()["sessions"]
    u=tables()["users"]
    with engine.connect() as conn:
        row=conn.execute(select(s).where(s.c.digest==digest(req.cookies.get(COOKIE,"")),
                                          s.c.expires>int(time.time()))).mappings().first()
        urow=conn.execute(select(u.c.id,u.c.role,u.c.full_name,u.c.email,u.c.faculty_id,u.c.status).where(u.c.id==row["user_id"])).mappings().first() if row else None
    if not row or not urow or urow["status"]!="Active":
        raise HTTPException(401,"Sign in to continue.")
    if req.method not in ("GET","HEAD","OPTIONS") and not hmac.compare_digest(req.headers.get("x-csrf-token",""),row["csrf"]):
        raise HTTPException(403,"Refresh the page and retry.")
    return {"username":row["user_id"],"csrf":row["csrf"],"role":urow["role"],"full_name":urow["full_name"],"email":urow["email"],"faculty_id":urow["faculty_id"]}


def require_roles(*roles):
    def check(user=Depends(identity)):
        if user["role"] not in roles:
            raise HTTPException(403,"You do not have permission to perform this action.")
        return user
    return check


@api.post("/login")
def login(data:Login,req:Request,res:Response):
    u,s,b=(tables()[n] for n in ("users","sessions","login_attempts"))
    now=int(time.time())
    with engine.begin() as conn:
        serialize_writes(conn)
        client_ip=(req.headers.get("x-forwarded-for","").split(",")[0].strip() or (req.client.host if req.client else "unknown"))
        keys=[digest("user:"+data.username.casefold()),digest("ip:"+client_ip)]
        conn.execute(b.delete().where(b.c.reset_at<=now))
        buckets=[conn.execute(select(b).where(b.c.bucket==key)).mappings().first() for key in keys]
        if any(row and row["count"]>=10 for row in buckets):
            raise HTTPException(429,"Too many sign-in attempts. Retry after 15 minutes.")
        urow=conn.execute(select(u).where(u.c.id==data.username)).mappings().first()
        stored=urow["password_hash"] if urow and urow["status"]=="Active" else None
        ok=verify(stored or dummy,data.password) and stored is not None
        if ok:
            token=secrets.token_urlsafe(40)
            csrf=secrets.token_urlsafe(32)
            conn.execute(s.delete().where(s.c.expires<=now))
            conn.execute(s.insert().values(digest=digest(token),user_id=data.username,csrf=csrf,expires=now+8*3600))
            conn.execute(b.delete().where(b.c.bucket==keys[0]))
            audit(conn,data.username,"sign-in",urow["role"])
        else:
            for key,row in zip(keys,buckets):
                if row:
                    conn.execute(b.update().where(b.c.bucket==key).values(count=b.c.count+1))
                else:
                    conn.execute(b.insert().values(bucket=key,count=1,reset_at=now+900))
    if not ok:
        raise HTTPException(401,"Incorrect username or password.")
    is_https=req.url.scheme=="https" or req.headers.get("x-forwarded-proto")=="https"
    res.set_cookie(COOKIE,token,max_age=8*3600,httponly=True,secure=(os.getenv("APP_ENV")=="production" or is_https),samesite="lax",path="/")
    return {"username":data.username,"csrf":csrf,"role":urow["role"],"full_name":urow["full_name"],"email":urow["email"],"faculty_id":urow["faculty_id"]}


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


@users_api.get("")
def list_users(user=Depends(require_roles("admin"))):
    u=tables()["users"]
    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(select(u.c.id,u.c.role,u.c.full_name,u.c.email,u.c.faculty_id,u.c.status).order_by(u.c.role,u.c.id)).mappings()]


@users_api.post("",status_code=201)
def create_user(data:UserCreate,user=Depends(require_roles("admin"))):
    if not re.fullmatch(r"[\w.@-]{2,80}",data.username):
        raise ValueError("Username must use letters, digits, dots, @, hyphens, or underscores.")
    if data.role=="faculty" and not data.faculty_id:
        raise ValueError("Select a faculty record for a teacher login.")
    u=tables()["users"]
    with engine.begin() as conn:
        serialize_writes(conn)
        if data.faculty_id:
            f=tables()["faculty"]
            if not conn.scalar(select(f.c.faculty_id).where(f.c.faculty_id==data.faculty_id)):
                raise ValueError("Unknown faculty_id.")
        conn.execute(u.insert().values(
            id=data.username,
            password_hash=hasher.hash(data.password),
            role=data.role,
            full_name=data.full_name,
            email=data.email,
            faculty_id=data.faculty_id or None,
            status="Active",
        ))
        audit(conn,user["username"],"created user",f"{data.username} ({data.role})")
    return {"id":data.username,"role":data.role,"full_name":data.full_name,"email":data.email,"faculty_id":data.faculty_id,"status":"Active"}


@users_api.patch("/{username}")
def update_user(username:str,data:UserUpdate,user=Depends(require_roles("admin"))):
    u,s=tables()["users"],tables()["sessions"]
    values=data.model_dump(exclude_none=True)
    if "password" in values:
        values["password_hash"]=hasher.hash(values.pop("password"))
    with engine.begin() as conn:
        serialize_writes(conn)
        if not conn.scalar(select(u.c.id).where(u.c.id==username)):
            raise HTTPException(404,"User not found.")
        if username==user["username"] and values.get("status")=="Archived":
            raise ValueError("You cannot archive your own active account.")
        if values:
            conn.execute(u.update().where(u.c.id==username).values(**values))
            if "password_hash" in values or values.get("status")=="Archived":
                conn.execute(s.delete().where(s.c.user_id==username))
            audit(conn,user["username"],"updated user",username)
    return {"ok":True}
