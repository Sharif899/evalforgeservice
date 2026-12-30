"""User accounts, sessions, organisations and audit.

Passwords use PBKDF2 SHA256 with a random salt. Session tokens and
API keys are shown once and stored only as SHA256 hashes.
"""
from __future__ import annotations
import hashlib, hmac, re, secrets, time
from ..dbmodels import ApiKey, AuditEvent, Membership, Organization, User, UserSession, AuthAttempt, ROLE_RANK
from ..security import generate_api_key, hash_api_key, key_prefix

SESSION_COOKIE="evalforge_session"
SESSION_DAYS=14
INVITE_COOKIE="evalforge_pending_invite"
INVITE_COOKIE_DAYS=7
DUMMY_PASSWORD_HASH="pbkdf2_sha256$600000$00000000000000000000000000000000$a44c04bc8cc043f1c9805d516f79c272e6e2c623381b763e1a8232f2f97c54d4"

def hash_password(password:str)->str:
    salt=secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac("sha256",password.encode(),salt,600_000)
    return f"pbkdf2_sha256$600000${salt.hex()}${digest.hex()}"

def verify_password(password:str,stored:str)->bool:
    try:
        _,rounds,salt,digest=stored.split("$")
        candidate=hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt),int(rounds))
        return hmac.compare_digest(candidate.hex(),digest)
    except Exception:
        return False

def slugify(name:str)->str:
    slug=re.sub(r"[^a-z0-9]+","",name.lower())[:60] or "workspace"
    return slug

def audit(session,event,org_id=None,user_id=None,run_id=None,detail=""):
    session.add(AuditEvent(run_id=run_id,org_id=org_id,user_id=user_id,event=event,detail=detail[:500],created_at=time.time()))

def rate_limit_auth(session,bucket,limit=10,window=900):
    now=time.time()
    count=session.query(AuthAttempt).filter(AuthAttempt.bucket==bucket,AuthAttempt.created_at>now-window).count()
    if count>=limit:
        return False
    session.add(AuthAttempt(bucket=bucket,created_at=now)); session.commit(); return True

def auth_email_cooldown_active(session,purpose,email,window=120):
    """True when this auth email was successfully sent moments ago.

    Repeated reset or verification clicks (including an operator or
    browser agent retrying because no confirmation was visible) must
    not each mint a token, invalidate the previous link and send
    another message. Only successful sends are recorded, so a failed
    delivery can still be retried at once.
    """
    bucket=f"auth-mail:{purpose}:{email.strip().lower()}"
    return session.query(AuthAttempt).filter(
        AuthAttempt.bucket==bucket,
        AuthAttempt.created_at>time.time()-window).first() is not None

def record_auth_email_sent(session,purpose,email):
    bucket=f"auth-mail:{purpose}:{email.strip().lower()}"
    session.add(AuthAttempt(bucket=bucket,created_at=time.time()))
    session.commit()

def clear_login_attempts(session,email):
    session.query(AuthAttempt).filter_by(bucket=f"login:{email.strip().lower()}").delete()
    session.commit()

def create_session(session,user):
    token=secrets.token_urlsafe(32); now=time.time()
    session.add(UserSession(user_id=user.id,token_hash=hash_api_key(token),created_at=now,expires_at=now+SESSION_DAYS*86400))
    session.commit(); return token

def user_for_token(session,token):
    if not token: return None
    row=session.query(UserSession).filter_by(token_hash=hash_api_key(token)).first()
    if row is None or row.revoked_at or row.expires_at<time.time(): return None
    user=session.get(User,row.user_id)
    return user if user and user.is_active else None

def membership(session,org_id,user_id):
    return session.query(Membership).filter_by(org_id=org_id,user_id=user_id).first()

def require_role(session,org_id,user_id,minimum):
    m=membership(session,org_id,user_id)
    if m is None or ROLE_RANK.get(m.role,0)<ROLE_RANK[minimum]: return None
    return m

def orgs_for_user(session,user_id):
    rows=(session.query(Organization,Membership).join(Membership,Membership.org_id==Organization.id)
          .filter(Membership.user_id==user_id).order_by(Organization.id).all())
    return [{**org.as_dict(),"role":m.role} for org,m in rows]

def make_key(session,user,org,name="dashboard",cap=180):
    plain=generate_api_key()
    row=ApiKey(name=name[:200],key_hash=hash_api_key(plain),key_prefix=key_prefix(plain),is_admin=False,is_active=True,
               daily_task_cap=cap,created_at=time.time(),user_id=user.id if user else None,org_id=org.id if org else None)
    session.add(row); session.flush(); return row,plain

def register(session,email,password,display_name,org_name):
    email=email.strip().lower(); now=time.time()
    user=User(email=email,display_name=display_name.strip()[:200],password_hash=hash_password(password),is_active=True,created_at=now)
    session.add(user); session.flush()
    base=slugify(org_name or display_name or email.split("@")[0]); slug=base; n=2
    while session.query(Organization).filter_by(slug=slug).first():
        slug=f"{base}{n}"; n+=1
    org=Organization(name=(org_name or display_name or "My workspace").strip()[:200],slug=slug,plan="community",created_at=now)
    session.add(org); session.flush()
    session.add(Membership(org_id=org.id,user_id=user.id,role="owner",created_at=now))
    key,plain=make_key(session,user,org)
    audit(session,"account.registered",org.id,user.id,detail=email)
    session.commit()
    return user,org,key,plain

from ..dbmodels import AuthToken
TOKEN_TTL={"verify_email":86400,"password_reset":3600}
def issue_auth_token(session,user,purpose):
    if purpose not in TOKEN_TTL: raise ValueError("unknown token purpose")
    # Invalidate older unused tokens for this purpose.
    for row in session.query(AuthToken).filter_by(user_id=user.id,purpose=purpose,used_at=None).all(): row.used_at=time.time()
    plain=secrets.token_urlsafe(32); now=time.time()
    session.add(AuthToken(user_id=user.id,purpose=purpose,token_hash=hash_api_key(plain),created_at=now,expires_at=now+TOKEN_TTL[purpose]))
    session.commit(); return plain

def consume_auth_token(session,plain,purpose):
    row=session.query(AuthToken).filter_by(token_hash=hash_api_key(plain or ""),purpose=purpose).first()
    if row is None or row.used_at or row.expires_at<time.time(): return None
    user=session.get(User,row.user_id)
    if user is None or not user.is_active: return None
    row.used_at=time.time(); session.commit(); return user

def revoke_user_sessions(session,user_id):
    for row in session.query(UserSession).filter_by(user_id=user_id,revoked_at=None).all(): row.revoked_at=time.time()
    session.commit()
