"""Signed organisation webhooks with durable retries.

Payloads contain run metadata only, never model keys, prompts,
answers, or private results. Receivers verify
X-EvalForge-Signature: sha256=<HMAC SHA256 of raw body>.
"""
from __future__ import annotations
import hashlib,hmac,ipaddress,json,logging,socket,time,urllib.error,urllib.parse,urllib.request
from ..dbmodels import Run,WebhookDelivery,WebhookEndpoint
log=logging.getLogger("evalforge.webhooks")
EVENTS=("run.finished","run.failed","run.interrupted","webhook.test")
MAX_ATTEMPTS=5

def validate_webhook_url(url:str)->str:
    p=urllib.parse.urlparse(url)
    if p.scheme!="https" or not p.hostname or p.username or p.password or p.query or p.fragment or p.port not in (None,443):
        raise ValueError("webhook URL must be public https without credentials")
    host=p.hostname.lower()
    if host in ("localhost",) or host.endswith(".local"):
        raise ValueError("webhook URL must be public")
    try:
        infos=socket.getaddrinfo(host,p.port or 443,type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError("webhook host does not resolve") from exc
    for info in infos:
        ip=ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ValueError("webhook URL must resolve to a public address")
    return url

def enqueue_run_event(session,run:Run,event:str)->int:
    if not run.org_id: return 0
    payload={"event":event,"run_id":run.id,"model":run.model,"provider":run.provider,"status":run.status,"gate":run.gate,"visibility":run.visibility,"created_at":run.created_at,"finished_at":run.finished_at}
    count=0
    for ep in session.query(WebhookEndpoint).filter_by(org_id=run.org_id,is_active=True).all():
        if event in (ep.events or []):
            session.add(WebhookDelivery(endpoint_id=ep.id,event=event,payload=payload,status="pending",next_attempt_at=time.time(),created_at=time.time())); count+=1
    if count: session.commit()
    return count

def sign(secret:str,body:bytes)->str:
    return "sha256="+hmac.new(secret.encode(),body,hashlib.sha256).hexdigest()

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args): raise urllib.error.HTTPError(args[0].full_url,302,"redirect refused",{},None)

def deliver_due(session,vault,settings,limit=20,opener=None,endpoint_id=None)->dict:
    now=time.time(); q=session.query(WebhookDelivery).filter(WebhookDelivery.status.in_(("pending","retry")),WebhookDelivery.next_attempt_at<=now)
    if endpoint_id is not None: q=q.filter(WebhookDelivery.endpoint_id==endpoint_id)
    due=q.order_by(WebhookDelivery.id).limit(limit).all()
    sent=failed=0
    for d in due:
        ep=session.get(WebhookEndpoint,d.endpoint_id)
        if ep is None or not ep.is_active:
            d.status="failed"; d.last_error="endpoint inactive"; continue
        body=json.dumps(d.payload,sort_keys=True,separators=(",",":")).encode(); ts=str(int(time.time()))
        try:
            validate_webhook_url(ep.url)
            secret=vault.decrypt(ep.secret_enc)
            req=urllib.request.Request(ep.url,data=body,method="POST",headers={"Content-Type":"application/json","User-Agent":"EvalForge-Webhooks/1.0","X-EvalForge-Event":d.event,"X-EvalForge-Delivery":str(d.id),"X-EvalForge-Timestamp":ts,"X-EvalForge-Signature":sign(secret,ts.encode()+b"."+body)})
            open_fn=opener.open if opener else urllib.request.build_opener(_NoRedirect()).open
            with open_fn(req,timeout=settings.webhook_timeout_seconds) as resp:
                code=int(resp.status); resp.read(1024)
            d.last_status_code=code
            if 200<=code<300:
                d.status="delivered"; d.delivered_at=time.time(); d.last_error=None; sent+=1
            else: raise RuntimeError(f"receiver returned {code}")
        except Exception as exc:
            d.attempts+=1; d.last_error=str(exc)[:500]
            if isinstance(exc,urllib.error.HTTPError): d.last_status_code=exc.code
            if d.attempts>=MAX_ATTEMPTS: d.status="failed"; failed+=1
            else:
                d.status="retry"; d.next_attempt_at=time.time()+min(3600,60*(2**(d.attempts-1)))
            log.warning("webhook_delivery_failed",extra={"event":"webhook_delivery_failed","delivery_id":d.id})
        else:
            d.attempts+=1
        session.commit()
    return {"attempted":len(due),"delivered":sent,"failed":failed}
