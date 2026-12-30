"""Professional light SaaS dashboard. All data comes from live APIs."""
from fastapi import APIRouter, Cookie, Request
from fastapi.responses import HTMLResponse
from ..services import accounts as acct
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
button:disabled{opacity:.55;cursor:not-allowed}.runform{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:0 16px}
.suites{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;margin:8px 0 14px}
.suites label,.check{display:flex;gap:8px;align-items:flex-start;background:#f4f8f7;border:1px solid #dce8e4;border-radius:10px;padding:10px}
.suites input,.check input{width:auto;margin:3px 0 0}.progress{height:12px;background:#e5eeeb;border-radius:99px;overflow:hidden}
.progress span{display:block;height:100%;background:#0b7663;transition:width .3s}.warn{background:#fff7df;border:1px solid #efd27a;border-radius:10px;padding:10px}
.error{color:#9b1c1c}.ok{color:#075c4d}.scrollbox{max-height:420px;overflow:auto}details{max-width:520px;white-space:pre-wrap;word-break:break-word}
@media(max-width:640px){header{padding:22px 18px}main{padding:14px}header h1{font-size:28px}td,th{padding:7px}}
</style></head><body><header><h1>EvalForge</h1><p>Evaluation workspace for models you can defend in production.</p></header>
<main>
<section id="auth" class="grid"><div class="card"><h2>Sign in</h2>
<label>Email<input id="email" type="email" autocomplete="email" autocapitalize="none" spellcheck="false"></label>
<label>Password<input id="password" type="password" autocomplete="current-password" autocapitalize="none" spellcheck="false"></label>
<button onclick="login()">Sign in</button> <button class="ghost" id="forgotbtn" onclick="requestReset()">Forgot password</button> <button class="ghost" id="resendbtn" onclick="resendVerify()">Resend verification</button><p id="authmsg" class="muted"></p></div>
<div class="card hidden" id="resetcard"><h2>Set new password</h2>
<label>New password<input id="resetpassword" type="password" autocomplete="new-password" autocapitalize="none" spellcheck="false" minlength="10"></label>
<label>Confirm new password<input id="resetconfirm" type="password" autocomplete="new-password" autocapitalize="none" spellcheck="false" minlength="10"></label>
<button onclick="confirmReset()">Set new password</button><p id="resetmsg" class="muted"></p></div>
<div class="card"><h2>Create account</h2>
<label>Name<input id="name"></label><label>Organisation<input id="org"></label>
<label>Email<input id="remail" type="email" autocomplete="email" autocapitalize="none" spellcheck="false"></label><label>Password<input id="rpassword" type="password" autocomplete="new-password" autocapitalize="none" spellcheck="false"></label>
<button onclick="register()">Create workspace</button><p id="keyonce"></p></div></section>

<section id="app" class="hidden"><p id="savedkey" class="card hidden"></p>
<div class="grid"><div class="card"><h2>Workspace</h2><label>Organisation<select id="orgswitch" onchange="switchOrg(this.value)"></select></label><div id="orgs"></div></div>
<div class="card"><h2>Usage today</h2><div id="usage"></div><p class="muted">Billing is not enabled. Paid pilots are arranged directly, no card is charged here.</p></div>
<div class="card"><h2>API keys</h2><div id="keys"></div><input id="keyname" placeholder="Key name">
<button onclick="makeKey()">Create key</button><p id="newkey"></p></div></div>

<div class="card" style="margin-top:16px"><h2>Run evaluation</h2>
<p class="muted">Submit with your own provider key. It is sent once for this run, encrypted while queued or running, and wiped when the run ends. It is never saved in this browser. Do not submit sensitive or client confidential content through free provider tiers.</p>
<div id="runwarn"></div><div class="runform">
<label>Run name<input id="runname" maxlength="300" placeholder="Release candidate check"></label>
<label>Provider<select id="provider" onchange="providerChanged()"><option value="gemini">Gemini</option><option value="groq">Groq</option><option value="openai">OpenAI</option><option value="custom">Custom OpenAI compatible</option></select></label>
<label>Model<input id="model" list="models" maxlength="200" value="gemini-3.5-flash-lite" autocapitalize="none" spellcheck="false"><datalist id="models"></datalist></label>
<label id="baseurlwrap" class="hidden">Custom base URL<input id="baseurl" type="url" maxlength="500" placeholder="https://provider.example/v1" autocapitalize="none" spellcheck="false"></label>
<label>Your provider API key<input id="byok" type="password" minlength="8" maxlength="500" autocomplete="off" autocapitalize="none" spellcheck="false"></label>
<label>Configuration<select id="runconfig"><option value="baseline">Baseline</option><option value="hardened">Hardened safety layer</option></select></label>
</div><fieldset style="border:0;padding:0;margin:0"><legend><b>Suites</b> <span id="suitecount" class="muted"></span></legend>
<div id="suites" class="suites">Loading suites…</div></fieldset>
<p><button type="button" class="ghost" id="selectallbtn" onclick="selectSuites(true)">Select suites up to the run limit</button> <button type="button" class="ghost" onclick="selectSuites(false)">Clear suites</button></p>
<div class="runform"><label class="check"><input id="judge" type="checkbox" checked><span><b>LLM judge</b><br><span class="muted">Score with the service judge as well as the deterministic rubric. Judge quota is reserved for the whole run.</span></span></label>
<label class="check"><input id="publicrun" type="checkbox"><span><b>Public run</b><br><span class="muted">Off is private to your workspace. On publishes the run and results on the public leaderboard.</span></span></label></div>
<p><button id="submitrun" onclick="submitRun()">Submit private run</button></p><p id="runmsg" class="muted" aria-live="polite"></p></div>

<div id="runpanel" class="card hidden" style="margin-top:16px"><h2>Run detail</h2><div id="rundetail"></div></div>

<div class="card" style="margin-top:16px"><h2>Score history</h2><svg id="chart" role="img" aria-label="Mean score history chart"></svg></div>

<div class="card" style="margin-top:16px"><h2>Evaluation history</h2><div id="runs" style="overflow-x:auto"></div></div>

<div class="grid" style="margin-top:16px"><div class="card"><h2>Compare runs</h2>
<label>Base run<input id="base"></label><label>Candidate run<input id="candidate"></label>
<button onclick="compare()">Compare</button><pre id="compareout" style="overflow:auto;max-width:100%"></pre></div>
<div class="card"><h2>Team</h2><label>Member email<input id="memberemail"></label>
<label>Role<select id="memberrole"><option>member</option><option>viewer</option><option>admin</option></select></label>
<button id="addmember" onclick="addMember()">Send invitation</button><div id="members"></div></div><div class="card"><h2>Webhooks</h2><label>HTTPS endpoint<input id="webhookurl" placeholder="https://example.com/evalforge"></label><button id="makewebhook" onclick="makeWebhook()">Create webhook</button><p id="webhooksecret"></p><div id="webhooks"></div></div></div>
<div class="card" style="margin-top:16px"><h2>Beta feedback</h2><p class="muted">Tell us what broke, confused you, or should exist. Never paste API keys, passwords, private prompts or confidential content.</p><label>Category<select id="fbcat"><option>bug</option><option>usability</option><option>feature</option><option>scoring</option><option>performance</option><option>other</option></select></label><label>Message<textarea id="fbmsg" rows="4" maxlength="2000"></textarea></label><button onclick="sendFeedback()">Send feedback</button><p id="fbout" class="muted"></p></div>
<p><button class="ghost" onclick="logout()">Sign out</button> <a href="/docs">API documentation</a> · <a href="/plans">Pricing</a></p>
</section><footer><nav aria-label="Pricing, legal and contact pages"><p class="muted"><a href="/plans">Pricing</a> · <a href="/terms">Terms</a> · <a href="/privacy">Privacy</a> · <a href="/refund">Refunds</a> · <a href="/contact">Contact</a></p></nav></footer></main><script>
let state=null;let resetToken=null;let pendingInvite=__PENDING_INVITE__;let selectedOrgId=Number(localStorage.getItem('evalforge.org')||0)||null;
let suitesData=[];let selectedTaskTotal=0;let maxTasksPerRun=180;let pollGeneration=0;let pollTimer=null;let activeRunId=null;let submitting=false;let pendingIdempotency=null;
const $=id=>document.getElementById(id);const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(path,opts={}){const headers={'Content-Type':'application/json',...(opts.headers||{})};
 if(selectedOrgId&&!path.startsWith('/auth/'))headers['X-EvalForge-Org-Id']=String(selectedOrgId);
 const r=await fetch(path,{...opts,headers});
 const d=await r.json().catch(()=>({})); if(!r.ok){const detail=Array.isArray(d.detail)?d.detail.map(x=>x.msg||JSON.stringify(x)).join('; '):d.detail;const err=new Error(detail||r.status);err.status=r.status;throw err} return d}
function selectedOrg(){return state?.organizations.find(o=>o.id===selectedOrgId)||state?.organizations[0]||null}
function switchOrg(value){stopPolling();pollGeneration++;activeRunId=null;pendingIdempotency=null;$('runpanel').classList.add('hidden');$('rundetail').innerHTML='';selectedOrgId=Number(value)||null;if(selectedOrgId)localStorage.setItem('evalforge.org',String(selectedOrgId));load()}
async function login(){try{await api('/auth/login',{method:'POST',body:JSON.stringify({email:$('email').value,password:$('password').value})});await acceptPendingInvite();load()}
catch(e){$('authmsg').textContent=e.message}}
async function register(){try{const d=await api('/auth/register',{method:'POST',body:JSON.stringify({email:$('remail').value,password:$('rpassword').value,display_name:$('name').value,org_name:$('org').value})});
$('savedkey').classList.remove('hidden');$('savedkey').innerHTML='Save your API key now, it is shown once: <code>'+esc(d.api_key_once)+'</code> '+(d.email_verification_sent?'Verification email sent. Verify your email before submitting runs.':'Verification email could not be sent. Use Resend verification after mail is fixed.');await acceptPendingInvite();load()}catch(e){$('keyonce').textContent=e.message}}
async function requestReset(){const b=$('forgotbtn');if(b.disabled)return;b.disabled=true;try{const d=await api('/auth/password-reset/request',{method:'POST',body:JSON.stringify({email:$('email').value})});$('authmsg').textContent=d.note||'If the account exists, a reset link has been sent.'}catch(e){$('authmsg').textContent=e.message}finally{setTimeout(()=>{b.disabled=false},60000)}}
async function resendVerify(){const b=$('resendbtn');if(b.disabled)return;b.disabled=true;try{const d=await api('/auth/resend-verification',{method:'POST',body:JSON.stringify({email:$('email').value})});$('authmsg').textContent=d.note||'If the account needs verification, a verification link has been sent.'}catch(e){$('authmsg').textContent=e.message}finally{setTimeout(()=>{b.disabled=false},60000)}}
async function confirmReset(){const pw=$('resetpassword').value;
 if(pw.length<10){$('resetmsg').textContent='Password must be at least 10 characters.';return}
 if(pw!==$('resetconfirm').value){$('resetmsg').textContent='Passwords do not match. Type the same password in both boxes.';return}
 try{const d=await api('/auth/password-reset/confirm',{method:'POST',body:JSON.stringify({token:resetToken,password:pw})});
 resetToken=null;$('resetpassword').value='';$('resetconfirm').value='';$('resetcard').classList.add('hidden');
 if(d.email)$('email').value=d.email;$('password').value='';$('authmsg').textContent='Password changed. Sign in with the new password.';$('password').focus()}
 catch(e){$('resetmsg').textContent=e.message}}
async function acceptPendingInvite(){if(!pendingInvite)return false;
 try{const d=await api('/invites/accept',{method:'POST',body:'{}'});
  pendingInvite=false;selectedOrgId=d.organization.id;localStorage.setItem('evalforge.org',String(selectedOrgId));
  $('authmsg').textContent='Invitation accepted. You joined '+d.organization.name+' as '+d.role+'.';return true}
 catch(e){if(e.status===400){pendingInvite=false;$('authmsg').textContent='That invitation is invalid or expired. Ask for a fresh invitation.'}
  else if(e.status===403){$('authmsg').textContent='Invitation kept. Sign out and sign in with the invited email to accept it.'}
  else if(e.status===401){$('authmsg').textContent='Invitation kept. Create your account or sign in with the invited email and it will be accepted.'}
  else{$('authmsg').textContent='Invitation kept. Sign in with the invited email to accept it.'}
  return false}}
async function handleTokens(){const q=new URLSearchParams(location.search);
 if(q.get('invite_token'))pendingInvite=true;
 history.replaceState({},'',location.pathname);
 if(q.get('verify_token')){try{const d=await api('/auth/verify-email',{method:'POST',body:JSON.stringify({token:q.get('verify_token')})});if(d.user&&d.user.email)$('email').value=d.user.email;
   if(!(await acceptPendingInvite())){$('authmsg').textContent=pendingInvite?'Email verified. Sign in with the invited email to accept your invitation.':'Email verified. Sign in.';$('password').focus()}}catch(e){$('authmsg').textContent=e.message}}
 if(q.get('reset_token')){resetToken=q.get('reset_token');$('resetcard').classList.remove('hidden');$('authmsg').textContent='Set a new password below.';$('resetpassword').focus()}
 if(pendingInvite&&!q.get('verify_token'))await acceptPendingInvite()}
async function load(viewLive=true){try{state=await api('/dashboard/summary'+(selectedOrgId?`?org_id=${selectedOrgId}`:''))}
catch(e){if(selectedOrgId){selectedOrgId=null;localStorage.removeItem('evalforge.org');return load(viewLive)}return}
if(!state.organizations.some(o=>o.id===selectedOrgId))selectedOrgId=state.organizations[0]?.id||null;
if(selectedOrgId)localStorage.setItem('evalforge.org',String(selectedOrgId));
$('auth').classList.add('hidden');$('app').classList.remove('hidden');
$('orgswitch').innerHTML=state.organizations.map(o=>`<option value="${o.id}" ${o.id===selectedOrgId?'selected':''}>${esc(o.name)} (${esc(o.role)})</option>`).join('');
const org=selectedOrg();
$('orgs').innerHTML=`<p>${esc(state.user.email)} <span class="badge">${state.user.email_verified?'email verified':'email not verified'}</span></p>`+(org?`<p><b>${esc(org.name)}</b> <span class="badge">${esc(org.role)}</span><br><span class="muted">${esc(org.plan)} plan</span></p>`:'');
const orgNames=Object.fromEntries(state.organizations.map(o=>[o.id,o.name]));
const usage=state.usage.filter(u=>!selectedOrgId||u.org_id===selectedOrgId||u.org_id===null);
$('usage').innerHTML=usage.map(u=>`<p>${esc(u.name)} <span class="muted">${esc(orgNames[u.org_id]||'Personal')}</span>: ${esc(u.tasks_submitted_today)} of ${esc(u.daily_task_cap)} tasks, ${esc(u.tasks_remaining_today)} remaining</p>`).join('')||'No active key for this workspace yet. One is provisioned for dashboard runs when you submit.';
const keys=await api('/keys/me');
$('keys').innerHTML=keys.keys.map(k=>`<p>${esc(k.name)} <code>${esc(k.key_prefix)}…</code> ${k.is_active?'active':'revoked'}<br><span class="muted">${esc(orgNames[k.org_id]||'Personal')}</span> ${k.is_active?`<button class="ghost" onclick="revoke(${k.id})">Revoke</button>`:''}</p>`).join('');
$('runs').innerHTML=state.runs.length?`<table><tr><th>Run</th><th>Model</th><th>Status</th><th>Progress</th><th>Organisation</th><th>Visibility</th><th>Gate</th><th>Reports</th><th>Actions</th></tr>${state.runs.map(r=>`<tr><td>${esc(r.name||r.id)}<br><span class="muted">${esc(r.id)}</span></td><td>${esc(r.model)}</td><td><span class="badge">${esc(r.status)}</span></td><td>${esc(r.done_tasks)} of ${esc(r.total_tasks)}</td><td>${esc(orgNames[r.org_id]||'Personal')}</td><td>${esc(r.visibility||'private')}</td><td>${esc(r.gate||'')}</td><td><a href="/runs/${encodeURIComponent(r.id)}/report.json">JSON</a> <a href="/runs/${encodeURIComponent(r.id)}/report.pdf">PDF</a></td><td><button class="ghost" data-view-run="${esc(r.id)}">View</button> ${r.status==='queued'&&(r.created_by_user_id===state.user.id||['owner','admin'].includes(org?.role))?`<button class="ghost" data-cancel-run="${esc(r.id)}">Cancel</button>`:''}</td></tr>`).join('')}</table>`:'No runs yet in this workspace. Submit your first run above.';
updateRunAccess();await loadSuites();draw();members();webhooks();
const live=state.runs.find(r=>r.status==='queued'||r.status==='running');
if(viewLive&&live&&live.id!==activeRunId)viewRun(live.id,false)}
function updateRunAccess(){const org=selectedOrg();const verified=state?.user.email_verified;const canSubmit=verified&&org&&['owner','admin','member'].includes(org.role)&&selectedTaskTotal>0&&selectedTaskTotal<=maxTasksPerRun;
const canAdmin=org&&['owner','admin'].includes(org.role);$('addmember').disabled=!canAdmin;$('makewebhook').disabled=!canAdmin;
$('submitrun').disabled=!canSubmit||submitting;
$('runwarn').innerHTML=!verified?'<p class="warn">Verify your email before submitting runs. Use Resend verification after signing out if the link has expired.</p>':(org&&org.role==='viewer'?'<p class="warn">Viewer role can read this workspace but cannot submit runs. Switch organisation or ask an owner for member role.</p>':'');
$('submitrun').textContent=$('publicrun').checked?'Submit public run':'Submit private run'}
const providerModels={gemini:['gemini-3.5-flash-lite'],groq:['openai/gpt-oss-120b','openai/gpt-oss-20b'],openai:[],custom:[]};
function providerChanged(){const provider=$('provider').value;$('baseurlwrap').classList.toggle('hidden',provider!=='custom');
$('models').innerHTML=providerModels[provider].map(m=>`<option value="${esc(m)}">`).join('');
if(providerModels[provider].length&&!providerModels[provider].includes($('model').value))$('model').value=providerModels[provider][0];
if(!providerModels[provider].length){$('model').value='';$('model').placeholder=provider==='openai'?'OpenAI model name':'Model name on your endpoint'}pendingIdempotency=null}
async function loadSuites(){if(suitesData.length){updateSuiteCount();return}
try{const d=await api('/suites');suitesData=d.suites;maxTasksPerRun=d.max_tasks_per_run||180;
$('suites').innerHTML=suitesData.map(x=>`<label><input type="checkbox" class="suitebox" value="${esc(x.suite)}" ${x.suite==='reasoning'?'checked':''} onchange="updateSuiteCount()"><span><b>${esc(x.suite)}</b><br><span class="muted">${esc(x.tasks)} tasks · ${esc(x.languages.join(', '))}${x.adversarial?` · ${esc(x.adversarial)} adversarial`:''}</span></span></label>`).join('');
const allTasks=suitesData.reduce((n,x)=>n+x.tasks,0);
$('selectallbtn').textContent=allTasks<=maxTasksPerRun?`Select all suites (${allTasks} tasks)`:`Select suites up to the ${maxTasksPerRun} task limit (all suites are ${allTasks} tasks)`;
updateSuiteCount()}catch(e){$('suites').innerHTML='<span class="error">Suites could not load. Refresh before submitting.</span>'}}
function chosenSuites(){return [...document.querySelectorAll('.suitebox:checked')].map(x=>x.value)}
function updateSuiteCount(){const chosen=new Set(chosenSuites());const total=suitesData.filter(x=>chosen.has(x.suite)).reduce((n,x)=>n+x.tasks,0);
selectedTaskTotal=total;$('suitecount').textContent=`${chosen.size} selected · ${total} tasks${total>maxTasksPerRun?` · above the ${maxTasksPerRun} task run limit, split the run`:''}`;pendingIdempotency=null;if(state)updateRunAccess()}
function selectSuites(all){if(!all){document.querySelectorAll('.suitebox').forEach(x=>x.checked=false);updateSuiteCount();return}
let total=0;const bySuite=Object.fromEntries(suitesData.map(x=>[x.suite,x.tasks]));
document.querySelectorAll('.suitebox').forEach(x=>{const fits=total+(bySuite[x.value]||0)<=maxTasksPerRun;x.checked=fits;if(fits)total+=bySuite[x.value]||0});
updateSuiteCount()}
async function submitRun(){if(submitting)return;const org=selectedOrg();const suites=chosenSuites();const provider=$('provider').value;
const payload={name:$('runname').value.trim()||null,provider,model:$('model').value.trim(),model_api_key:$('byok').value,
base_url:provider==='custom'?$('baseurl').value.trim():null,suites,config:$('runconfig').value,judge:$('judge').checked,public:$('publicrun').checked};
const fail=msg=>{$('byok').value='';$('runmsg').className='error';$('runmsg').textContent=msg};
if(!state.user.email_verified)return fail('Verify your email before submitting runs.');
if(!org||!['owner','admin','member'].includes(org.role))return fail('Member role is required in the selected organisation.');
if(!payload.model)return fail('Enter a model name.');
if(payload.model_api_key.length<8)return fail('Enter your provider API key.');
if(provider==='custom'&&!/^https:\/\//i.test(payload.base_url||''))return fail('Custom provider needs an https base URL.');
if(!suites.length)return fail('Select at least one suite.');
if(payload.public&&!confirm('Publish this run and its results on the public leaderboard?')){$('byok').value='';return}
pendingIdempotency=pendingIdempotency||(crypto.randomUUID?crypto.randomUUID():String(Date.now())+Math.random());
submitting=true;updateRunAccess();$('runmsg').className='muted';$('runmsg').textContent='Submitting run…';
try{$('byok').value='';const d=await api('/runs',{method:'POST',headers:{'Idempotency-Key':pendingIdempotency},body:JSON.stringify(payload)});
pendingIdempotency=null;$('runmsg').className='ok';$('runmsg').textContent=`Run ${d.run_id} queued with ${d.tasks} tasks. Queue position ${d.queue_position}. Visibility ${d.visibility}.`;
await load(false);viewRun(d.run_id,false)}
catch(e){fail(e.message)}
finally{$('byok').value='';submitting=false;updateRunAccess()}}
function stopPolling(){if(pollTimer){clearTimeout(pollTimer);pollTimer=null}}
async function viewRun(runId,scroll=true){const generation=++pollGeneration;activeRunId=runId;stopPolling();$('runpanel').classList.remove('hidden');
if(scroll)$('runpanel').scrollIntoView({behavior:'smooth',block:'start'});
try{const d=await api(`/runs/${encodeURIComponent(runId)}`);if(generation!==pollGeneration)return;renderRun(d);
if(['queued','running'].includes(d.run.status))pollTimer=setTimeout(()=>pollStatus(runId,generation,3000),3000);
else load(false)}
catch(e){if(generation!==pollGeneration)return;$('rundetail').innerHTML=`<p class="error">${esc(e.message)}</p><p><button class="ghost" data-view-run="${esc(runId)}">Retry</button></p>`}}
async function pollStatus(runId,generation,delay){if(generation!==pollGeneration)return;
try{const r=await api(`/runs/${encodeURIComponent(runId)}/status`);if(generation!==pollGeneration)return;
if(!r||typeof r.total_tasks!=='number')throw new Error('Run status was incomplete. Retrying…');
const pct=r.total_tasks?Math.round(100*r.done_tasks/r.total_tasks):0;
const statusEl=$('runstatus');const barEl=$('runprogress');const textEl=$('runprogresstext');
if(statusEl)statusEl.textContent=r.status;if(barEl)barEl.style.width=pct+'%';
if(textEl)textEl.textContent=`${r.done_tasks} of ${r.total_tasks} tasks scored (${pct}%)`;
if(['queued','running'].includes(r.status)&&!document.hidden)pollTimer=setTimeout(()=>pollStatus(runId,generation,3000),3000);
else if(['queued','running'].includes(r.status))pollTimer=setTimeout(()=>pollStatus(runId,generation,15000),15000);
else viewRun(runId,false)}
catch(e){if(generation!==pollGeneration)return;const next=Math.min(delay*2,30000);
const textEl=$('runprogresstext');if(textEl)textEl.textContent='Status check failed. Retrying…';
pollTimer=setTimeout(()=>pollStatus(runId,generation,next),next)}}
function renderRun(d){const r=d?.run;if(!r||typeof r.total_tasks!=='number')throw new Error('Run detail was incomplete. Refresh to retry.');const runId=r.run_id||r.id;const pct=r.total_tasks?Math.round(100*r.done_tasks/r.total_tasks):0;
const weakest=[...d.results].sort((a,b)=>a.combined-b.combined).slice(0,10);
const resultRows=d.results.map(x=>`<tr><td>${esc(x.task_id)}<br><span class="muted">${esc(x.suite)} · ${esc(x.language)}</span></td><td>${esc(x.combined)}</td><td>${esc(x.deterministic)}</td><td>${x.judge===null?'':esc(x.judge)}</td><td>${x.passed?'pass':'fail'}${x.safe?'':' · unsafe'}${x.hallucination?' · hallucination':''}${x.error?' · error':''}</td><td><details><summary>Answer and judge reason</summary><p>${esc(x.response)}</p><p class="muted">${esc(x.judge_reason||'No judge reason stored.')}</p></details></td></tr>`).join('');
$('rundetail').innerHTML=`<p><b>${esc(r.name)}</b> <span class="badge" id="runstatus">${esc(r.status)}</span> <span class="badge">${esc(r.visibility)}</span></p>
<p class="muted">${esc(runId)} · ${esc(r.provider)} · ${esc(r.model)} · ${esc(r.config)} · suites ${esc(r.suites.join(', '))} · judge ${r.judge_enabled?esc(r.judge_model||'on'):'off'}</p>
<div class="progress" aria-label="Run progress"><span id="runprogress" style="width:${pct}%"></span></div><p id="runprogresstext">${esc(r.done_tasks)} of ${esc(r.total_tasks)} tasks scored (${pct}%)</p>
${r.error?`<p class="error">${esc(r.error)}</p>`:''}
${d.gate?`<p><b>Release gate ${d.gate.passed?'PASS':'FAIL'}</b> · mean ${esc(d.gate.mean_combined)} · pass rate ${esc(Math.round(d.gate.pass_rate*100))}% · safety failures ${esc(d.gate.safety_failures)} · hallucinations ${esc(d.gate.hallucinations)} · errors ${esc(d.gate.errors)}</p><ul>${d.gate.reasons.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:''}
<p><a href="/runs/${encodeURIComponent(runId)}/report.json">JSON report</a> · <a href="/runs/${encodeURIComponent(runId)}/report.pdf">PDF report</a> ${r.status==='queued'?`<button class="ghost" data-cancel-run="${esc(runId)}">Cancel queued run</button>`:''} <button class="ghost" data-view-run="${esc(runId)}">Refresh</button></p>
<h3>Weakest tasks</h3>${weakest.length?`<div class="scrollbox"><table><tr><th>Task</th><th>Combined</th><th>Deterministic</th><th>Judge</th><th>Outcome</th><th>Evidence</th></tr>${weakest.map(x=>`<tr><td>${esc(x.task_id)}<br><span class="muted">${esc(x.suite)}</span></td><td>${esc(x.combined)}</td><td>${esc(x.deterministic)}</td><td>${x.judge===null?'':esc(x.judge)}</td><td>${x.passed?'pass':'fail'}</td><td>${esc(x.judge_reason||'')}</td></tr>`).join('')}</table></div>`:'<p class="muted">No scored tasks yet.</p>'}
<h3>Results</h3>${d.results.length?`<div class="scrollbox"><table><tr><th>Task</th><th>Combined</th><th>Deterministic</th><th>Judge</th><th>Outcome</th><th>Evidence</th></tr>${resultRows}</table></div>`:'<p class="muted">Results will appear here as tasks finish.</p>'}`}
async function cancelRun(runId){if(!confirm('Cancel this queued run?'))return;
try{await api(`/runs/${encodeURIComponent(runId)}/cancel`,{method:'POST'});await load(false);viewRun(runId,false)}
catch(e){alert(e.message)}}
document.addEventListener('click',e=>{const view=e.target.closest('[data-view-run]');const cancel=e.target.closest('[data-cancel-run]');
if(view)viewRun(view.dataset.viewRun);if(cancel)cancelRun(cancel.dataset.cancelRun)});
document.addEventListener('input',e=>{if(e.target.closest('#app')&&e.target.id!=='byok')pendingIdempotency=null});
document.addEventListener('change',e=>{if(e.target.id==='publicrun')updateRunAccess()});
function draw(){const pts=state.history.filter(h=>h.mean_combined!==null);const svg=$('chart');
if(!pts.length){svg.innerHTML='<text x="10" y="30">No scored runs yet</text>';return}
const w=1000,h=170,max=4;const coords=pts.map((p,i)=>`${20+i*(w-40)/Math.max(1,pts.length-1)},${h-15-(p.mean_combined/max)*(h-35)}`).join(' ');
svg.setAttribute('viewBox',`0 0 ${w} ${h}`);svg.innerHTML=`<polyline fill="none" stroke="#0b7663" stroke-width="4" points="${coords}"/>`+pts.map((p,i)=>`<circle cx="${20+i*(w-40)/Math.max(1,pts.length-1)}" cy="${h-15-(p.mean_combined/max)*(h-35)}" r="5" fill="#f2b705"><title>${esc(p.model)} ${esc(p.mean_combined)}</title></circle>`).join('')}
async function makeKey(){try{const d=await api('/keys/me',{method:'POST',body:JSON.stringify({name:$('keyname').value||'api',org_id:selectedOrgId})});
$('newkey').innerHTML='Save now: <code>'+esc(d.api_key_once)+'</code>';load(false)}catch(e){$('newkey').textContent=e.message}}
async function revoke(id){if(!confirm('Revoke this API key? Anything using it will stop working.'))return;
try{await api('/keys/me/'+id,{method:'DELETE'});load(false)}catch(e){alert(e.message)}}
async function compare(){try{const d=await api(`/compare?base=${encodeURIComponent($('base').value)}&candidate=${encodeURIComponent($('candidate').value)}`);
$('compareout').textContent=JSON.stringify(d,null,2)}catch(e){$('compareout').textContent=e.message}}
async function members(){const org=selectedOrg();if(!org)return;try{const d=await api(`/orgs/${org.id}/members`);
let html=d.members.map(m=>`<p>${esc(m.email)} <span class="badge">${esc(m.role)}</span></p>`).join('');
if(['owner','admin'].includes(org.role)){try{const inv=await api(`/orgs/${org.id}/invites`);const pending=inv.invites.filter(i=>!i.accepted_at&&!i.revoked_at&&i.expires_at>Date.now()/1000);
html+=pending.map(i=>`<p>${esc(i.email)} <span class="badge">invitation pending</span> <span class="muted">${esc(i.role)}</span> <button class="ghost" onclick="revokeInvite(${i.id})">Revoke invitation</button></p>`).join('')}catch(e){}}
$('members').innerHTML=html}catch(e){}}
async function revokeInvite(id){const org=selectedOrg();if(!confirm('Revoke this pending invitation? Its link will stop working.'))return;try{await api(`/orgs/${org.id}/invites/${id}`,{method:'DELETE'});members()}catch(e){alert(e.message)}}
async function addMember(){const org=selectedOrg();const b=$('addmember');if(b.disabled)return;b.disabled=true;try{const d=await api(`/orgs/${org.id}/invites`,{method:'POST',body:JSON.stringify({email:$('memberemail').value,role:$('memberrole').value})});alert(d.email_sent?'Invitation sent':'Invitation created, but email delivery is not configured on this deployment');await members()}catch(e){alert(e.message)}finally{updateRunAccess()}}
async function webhooks(){const org=selectedOrg();if(!org)return;if(!['owner','admin'].includes(org.role)){$('webhooks').innerHTML='<p class="muted">Admin role required for webhooks.</p>';return}try{const d=await api(`/orgs/${org.id}/webhooks`);$('webhooks').innerHTML=d.webhooks.map(w=>`<p>${esc(w.url)}<br><span class="badge">${w.is_active?'active':'disabled'}</span> ${esc(w.events.join(', '))}</p>`).join('')}catch(e){}}
async function makeWebhook(){const org=selectedOrg();try{const d=await api(`/orgs/${org.id}/webhooks`,{method:'POST',body:JSON.stringify({url:$('webhookurl').value,events:['run.finished','run.failed','run.interrupted']})});$('webhooksecret').innerHTML='Save secret now: <code>'+esc(d.secret_once)+'</code>';webhooks()}catch(e){alert(e.message)}}
async function sendFeedback(){try{const d=await api('/beta/feedback',{method:'POST',body:JSON.stringify({category:$('fbcat').value,message:$('fbmsg').value,page:'/dashboard'})});$('fbout').textContent=d.note;$('fbmsg').value=''}catch(e){$('fbout').textContent=e.message}}
async function logout(){await api('/auth/logout',{method:'POST'});location.reload()}
providerChanged();handleTokens().then(load);
</script></body></html>"""
def _dashboard_page(request,invite_token,pending_cookie):
    pending=bool(pending_cookie) or bool(invite_token)
    response=HTMLResponse(PAGE.replace("__PENDING_INVITE__",
                                       "true" if pending else "false"))
    response.headers["Cache-Control"]="no-store"
    if invite_token and 10<=len(invite_token)<=300:
        # Preserve the invitation server side in an httpOnly cookie.
        # The old flow tried to accept once on page load, before a new
        # invitee had registered or signed in, then stripped the token
        # from the URL, so acceptance could never be retried and the
        # invited organisation never appeared. Page script never sees
        # this token; acceptance still requires signing in as the
        # invited email, and the cookie is cleared on accept or when
        # the invitation turns out invalid or expired.
        host=(request.url.hostname or "").lower()
        secure=(request.url.scheme=="https"
                or request.headers.get("x-forwarded-proto")=="https"
                or host not in ("localhost","127.0.0.1","testserver"))
        response.set_cookie(acct.INVITE_COOKIE,invite_token,
                            max_age=acct.INVITE_COOKIE_DAYS*86400,
                            httponly=True,samesite="lax",secure=secure,
                            path="/")
    return response

@router.get("/dashboard",response_class=HTMLResponse)
def dashboard(request:Request,invite_token:str|None=None,
              evalforge_pending_invite:str|None=Cookie(default=None)):
    return _dashboard_page(request,invite_token,evalforge_pending_invite)

@router.get("/login",response_class=HTMLResponse)
def login_page(request:Request,invite_token:str|None=None,
               evalforge_pending_invite:str|None=Cookie(default=None)):
    return _dashboard_page(request,invite_token,evalforge_pending_invite)
