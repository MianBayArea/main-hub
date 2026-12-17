import json, re
from flask import abort, request, session, redirect, send_file
from io import BytesIO

STANDARD_CERTS = ("Food Handler", "Sexual Harassment", "ABC RBS")
PRIVATE_DOCS = ("Photo ID", "SSN Card")


def blocked(name):
    return name.strip().casefold() in {
        "photo id",
        "ssn card",
        "ssn",
        "social security card",
        "i-9",
        "w-4",
        "de 4",
        "voided check",
        "handbook",
    }


PERSONAL = "first_name last_name middle_name preferred_name email phone address unit city state zip dob".split()
BANK = "bank holder account_type routing account dd_signature dd_ack".split()


def normalize(raw):
    steps = json.loads(raw)
    for i, s in enumerate(steps):
        legacy = "kind" not in s
        if "kind" not in s:
            s["kind"] = ["identity", "deposit", "form", "form", "handbook"][i]
            if i == 1:
                s["docs"] = [dict(name="Voided Check", required=False)]
        for x in s["docs"]:
            x["certificate"] = not blocked(x["name"]) and (
                x["name"] in STANDARD_CERTS
                or bool(x.get("certificate", legacy and i == 3))
            )
        s.setdefault("fields", [])
        if i == 0 and not s["fields"]:
            s["fields"] = [
                dict(
                    key=k,
                    label=k.replace("_", " ").title(),
                    type=k if k == "email" else "date" if k == "dob" else "text",
                    required=k not in ("middle_name", "unit", "preferred_name"),
                )
                for k in PERSONAL
            ]
    return steps


def check(steps):
    if not isinstance(steps, list) or not 1 <= len(steps) <= 60:
        abort(400)
    if sum(s["kind"] == "handbook" for s in steps) > 1:
        abort(400)
    keys = {"dept", "role", "store"}
    files = {"Handbook"}
    for i, s in enumerate(steps):
        kind = s["kind"]
        if kind not in (["identity"] if i == 0 else ["form", "deposit", "handbook"]):
            abort(400)
        if not s["title"].strip() or len(s["title"]) > 120:
            abort(400, "Enter a step title")
        if kind == "identity" and (s.get("hidden") or s.get("when")):
            abort(400)
        for item in [s] + s["fields"] + s["docs"]:
            if item.get("when") and item["when"] not in keys:
                abort(400, "Conditions must reference an earlier step")
        for x in s["fields"]:
            k = x["key"]
            if k in keys or not (
                i == 0 and k in PERSONAL or re.fullmatch("x_[a-zA-Z0-9_]{1,50}", k)
            ):
                abort(400, "Use a unique x_ field ID")
            if (
                not x["label"].strip()
                or x["type"] not in ("text", "date", "email", "number", "tel", "select")
                or x["type"] == "select"
                and not x.get("options", "").strip()
            ):
                abort(400, "Check field label and options")
            if k == "email" and x["type"] != "email":
                abort(400)
            if k in ("email", "first_name", "last_name") and (
                not x.get("required") or x.get("when")
            ):
                abort(400)
            keys.add(k)
        if i == 0 and (not {"email", "first_name", "last_name"} <= keys or s["docs"]):
            abort(400)
        if kind == "deposit":
            if "direct_deposit" in keys:
                abort(400)
            keys.add("direct_deposit")
        for x in s["docs"]:
            name = x["name"].strip()
            if not name or name in files or len(name) > 100:
                abort(400, "Use unique document names")
            if blocked(name) and x.get("certificate"):
                abort(400, "Private or tax documents cannot be certificates")
            files.add(name)
            x["name"] = name


def visible(x, data):
    return not x.get("hidden") and (
        not x.get("when") or data.get(x["when"]) == x.get("equals", "")
    )


def route(cfg, r, d):
    ctx = {k: r[k] for k in ("dept", "role", "store")}
    result = []
    for s in cfg:
        if not visible(s, ctx):
            continue
        fields = [x for x in s["fields"] if visible(x, ctx)]
        docs = [x for x in s["docs"] if visible(x, ctx)]
        result.append(dict(s, fields=fields, docs=docs))
        for x in fields:
            if x["key"] in d:
                ctx[x["key"]] = d[x["key"]]
        if s["kind"] == "deposit":
            ctx["direct_deposit"] = d.get("direct_deposit")
    return result


def bank_ok(d, form):
    return d.get("direct_deposit") == "no" or (
        d.get("direct_deposit") == "yes"
        and all(d.get(k, "").strip() for k in BANK)
        and d["dd_ack"] == "yes"
        and d["account_type"] in ("Checking", "Savings")
        and all(
            form.get(k) == d[k] == form.get("confirm_" + k)
            for k in ("routing", "account")
        )
        and re.fullmatch("[0-9]{9}", d["routing"])
        and re.fullmatch("[0-9]{4,17}", d["account"])
    )


def builder(app, db, page, now, validated, render):
    with db() as c:
        c.execute(
            "CREATE TABLE IF NOT EXISTS form_templates(id INTEGER PRIMARY KEY,filename TEXT,content BLOB)"
        )

    def admin(c):
        return c.execute(
            "select 1 from profiles where name=? and active=1 and role='Admin'",
            (session.get("user"),),
        ).fetchone()

    @app.get("/form-template/<int:id>")
    def form_template(id):
        with db() as c:
            if not admin(c):
                row = c.execute(
                    "select config from invitations i join wizard_version_map m using(token) join wizard_versions v on m.version=v.id where i.token=? and status='Invited' and expires>=?",
                    (session.get("wizard_token"), now()),
                ).fetchone()
                if not row or not any(
                    x.get("template") == id
                    for s in normalize(row[0])
                    for x in s["docs"]
                ):
                    abort(403)
            row = c.execute("select * from form_templates where id=?", (id,)).fetchone()
            if not row:
                abort(404)
            return send_file(
                BytesIO(row["content"]),
                download_name=row["filename"],
                as_attachment=True,
            )

    @app.route("/settings/onboarding-builder", methods=["GET", "POST"])
    def onboarding_builder():
        with db() as c:
            if not admin(c):
                abort(403)
            versions = c.execute(
                "select id,stamp from wizard_versions order by id desc"
            ).fetchall()
            latest = versions[0][0]
            draft = c.execute(
                "select config from wizard_builder_draft where id=1"
            ).fetchone()
            cfg = normalize(
                draft[0]
                if draft
                else c.execute(
                    "select config from wizard_versions where id=?", (latest,)
                ).fetchone()[0]
            )
            if request.method == "POST":
                f = request.form
                if f.get("restore"):
                    row = c.execute(
                        "select config from wizard_versions where id=?", (f["restore"],)
                    ).fetchone()
                    if not row:
                        abort(404)
                    cfg = normalize(row[0])
                else:
                    try:
                        cfg = json.loads(f["config"])
                        check(cfg)
                    except (TypeError, KeyError, ValueError, AttributeError):
                        abort(400, "Invalid workflow")
                    for i, s in enumerate(cfg):
                        for j, x in enumerate(s["docs"]):
                            file = request.files.get(f"tpl{i}_{j}")
                            if file:
                                x["template"] = c.execute(
                                    "insert into form_templates(filename,content) values(?,?)",
                                    (file.filename, validated(file)),
                                ).lastrowid
                raw = json.dumps(cfg)
                c.execute(
                    "insert or replace into wizard_builder_draft values(1,?)", (raw,)
                )
                if f.get("action") == "publish":
                    c.execute(
                        "insert into wizard_versions(config,stamp) values(?,?)",
                        (raw, now()),
                    )
                return redirect(
                    request.path
                    + ("?preview=1" if f.get("action") == "preview" else "?saved=1")
                )
            if request.args.get("preview"):
                return render(c, cfg)
            return page(
                "Onboarding Builder", EDITOR, cfg=cfg, latest=latest, versions=versions
            )


EDITOR = """<p>Live v{{latest}} · Started invitations stay on their original version. {% if request.args.saved %}Saved ✓{% endif %}</p>
<form id="editFlow" method="post" enctype="multipart/form-data"><input type=hidden name=csrf value="{{session.csrf}}"><input type=hidden name=config>
<details><summary>Conditions and field IDs</summary>Use dept, role, store, direct_deposit (yes/no) or a field ID from an earlier step. Values match exactly. Leave Show if blank for everyone. Account creation stays first. A skipped handbook can be signed from My Onboarding. Deposit documents apply to Yes only.</details>
<div id=steps></div><button type=button id=addStep>+ Step</button><button type=button id=addBank>+ Direct Deposit</button><button type=button id=addBook>+ Handbook</button>
<section style="position:sticky;bottom:0;z-index:2"><button name=action value=draft>Save draft</button><button name=action value=preview>Save & preview</button><button name=action value=publish>Publish</button></section></form>
<section><h2>Published versions</h2>{% for v in versions %}<form method=post><input type=hidden name=csrf value="{{session.csrf}}">v{{v.id}} · {{v.stamp}} <button name=restore value="{{v.id}}">Restore to draft</button></form>{% endfor %}</section>
<script>
const flow={{cfg|tojson}},uploads=new Map(),root=document.getElementById('steps'),editor=document.getElementById('editFlow');
function node(p,t,txt=''){let e=document.createElement(t);e.textContent=txt;p.append(e);return e}
function btn(p,label,fn){let b=node(p,'button',label);b.type='button';b.onclick=()=>{fn();draw()}}
function field(p,x,key,title,type='text'){
 let l=node(p,'label',title),a=node(l,type==='select'?'select':type==='area'?'textarea':'input');
 if(type==='select')for(let t of ['text','date','email','tel','number','select'])a.add(new Option(t,t));
 else if(type!=='area')a.type=type;
 if(type==='checkbox')a.checked=!!x[key];else a.value=x[key]||'';
 a.oninput=()=>x[key]=type==='checkbox'?a.checked:a.value;return a}
function cond(p,x){field(p,x,'when','Show if · field ID');field(p,x,'equals','Equals')}
const opened=new Set([flow[0]]);function draw(){root.replaceChildren();flow.forEach((s,i)=>{
 let wrap=node(root,'section'),fixed=i===0;
 let details=node(wrap,'details');details.open=opened.has(s);
 details.ontoggle=()=>{if(details.open)opened.add(s);else opened.delete(s)};
 let summary=node(details,'summary',(i+1)+' · '+s.title+(s.hidden?' · Hidden':'')+(s.when?' · '+s.when+' = '+s.equals:'')+' · '+s.fields.length+' fields / '+s.docs.length+' documents');
 summary.style.cssText='font-weight:600;color:#942f30;cursor:pointer';let p=node(details,'div');
 node(p,'b',(i+1)+' · '+s.kind.toUpperCase()+' ');
 if(!fixed){
 if(i>1)btn(p,'↑',()=>flow.splice(i-1,0,...flow.splice(i,1)));
 if(i<flow.length-1)btn(p,'↓',()=>flow.splice(i+1,0,...flow.splice(i,1)));
 btn(p,'Delete step',()=>{if(confirm('Delete step?'))flow.splice(i,1)})}
 let g=node(p,'div');g.className='compact';field(g,s,'title','Title').addEventListener('change',()=>summary.textContent=(i+1)+' · '+s.title);field(g,s,'instructions','Instructions','area');
 if(!fixed){field(g,s,'hidden','Hidden','checkbox');cond(g,s)}
 for(let group of ['fields','docs']){
 if(group==='docs'&&!i)continue;
 let list=s[group],doc=group==='docs';
 list.forEach((x,j)=>{
 let row=node(p,'div');row.className='compact line';
 let locked=['first_name','last_name','email'].includes(x.key);
 field(row,x,doc?'name':'label',doc?'Document':'Field · '+x.key);
 if(doc){
 if(!['Photo ID','SSN Card','I-9','W-4','DE 4','Voided Check'].includes(x.name)){
 let cert=field(row,x,'certificate','Certificate · expiration date','checkbox');
 if(['Food Handler','Sexual Harassment','ABC RBS'].includes(x.name))cert.disabled=true;
 }
 let a=node(node(row,'label','Template · PDF/JPG/PNG'),'input');a.type='file';a.name='tpl'+i+'_'+j;
 if(uploads.has(x))a.files=uploads.get(x);a.onchange=()=>uploads.set(x,a.files);
 if(x.template){node(row,'a','Template #'+x.template).href='/form-template/'+x.template;btn(row,'Detach',()=>{delete x.template;uploads.delete(x)})}
 }else if(!locked){field(row,x,'type','Type','select');field(row,x,'options','Choices · comma separated')}
 if(!locked){field(row,x,'required','Required','checkbox');cond(row,x);btn(row,'Remove',()=>list.splice(j,1))}
 });
 btn(p,doc?'+ Document':'+ Field',()=>list.push(doc?{name:''}:{key:'x_'+Math.random().toString(36).slice(2),label:'',type:'text'}))
 }
 });document.getElementById('addBook').hidden=flow.some(s=>s.kind==='handbook');document.getElementById('addBank').hidden=flow.some(s=>s.kind==='deposit')}
function add(kind){flow.push({kind,title:kind==='form'?'New step':kind==='handbook'?'Employee Handbook':'Direct Deposit',instructions:'',fields:[],docs:kind==='form'?[]:[{name:'Voided Check'}]});opened.add(flow.at(-1));draw()}
document.getElementById('addBook').onclick=()=>add('handbook');document.getElementById('addStep').onclick=()=>add('form');document.getElementById('addBank').onclick=()=>add('deposit');
editor.onsubmit=async e=>{e.preventDefault();editor.elements.config.value=JSON.stringify(flow);
 const fd=new FormData(editor);fd.set('action',e.submitter?.value||'draft');
 editor.inert=true;
 try{const res=await fetch(location.pathname,{method:'POST',body:fd});
 if(res.redirected){location.assign(res.url);return}
 alert(new DOMParser().parseFromString(await res.text(),'text/html').querySelector('p')?.textContent||'Unable to save')
 }catch{alert('Could not confirm save. Check version history before retrying.')}finally{editor.inert=false}
 };draw()
</script>"""
