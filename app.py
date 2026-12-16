import os, sqlite3, secrets, datetime, re
from flask import Flask, request, session, redirect, abort, render_template_string
from werkzeug.security import generate_password_hash, check_password_hash
app=Flask(__name__); app.secret_key=os.getenv('SECRET_KEY') or secrets.token_hex(32)
app.config.update(MAX_CONTENT_LENGTH=1024*1024,SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Lax')
ROOT=os.getenv('DATA_DIR',os.path.dirname(__file__)); os.makedirs(ROOT,exist_ok=True)
STORES=['Milpitas','Cupertino','Mountain View','Redwood City','Campbell','Sunnyvale','Valley Fair']
def db():
 c=sqlite3.connect(os.path.join(ROOT,'mian.db')); c.row_factory=sqlite3.Row; return c
 def_unused=0
with db() as c:
 c.executescript('''CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY,password TEXT); CREATE TABLE IF NOT EXISTS profiles(name TEXT PRIMARY KEY,display TEXT,role TEXT,store TEXT,dept TEXT,active INTEGER); CREATE TABLE IF NOT EXISTS courses(id INTEGER PRIMARY KEY,category TEXT,title TEXT,content TEXT,version INTEGER); CREATE TABLE IF NOT EXISTS signatures(user TEXT,course INTEGER,signature TEXT,stamp TEXT,PRIMARY KEY(user,course)); CREATE TABLE IF NOT EXISTS punches(id INTEGER PRIMARY KEY,user TEXT,store TEXT,day TEXT,kind TEXT,original TEXT,actual TEXT,reason TEXT,signature TEXT,stamp TEXT,status TEXT); CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY,punch INTEGER,reviewer TEXT,status TEXT,notes TEXT,signature TEXT,stamp TEXT);''')
 if not c.execute("SELECT 1 FROM users WHERE name='admin'").fetchone():
  p=os.getenv('ADMIN_PASSWORD') or secrets.token_urlsafe(14); print('Initial admin password:',p,flush=True) if not os.getenv('ADMIN_PASSWORD') else None
  c.execute('INSERT INTO users VALUES (?,?)',('admin',generate_password_hash(p)))
 c.execute("INSERT OR IGNORE INTO profiles VALUES ('admin','Administrator','Admin','','Both',1)")
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
def user():
 with db() as c: return c.execute('SELECT * FROM profiles WHERE name=? AND active=1',(session.get('user'),)).fetchone()
@app.before_request
def guard():
 if request.endpoint=='login': return
 if not user(): return redirect('/login')
 if request.method=='POST' and (not session.get('csrf') or request.form.get('csrf')!=session['csrf']): abort(403)
def page(title,body,**kw):
 u=user(); return render_template_string('''<!doctype html><html><meta name="viewport" content="width=device-width,initial-scale=1"><title>MIAN</title><style> *{box-sizing:border-box}body{margin:0;background:#f4f7f4;color:#23382c;font:15px system-ui}header,nav{background:white;padding:16px 5%;display:flex;gap:16px;flex-wrap:wrap}header{justify-content:space-between;border-bottom:1px solid #dce5df}a{color:#35694d;text-decoration:none}main{max-width:900px;margin:auto;padding:24px}section{background:white;border:1px solid #dce5df;border-radius:12px;padding:20px;margin:14px 0}input,select,textarea{display:block;width:100%;padding:11px;margin:7px 0 15px;border:1px solid #cbd8ce;border-radius:7px;font:inherit}button{background:#397957;color:white;border:0;padding:12px 18px;border-radius:7px;cursor:pointer}small{color:#64766b}h1{font-size:25px}h2{font-size:19px}pre{white-space:pre-wrap;font:inherit}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}</style><header><b>MIAN / OPERATIONS</b>{% if u %}<span>{{u.display}} · {{u.role}} <a href="/logout">Sign out</a></span>{% endif %}</header>{% if u %}<nav><a href="/">Home</a><a href="/onboarding">Onboarding</a><a href="/training">Training</a><a href="/punch">Time Punch</a><a href="/profile">Profile</a>{% if u.role in ['Admin','Store Lead'] %}<a href="/review">Review</a><a href="/people">Employees</a>{% endif %}{% if u.role=='Admin' %}<a href="/courses">Course Setup</a>{% endif %}</nav>{% endif %}<main><h1>{{title}}</h1>{{body|safe}}</main></html>''',title=title,u=u,body=render_template_string(body,u=u,stores=STORES,**kw))
TOKEN='<input type="hidden" name="csrf" value="{{session.csrf}}">'
@app.route('/login',methods=['GET','POST'])
def login():
 if request.method=='POST':
  with db() as c: r=c.execute('SELECT users.* FROM users JOIN profiles USING(name) WHERE name=? AND active=1',(request.form.get('name'),)).fetchone()
  if r and check_password_hash(r['password'],request.form.get('password','')):
   session.clear(); session.update(user=r['name'],csrf=secrets.token_hex(24)); return redirect('/')
 return page('Sign in','<section><form method="post"><input name="name" placeholder="Username" required><input name="password" type="password" placeholder="Password" required><button>Sign in</button></form></section>')
@app.route('/logout')
def logout(): session.clear(); return redirect('/login')
@app.route('/')
def home(): return page('Welcome, '+user()['display'],'<p>{{u.store}} · {{u.dept}}</p><div class="grid">{% for url,title,desc in cards %}<section><a href="{{url}}"><h2>{{title}}</h2>{{desc}}</a></section>{% endfor %}</div>',cards=[('/onboarding','My Onboarding','Personal onboarding'),('/training','My Training','Assigned courses and signatures'),('/punch','Time Punch Correction','Submit and track requests'),('/profile','My Profile','Account details')])
@app.route('/profile',methods=['GET','POST'])
def profile():
 u=user()
 if request.method=='POST':
  with db() as c:
   p=c.execute('SELECT password FROM users WHERE name=?',(u['name'],)).fetchone()[0]
   if not check_password_hash(p,request.form.get('old','')) or len(request.form.get('new',''))<10: abort(400,'Invalid password or new password too short')
   c.execute('UPDATE users SET password=? WHERE name=?',(generate_password_hash(request.form['new']),u['name']))
  return redirect('/profile')
 return page('My Profile','<section>{{u.display}} · {{u.store}} · {{u.role}} · {{u.dept}}<form method="post">'+TOKEN+'<input type="password" name="old" placeholder="Current password" required><input type="password" name="new" minlength="10" placeholder="New password" required><button>Change password</button></form></section>')
@app.route('/people',methods=['GET','POST'])
def people():
 u=user(); admin=u['role']=='Admin'
 if not admin and u['role']!='Store Lead': abort(403)
 with db() as c:
  if request.method=='POST':
   f=request.form; store=f.get('store') if admin else u['store']; role=f.get('role'); name=f.get('name','').strip()
   if store not in STORES or role not in (['Store Lead','Shift Lead','Employee'] if admin else ['Shift Lead','Employee']) or f.get('dept') not in ['FOH','BOH','Both'] or not re.fullmatch(r'[\w.@-]{1,80}',name) or len(f.get('password',''))<10: abort(400)
   if c.execute('SELECT 1 FROM users WHERE name=?',(name,)).fetchone(): abort(400,'Username already exists')
   c.execute('INSERT INTO users VALUES (?,?)',(name,generate_password_hash(f['password']))); c.execute('INSERT INTO profiles VALUES (?,?,?,?,?,1)',(name,f['display'],role,store,f['dept'])); return redirect('/people')
  rows=c.execute('SELECT * FROM profiles WHERE role!=\'Admin\''+('' if admin else ' AND store=?'),() if admin else (u['store'],)).fetchall()
 return page('Employees','<section><h2>Create account</h2><form method="post">'+TOKEN+'''<input name="display" placeholder="Employee name" required><input name="name" placeholder="Username" required><input name="password" type="password" minlength="10" placeholder="Temporary password" required>{% if admin %}<label>Store</label><select name="store">{% for s in stores %}<option>{{s}}</option>{% endfor %}</select>{% endif %}<label>Role</label><select name="role">{% if admin %}<option>Store Lead</option>{% endif %}<option>Shift Lead</option><option>Employee</option></select><label>Department</label><select name="dept"><option>FOH</option><option>BOH</option><option>Both</option></select><button>Create</button></form></section>{% for r in rows %}<section><b>{{r.display}}</b><p>{{r.name}} · {{r.store}} · {{r.role}} · {{r.dept}}</p></section>{% endfor %}''',admin=admin,rows=rows)
@app.route('/courses',methods=['GET','POST'])
def courses():
 if user()['role']!='Admin': abort(403)
 with db() as c:
  if request.method=='POST':
   f=request.form
   if f.get('category') not in ['General','FOH','BOH','Onboarding'] or not f.get('title','').strip() or not f.get('content','').strip(): abort(400)
   v=c.execute('SELECT COALESCE(MAX(version),0)+1 FROM courses WHERE category=? AND title=?',(f['category'],f['title'])).fetchone()[0]; c.execute('INSERT INTO courses(category,title,content,version) VALUES (?,?,?,?)',(f['category'],f['title'],f['content'],v)); return redirect('/courses')
  rows=c.execute('SELECT * FROM courses ORDER BY id DESC').fetchall()
 return page('Course & Onboarding Setup','<section><form method="post">'+TOKEN+'''<select name="category">{% for x in ['General','FOH','BOH','Onboarding'] %}<option>{{x}}</option>{% endfor %}</select><input name="title" placeholder="Item title" required><textarea name="content" placeholder="Training material / onboarding instructions" required></textarea><button>Publish item / new version</button></form></section>{% for r in rows %}<section>{{r.category}} · {{r.title}} · V{{r.version}}</section>{% endfor %}''',rows=rows)
def allowed(u,cat): return cat in ['General','Onboarding'] or u['dept'] in [cat,'Both'] or u['role']=='Admin'
@app.route('/training')
@app.route('/onboarding')
def training():
 u=user(); onboarding=request.path=='/onboarding'
 with db() as c: rows=[r for r in c.execute('SELECT c.*,s.signature,s.stamp FROM courses c LEFT JOIN signatures s ON s.course=c.id AND s.user=? WHERE c.version=(SELECT MAX(version) FROM courses WHERE category=c.category AND title=c.title) ORDER BY category,title',(u['name'],)) if allowed(u,r['category']) and (r['category']=='Onboarding')==onboarding]
 return page('My Onboarding' if onboarding else 'My Training','''{% for r in rows %}<section><small>{{r.category}} · Version {{r.version}}</small><h2>{{r.title}}</h2><pre>{{r.content}}</pre>{% if r.signature %}<b>Signed · {{r.signature}}</b><p>{{r.stamp}}</p>{% else %}<form method="post" action="/sign/{{r.id}}">'''+TOKEN+'''<label><input style="width:auto;display:inline" type="checkbox" name="ack" required> I have reviewed and understood this item.</label><input name="signature" placeholder="Type your full name as electronic signature" required><button>Sign & Complete</button></form>{% endif %}</section>{% else %}<section>No items published yet.</section>{% endfor %}''',rows=rows)
@app.post('/sign/<int:id>')
def sign(id):
 u=user()
 with db() as c:
  r=c.execute('SELECT * FROM courses WHERE id=?',(id,)).fetchone()
  if not r or not allowed(u,r['category']): abort(403)
  if not request.form.get('ack') or not request.form.get('signature','').strip(): abort(400)
  c.execute('INSERT OR IGNORE INTO signatures VALUES (?,?,?,?)',(u['name'],id,request.form['signature'].strip(),now()))
 return redirect('/onboarding' if r['category']=='Onboarding' else '/training')
@app.route('/punch',methods=['GET','POST'])
def punch():
 u=user()
 with db() as c:
  if request.method=='POST':
   f=request.form
   if f.get('store') not in STORES or f.get('kind') not in KINDS or any(not f.get(k,'').strip() for k in ['day','actual','reason','signature']): abort(400)
   try: datetime.date.fromisoformat(f['day'])
   except ValueError: abort(400)
   c.execute('INSERT INTO punches(user,store,day,kind,original,actual,reason,signature,stamp,status) VALUES (?,?,?,?,?,?,?,?,?,?)',(u['name'],f['store'],f['day'],f['kind'],f.get('original',''),f['actual'],f['reason'],f['signature'],now(),'Pending')); return redirect('/punch')
  rows=c.execute('SELECT * FROM punches WHERE user=? ORDER BY id DESC',(u['name'],)).fetchall()
 return page('Time Punch Correction','<section><form method="post">'+TOKEN+'''<label>Work location</label><select name="store">{% for s in stores %}<option {% if s==u.store %}selected{% endif %}>{{s}}</option>{% endfor %}</select><label>Work date</label><input type="date" name="day" required><label>Correction type</label><select name="kind">{% for k in kinds %}<option>{{k}}</option>{% endfor %}</select><input name="original" placeholder="Original punch (if any)"><textarea name="actual" placeholder="Actual time(s), including meal start/end if applicable" required></textarea><textarea name="reason" placeholder="Reason" required></textarea><input name="signature" placeholder="Type full name as signature" required><button>Submit request</button></form></section>{% for r in rows %}<section><b>{{r.store}} · {{r.day}} · {{r.status}}</b><p>{{r.kind}} · {{r.actual}}</p>{{r.reason}}</section>{% endfor %}''',rows=rows,kinds=KINDS)
KINDS=['Missing Clock In','Missing Clock Out','Meal Break Correction','Incorrect Punch Time','Missing Entire Shift','Other']
def canreview(u,r): return u['name']!=r['user'] and (u['role']=='Admin' or (u['role']=='Store Lead' and u['store']==r['store']))
@app.route('/review',methods=['GET','POST'])
def review():
 u=user()
 if u['role'] not in ['Admin','Store Lead']: abort(403)
 with db() as c:
  if request.method=='POST':
   f=request.form; r=c.execute('SELECT * FROM punches WHERE id=?',(f.get('id'),)).fetchone(); action=f.get('action')
   if not r or not canreview(u,r): abort(403)
   owner=c.execute('SELECT role FROM profiles WHERE name=?',(r['user'],)).fetchone()
   if action=='Corrected': ok=u['role']=='Admin' and r['status']=='Approved'
   else: ok=r['status']=='Pending' and action in ['Approved','Returned','Rejected'] and ((u['role']=='Store Lead' and owner['role']!='Store Lead') or (u['role']=='Admin' and owner['role']=='Store Lead'))
   if not ok or not f.get('signature','').strip(): abort(403)
   c.execute('UPDATE punches SET status=? WHERE id=?',(action,r['id'])); c.execute('INSERT INTO reviews(punch,reviewer,status,notes,signature,stamp) VALUES (?,?,?,?,?,?)',(r['id'],u['name'],action,f.get('notes',''),f['signature'],now())); return redirect('/review')
  rows=[r for r in c.execute('SELECT p.*,pr.role AS ownerrole FROM punches p JOIN profiles pr ON p.user=pr.name ORDER BY p.id DESC') if canreview(u,r)]
  history={r['id']:c.execute('SELECT * FROM reviews WHERE punch=? ORDER BY id',(r['id'],)).fetchall() for r in rows}
 return page('Time Punch Requests','''{% for r in rows %}<section><b>{{r.user}} · {{r.store}} · {{r.day}} · {{r.status}}</b><p>{{r.kind}} | Original: {{r.original}} | Actual: {{r.actual}}</p><p>{{r.reason}}</p><small>Signed: {{r.signature}} · {{r.stamp}}</small>{% for h in history[r.id] %}<p>{{h.status}} · {{h.reviewer}} · {{h.signature}} · {{h.stamp}} · {{h.notes}}</p>{% endfor %}{% if (r.status=='Pending' and ((u.role=='Store Lead' and r.ownerrole!='Store Lead') or (u.role=='Admin' and r.ownerrole=='Store Lead'))) or (r.status=='Approved' and u.role=='Admin') %}<form method="post">'''+TOKEN+'''<input type="hidden" name="id" value="{{r.id}}"><textarea name="notes" placeholder="Review notes"></textarea><input name="signature" placeholder="Type full name as signature" required><select name="action">{% if r.status=='Approved' %}<option>Corrected</option>{% else %}<option>Approved</option><option>Returned</option><option>Rejected</option>{% endif %}</select><button>Save review</button></form>{% endif %}</section>{% else %}<section>No requests.</section>{% endfor %}''',rows=rows,history=history)
if __name__=='__main__': app.run(host='0.0.0.0',port=int(os.getenv('PORT','8080')))
