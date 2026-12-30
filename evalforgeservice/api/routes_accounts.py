"""Accounts, organisations, self service keys, usage and audit."""
from __future__ import annotations
import secrets,time
from fastapi import APIRouter, Body, Cookie, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from .. import quotas
from ..dbmodels import ApiKey, AuditEvent, KeyUsage, Membership, Organization, OrganizationInvite, Result, Run, User, UserSession, WebhookDelivery, WebhookEndpoint, ROLES
from ..security import hash_api_key
from ..services import accounts as acct
from .deps import AppState,get_db,get_state,reject_cross_site_session_mutation,require_session_user
from ..services.mail import send_email
from ..services.webhooks import EVENTS,deliver_due,validate_webhook_url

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
class TokenIn(BaseModel):
    token:str=Field(min_length=10,max_length=300)
class EmailIn(BaseModel):
    email:str=Field(max_length=320)
class ResetIn(BaseModel):
    token:str=Field(min_length=10,max_length=300); password:str=Field(min_length=10,max_length=200)
class InviteIn(BaseModel):
    email:str=Field(max_length=320); role:str="member"
class InviteAcceptIn(BaseModel):
    # Optional: the dashboard carries the token in an httpOnly cookie
    # so it survives registration, verification and sign in without
    # ever being readable by page script. API callers may still post it.
    token:str|None=Field(default=None,min_length=10,max_length=300)
class WebhookIn(BaseModel):
    url:str=Field(max_length=1000); events:list[str]=Field(default_factory=lambda:["run.finished","run.failed","run.interrupted"])
class KeyIn(BaseModel):
    name:str=Field(default="api",min_length=1,max_length=200); org_id:int|None=None

def _cookie(resp,token,request):
    host=(request.url.hostname or "").lower()
    secure=(request.url.scheme=="https"
            or request.headers.get("x-forwarded-proto")=="https"
            or host not in ("localhost","127.0.0.1","testserver"))
    resp.set_cookie(acct.SESSION_COOKIE,token,max_age=acct.SESSION_DAYS*86400,httponly=True,samesite="lax",secure=secure,path="/")

@router.post("/auth/register",status_code=201)
def register(payload:RegisterIn,request:Request,response:Response,session:Session=Depends(get_db),state:AppState=Depends(get_state)):
    email=payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(422,"valid email required")
    if not acct.rate_limit_auth(session,f"register:{request.client.host if request.client else ''}"):
        raise HTTPException(429,"too many attempts, try later")
    if session.query(User).filter_by(email=email).first():
        raise HTTPException(409,"account already exists, sign in")
    user,org,key,plain=acct.register(session,email,payload.password,payload.display_name,payload.org_name)
    verify_token=acct.issue_auth_token(session,user,"verify_email")
    sent=send_email(state.settings,email,"Verify your EvalForge email",f"Verify your email: {state.settings.public_base_url}/dashboard?verify_token={verify_token}\nThis link expires in 24 hours. If you did not register, ignore this message.")
    token=acct.create_session(session,user); _cookie(response,token,request)
    return {"user":user.as_dict(),"organization":org.as_dict(),"role":"owner","email_verification_sent":sent,
            "api_key_once":plain,"note":"Save this API key now. It is shown once."}

@router.post("/auth/login")
def login(payload:LoginIn,request:Request,response:Response,session:Session=Depends(get_db)):
    email=payload.email.strip().lower()
    ip=request.client.host if request.client else ""
    if not acct.rate_limit_auth(session,f"login:{email}") or not acct.rate_limit_auth(session,f"login-ip:{ip}",limit=30):
        raise HTTPException(429,"too many attempts, try later")
    user=session.query(User).filter_by(email=email).first()
    stored=user.password_hash if user else acct.DUMMY_PASSWORD_HASH
    password_ok=acct.verify_password(payload.password,stored)
    if user is None or not user.is_active or not password_ok:
        raise HTTPException(401,"invalid email or password")
    user.last_login_at=time.time(); session.commit(); acct.clear_login_attempts(session,email)
    token=acct.create_session(session,user); _cookie(response,token,request)
    return {"user":user.as_dict(),"organizations":acct.orgs_for_user(session,user.id)}

@router.post("/auth/verify-email")
def verify_email(payload:TokenIn,session:Session=Depends(get_db)):
    user=acct.consume_auth_token(session,payload.token,"verify_email")
    if user is None: raise HTTPException(400,"verification link is invalid or expired")
    user.email_verified_at=time.time(); acct.audit(session,"account.email_verified",None,user.id); session.commit()
    return {"ok":True,"user":user.as_dict()}

@router.post("/auth/resend-verification")
def resend_verification(payload:EmailIn,request:Request,session:Session=Depends(get_db),state:AppState=Depends(get_state)):
    email=payload.email.strip().lower()
    if not acct.rate_limit_auth(session,f"verify:{email}",limit=5): raise HTTPException(429,"too many attempts, try later")
    user=session.query(User).filter_by(email=email).first()
    if (user and user.is_active and not user.email_verified_at
            and not acct.auth_email_cooldown_active(session,"verify_email",email)):
        token=acct.issue_auth_token(session,user,"verify_email")
        if send_email(state.settings,email,"Verify your EvalForge email",f"Verify your email: {state.settings.public_base_url}/dashboard?verify_token={token}\nThis link expires in 24 hours."):
            acct.record_auth_email_sent(session,"verify_email",email)
    # Identical reply whether or not the account exists or mail was
    # sent, so this endpoint cannot enumerate accounts.
    return {"ok":True,"note":"If the account needs verification, a verification link has been sent."}

@router.post("/auth/password-reset/request")
def request_reset(payload:EmailIn,request:Request,session:Session=Depends(get_db),state:AppState=Depends(get_state)):
    email=payload.email.strip().lower()
    if not acct.rate_limit_auth(session,f"reset:{email}",limit=5): raise HTTPException(429,"too many attempts, try later")
    user=session.query(User).filter_by(email=email).first()
    if (user and user.is_active
            and not acct.auth_email_cooldown_active(session,"password_reset",email)):
        token=acct.issue_auth_token(session,user,"password_reset")
        if send_email(state.settings,email,"Reset your EvalForge password",f"Reset your password: {state.settings.public_base_url}/dashboard?reset_token={token}\nThis link expires in 1 hour. If you did not request it, ignore this message."):
            acct.record_auth_email_sent(session,"password_reset",email)
    # Identical reply whether or not the account exists or mail was
    # sent, so this endpoint cannot enumerate accounts.
    return {"ok":True,"note":"If the account exists, a reset link has been sent."}

@router.post("/auth/password-reset/confirm")
def confirm_reset(payload:ResetIn,session:Session=Depends(get_db)):
    user=acct.consume_auth_token(session,payload.token,"password_reset")
    if user is None: raise HTTPException(400,"reset link is invalid or expired")
    user.password_hash=acct.hash_password(payload.password); user.email_verified_at=user.email_verified_at or time.time()
    acct.revoke_user_sessions(session,user.id); acct.audit(session,"account.password_reset",None,user.id); session.commit(); acct.clear_login_attempts(session,user.email)
    return {"ok":True,"email":user.email,"note":"Password changed. Sign in again."}

@router.post("/auth/logout")
def logout(request:Request,response:Response,session:Session=Depends(get_db),evalforge_session:str|None=Cookie(default=None)):
    reject_cross_site_session_mutation(request)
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
    # Direct addition without consent is disabled. Use invitations,
    # which bind acceptance to the invited email account.
    raise HTTPException(403,"use an invitation; members must accept before joining")

@router.delete("/orgs/{org_id}/members/{member_user_id}")
def remove_member(org_id:int,member_user_id:int,session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    if acct.require_role(session,org_id,user_id,"admin") is None: raise HTTPException(403,"admin role required")
    m=acct.membership(session,org_id,member_user_id)
    if m is None: raise HTTPException(404,"member not found")
    if m.role=="owner": raise HTTPException(409,"organization owner cannot be removed")
    session.delete(m)
    for key in session.query(ApiKey).filter_by(org_id=org_id,user_id=member_user_id,is_active=True).all():
        key.is_active=False; key.revoked_at=time.time()
    acct.audit(session,"member.removed",org_id,user_id,detail=f"user {member_user_id}"); session.commit()
    return {"ok":True,"user_id":member_user_id}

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

@router.post("/orgs/{org_id}/invites",status_code=201)
def invite_member(org_id:int,payload:InviteIn,session:Session=Depends(get_db),state:AppState=Depends(get_state),user_id:int=Depends(require_session_user)):
    if payload.role not in ROLES or payload.role=="owner": raise HTTPException(422,"role must be admin, member or viewer")
    if acct.require_role(session,org_id,user_id,"admin") is None: raise HTTPException(403,"admin role required")
    email=payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]: raise HTTPException(422,"valid email required")
    existing=session.query(User).filter_by(email=email).first()
    if existing and acct.membership(session,org_id,existing.id): raise HTTPException(409,"already a member")
    pending=session.query(OrganizationInvite).filter_by(org_id=org_id,email=email,accepted_at=None,revoked_at=None).all()
    # Duplicate guard: a fresh pending invitation already went to this
    # address. Reinviting at once would revoke its link and send
    # another email, which is how repeated operator retries produced
    # a stream of invitations where only the last link worked. Wait
    # out the cooldown, or revoke the pending invitation first.
    if any(row.expires_at>time.time() and row.created_at>time.time()-900 for row in pending):
        raise HTTPException(409,"invitation already pending for this email; wait 15 minutes or revoke the pending invitation before resending")
    for old in pending: old.revoked_at=time.time()
    plain=secrets.token_urlsafe(32); now=time.time()
    invite=OrganizationInvite(org_id=org_id,email=email,role=payload.role,token_hash=hash_api_key(plain),invited_by_user_id=user_id,created_at=now,expires_at=now+7*86400)
    session.add(invite); session.flush(); org=session.get(Organization,org_id)
    sent=send_email(state.settings,email,f"Invitation to {org.name} on EvalForge",f"You were invited as {payload.role}. Register or sign in with {email} and the invitation will be kept for you while you verify your email and sign in, then accept: {state.settings.public_base_url}/dashboard?invite_token={plain}\nThis invitation expires in 7 days.")
    acct.audit(session,"member.invited",org_id,user_id,detail=f"{email} {payload.role}"); session.commit()
    return {**invite.as_dict(),"email_sent":sent}

@router.get("/orgs/{org_id}/invites")
def list_invites(org_id:int,session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    if acct.require_role(session,org_id,user_id,"admin") is None: raise HTTPException(403,"admin role required")
    rows=session.query(OrganizationInvite).filter_by(org_id=org_id).order_by(OrganizationInvite.id.desc()).limit(100).all()
    return {"invites":[r.as_dict() for r in rows]}

@router.delete("/orgs/{org_id}/invites/{invite_id}")
def revoke_invite(org_id:int,invite_id:int,session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    if acct.require_role(session,org_id,user_id,"admin") is None: raise HTTPException(403,"admin role required")
    invite=session.query(OrganizationInvite).filter_by(id=invite_id,org_id=org_id).first()
    if invite is None: raise HTTPException(404,"invite not found")
    if not invite.accepted_at: invite.revoked_at=time.time()
    acct.audit(session,"member.invite_revoked",org_id,user_id,detail=invite.email); session.commit(); return invite.as_dict()

@router.post("/invites/accept")
def accept_invite(response:Response,payload:InviteAcceptIn|None=Body(default=None),session:Session=Depends(get_db),user_id:int=Depends(require_session_user),evalforge_pending_invite:str|None=Cookie(default=None)):
    token=(payload.token if payload else None) or evalforge_pending_invite
    if not token:
        return JSONResponse({"detail":"no pending invitation"},status_code=400)
    invite=session.query(OrganizationInvite).filter_by(token_hash=hash_api_key(token)).first()
    user=session.get(User,user_id)
    if invite is None or invite.revoked_at or invite.accepted_at or invite.expires_at<time.time():
        # Dead link: drop the preserved copy so it cannot shadow a
        # later valid invitation in this browser.
        dead=JSONResponse({"detail":"invitation is invalid or expired"},status_code=400)
        dead.delete_cookie(acct.INVITE_COOKIE,path="/")
        return dead
    if user.email.lower()!=invite.email.lower():
        # Wrong account signed in. Keep the preserved invitation so
        # signing out and back in as the invited address can accept it.
        raise HTTPException(403,"sign in with the invited email address")
    if acct.membership(session,invite.org_id,user_id) is None:
        session.add(Membership(org_id=invite.org_id,user_id=user_id,role=invite.role,created_at=time.time()))
    invite.accepted_at=time.time(); user.email_verified_at=user.email_verified_at or time.time()
    acct.audit(session,"member.invite_accepted",invite.org_id,user_id,detail=invite.role); session.commit()
    response.delete_cookie(acct.INVITE_COOKIE,path="/")
    org=session.get(Organization,invite.org_id); return {"organization":org.as_dict(),"role":invite.role}

@router.post("/orgs/{org_id}/webhooks",status_code=201)
def create_webhook(org_id:int,payload:WebhookIn,session:Session=Depends(get_db),state:AppState=Depends(get_state),user_id:int=Depends(require_session_user)):
    if acct.require_role(session,org_id,user_id,"admin") is None: raise HTTPException(403,"admin role required")
    if session.query(WebhookEndpoint).filter_by(org_id=org_id,is_active=True).count()>=10: raise HTTPException(429,"active webhook limit reached")
    events=sorted(set(payload.events))
    if not events or any(e not in EVENTS for e in events): raise HTTPException(422,f"events must be from {list(EVENTS)}")
    try: url=validate_webhook_url(payload.url.strip())
    except ValueError as exc: raise HTTPException(422,str(exc))
    secret="whsec_"+secrets.token_urlsafe(32)
    row=WebhookEndpoint(org_id=org_id,created_by_user_id=user_id,url=url,events=events,secret_enc=state.vault.encrypt(secret),is_active=True,created_at=time.time())
    session.add(row); session.flush(); acct.audit(session,"webhook.created",org_id,user_id,detail=url); session.commit()
    return {**row.as_dict(),"secret_once":secret,"note":"Save this secret now. Verify X-EvalForge-Signature over the raw body."}

@router.get("/orgs/{org_id}/webhooks")
def list_webhooks(org_id:int,session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    if acct.require_role(session,org_id,user_id,"admin") is None: raise HTTPException(403,"admin role required")
    return {"webhooks":[r.as_dict() for r in session.query(WebhookEndpoint).filter_by(org_id=org_id).order_by(WebhookEndpoint.id.desc()).all()]}

@router.delete("/orgs/{org_id}/webhooks/{webhook_id}")
def disable_webhook(org_id:int,webhook_id:int,session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    if acct.require_role(session,org_id,user_id,"admin") is None: raise HTTPException(403,"admin role required")
    row=session.query(WebhookEndpoint).filter_by(id=webhook_id,org_id=org_id).first()
    if row is None: raise HTTPException(404,"webhook not found")
    row.is_active=False; acct.audit(session,"webhook.disabled",org_id,user_id,detail=row.url); session.commit(); return row.as_dict()

@router.post("/orgs/{org_id}/webhooks/{webhook_id}/test",status_code=202)
def test_webhook(org_id:int,webhook_id:int,session:Session=Depends(get_db),state:AppState=Depends(get_state),user_id:int=Depends(require_session_user)):
    if acct.require_role(session,org_id,user_id,"admin") is None: raise HTTPException(403,"admin role required")
    if not acct.rate_limit_auth(session,f"webhook-test:{org_id}",limit=10,window=60): raise HTTPException(429,"webhook test rate limit reached")
    row=session.query(WebhookEndpoint).filter_by(id=webhook_id,org_id=org_id,is_active=True).first()
    if row is None: raise HTTPException(404,"active webhook not found")
    d=WebhookDelivery(endpoint_id=row.id,event="webhook.test",payload={"event":"webhook.test","org_id":org_id,"created_at":time.time()},status="pending",next_attempt_at=time.time(),created_at=time.time())
    session.add(d); session.commit(); result=deliver_due(session,state.vault,state.settings,limit=1,endpoint_id=row.id); session.refresh(d)
    return {"delivery":d.as_dict(),"result":result}

@router.get("/orgs/{org_id}/webhook-deliveries")
def webhook_deliveries(org_id:int,session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    if acct.require_role(session,org_id,user_id,"admin") is None: raise HTTPException(403,"admin role required")
    rows=(session.query(WebhookDelivery).join(WebhookEndpoint,WebhookEndpoint.id==WebhookDelivery.endpoint_id).filter(WebhookEndpoint.org_id==org_id).order_by(WebhookDelivery.id.desc()).limit(100).all())
    return {"deliveries":[r.as_dict() for r in rows]}

@router.get("/keys/me")
def my_keys(session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    rows=session.query(ApiKey).filter_by(user_id=user_id).order_by(ApiKey.id.desc()).all()
    return {"keys":[r.as_dict() for r in rows]}

@router.post("/keys/me",status_code=201)
def create_key(payload:KeyIn,session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    user=session.get(User,user_id); org=None
    if not user or not user.email_verified_at: raise HTTPException(403,"verify your email before creating more API keys")
    if session.query(ApiKey).filter_by(user_id=user_id,is_active=True).count()>=5: raise HTTPException(429,"active API key limit reached; revoke a key first")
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
def dashboard_summary(org_id:int|None=None,session:Session=Depends(get_db),user_id:int=Depends(require_session_user)):
    orgs=acct.orgs_for_user(session,user_id); org_ids=[o["id"] for o in orgs]
    if org_id is not None and org_id not in org_ids:
        raise HTTPException(404,"organization not found")
    run_filter=((Run.created_by_user_id==user_id)|(Run.org_id.in_(org_ids) if org_ids else False))
    if org_id is not None:
        run_filter=((Run.org_id==org_id)
                    | ((Run.created_by_user_id==user_id)
                       & (Run.org_id.is_(None))))
    runs=(session.query(Run).filter(run_filter)
          .order_by(Run.created_at.desc()).limit(100).all())
    keys=session.query(ApiKey).filter_by(user_id=user_id,is_active=True).all()
    usage=[]
    for k in keys:
        today=quotas.key_tasks_today(session,k.id)
        usage.append({"key_id":k.id,"org_id":k.org_id,"name":k.name,"daily_task_cap":k.daily_task_cap,
                      "tasks_submitted_today":today,"tasks_remaining_today":max(0,k.daily_task_cap-today)})
    history=[]
    for r in reversed(runs[:30]):
        results=session.query(Result).filter_by(run_id=r.id).all()
        mean=round(sum(x.combined for x in results)/len(results),3) if results else None
        history.append({"run_id":r.id,"model":r.model,"status":r.status,"gate":r.gate,
                        "created_at":r.created_at,"mean_combined":mean,
                        "pass_rate":round(sum(1 for x in results if x.passed)/len(results),3) if results else None})
    return {"user":session.get(User,user_id).as_dict(),"organizations":orgs,
            "selected_org_id":org_id,
            "runs":[r.as_dict() for r in runs[:50]],"history":history,"usage":usage,
            "billing_enabled":False}
