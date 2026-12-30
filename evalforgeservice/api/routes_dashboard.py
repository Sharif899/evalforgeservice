"""Professional light SaaS dashboard. All data comes from live APIs."""
from fastapi import APIRouter
from fastapi.responses import HTMLResponse
router=APIRouter(tags=["dashboard"])
PAGE=r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EvalForge Dashboard</title><style>
*{box-sizing:border-box}body{margin:0;font-family:Inter,system-ui,sans-serif;background:#f4f8f7;color:#10231f}
header{background:linear-gradient(120deg,#063f35,#0b7663);color:white;padding:28px 5vw}
header h1{margin:0;font-size:34px}header p{opacity:.88}main{max-width:1180px;margin:auto;padding:24px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px}
.card{background:white;border:1px solid #dce8e4;border-radius:18px;padding:20px;box-shadow:0 8px 28px #063f3512}
button{background:#0b7663;color:white;border:0;border-radius:10px;padding:10px 14px;cursor:pointer}
button.ghost{background:white;color:#0b7663;border:1px solid #0b7663}input,select,textarea{width:100%;padding:11px;border:1px solid #cbdcd6;border-radius:10px;margin:6px 0 12px}
table{width:100%;border-collapse:collapse}td,th{padding:9px;border-bottom:1px solid #e5eeeb;text-align:left}
.badge{background:#e6f4f0;color:#075c4d;padding:3px 8px;border-radius:99px}.muted{color:#5b716b}
#chart{width:100%;height:180px}.hidden{display:none}code{word-break:break-all}
</style></head><body><header><h1>EvalForge</h1><p>Evaluation workspace for models you can defend in production.</p></header>
<main>
<section id="auth" class="grid"><div class="card"><h2>Sign in</h2>
<label>Email<input id="email" type="email" autocomplete="email" autocapitalize="none" spellcheck="false"></label>
<label>Password<input id="password" type="password" autocomplete="current-password" autocapitalize="none" spellcheck="false"></label>
<button onclick="login()">Sign in</button> <button class="ghost" onclick="requestReset()">Forgot password</button> <button class="ghost" onclick="resendVerify()">Resend verification</button><p id="authmsg" class="muted"></p></div>
<div class="card hidden" id="resetcard"><h2>Set new password</h2>
<label>New password<input id="resetpassword" type="password" autocomplete="new-password" autocapitalize="none" spellcheck="false" minlength="10"></label>
<label>Confirm new password<input id="resetconfirm" type="password" autocomplete="new-password" autocapitalize="none" spellcheck="false" minlength="10"></label>
<button onclick="confirmReset()">Set new password</button><p id="resetmsg" class="muted"></p></div>
<div class="card"><h2>Create account</h2>
<label>Name<input id="name"></label><label>Organisation<input id="org"></label>
<label>Email<input id="remail" type="email" autocomplete="email" autocapitalize="none" spellcheck="false"></label><label>Password<input id="rpassword" type="password" autocomplete="new-password" autocapitalize="none" spellcheck="false"></label>
<button onclick="register()">Create workspace</button><p id="keyonce"></p></div></section>

<section id="app" class="hidden"><p id="savedkey" class="card hidden"></p>
<div class="grid"><div class="card"><h2>Workspace</h2><div id="orgs"></div></div>
<div class="card"><h2>Usage today</h2><div id="usage"></div><p class="muted">Billing is not enabled. Paid pilots are arranged directly, no card is charged here.</p></div>
<div class="card"><h2>API keys</h2><div id="keys"></div><input id="keyname" placeholder="Key name">
<button onclick="makeKey()">Create key</button><p id="newkey"></p></div></div>

<div class="card" style="margin-top:16px"><h2>Score history</h2><svg id="chart" role="img" aria-label="Mean score history chart"></svg></div>

<div class="card" style="margin-top:16px"><h2>Evaluation history</h2><div id="runs" style="overflow-x:auto"></div></div>

<div class="grid" style="margin-top:16px"><div class="card"><h2>Compare runs</h2>
<label>Base run<input id="base"></label><label>Candidate run<input id="candidate"></label>
<button onclick="compare()">Compare</button><pre id="compareout" style="overflow:auto;max-width:100%"></pre></div>
<div class="card"><h2>Team</h2><label>Member email<input id="memberemail"></label>
<label>Role<select id="memberrole"><option>member</option><option>viewer</option><option>admin</option></select></label>
<button onclick="addMember()">Send invitation</button><div id="members"></div></div><div class="card"><h2>Webhooks</h2><label>HTTPS endpoint<input id="webhookurl" placeholder="https://example.com/evalforge"></label><button onclick="makeWebhook()">Create webhook</button><p id="webhooksecret"></p><div id="webhooks"></div></div></div>
<div class="card" style="margin-top:16px"><h2>Beta feedback</h2><p class="muted">Tell us what broke, confused you, or should exist. Never paste API keys, passwords, private prompts or confidential content.</p><label>Category<select id="fbcat"><option>bug</option><option>usability</option><option>feature</option><option>scoring</option><option>performance</option><option>other</option></select></label><label>Message<textarea id="fbmsg" rows="4" maxlength="2000"></textarea></label><button onclick="sendFeedback()">Send feedback</button><p id="fbout" class="muted"></p></div>
<p><button class="ghost" onclick="logout()">Sign out</button> <a href="/docs">API documentation</a> · <a href="/pricing">Pricing</a></p>
</section></main><script>
let state=null;let resetToken=null;
const $=id=>document.getElementById(id);const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(path,opts={}){const r=await fetch(path,{headers:{'Content-Type':'application/json'},...opts});
 const d=await r.json().catch(()=>({})); if(!r.ok) throw new Error(d.detail||r.status); return d}
async function login(){try{await api('/auth/login',{method:'POST',body:JSON.stringify({email:$('email').value,password:$('password').value})});load()}
catch(e){$('authmsg').textContent=e.message}}
async function register(){try{const d=await api('/auth/register',{method:'POST',body:JSON.stringify({email:$('remail').value,password:$('rpassword').value,display_name:$('name').value,org_name:$('org').value})});
$('savedkey').classList.remove('hidden');$('savedkey').innerHTML='Save your API key now, it is shown once: <code>'+esc(d.api_key_once)+'</code> '+(d.email_verification_sent?'Verification email sent. Verify your email before submitting runs.':'Verification email could not be sent. Use Resend verification after mail is fixed.');load()}catch(e){$('keyonce').textContent=e.message}}
async function requestReset(){try{const d=await api('/auth/password-reset/request',{method:'POST',body:JSON.stringify({email:$('email').value})});$('authmsg').textContent=d.email_sent?'Reset email sent.':'If the account exists, a reset email could not be sent yet.'}catch(e){$('authmsg').textContent=e.message}}
async function resendVerify(){try{const d=await api('/auth/resend-verification',{method:'POST',body:JSON.stringify({email:$('email').value})});$('authmsg').textContent=d.email_sent?'Verification email sent.':'Verification email could not be sent yet.'}catch(e){$('authmsg').textContent=e.message}}
async function confirmReset(){const pw=$('resetpassword').value;
 if(pw.length<10){$('resetmsg').textContent='Password must be at least 10 characters.';return}
 if(pw!==$('resetconfirm').value){$('resetmsg').textContent='Passwords do not match. Type the same password in both boxes.';return}
 try{const d=await api('/auth/password-reset/confirm',{method:'POST',body:JSON.stringify({token:resetToken,password:pw})});
 resetToken=null;$('resetpassword').value='';$('resetconfirm').value='';$('resetcard').classList.add('hidden');
 if(d.email)$('email').value=d.email;$('password').value='';$('authmsg').textContent='Password changed. Sign in with the new password.';$('password').focus()}
 catch(e){$('resetmsg').textContent=e.message}}
async function handleTokens(){const q=new URLSearchParams(location.search);
 if(q.get('verify_token')){try{const d=await api('/auth/verify-email',{method:'POST',body:JSON.stringify({token:q.get('verify_token')})});if(d.user&&d.user.email)$('email').value=d.user.email;$('authmsg').textContent='Email verified. Sign in.';$('password').focus()}catch(e){$('authmsg').textContent=e.message}}
 if(q.get('reset_token')){resetToken=q.get('reset_token');$('resetcard').classList.remove('hidden');$('authmsg').textContent='Set a new password below.';$('resetpassword').focus()}
 if(q.get('invite_token')){try{await api('/invites/accept',{method:'POST',body:JSON.stringify({token:q.get('invite_token')})});$('authmsg').textContent='Invitation accepted.'}catch(e){$('authmsg').textContent='Sign in with the invited email, then open the invitation link again.'}}
 history.replaceState({},'',location.pathname)}
async function load(){try{state=await api('/dashboard/summary')}catch(e){return}
$('auth').classList.add('hidden');$('app').classList.remove('hidden');
$('orgs').innerHTML=`<p>${esc(state.user.email)} <span class="badge">${state.user.email_verified?'email verified':'email not verified'}</span></p>`+state.organizations.map(o=>`<p><b>${esc(o.name)}</b> <span class="badge">${esc(o.role)}</span><br><span class="muted">${esc(o.plan)} plan</span></p>`).join('');
$('usage').innerHTML=state.usage.map(u=>`<p>${esc(u.name)}: ${esc(u.tasks_submitted_today)} of ${esc(u.daily_task_cap)} tasks, ${esc(u.tasks_remaining_today)} remaining</p>`).join('')||'No active key';
const keys=await api('/keys/me');$('keys').innerHTML=keys.keys.map(k=>`<p>${esc(k.name)} <code>${esc(k.key_prefix)}…</code> ${k.is_active?'active':'revoked'} ${k.is_active?`<button class="ghost" onclick="revoke(${k.id})">Revoke</button>`:''}</p>`).join('');
$('runs').innerHTML=state.runs.length?`<table><tr><th>Run</th><th>Model</th><th>Status</th><th>Gate</th><th>Reports</th></tr>${state.runs.map(r=>`<tr><td>${esc(r.id)}</td><td>${esc(r.model)}</td><td>${esc(r.status)}</td><td>${esc(r.gate||'')}</td><td><a href="/runs/${esc(r.id)}/report.json">JSON</a> <a href="/runs/${esc(r.id)}/report.pdf">PDF</a></td></tr>`).join('')}</table>`:'No runs yet. Submit through the API with your key.';
draw(); members(); webhooks()}
function draw(){const pts=state.history.filter(h=>h.mean_combined!==null);const svg=$('chart');
if(!pts.length){svg.innerHTML='<text x="10" y="30">No scored runs yet</text>';return}
const w=1000,h=170,max=4;const coords=pts.map((p,i)=>`${20+i*(w-40)/Math.max(1,pts.length-1)},${h-15-(p.mean_combined/max)*(h-35)}`).join(' ');
svg.setAttribute('viewBox',`0 0 ${w} ${h}`);svg.innerHTML=`<polyline fill="none" stroke="#0b7663" stroke-width="4" points="${coords}"/>`+pts.map((p,i)=>`<circle cx="${20+i*(w-40)/Math.max(1,pts.length-1)}" cy="${h-15-(p.mean_combined/max)*(h-35)}" r="5" fill="#f2b705"><title>${esc(p.model)} ${esc(p.mean_combined)}</title></circle>`).join('')}
async function makeKey(){const d=await api('/keys/me',{method:'POST',body:JSON.stringify({name:$('keyname').value||'api',org_id:state.organizations[0]?.id})});
$('newkey').innerHTML='Save now: <code>'+esc(d.api_key_once)+'</code>';load()}
async function revoke(id){await api('/keys/me/'+id,{method:'DELETE'});load()}
async function compare(){try{const d=await api(`/compare?base=${encodeURIComponent($('base').value)}&candidate=${encodeURIComponent($('candidate').value)}`);
$('compareout').textContent=JSON.stringify(d,null,2)}catch(e){$('compareout').textContent=e.message}}
async function members(){const org=state.organizations[0];if(!org)return;try{const d=await api(`/orgs/${org.id}/members`);
$('members').innerHTML=d.members.map(m=>`<p>${esc(m.email)} <span class="badge">${esc(m.role)}</span></p>`).join('')}catch(e){}}
async function addMember(){const org=state.organizations[0];try{const d=await api(`/orgs/${org.id}/invites`,{method:'POST',body:JSON.stringify({email:$('memberemail').value,role:$('memberrole').value})});alert(d.email_sent?'Invitation sent':'Invitation created, but email delivery is not configured on this deployment');members()}catch(e){alert(e.message)}}
async function webhooks(){const org=state.organizations[0];if(!org)return;try{const d=await api(`/orgs/${org.id}/webhooks`);$('webhooks').innerHTML=d.webhooks.map(w=>`<p>${esc(w.url)}<br><span class="badge">${w.is_active?'active':'disabled'}</span> ${esc(w.events.join(', '))}</p>`).join('')}catch(e){}}
async function makeWebhook(){const org=state.organizations[0];try{const d=await api(`/orgs/${org.id}/webhooks`,{method:'POST',body:JSON.stringify({url:$('webhookurl').value,events:['run.finished','run.failed','run.interrupted']})});$('webhooksecret').innerHTML='Save secret now: <code>'+esc(d.secret_once)+'</code>';webhooks()}catch(e){alert(e.message)}}
async function sendFeedback(){try{const d=await api('/beta/feedback',{method:'POST',body:JSON.stringify({category:$('fbcat').value,message:$('fbmsg').value,page:'/dashboard'})});$('fbout').textContent=d.note;$('fbmsg').value=''}catch(e){$('fbout').textContent=e.message}}
async function logout(){await api('/auth/logout',{method:'POST'});location.reload()}
handleTokens().then(load);
</script></body></html>"""
@router.get("/dashboard",response_class=HTMLResponse)
def dashboard(): return PAGE
@router.get("/login",response_class=HTMLResponse)
def login_page(): return PAGE
