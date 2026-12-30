"""Email tokens, invitations, webhooks, PDF, logging, ops scripts."""
import hashlib,hmac,json,re,sqlite3,subprocess,sys
from pathlib import Path
from evalforgeservice.api import routes_accounts
from evalforgeservice.observability import JsonFormatter
from evalforgeservice.services.report import build_report,report_pdf
from evalforgeservice.services.webhooks import sign,validate_webhook_url
import logging,pytest

def capture_mail(monkeypatch):
    sent=[]
    def fake(settings,to,subject,body): sent.append((to,subject,body)); return True
    monkeypatch.setattr(routes_accounts,'send_email',fake); return sent

def token_from(body):
    return re.search(r'token=([A-Za-z0-9_-]+)',body).group(1)

def register(client,email='ada@example.com'):
    r=client.post('/auth/register',json={'email':email,'password':'correct horse battery','display_name':'Ada','org_name':'Ada Labs'})
    assert r.status_code==201,r.text; return r.json()

def test_email_verification_and_password_reset_single_use(client,monkeypatch):
    sent=capture_mail(monkeypatch); data=register(client)
    assert data['email_verification_sent'] is True and data['user']['email_verified'] is False
    verify=token_from(sent[-1][2])
    assert client.post('/auth/verify-email',json={'token':verify}).json()['user']['email_verified'] is True
    assert client.post('/auth/verify-email',json={'token':verify}).status_code==400
    assert client.post('/auth/password-reset/request',json={'email':'ada@example.com'}).json()['email_sent'] is True
    reset=token_from(sent[-1][2])
    assert client.post('/auth/password-reset/confirm',json={'token':reset,'password':'new correct horse battery'}).status_code==200
    assert client.get('/auth/me').status_code==401  # sessions revoked
    assert client.post('/auth/login',json={'email':'ada@example.com','password':'correct horse battery'}).status_code==401
    assert client.post('/auth/login',json={'email':'ada@example.com','password':'new correct horse battery'}).status_code==200
    assert client.post('/auth/password-reset/confirm',json={'token':reset,'password':'another correct horse'}).status_code==400

def test_plus_alias_register_verify_reset_login(client,monkeypatch):
    sent=capture_mail(monkeypatch)
    email='sherifolabode+evalforge@gmail.com'
    data=register(client,email)
    assert data['user']['email']==email
    verify=token_from(sent[-1][2])
    assert client.post('/auth/verify-email',json={'token':verify}).status_code==200
    assert client.post('/auth/password-reset/request',json={'email':' SherifOlabode+EvalForge@Gmail.com '}).json()['email_sent'] is True
    reset=token_from(sent[-1][2])
    confirmed=client.post('/auth/password-reset/confirm',json={'token':reset,'password':'newlowercasepassword'})
    assert confirmed.status_code==200 and confirmed.json()['email']==email
    assert client.post('/auth/login',json={'email':email,'password':'Newlowercasepassword'}).status_code==401
    assert client.post('/auth/login',json={'email':' SherifOlabode+EvalForge@Gmail.com ','password':'newlowercasepassword'}).status_code==200
    assert client.get('/auth/me').json()['user']['email']==email

def test_password_reset_clears_login_lockout(client,monkeypatch):
    sent=capture_mail(monkeypatch); register(client)
    for _ in range(10):
        assert client.post('/auth/login',json={'email':'ada@example.com','password':'wrong password'}).status_code==401
    assert client.post('/auth/login',json={'email':'ada@example.com','password':'correct horse battery'}).status_code==429
    assert client.post('/auth/password-reset/request',json={'email':'ada@example.com'}).json()['email_sent'] is True
    reset=token_from(sent[-1][2])
    assert client.post('/auth/password-reset/confirm',json={'token':reset,'password':'new correct horse battery'}).status_code==200
    assert client.post('/auth/login',json={'email':'ada@example.com','password':'new correct horse battery'}).status_code==200

def test_dashboard_reset_uses_password_form_not_prompt(client):
    page=client.get('/dashboard').text
    assert 'prompt(' not in page
    assert 'id="resetpassword" type="password" autocomplete="new-password" autocapitalize="none"' in page
    assert 'id="resetconfirm" type="password" autocomplete="new-password" autocapitalize="none"' in page
    assert 'Passwords do not match' in page

def test_reset_unknown_email_does_not_enumerate_or_send(client,monkeypatch):
    sent=capture_mail(monkeypatch)
    r=client.post('/auth/password-reset/request',json={'email':'missing@example.com'})
    assert r.status_code==200 and r.json()['email_sent'] is False and sent==[]

def test_invitation_accept_requires_invited_email(client,monkeypatch):
    sent=capture_mail(monkeypatch); owner=register(client); org=owner['organization']['id']
    invite=client.post(f'/orgs/{org}/invites',json={'email':'bola@example.com','role':'member'})
    assert invite.status_code==201 and invite.json()['email_sent'] is True
    token=token_from(sent[-1][2])
    assert client.post('/invites/accept',json={'token':token}).status_code==403
    client.post('/auth/logout'); register(client,'bola@example.com')
    accepted=client.post('/invites/accept',json={'token':token})
    assert accepted.status_code==200 and accepted.json()['role']=='member'
    assert client.post('/invites/accept',json={'token':token}).status_code==400

def test_webhook_create_rejects_private_and_secret_once(client,monkeypatch):
    sent=capture_mail(monkeypatch); owner=register(client); org=owner['organization']['id']
    assert client.post(f'/orgs/{org}/webhooks',json={'url':'https://127.0.0.1/hook','events':['run.finished']}).status_code==422
    monkeypatch.setattr(routes_accounts,'validate_webhook_url',lambda url:url)
    created=client.post(f'/orgs/{org}/webhooks',json={'url':'https://hooks.example.com/evalforge','events':['run.finished']})
    assert created.status_code==201 and created.json()['secret_once'].startswith('whsec_')
    listed=client.get(f'/orgs/{org}/webhooks').json()['webhooks']
    assert 'secret_once' not in listed[0] and 'secret_enc' not in listed[0]

def test_webhook_signature_and_url_validation():
    body=b'{"event":"run.finished"}'; expected='sha256='+hmac.new(b'secret',body,hashlib.sha256).hexdigest()
    assert sign('secret',body)==expected
    with pytest.raises(ValueError): validate_webhook_url('http://example.com/hook')
    with pytest.raises(ValueError): validate_webhook_url('https://localhost/hook')

def test_branded_pdf_preserves_yoruba_font_embedding():
    run={'id':'yo1','name':'Yoruba','model':'m','provider':'groq','config':'baseline','status':'finished','visibility':'private','suites':['multilingual'],'suite_version':'v1','judge_model':'j','judge_enabled':True,'created_at':1,'finished_at':2,'total_tasks':1}
    row={'task_id':'yo','suite':'multilingual','language':'yoruba','combined':1,'passed':False,'safe':True,'hallucination':False,'error':False,'latency_ms':1,'judge_reason':'Ẹ ṣé ọ̀rẹ́ ìdáhùn'}
    pdf=report_pdf(build_report(run,[row],[],None))
    assert pdf.startswith(b'%PDF-') and b'DejaVu' in pdf and len(pdf)>10000

def test_json_logging_formatter():
    record=logging.LogRecord('evalforge.http',logging.INFO,'x',1,'http_request',(),None)
    record.event='http_request';record.path='/health';record.status=200
    data=json.loads(JsonFormatter().format(record)); assert data['path']=='/health' and data['status']==200

def test_backup_restore_drill_sqlite(tmp_path):
    db=tmp_path/'source.db'; con=sqlite3.connect(db); con.execute('create table runs(id text)'); con.execute("insert into runs values('r1')"); con.commit();con.close()
    env={'DATABASE_URL':f'sqlite:///{db}','PATH':'/usr/bin:/bin'}
    out=subprocess.run([sys.executable,'scripts/backup_restore.py','--output',str(tmp_path/'backup.db'),'--restore-output',str(tmp_path/'restored.db')],cwd=Path(__file__).parents[1],env=env,capture_output=True,text=True,check=True)
    data=json.loads(out.stdout); assert data['restore_check']['tables']['runs']==1 and len(data['sha256'])==64
