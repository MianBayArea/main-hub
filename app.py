import os, sqlite3, json, secrets, datetime
from flask import Flask, request, redirect, session, render_template_string, send_from_directory, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
app=Flask(__name__); app.secret_key=os.environ.get('SECRET_KEY') or secrets.token_hex(32)
ROOT=os.path.dirname(os.path.abspath(__file__)); DB=os.path.join(ROOT,'mian.db'); UP=os.path.join(ROOT,'uploads'); os.makedirs(UP,exist_ok=True)
MODULES={'operations':('Daily Operations',['Store','Session','Station','Task','Publish time','Deadline','Status','Notes']), 'employees':('Employee Management',['Store','Employee','Position','Onboarding status','Notes']), 'training':('Training Center',['Store','Employee','Course','Due date','Status','Notes']), 'receiving':('Purchasing & Receiving',['Store','Supplier','Delivery date','Reference','Amount','Condition','Notes']), 'transfer':('Inventory Transfer',['From store','To store','Product','Quantity','Unit','Received quantity','Status','Notes']), 'expense':('Credit Card & Expense',['Credit card','Purchase for','Purchased by','Purchase date','Merchant','Amount','Category','Description','Allocation details','Status']), 'settings':('Administration',['Type','Name','Details'])}
def db():
 c=sqlite3.connect(DB,timeout=20); c.row_factory=sqlite3.Row; return c
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS users (name TEXT PRIMARY KEY,password TEXT)'); c.execute('CREATE TABLE IF NOT EXISTS records (id INTEGER PRIMARY KEY,module TEXT,data TEXT,attachment TEXT,author TEXT,created TEXT)')
 if not c.execute('SELECT 1 FROM users').fetchone():
  p=os.environ.get('ADMIN_PASSWORD')
  if not p: p=secrets.token_urlsafe(12); print('Initial admin password:',p,flush=True)
  c.execute('INSERT INTO users VALUES (?,?)',('admin',generate_password_hash(p)))
 if not c.execute("SELECT 1 FROM records WHERE module='settings'").fetchone():
  for s in ['Milpitas','Cupertino','Mountain View','Redwood City','Campbell','Sunnyvale','Valley Fair','Warehouse','Corporate']:
   c.execute('INSERT INTO records(module,data,attachment,author,created) VALUES (?,?,?,?,?)',('settings',json.dumps({'Type':'Store','Name':s,'Details':''}),'','system',''))
PAGE='''<!doctype html><html><meta name="viewport" content="width=device-width, initial-scale=1"><title>MIAN Operations</title><style>*{box-sizing:border-box}body{margin:0;background:#f5f7f5;color:#23342d;font:15px system-ui}header{background:white;padding:22px 5%;display:flex;justify-content:space-between;border-bottom:1px solid #dce5df}nav{padding:16px 5%;display:flex;gap:8px;flex-wrap:wrap}a{color:#285d43;text-decoration:none}nav a,button{background:#dcece1;padding:10px 14px;border:0;border-radius:7px;color:#214c36;cursor:pointer}main{margin:12px auto;max-width:1200px;padding:0 20px}section{background:white;border:1px solid #e0e6e1;border-radius:12px;padding:20px;margin-bottom:16px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px}label{display:block;font-weight:600;margin-bottom:5px}input,select,textarea{width:100%;padding:10px;border:1px solid #cbd6ce;border-radius:6px;background:white}table{border-collapse:collapse;width:100%;font-size:13px}td,th{text-align:left;padding:12px;border-bottom:1px solid #e5eae6;vertical-align:top}small{color:#65756c}.scroll{overflow:auto}h1{margin:0;font-size:24px}h2{font-size:19px}form{margin:0}</style><header><b>MIAN / OPERATIONS</b>{% if session.get('user') %}<a href="/logout">{{session.user}} · Sign out</a>{% endif %}</header>{% if session.get('user') %}<nav><a href="/">Dashboard</a>{% for k,v in modules.items() %}<a href="/m/{{k}}">{{v[0]}}</a>{% endfor %}</nav>{% endif %}<main>{{body|safe}}</main></html>'''
def page(body,**kw): return render_template_string(PAGE,body=render_template_string(body,**kw),modules=MODULES)
def auth(): return bool(session.get('user'))
@app.route('/login',methods=['GET','POST'])
def login():
 if request.method=='POST':
  with db() as c: u=c.execute('SELECT * FROM users WHERE name=?',(request.form.get('name'),)).fetchone()
  if u and check_password_hash(u['password'],request.form.get('password','')): session['user']=u['name']; session['csrf']=secrets.token_hex(24); return redirect('/')
 return page('<section><h1>Sign in</h1><form method="post"><p><input name="name" placeholder="Username" required></p><p><input name="password" type="password" placeholder="Password" required></p><button>Sign in</button></form></section>')
@app.route('/logout')
def logout(): session.clear(); return redirect('/login')
@app.route('/')
def home():
 if not auth(): return redirect('/login')
 with db() as c: counts=dict(c.execute('SELECT module,count(*) FROM records GROUP BY module').fetchall())
 return page('<h1>Operations Dashboard</h1><p>MIAN · V1 prototype</p><div class="grid">{% for k,v in mods.items() %}<section><a href="/m/{{k}}"><h2>{{v[0]}}</h2><h1>{{counts.get(k,0)}}</h1><small>Saved records</small></a></section>{% endfor %}</div>',mods=MODULES,counts=counts)
@app.route('/m/<m>',methods=['GET','POST'])
def module(m):
 if not auth(): return redirect('/login')
 if m not in MODULES: abort(404)
 title,fields=MODULES[m]
 with db() as c:
  settings=[json.loads(r[0]) for r in c.execute("SELECT data FROM records WHERE module='settings'")]; stores=[r['Name'] for r in settings if r['Type']=='Store']; cards=[r['Name'] for r in settings if r['Type']=='Credit card']
  if request.method=='POST':
   if request.form.get('csrf')!=session.get('csrf'): abort(403)
   data={f:request.form.get(f,'') for f in fields}; names=[]
   for f in request.files.getlist('attachment'):
    if f and f.filename:
     ext=os.path.splitext(secure_filename(f.filename))[1].lower()
     if ext not in ['.jpg','.jpeg','.png','.webp','.pdf']: abort(400)
     name=secrets.token_hex(16)+ext; f.save(os.path.join(UP,name)); names.append(name)
   if m=='expense' and (data['Credit card'] not in cards or not names): abort(400,'Select a configured card and attach a receipt.')
   c.execute('INSERT INTO records(module,data,attachment,author,created) VALUES (?,?,?,?,?)',(m,json.dumps(data),json.dumps(names),session['user'],datetime.datetime.now(datetime.timezone.utc).isoformat())); return redirect('/m/'+m)
  rows=[(r,json.loads(r['data']),json.loads(r['attachment'] or '[]')) for r in c.execute('SELECT * FROM records WHERE module=? ORDER BY id DESC',(m,))]
 opts={f:stores for f in ['Store','From store','To store','Purchase for']}; opts['Credit card']=cards; opts['Type']=['Store','Credit card','Supplier','Product','Station','Template']; opts['Status']=['Pending','In Progress','Completed','Dispatched','Received','Discrepancy','Verified']; opts['Session']=['Opening','Pre-Closing','Closing']
 return page('''<h1>{{title}}</h1><section><h2>New record</h2>{% if m=='expense' and not cards %}<p>Add a credit card in Administration first (name and last four digits only).</p>{% endif %}<form method="post" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{{session.csrf}}"><div class="grid">{% for f in fields %}<div><label>{{f}}</label>{% if f in opts %}<select name="{{f}}" {% if f=='Credit card' %}required{% endif %}><option value="">Select</option>{% for o in opts[f] %}<option>{{o}}</option>{% endfor %}</select>{% else %}<input name="{{f}}" {% if f=='Amount' %}type="number" min="0" step="0.01"{% elif 'date' in f.lower() %}type="date"{% endif %}></div>{% endif %}{% if f in opts %}</div>{% endif %}{% endfor %}<div><label>Attachments / receipts</label><input type="file" name="attachment" accept="image/jpeg,image/png,image/webp,application/pdf" multiple {% if m=='expense' %}required{% endif %}></div></div><p><button>Save record</button></p></form></section><section><h2>History</h2><div class="scroll"><table><tr><th>ID</th>{% for f in fields %}<th>{{f}}</th>{% endfor %}<th>Files</th><th>Created by</th></tr>{% for r,d,files in rows %}<tr><td>{{r.id}}</td>{% for f in fields %}<td>{{d.get(f,'')}}</td>{% endfor %}<td>{% for a in files %}<a href="/file/{{a}}">Attachment {{loop.index}}</a> {% endfor %}</td><td>{{r.author}}</td></tr>{% endfor %}</table></div></section>''',title=title,fields=fields,opts=opts,rows=rows,m=m,cards=cards)
@app.route('/file/<name>')
def file(name):
 if not auth(): abort(403)
 return send_from_directory(UP,name,as_attachment=True)
app.config['MAX_CONTENT_LENGTH']=20*1024*1024
if __name__=='__main__': app.run(host='0.0.0.0',port=int(__import__('os').environ.get('PORT',8080)))
