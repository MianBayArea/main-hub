import os,json,secrets,datetime,re
from io import BytesIO
from zoneinfo import ZoneInfo
from cryptography.fernet import Fernet
from flask import request,session,abort,redirect,send_file
from werkzeug.security import generate_password_hash,check_password_hash

def install(app,db,page,now,digest,active_stores):
 with db() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS wizard(token TEXT PRIMARY KEY, secret TEXT, data BLOB, step INTEGER DEFAULT 1); CREATE TABLE IF NOT EXISTS wizard_files(id INTEGER PRIMARY KEY,token TEXT,kind TEXT,filename TEXT,content BLOB); CREATE TABLE IF NOT EXISTS wizard_done(user TEXT PRIMARY KEY,token TEXT,declared INTEGER DEFAULT 0);''')
 def cipher():
  key=os.getenv('ONBOARDING_ENCRYPTION_KEY')
  if not key: abort(503,'Onboarding encryption key must be configured by administrator')
  try: return Fernet(key.strip().encode())
  except ValueError: abort(503,"Invalid onboarding encryption key; administrator must verify Fernet configuration")
 def enc(d): return cipher().encrypt(json.dumps(d).encode())
 def dec(d): return json.loads(cipher().decrypt(d))
 def localdate(): return datetime.datetime.now(ZoneInfo('America/Los_Angeles')).date().isoformat()
 def csrf():
  if request.form.get('csrf')!=session.get('wizard_csrf') or not session.get('wizard_csrf'): abort(403)
 def invite(token):
  t=digest(token); session.setdefault('wizard_csrf',secrets.token_hex(24)); f=request.form
  with db() as c:
   r=c.execute('SELECT * FROM invitations WHERE token=?',(t,)).fetchone()
   if not r or r['status']!='Invited' or r['expires']<now(): abort(410)
   w=c.execute('SELECT * FROM wizard WHERE token=?',(t,)).fetchone()
   if request.method=='POST': csrf()
   if not w:
    names=r['display'].split(); d={'first_name':names[0] if names else '', 'last_name':' '.join(names[1:]),'email':r['email'],'phone':r['phone'] if 'phone' in r.keys() else ''}
    c.execute('INSERT OR IGNORE INTO wizard VALUES (?,?,?,1)',(t,'',enc(d)))
    w=c.execute('SELECT * FROM wizard WHERE token=?',(t,)).fetchone()
   if not w['secret']:
    # Until a password is set, only the browser that owns the draft may read it.
    if session.get('wizard_token')!=t:
     names=r['display'].split(); initial={'first_name':names[0] if names else '', 'last_name':' '.join(names[1:]),'email':r['email'],'phone':r['phone'] if 'phone' in r.keys() else ''}
     c.execute('UPDATE wizard SET data=?,step=1 WHERE token=? AND secret=?',(enc(initial),t,''))
     w=c.execute('SELECT * FROM wizard WHERE token=?',(t,)).fetchone()
    session['wizard_token']=t
   elif session.get('wizard_token')!=t:
    if request.method=='POST':
     pw=f.get('resume','')
     if not check_password_hash(w['secret'],pw): abort(403,'Incorrect password')
     session['wizard_token']=t; return redirect(request.path)
    return page('Resume Onboarding','<section><p>Enter the password you previously created to restore your saved progress.</p><form method="post"><input type="hidden" name="csrf" value="{{session.wizard_csrf}}"><input type="password" name="resume" required autocomplete="current-password"><button>Resume Onboarding</button></form></section>')
   d=dec(w['data']); step=w['step']; kinds=['I-9','W-4','DE 4','Food Handler','Sexual Harassment','ABC RBS']
   personal=['first_name','last_name','middle_name','preferred_name','email','phone','address','unit','city','state','zip','dob']
   payment=['direct_deposit','bank','holder','account_type','routing','account','dd_signature','dd_ack']
   if request.method=='POST':
    action=f.get('action','save')
    if action=='back': c.execute('UPDATE wizard SET step=? WHERE token=?',(max(1,step-1),t)); return redirect(request.path)
    for k in (personal if step==1 else payment if step==2 else ['signature','ack','lang'] if step==5 else []):
     if k in f: d[k]=f[k][:500]
    if step==2 and d.get('direct_deposit')=='no':
     for k in payment[1:]: d.pop(k,None)
    for kind in (kinds[:3] if step==3 else kinds[3:] if step==4 else []):
     for file in request.files.getlist(kind):
      if not file.filename: continue
      b=file.read();
      if not (b.startswith(b'%PDF-') or b.startswith(b'\xff\xd8\xff') or b.startswith(b'\x89PNG\r\n\x1a\n')): abort(400,'PDF/JPEG/PNG only')
      c.execute('INSERT INTO wizard_files(token,kind,filename,content) VALUES (?,?,?,?)',(t,kind,file.filename[:200],cipher().encrypt(b)))
    c.execute('UPDATE wizard SET data=? WHERE token=?',(enc(d),t))
    if action=='save': return {'saved':True}
    if step==1 and (any(not d.get(k) for k in ['first_name','last_name','email','phone','address','city','state','zip','dob']) or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',d['email'])): abort(400,'Complete personal information')
    if step==1 and not w['secret']:
     pw=f.get('password','')
     if len(pw)<10 or pw!=f.get('confirm_password'): abort(400,'Passwords must match and contain at least 10 characters')
     c.execute('UPDATE wizard SET secret=? WHERE token=? AND secret=?',(generate_password_hash(pw),t,''))
    if step==2 and (d.get('direct_deposit') not in ['yes','no'] or (d['direct_deposit']=='yes' and (not all(d.get(k) for k in payment[1:]) or not re.fullmatch(r'\d{9}',d['routing']) or not re.fullmatch(r'\d{4,17}',d['account'])))): abort(400,'Complete payment authorization')
    if step==3 and any(not c.execute('SELECT 1 FROM wizard_files WHERE token=? AND kind=?',(t,k)).fetchone() for k in kinds[:3]): abort(400,'Upload all three forms')
    if step<5: c.execute('UPDATE wizard SET step=? WHERE token=?',(step+1,t)); return redirect(request.path)
    doc=c.execute("SELECT id FROM documents WHERE kind='Handbook' AND lang=? ORDER BY id DESC LIMIT 1",(d.get('lang','en'),)).fetchone()
    if not doc or str(doc[0])!=f.get('document') or not d.get('signature') or d.get('ack')!='yes': abort(400,'Read and sign current handbook')
    email=d['email'].strip().lower()
    if c.execute('SELECT 1 FROM profiles WHERE name=?',(email,)).fetchone(): abort(409,'Account exists')
    c.execute('INSERT INTO users VALUES (?,?)',(email,w['secret'])); c.execute('INSERT INTO profiles VALUES (?,?,?,?,?,1)',(email,d['first_name']+' '+d['last_name'],r['role'],r['store'],r['dept']))
    c.execute('INSERT INTO employee_records(user,hire_date) VALUES (?,?)',(email,r['hire']))
    c.execute('INSERT INTO intake VALUES (?,?,?)',(email,json.dumps({k:d.get(k,'') for k in personal if k!='dob'}|{'direct_deposit':d['direct_deposit']}),now()))
    for k in kinds:
     if c.execute('SELECT 1 FROM wizard_files WHERE token=? AND kind=?',(t,k)).fetchone(): c.execute('INSERT INTO submissions(user,kind,status,stamp) VALUES (?,?,?,?)',(email,k,'Pending Review',now()))
    c.execute('INSERT INTO submissions(user,kind,document,signature,status,stamp) VALUES (?,?,?,?,?,?)',(email,'Handbook',doc[0],d['signature'],'Completed',now()))
    c.execute('UPDATE invitations SET status=?,email=? WHERE token=?',('Account Created',email,t)); c.execute('INSERT INTO wizard_done(user,token) VALUES (?,?)',(email,t)); session.clear(); session.update(user=email,csrf=secrets.token_hex(24)); return redirect('/first-hours')
   docs=c.execute('SELECT id,kind,filename FROM wizard_files WHERE token=?',(t,)).fetchall(); lang=request.args.get('lang',d.get('lang','en')); lang=lang if lang in ['en','es'] else 'en'; doc=c.execute("SELECT id FROM documents WHERE kind='Handbook' AND lang=? ORDER BY id DESC LIMIT 1",(lang,)).fetchone()
  return page(['Personal Information','Direct Deposit','Employment & Tax Documents','Training & Certificates','Employee Handbook'][step-1],TEMPLATE,step=step,d=d,r=r,personal=personal,kinds=kinds,docs=docs,doc=doc,lang=lang,today=localdate(),needs_password=not w['secret'])
 app.view_functions['invite']=invite
 @app.get('/invite/<token>/handbook/<int:id>')
 def wizard_handbook(token,id):
  if session.get('wizard_token')!=digest(token): abort(403)
  with db() as c: r=c.execute("SELECT content FROM documents WHERE id=? AND kind='Handbook'",(id,)).fetchone()
  if not r: abort(404)
  return send_file(BytesIO(r[0]),mimetype='application/pdf',max_age=0)
 @app.route('/first-hours',methods=['GET','POST'])
 def first_hours():
  u=session['user']
  with db() as c:
   if request.method=='POST':
    if request.form.get('choice') not in ['yes','no']: abort(400)
    if request.form['choice']=='yes':
     for store,day,start,end,meal in zip(*(request.form.getlist(k) for k in ['store','day','start','end','meal'])):
      if store not in active_stores() or not day or not start or not end: abort(400)
      c.execute('INSERT INTO punches(user,store,day,kind,actual,reason,signature,stamp,status) VALUES (?,?,?,?,?,?,?,?,?)',(u,store,day,'Missing Entire Shift',start+' – '+end+'; meal: '+meal,'Initial onboarding declaration',u,now(),'Pending'))
    c.execute('UPDATE wizard_done SET declared=1 WHERE user=?',(u,)); return redirect('/')
  return page('Registration Successful!','''<section><h2>Unrecorded Work Hours</h2><form method="post"><input type="hidden" name="csrf" value="{{session.csrf}}"><label>Have you worked any hours not recorded in the time clock?</label><select name="choice" required onchange="document.getElementById('shifts').hidden=this.value!='yes';document.getElementById('shifts').disabled=this.value!='yes'"><option value="">Select</option><option value="yes">Yes</option><option value="no">No</option></select><fieldset id="shifts" hidden disabled><div id="rows"><div class="shift"><select name="store">{% for s in stores %}<option>{{s}}</option>{% endfor %}</select><label>Work date</label><input type="date" name="day" required><label>Clock in</label><input type="time" name="start" required><label>Clock out</label><input type="time" name="end" required><input name="meal" placeholder="Meal break start/end or none"></div></div><button type="button" onclick="document.getElementById('rows').append(document.querySelector('.shift').cloneNode(true))">Add shift</button></fieldset><button>Submit & Continue</button></form></section>''')
 @app.before_request
 def wizard_gate():
  if request.endpoint in ['invite','wizard_handbook','first_hours','login','logout','static']: return
  if session.get('user'):
   with db() as c: r=c.execute('SELECT declared FROM wizard_done WHERE user=?',(session['user'],)).fetchone()
   if r and not r[0]: return redirect('/first-hours')
 @app.get('/hr/onboarding-files')
 def wizard_admin():
  with db() as c:
   u=c.execute('SELECT role FROM profiles WHERE name=?',(session.get('user'),)).fetchone()
   if not u or u[0]!='Admin': abort(403)
   rows=c.execute('SELECT w.user,f.id,f.kind,f.filename FROM wizard_done w JOIN wizard_files f ON f.token=w.token').fetchall()
  return page('Onboarding Documents','{% for r in rows %}<section>{{r.user}} · {{r.kind}} · <a href="/hr/onboarding-files/{{r.id}}">{{r.filename}}</a></section>{% endfor %}',rows=rows)
 @app.get('/hr/onboarding-files/<int:id>')
 def wizard_download(id):
  with db() as c:
   u=c.execute('SELECT role FROM profiles WHERE name=?',(session.get('user'),)).fetchone()
   if not u or u[0]!='Admin': abort(403)
   r=c.execute('SELECT f.* FROM wizard_files f JOIN wizard_done w ON w.token=f.token WHERE f.id=?',(id,)).fetchone()
   if not r: abort(404)
  return send_file(BytesIO(cipher().decrypt(r['content'])),as_attachment=True,download_name=r['filename'],max_age=0)
TEMPLATE='''<style>body.public main{max-width:680px;padding:16px}body.public .shell{padding:12px}#wizard section{padding:16px;border-radius:12px;margin:12px 0}#wizard .grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 12px}#wizard .grid>div{min-width:0}#wizard .wide{grid-column:1/-1}#wizard label{font-size:13px}#wizard input:not([type=checkbox]):not([type=file]),#wizard select{height:40px;min-height:40px;padding:8px 12px;border-radius:8px;font-size:16px;margin:4px 0 10px}#wizard h2{font-size:16px;margin:12px 0 6px}body.public h1{font-size:22px}#wizard button{border-radius:8px;padding:10px 16px}#wizard .upload-row{border:1px solid #e2e2e2;border-radius:10px;padding:12px;margin:10px 0}#wizard .upload-action{display:inline-block;border:1px solid #ddd;border-radius:8px;padding:8px 12px;margin:4px 4px 0 0;color:#A33D36;cursor:pointer}#wizard .upload-action input{position:absolute;width:1px;height:1px;opacity:0;margin:0;padding:0}#wizard .upload-action:focus-within{outline:2px solid #A33D36}#wizard iframe{max-height:260px}#wizard progress{accent-color:#A33D36}#save-status{font-size:12px;color:#666}@media(max-width:380px){ #wizard .grid{grid-template-columns:1fr}}</style><p>Step {{step}} of 5</p><progress value="{{step}}" max="5" style="width:100%"></progress><form id="wizard" method="post" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{{session.wizard_csrf}}"><section>{% if step==1 %}<p>{{r.store}} · {{r.dept}} · {{r.hire}}</p><div class="grid">{% for k in personal %}<div class="{{'wide' if k in ['email','address'] else ''}}"><label>{{k|replace('_',' ')|title}}</label><input name="{{k}}" value="{{d.get(k,'')}}" {% if k=='dob' %}type="date"{% endif %}></div>{% endfor %}</div>{% if needs_password %}<h2>Create Your Account</h2><label>Password</label><input type="password" name="password" minlength="10" required autocomplete="new-password"><label>Confirm Password</label><input type="password" name="confirm_password" minlength="10" required autocomplete="new-password">{% endif %}{% elif step==2 %}<label>Direct deposit</label><select name="direct_deposit" id="dd"><option value="">Select</option>{% for k in ['yes','no'] %}<option {% if d.get('direct_deposit')==k %}selected{% endif %}>{{k}}</option>{% endfor %}</select><fieldset id="bank">{% for k in ['bank','holder','account_type','routing','account','dd_signature'] %}<label>{{k|replace('_',' ')|title}}</label><input name="{{k}}" value="{{d.get(k,'')}}" {% if k in ['routing','account'] %}type="password"{% endif %}>{% endfor %}<label><input type="checkbox" name="dd_ack" value="yes" {% if d.get('dd_ack') %}checked{% endif %}>I authorize voluntary direct deposit of my net pay.</label></fieldset><script>function toggle(){bank.hidden=dd.value!='yes';bank.disabled=bank.hidden}dd.onchange=toggle;toggle()</script>{% elif step in [3,4] %}{% if step==4 %}<p>Optional now. Submit applicable certificates within 7 days of hire. ABC RBS applies to alcohol service roles.</p>{% endif %}{% for k in (kinds[:3] if step==3 else kinds[3:]) %}<div class="upload-row"><h2>{{k}}</h2>{% for f in docs if f.kind==k %}<p style="font-size:13px">Saved: {{f.filename}}</p>{% endfor %}<label class="upload-action">Take Photo<input type="file" name="{{k}}" accept="image/jpeg,image/png" capture="environment"></label><label class="upload-action">Upload File<input type="file" name="{{k}}" accept="application/pdf,image/jpeg,image/png" multiple></label></div>{% endfor %}{% else %}<a href="?lang=en">English</a> · <a href="?lang=es">Español</a><input type="hidden" name="lang" value="{{lang}}">{% if doc %}<input type="hidden" name="document" value="{{doc[0]}}"><iframe title="Handbook" src="{{request.path}}/handbook/{{doc[0]}}" style="width:100%;height:420px;border:1px solid #ddd"></iframe><p><a href="{{request.path}}/handbook/{{doc[0]}}" target="_blank">Open PDF</a></p><label><input type="checkbox" name="ack" value="yes" {% if d.get('ack') %}checked{% endif %}>I acknowledge receipt and reading of the handbook.</label><label>Electronic signature</label><input name="signature" value="{{d.get('signature','')}}"><label>Date</label><input readonly value="{{today}}">{% else %}<p>Administrator must publish a handbook first.</p>{% endif %}{% endif %}</section><p id="save-status" role="status">Draft restored</p>{% if step>1 %}<button name="action" value="back" formnovalidate>Back</button>{% endif %}<button name="action" value="next" {% if step==5 and not doc %}disabled{% endif %}>{{'Sign & Complete Registration' if step==5 else 'Save & Continue'}}</button></form><script>const form=document.getElementById('wizard'),status=document.getElementById('save-status');let timer,chain=Promise.resolve();function save(){const data=new FormData(form);data.set('action','save');data.delete('password');data.delete('confirm_password');for(const el of form.querySelectorAll('input[type=file]'))el.value='';status.textContent='Saving...';chain=chain.catch(()=>{}).then(async()=>{const r=await fetch(location.href,{method:'POST',body:data});if(!r.ok)throw Error();status.textContent='All changes saved';}).catch(()=>{status.textContent='Not saved — reselect files if needed and retry';});}form.addEventListener('input',e=>{if(['password','confirm_password'].includes(e.target.name))return;clearTimeout(timer);timer=setTimeout(save,500)});form.addEventListener('change',e=>{if(['password','confirm_password'].includes(e.target.name))return;clearTimeout(timer);save()});form.addEventListener('submit',async e=>{if(form.dataset.ready)return;e.preventDefault();clearTimeout(timer);await chain;form.dataset.ready='1';form.requestSubmit(e.submitter)});</script>'''
