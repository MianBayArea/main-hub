from deposit_fields import FIELDS
import re, json, secrets
from io import BytesIO
from flask import abort, request, session, redirect, send_file
from werkzeug.security import check_password_hash, generate_password_hash
from workflow import BANK, bank_ok, normalize

TOKEN = '<input type=hidden name=csrf value="{{session.csrf}}">'
REVIEW = ("Admin", "Office Manager")


def submit_bank(c, user, d, enc, now):
    stamp = now()
    payload = {k: d[k] for k in BANK + ["direct_deposit"] if k in d}
    rid = c.execute(
        """insert into deposit_requests(user,choice,bank,holder,account_type,last4,signature,language,status,stamp)
    values(?,?,'','','',?,'','en','Pending Review',?)""",
        (user, d["direct_deposit"], d.get("account", "")[-4:], stamp),
    ).lastrowid
    c.execute("insert into bank_payload values(?,?)", (rid, enc(payload)))
    c.execute(
        "insert into bank_events(request_id,actor,action,stamp) values(?,?,'Submitted',?)",
        (rid, user, stamp),
    )


def register(app, db, page, now, enc, dec, cipher):
    with db() as c:
        c.executescript("""
        create table if not exists original_assignment(user text primary key,store text,dept text,hire text,role text);
        insert or ignore into original_assignment select z.user,i.store,i.dept,i.hire,i.role from wizard_done z join invitations i using(token);
        create trigger if not exists snapshot_assignment after insert on wizard_done begin
          insert or ignore into original_assignment select new.user,store,dept,hire,role from invitations where token=new.token;
        end;
        create table if not exists login_alias(user text primary key,login text unique collate nocase);
        create table if not exists delivery_permission(user text primary key,enabled integer);
        create table if not exists bank_payload(id integer primary key,data blob);
        create table if not exists bank_events(id integer primary key,request_id integer,actor text,action text,stamp text);
        create table if not exists intake_archive(user text primary key,data text,stamp text);
        insert or ignore into intake_archive select user,data,stamp from intake;
        create trigger if not exists snapshot_intake after insert on intake begin
          insert or ignore into intake_archive values(new.user,new.data,new.stamp);
        end;
        """)

    @app.after_request
    def private(res):
        res.headers["Cache-Control"] = "private, no-store"
        res.headers["Referrer-Policy"] = "same-origin"
        res.headers["X-Content-Type-Options"] = "nosniff"
        return res

    def current(c):
        return c.execute(
            "select * from profiles where name=? and active=1", (session["user"],)
        ).fetchone()

    @app.context_processor
    def alerts():
        if not session.get("user") or request.endpoint in ("login", "invite"):
            return {}
        with db() as c:
            u = current(c)
            if not u:
                return {}
            name = u["name"]
            last = c.execute(
                "select d.lang,d.id from submissions s join documents d on d.id=s.document where s.user=? and s.kind='Handbook' order by s.id desc limit 1",
                (name,),
            ).fetchone()
            deferred=c.execute("select lang from handbook_later where user=? and signed is null",(name,)).fetchone()
            if last or deferred:
                doc = c.execute(
                    "select id,lang from documents where kind='Handbook' and lang=? order by id desc limit 1",
                    (last[0] if last else deferred[0],),
                ).fetchone()
            else:
                doc = c.execute(
                    "select id,lang from documents where kind='Handbook' order by id desc limit 1"
                ).fetchone()
            if deferred and not doc:
                doc=c.execute("select id,lang from documents where kind='Handbook' order by id desc limit 1").fetchone()
            pending = (
                c.execute(
                    """select count(*) from bank_payload b join deposit_requests d using(id)
                where d.status in ('Pending Review','Approved') and d.id=(select max(id) from deposit_requests where user=d.user)"""
                ).fetchone()[0]
                if u["role"] in REVIEW
                else 0
            )
            return dict(
                signlang=(
                    doc[1]
                    if doc and (not last or last[1] != doc[0]) and u["role"] != "Admin"
                    else None
                ),
                bank_count=pending,
                office=u["role"] == "Office Manager",
            )

    def account():
        name = session["user"]
        with db() as c:
            row = c.execute(
                "select password,coalesce(login,name) login from users left join login_alias on user=name where name=?",
                (name,),
            ).fetchone()
            if request.method == "POST":
                f = request.form
                if not check_password_hash(row[0], f.get("old", "")):
                    abort(400, "Current password incorrect")
                login = f.get("login", row[1]).strip()
                if login != row[1]:
                    if not re.fullmatch(r"[\w.@+\-]{1,120}", login) or login.startswith(
                        "record-"
                    ):
                        abort(400, "Invalid username")
                    if c.execute(
                        "select 1 from profiles where name=? collate nocase and name<>? union select 1 from login_alias where login=? and user<>?",
                        (login, name, login, name),
                    ).fetchone():
                        abort(409, "Username unavailable")
                    c.execute(
                        "insert or replace into login_alias values(?,?)", (name, login)
                    )
                if f.get("new") or f.get("confirm"):
                    if len(f["new"]) < 10 or f["new"] != f["confirm"]:
                        abort(
                            400,
                            "Passwords must match and contain at least 10 characters",
                        )
                    c.execute(
                        "update users set password=? where name=?",
                        (generate_password_hash(f["new"]), name),
                    )
                session["csrf"] = secrets.token_hex(24)
                return redirect("/profile?saved=1")
        return page(
            "My Profile",
            """<section>{{u.display}} · {{u.store}} · {{u.role}}<p>Record ID · {{u.name}}</p>{% if request.args.saved %}Account updated ✓{% endif %}
        <form method=post>"""
            + TOKEN
            + """<label>Login username</label><input name=login autocomplete=username value="{{login}}" required>
        <label>Current password</label><input type=password name=old autocomplete=current-password required>
        <label>New password · leave blank to keep</label><input type=password name=new autocomplete=new-password minlength=10>
        <label>Confirm new password</label><input type=password name=confirm autocomplete=new-password><button>Save account</button></form></section>""",
            login=row[1],
        )

    app.add_url_rule("/profile", "profile", account, methods=["GET", "POST"])

    @app.route("/settings/delivery", methods=["GET", "POST"])
    def permission():
        with db() as c:
            if current(c)["role"] != "Admin":
                abort(403)
            if request.method == "POST":
                f = request.form
                if f["mode"] == "default":
                    c.execute(
                        "delete from delivery_permission where user=?", (f["user"],)
                    )
                elif f["mode"] in ("0", "1"):
                    c.execute(
                        "insert or replace into delivery_permission values(?,?)",
                        (f["user"], int(f["mode"])),
                    )
                else:
                    abort(400)
                return redirect(request.path)
            rows = c.execute(
                "select p.*,enabled from profiles p left join delivery_permission on name=user where role!='Admin' order by display"
            ).fetchall()
        return page(
            "Delivery Notes access",
            """<p>Default · Store Leads and employees with existing store grants. <a href="/delivery/access">Manage stores</a></p>
        {% for p in rows %}<form method=post class="compact line">"""
            + TOKEN
            + """<input type=hidden name=user value="{{p.name}}"><span>{{p.display}} · {{p.store}} · {{p.role}}</span><select name=mode>{% for k,v in [(none,'Default'),(1,'Enabled'),(0,'Disabled')] %}<option value="{{k if k!=none else 'default'}}" {{'selected' if p.enabled==k else ''}}>{{v}}</option>{% endfor %}</select><button>Save</button></form>{% endfor %}""",
            rows=rows,
        )

    @app.get("/my-file/<source>/<int:id>")
    def my_file(source, id):
        with db() as c:
            if source == "wizard":
                row = c.execute(
                    "select f.* from wizard_files f join wizard_done w using(token) where w.user=? and f.id=?",
                    (session["user"], id),
                ).fetchone()
                if not row:
                    abort(404)
                if row["kind"] in ("Photo ID", "SSN Card"):
                    return redirect("/private-document/original/" + str(id))
                b = cipher().decrypt(row["content"])
                filename = row["filename"]
            else:
                row = c.execute(
                    "select content from submissions where user=? and id=?",
                    (session["user"], id),
                ).fetchone()
                if not row or not row[0]:
                    abort(404)
                b = row[0]
                filename = "submission.pdf"
        return send_file(
            BytesIO(b),
            mimetype=(
                "application/pdf"
                if b.startswith(b"%PDF")
                else "image/jpeg" if b.startswith(b"\xff") else "image/png"
            ),
            download_name=filename,
        )

    def archive(c, name):
        w = c.execute(
            "select w.data,v.config,v.id,i.store,i.dept,i.hire,i.role from wizard_done z join wizard w using(token) join wizard_version_map m using(token) join wizard_versions v on v.id=m.version join original_assignment i on i.user=z.user where z.user=?",
            (name,),
        ).fetchone()
        legacy = c.execute(
            "select * from intake_archive where user=?", (name,)
        ).fetchone()
        data = dec(w[0]) if w else json.loads(legacy["data"]) if legacy else {}
        labels = (
            {x["key"]: x["label"] for s in normalize(w["config"]) for x in s["fields"]}
            if w
            else {}
        )
        fields = [
            (
                {
                    "bank": "Bank Name",
                    "holder": "Account Holder Name",
                    "routing": "Routing Number",
                    "account": "Account Number",
                    "dd_signature": "Direct Deposit Signature",
                }.get(k, labels.get(k, k.replace("_", " ").title())),
                "••••" + str(v)[-4:] if k in ("account", "routing", "ssn") else v,
            )
            for k, v in data.items()
        ]
        files = c.execute(
            "select f.id,f.kind,f.filename from wizard_files f join wizard_done z using(token) where z.user=? and f.kind not in ('Photo ID','SSN Card')",
            (name,),
        ).fetchall()
        history = c.execute(
            "select id,kind,document,signature,status,stamp,reviewer,content is not null as attached from submissions where user=? order by id desc",
            (name,),
        ).fetchall()
        return dict(
            original=w,
            fields=fields,
            files=files,
            history=history,
            legacy_stamp=legacy["stamp"] if legacy else "",
        )

    app.archive = archive

    @app.get("/hr/original/<path:name>")
    def hr_original(name):
        with db() as c:
            if current(c)["role"] != "Admin":
                abort(403)
            result = archive(c, name)
        return page(
            "Original onboarding · " + name,
            ARCHIVE.replace("/my-file/wizard/", "/hr/onboarding-files/").replace(
                "/my-file/legacy/", "/certificate/"
            ),
            **result
        )

    def banking():
        review = request.endpoint == "payroll"
        name = session["user"]
        with db() as c:
            if review and current(c)["role"] not in REVIEW:
                abort(403)
            if request.method == "POST":
                f = request.form
                c.execute("begin immediate")
                if review:
                    act = f["action"]
                    stamp = now()
                    if act not in ("Approved", "Returned", "Active"):
                        abort(400)
                    cur = c.execute(
                        """update deposit_requests set status=?,reviewer=?,review_stamp=? where id=? and status=? and user<>?
                    and id=(select max(id) from deposit_requests x where x.user=deposit_requests.user)""",
                        (
                            act,
                            name,
                            stamp,
                            f["id"],
                            "Approved" if act == "Active" else "Pending Review",
                            name,
                        ),
                    )
                    if not cur.rowcount:
                        abort(409, "Stale request or self-review")
                    c.execute(
                        "insert into bank_events(request_id,actor,action,stamp) values(?,?,?,?)",
                        (f["id"], name, act, stamp),
                    )
                else:
                    pw = c.execute(
                        "select password from users where name=?", (name,)
                    ).fetchone()[0]
                    if not check_password_hash(pw, f.get("password", "")):
                        abort(403, "Current password incorrect")
                    d = {
                        k: f.get(k, "").strip()[:300] for k in BANK + ["direct_deposit"]
                    }
                    if (
                        not bank_ok(d, f)
                        or not d["dd_signature"]
                        or d["dd_ack"] != "yes"
                    ):
                        abort(400, "Check authorization and bank details")
                    if d["direct_deposit"] == "no":
                        d = {
                            k: d[k]
                            for k in ("direct_deposit", "dd_signature", "dd_ack")
                        }
                    submit_bank(c, name, d, enc, now)
                return redirect(request.path)
            rows = c.execute(
                """select d.*,p.display,p.store,b.id is not null as encrypted,
                d.id=(select max(id) from deposit_requests x where x.user=d.user) as latest
                from deposit_requests d join profiles p on d.user=p.name left join bank_payload b on b.id=d.id
                where ? or d.user=? order by d.id desc""",
                (review, name),
            ).fetchall()
            events = {
                r["id"]: c.execute(
                    "select * from bank_events where request_id=? order by id",
                    (r["id"],),
                ).fetchall()
                for r in rows
            }
            detail = None
            if review and request.args.get("view"):
                row = c.execute(
                    "select data from bank_payload where id=?", (request.args["view"],)
                ).fetchone()
                if row:
                    detail = dec(row[0])
        return page(
            "Direct Deposit Review" if review else "Direct Deposit",
            BANK_UI,
            d={},
            review=review,
            rows=rows,
            events=events,
            detail=detail,
        )

    for endpoint in ("deposit", "payroll"):
        app.add_url_rule("/" + endpoint, endpoint, banking, methods=["GET", "POST"])


ARCHIVE = """<section><h2>Original record · Read only</h2>{{legacy_stamp}}
{% if original %}<p>Workflow v{{original.id}} · {{original.store}} · {{original.dept}} · {{original.role}} · {{original.hire}}</p>{% endif %}
<div class=compact>{% for label,value in fields %}<div><small>{{label}}</small><br><span translate=no>{{value or '—'}}</span></div>{% endfor %}</div>
{% for f in files %}<p>{{f.kind}} · <a target=_blank href="/my-file/wizard/{{f.id}}">{{f.filename}}</a></p>{% endfor %}</section>
<section><h2>Submission & signature history</h2>{% for r in history %}<p>{{r.kind}} · {{r.status}} · {{r.stamp}} · {{r.signature or ''}} {{r.reviewer or ''}}
{% if r.document %}<a href="/document/{{r.document}}" target=_blank>Version {{r.document}}</a>{% endif %}
{% if r.attached %}<a href="/my-file/legacy/{{r.id}}" target=_blank>Attachment</a>{% endif %}</p>{% endfor %}</section>"""
BANK_UI = (
    """{% if detail %}<section><h2>Request #{{request.args.view}}</h2>{% for k,v in detail.items() %}<p>{{{'bank':'Bank Name','holder':'Account Holder Name','routing':'Routing Number','account':'Account Number','dd_signature':'Direct Deposit Signature'}.get(k,k|replace('_',' ')|title)}} · <span translate=no>{{v}}</span></p>{% endfor %}</section>{% endif %}
{% if not review %}<section><h2>Change payment instructions</h2>Changes require payroll review.
<form method=post>"""
    + TOKEN
    + """{% for v in ['yes','no'] %}<label class="choice pay-choice"><input type=radio name=direct_deposit value="{{v}}" required onchange="this.form.querySelector('fieldset').hidden=this.form.querySelector('fieldset').disabled=this.value==='no'">{{'Yes, I would like direct deposit.' if v=='yes' else 'No, I prefer to receive a paper check.'}}</label>{% endfor %}
<fieldset hidden disabled>"""
    + FIELDS
    + """</fieldset>
<label><input type=checkbox name=dd_ack value=yes required>I authorize this payment change.</label><label>Direct Deposit Signature</label><input name=dd_signature required><label>Current password</label><input type=password name=password required><button>Submit for review</button></form></section>{% endif %}
<h2>Request history</h2>{% for r in rows %}<section><b>#{{r.id}} · {{r.display}} · {{r.store}} · {{r.status}}</b> {{'· Superseded' if not r.latest else ''}}
<p>{{r.stamp}} · {{'Direct deposit' if r.choice=='yes' else 'Paper check'}} {{'••••'+r.last4 if r.last4 else ''}}</p>
{% if review and r.encrypted %}<a href="?view={{r.id}}">Review instructions</a>{% endif %}
{% for e in events[r.id] %}<p>{{e.action}} · {{e.actor}} · {{e.stamp}}</p>{% else %}{{r.reviewer or ''}} {{r.review_stamp or ''}}{% endfor %}
{% if review and r.latest and r.user!=u.name %}<form method=post>"""
    + TOKEN
    + """<input type=hidden name=id value="{{r.id}}">{% if r.status=='Pending Review' %}<button name=action value=Approved>Approve</button><button name=action value=Returned>Return</button>{% elif r.status=='Approved' %}<button name=action value=Active>Mark active</button>{% endif %}</form>{% endif %}</section>{% endfor %}"""
)
