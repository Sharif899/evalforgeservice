"""Accounts, organisations, self service keys, usage and audit."""
from __future__ import annotations
import time
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from .. import quotas
from ..dbmodels import ApiKey, AuditEvent, KeyUsage, Membership, Organization, Result, Run, User, UserSession, ROLES
from ..security import hash_api_key
from ..services import accounts as acct
from .deps import get_db, require_session_user

router=APIRouter(tags=["accounts"])

class RegisterIn(BaseModel):
    email:str=Field(min_length=3,max_length=320); password:str=Field(min_length=10,max_length=200)
    display_name:str=Field(default="",max_length=200); org_name:str=Field(default="",max_length=200)
class LoginIn(BaseModel):
    email:str=Field(max_length=320); password:str=Field(max_length=200)
class OrgIn(BaseModel):
    name:str=Field(min_length=2,max_length=200)
class MemberIn(BaseModel):
    email:str=Field(max_length=320); role:str="member"
class RoleIn(BaseModel):
    role:str
class KeyIn(BaseModel):
    name:str=Field(default="api",min_length=1,max_length=200); org_id:int|None=None

def _cookie(resp,token,request):
    secure=request.url.scheme=="https"
    resp.set_cookie(acct.SESSION_COOKIE,token,max_age=acct.SESSION_DAYS*86400,httponly=True,samesite="lax",secure=secure,path="/")

@router.post("/auth/register",status_code=201)
def register(payload:RegisterIn,request:Request,response:Response,session:Session=Depends(get_db)):
    email=payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(422,"valid email required")
    if not acct.rate_limit_auth(session,f"register:{request.client.host if request.client else ''}"):
        raise HTTPException(429,"too many attempts, try later")
    if session.query(User).filter_by(email=email).first():
        raise HTTPException(409,"account already exists, sign in")
    user,org,key,plain=acct.register(session,email,payload.password,payload.display_name,payload.org_name)
    token=acct.create_session(session,user); _cookie(response,token,request)
    return {"user":user.as_dict(),"organization":org.as_dict(),"role":"owner",
            "api_key_once":plain,"note":"Save this API key now. It is shown once."}

@router.post("/auth/login")
def login(payload:LoginIn,request:Request,response:Response,session:Session=Depends(get_db)):
    email=payload.email.strip().lower()
    if not acct.rate_limit_auth(session,f"login:{email}"):
        raise HTTPException(429,"too many attempts, try later")
    user=session.query(User).filter_by(email=email).first()
    if user is None or not user.is_active or not acct.verify_password(payload.password,user.password_hash):
        raise HTTPException(401,"invalid email or password")
    user.last_login_at=time.time(); session.commit()
    token=acct.create_session(session,user); _cookie(response,token,request)
    return {"user":user.as_dict(),"organizations":acct.orgs_for_user(session,user.id)}

@router.post("/auth/logout")
def logout(response:Response,session:Session=Depends(get_db),evalforge_session:str|None=Cookie(default=None)):
    if evalforge_session:
        row=session.query(UserSession).filter_by(token_hash=hash_api_key(evalforge_session)).first()
        if row: row.revoked_at=time.time(); session.commit()
    response.delete_cookie(acct.SESSION_COOKIE,path="/")
    return {"ok":True}

@router.get("/auth/me")
def me(session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    user=session.get(User,user_id)
    return {"user":user.as_dict(),"organizations":acct.orgs_for_user(session,user_id)}

@router.post("/orgs",status_code=201)
def create_org(payload:OrgIn,session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    base=acct.slugify(payload.name); slug=base; n=2
    while session.query(Organization).filter_by(slug=slug).first(): slug=f"{base}{n}"; n+=1
    org=Organization(name=payload.name.strip(),slug=slug,plan="community",created_at=time.time())
    session.add(org); session.flush()
    session.add(Membership(org_id=org.id,user_id=user_id,role="owner",created_at=time.time()))
    acct.audit(session,"org.created",org.id,user_id,detail=org.name); session.commit()
    return {**org.as_dict(),"role":"owner"}

@router.get("/orgs")
def list_orgs(session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    return {"organizations":acct.orgs_for_user(session,user_id)}

@router.get("/orgs/{org_id}/members")
def members(org_id:int,session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    if acct.membership(session,org_id,user_id) is None: raise HTTPException(404,"organization not found")
    rows=(session.query(User,Membership).join(Membership,Membership.user_id==User.id)
          .filter(Membership.org_id==org_id).all())
    return {"members":[{**u.as_dict(),"role":m.role} for u,m in rows]}

@router.post("/orgs/{org_id}/members",status_code=201)
def add_member(org_id:int,payload:MemberIn,session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    if payload.role not in ROLES or payload.role=="owner": raise HTTPException(422,"role must be admin, member or viewer")
    if acct.require_role(session,org_id,user_id,"admin") is None: raise HTTPException(403,"admin role required")
    target=session.query(User).filter_by(email=payload.email.strip().lower()).first()
    if target is None: raise HTTPException(404,"that person must register first")
    if acct.membership(session,org_id,target.id): raise HTTPException(409,"already a member")
    session.add(Membership(org_id=org_id,user_id=target.id,role=payload.role,created_at=time.time()))
    acct.audit(session,"member.added",org_id,user_id,detail=f"{target.email} {payload.role}"); session.commit()
    return {**target.as_dict(),"role":payload.role}

@router.patch("/orgs/{org_id}/members/{member_user_id}")
def set_role(org_id:int,member_user_id:int,payload:RoleIn,session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    if payload.role not in ROLES: raise HTTPException(422,"unknown role")
    if acct.require_role(session,org_id,user_id,"owner") is None: raise HTTPException(403,"owner role required")
    m=acct.membership(session,org_id,member_user_id)
    if m is None: raise HTTPException(404,"member not found")
    if m.role=="owner" and payload.role!="owner":
        owners=session.query(Membership).filter_by(org_id=org_id,role="owner").count()
        if owners<=1: raise HTTPException(409,"an organization needs an owner")
    m.role=payload.role; acct.audit(session,"member.role",org_id,user_id,detail=f"user {member_user_id} {payload.role}"); session.commit()
    return {"user_id":member_user_id,"role":payload.role}

@router.get("/keys/me")
def my_keys(session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    rows=session.query(ApiKey).filter_by(user_id=user_id).order_by(ApiKey.id.desc()).all()
    return {"keys":[r.as_dict() for r in rows]}

@router.post("/keys/me",status_code=201)
def create_key(payload:KeyIn,session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    user=session.get(User,user_id); org=None
    if payload.org_id:
        if acct.require_role(session,payload.org_id,user_id,"member") is None: raise HTTPException(403,"member role required")
        org=session.get(Organization,payload.org_id)
    row,plain=acct.make_key(session,user,org,name=payload.name)
    acct.audit(session,"key.created",payload.org_id,user_id,detail=payload.name); session.commit()
    return {**row.as_dict(),"api_key_once":plain,"note":"Shown once. Store it securely."}

@router.delete("/keys/me/{key_id}")
def revoke_key(key_id:int,session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    row=session.query(ApiKey).filter_by(id=key_id,user_id=user_id).first()
    if row is None: raise HTTPException(404,"key not found")
    row.is_active=False; row.revoked_at=time.time()
    acct.audit(session,"key.revoked",row.org_id,user_id,detail=row.name); session.commit()
    return {"ok":True,"id":key_id}

@router.get("/orgs/{org_id}/audit")
def org_audit(org_id:int,limit:int=50,session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    if acct.require_role(session,org_id,user_id,"admin") is None: raise HTTPException(403,"admin role required")
    rows=(session.query(AuditEvent).filter_by(org_id=org_id).order_by(AuditEvent.id.desc())
          .limit(min(max(limit,1),200)).all())
    return {"events":[r.as_dict() for r in rows]}

@router.get("/dashboard/summary")
def dashboard_summary(session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    orgs=acct.orgs_for_user(session,user_id); org_ids=[o["id"] for o in orgs]
    runs=(session.query(Run).filter((Run.created_by_user_id==user_id)|(Run.org_id.in_(org_ids) if org_ids else False))
          .order_by(Run.created_at.desc()).limit(100).all())
    keys=session.query(ApiKey).filter_by(user_id=user_id,is_active=True).all()
    usage=[]
    for k in keys:
        today=quotas.key_tasks_today(session,k.id)
        usage.append({"key_id":k.id,"name":k.name,"daily_task_cap":k.daily_task_cap,
                      "tasks_submitted_today":today,"tasks_remaining_today":max(0,k.daily_task_cap-today)})
    history=[]
    for r in reversed(runs[:30]):
        results=session.query(Result).filter_by(run_id=r.id).all()
        mean=round(sum(x.combined for x in results)/len(results),3) if results else None
        history.append({"run_id":r.id,"model":r.model,"status":r.status,"gate":r.gate,
                        "created_at":r.created_at,"mean_combined":mean,
                        "pass_rate":round(sum(1 for x in results if x.passed)/len(results),3) if results else None})
    return {"user":session.get(User,user_id).as_dict(),"organizations":orgs,
            "runs":[r.as_dict() for r in runs[:50]],"history":history,"usage":usage,
            "billing_enabled":False}
