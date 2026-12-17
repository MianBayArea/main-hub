from deposit_fields import FIELDS
from workflow import PRIVATE_DOCS, PERSONAL, BANK, normalize, route, bank_ok, builder
import os, json, secrets, datetime, re
from io import BytesIO
from zoneinfo import ZoneInfo
from cryptography.fernet import Fernet
from flask import request, session, abort, redirect, send_file
from werkzeug.security import generate_password_hash, check_password_hash


def install(app, db, page, now, digest, active_stores):
    with db() as c:
        c.executescript(
            """CREATE TABLE IF NOT EXISTS wizard(token TEXT PRIMARY KEY, secret TEXT, data BLOB, step INTEGER DEFAULT 1); CREATE TABLE IF NOT EXISTS wizard_files(id INTEGER PRIMARY KEY,token TEXT,kind TEXT,filename TEXT,content BLOB); CREATE TABLE IF NOT EXISTS wizard_done(user TEXT PRIMARY KEY,token TEXT,declared INTEGER DEFAULT 0);"""
        )
        c.executescript(
            "CREATE TABLE IF NOT EXISTS wizard_versions(id INTEGER PRIMARY KEY, config TEXT NOT NULL, stamp TEXT); CREATE TABLE IF NOT EXISTS wizard_version_map(token TEXT PRIMARY KEY, version INTEGER); CREATE TABLE IF NOT EXISTS wizard_builder_draft(id INTEGER PRIMARY KEY, config TEXT);"
        )
        c.execute("create table if not exists handbook_later(user text primary key,lang text,stamp text,signed text)")
        default = [
            {
                "title": title,
                "instructions": "",
                "docs": [{"name": k, "required": i == 2} for k in docs],
            }
            for i, (title, docs) in enumerate(
                [
                    ("Personal Information", []),
                    ("Direct Deposit", []),
                    ("Employment & Tax Documents", ["I-9", "W-4", "DE 4"]),
                    (
                        "Training & Certificates",
                        ["Food Handler", "Sexual Harassment", "ABC RBS"],
                    ),
                    ("Employee Handbook", []),
                ]
            )
        ]
        c.execute(
            "INSERT OR IGNORE INTO wizard_versions VALUES (1,?,?)",
            (json.dumps(default), now()),
        )
        c.execute("INSERT OR IGNORE INTO wizard_version_map SELECT token,1 FROM wizard")

    def cipher():
        key = os.getenv("ONBOARDING_ENCRYPTION_KEY")
        if not key:
            abort(503, "Onboarding encryption key must be configured by administrator")
        try:
            return Fernet(key.strip().encode())
        except ValueError:
            abort(
                503,
                "Invalid onboarding encryption key; administrator must verify Fernet configuration",
            )

    def enc(d):
        return cipher().encrypt(json.dumps(d).encode())

    def dec(d):
        return json.loads(cipher().decrypt(d))

    def localdate():
        return datetime.datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()

    def csrf():
        if request.form.get("csrf") != session.get("wizard_csrf") or not session.get(
            "wizard_csrf"
        ):
            abort(403)

    def attachment_name(kind, file, b):
        if kind not in PRIVATE_DOCS:
            return file.filename[:200]
        extension = (
            "pdf"
            if b.startswith(b"%PDF")
            else "png" if b.startswith(b"\x89") else "jpg"
        )
        return "document-" + secrets.token_hex(4) + "." + extension

    def validated(file):
        b = file.read(10 * 1024 * 1024 + 1)
        if len(b) > 10 * 1024 * 1024:
            abort(413, "Maximum 10 MB per file")
        if not (
            b.startswith(b"%PDF-")
            or b.startswith(b"\xff\xd8\xff")
            or b.startswith(b"\x89PNG\r\n\x1a\n")
        ):
            abort(400, "PDF/JPEG/PNG only")
        return b

    from portal import register

    app.decode_onboarding=dec
    register(app, db, page, now, enc, dec, cipher)
    import certificates, identity_docs

    identity_docs.install(app, db, page, now, cipher, validated)
    certificates.install(app, db, page, now, cipher, validated)

    def preview(c, cfg):
        step = max(1, min(len(cfg), request.args.get("preview", 1, type=int)))
        doc = c.execute(
            "SELECT id FROM documents WHERE kind='Handbook' AND lang='en' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return page(
            "Draft preview · " + cfg[step - 1]["title"],
            TEMPLATE,
            cfg=cfg,
            step=step,
            r={"store": "Sample", "dept": "FOH", "hire": localdate()},
            d={},
            docs=[],
            doc=doc,
            lang="en",
            today=localdate(),
            needs_password=True,
            preview=True,
        )

    builder(app, db, page, now, validated, preview)

    def invite(token):
        t = digest(token)
        session.setdefault("wizard_csrf", secrets.token_hex(24))
        f = request.form
        with db() as c:
            c.execute("BEGIN IMMEDIATE")
            r = c.execute("SELECT * FROM invitations WHERE token=?", (t,)).fetchone()
            if not r or r["status"] != "Invited" or r["expires"] < now():
                abort(410)
            w = c.execute("SELECT * FROM wizard WHERE token=?", (t,)).fetchone()
            if request.method == "POST":
                csrf()
            if not w:
                names = r["display"].split()
                d = {
                    "first_name": names[0] if names else "",
                    "last_name": " ".join(names[1:]),
                    "email": r["email"],
                    "phone": r["phone"] if "phone" in r.keys() else "",
                }
                c.execute(
                    "INSERT OR IGNORE INTO wizard VALUES (?,?,?,1)", (t, "", enc(d))
                )
                w = c.execute("SELECT * FROM wizard WHERE token=?", (t,)).fetchone()
            if not w["secret"]:
                # Until a password is set, only the browser that owns the draft may read it.
                if session.get("wizard_token") != t:
                    names = r["display"].split()
                    initial = {
                        "first_name": names[0] if names else "",
                        "last_name": " ".join(names[1:]),
                        "email": r["email"],
                        "phone": r["phone"] if "phone" in r.keys() else "",
                    }
                    c.execute(
                        "UPDATE wizard SET data=?,step=1 WHERE token=? AND secret=?",
                        (enc(initial), t, ""),
                    )
                    w = c.execute("SELECT * FROM wizard WHERE token=?", (t,)).fetchone()
                session["wizard_token"] = t
            elif session.get("wizard_token") != t or (
                w["secret"] and session.get("draft_auth") != digest(w["secret"])
            ):
                if request.method == "POST":
                    pw = f.get("resume", "")
                    if not check_password_hash(w["secret"], pw):
                        abort(403, "Incorrect password")
                    session["wizard_token"] = t
                    session["draft_auth"] = digest(w["secret"])
                    return redirect(request.path)
                return page(
                    "Resume Onboarding",
                    '<section><p>Enter the password you previously created to restore your saved progress.</p><form method="post"><input type="hidden" name="csrf" value="{{session.wizard_csrf}}"><input type="password" name="resume" required autocomplete="current-password"><button>Resume Onboarding</button></form></section>',
                )

            d = dec(w["data"])
            step = w["step"]
            c.execute(
                "INSERT OR IGNORE INTO wizard_version_map SELECT ?,MAX(id) FROM wizard_versions",
                (t,),
            )
            base = normalize(
                c.execute(
                    "SELECT config FROM wizard_versions JOIN wizard_version_map ON version=id WHERE token=?",
                    (t,),
                ).fetchone()[0]
            )
            cfg = route(base, r, d)
            s = cfg[step - 1]
            kind = s["kind"]
            names = [x["name"] for x in s["docs"]]
            if request.method == "POST":
                if f.get("_step") != str(step):
                    abort(409, "Step changed. Reload to resume.")
                action = f.get("action", "save")
                if action in ("delete_file", "replace_file"):
                    row = c.execute(
                        "SELECT * FROM wizard_files WHERE token=? AND id=?",
                        (t, f.get("file_id")),
                    ).fetchone()
                    if not row or row["kind"] not in names:
                        abort(404)
                    if action == "delete_file":
                        c.execute(
                            "DELETE FROM wizard_files WHERE id=? AND token=?",
                            (row["id"], t),
                        )
                    else:
                        file = request.files.get("replacement")
                        if not file or not file.filename:
                            abort(400)
                        b = validated(file)
                        c.execute(
                            "UPDATE wizard_files SET filename=?,content=? WHERE id=? AND token=?",
                            (
                                attachment_name(row["kind"], file, b),
                                cipher().encrypt(b),
                                row["id"],
                                t,
                            ),
                        )
                    return {"saved": True}

                for x in s["fields"]:
                    k = x["key"]
                    if k in f:
                        d[k] = f[k].strip()[:500]
                if kind == "deposit":
                    for k in BANK + ["direct_deposit"]:
                        if k in f:
                            d[k] = f[k].strip()[:500]
                    if f.get("_full") and "dd_ack" not in f:
                        d.pop("dd_ack", None)
                    if d.get("direct_deposit") != "yes":
                        for k in BANK:
                            d.pop(k, None)
                        names = []
                if kind == "handbook":
                    for k in ["lang", "signature", "ack", "document"]:
                        if k in f:
                            d[k] = f[k].strip()[:500]
                    if f.get("_full") and "ack" not in f:
                        d.pop("ack", None)
                if kind=="handbook" and (f.get("_full") or action=="next"):
                    if f.get("read_later")=="yes":
                        d["read_later"]="yes"
                        d["lang"]="es" if f.get("lang")=="es" else "en"
                        for field in ("signature","ack","document"):
                            d.pop(field,None)
                    else:
                        d.pop("read_later",None)
                dates = d.setdefault("_certificate_dates", {})
                for j, name in enumerate(names):
                    if s["docs"][j].get("certificate") and "expiry_" + str(j) in f:
                        dates[name] = f["expiry_" + str(j)]
                    for file in request.files.getlist("upload_" + str(j)):
                        if not file.filename:
                            continue
                        b = validated(file)
                        if (
                            c.execute(
                                "SELECT COUNT(*) FROM wizard_files WHERE token=? AND kind=?",
                                (t, name),
                            ).fetchone()[0]
                            >= 10
                        ):
                            abort(400, "Maximum 10 attachments per document")
                        c.execute(
                            "INSERT INTO wizard_files(token,kind,filename,content) VALUES (?,?,?,?)",
                            (
                                t,
                                name,
                                attachment_name(name, file, b),
                                cipher().encrypt(b),
                            ),
                        )
                c.execute("UPDATE wizard SET data=? WHERE token=?", (enc(d), t))
                if action == "save":
                    return {"saved": True}
                if action not in ("next", "back"):
                    abort(400)

                if action == "back":
                    c.execute(
                        "UPDATE wizard SET step=? WHERE token=?", (max(1, step - 1), t)
                    )
                    return redirect(request.path)
                for x in s["fields"]:
                    v = d.get(x["key"], "")
                    if x.get("required") and not v:
                        abort(400, "Required: " + x["label"])
                    if (
                        v
                        and x["type"] == "email"
                        and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", v)
                    ):
                        abort(400, "Invalid email")
                    if v and x["type"] == "date":
                        try:
                            datetime.date.fromisoformat(v)
                        except ValueError:
                            abort(400, "Invalid date")
                    if (
                        v
                        and x["type"] == "number"
                        and not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", v)
                    ):
                        abort(400, "Invalid number")
                    if (
                        v
                        and x["type"] == "select"
                        and v not in [a.strip() for a in x["options"].split(",")]
                    ):
                        abort(400, "Invalid selection")
                if kind == "deposit" and not bank_ok(d, f):
                    abort(
                        400,
                        "Select an account type. Enter the same 9-digit routing number and 4–17 digit account number twice.",
                    )
                for x in s["docs"]:
                    if (
                        x.get("certificate")
                        and x["name"] in names
                        and c.execute(
                            "select 1 from wizard_files where token=? and kind=?",
                            (t, x["name"]),
                        ).fetchone()
                    ):
                        certificates.expiry(dates.get(x["name"]))
                    if (
                        x["name"] in names
                        and x.get("required")
                        and not c.execute(
                            "SELECT 1 FROM wizard_files WHERE token=? AND kind=?",
                            (t, x["name"]),
                        ).fetchone()
                    ):
                        abort(400, "Upload " + x["name"])
                if step == 1:
                    email = d["email"].strip().lower()
                    if c.execute(
                        "SELECT 1 FROM profiles WHERE name=? COLLATE NOCASE UNION SELECT user FROM login_alias WHERE login=? COLLATE NOCASE",
                        (email, email),
                    ).fetchone():
                        abort(409, "Account already exists")
                if step == 1 and not w["secret"]:
                    pw = f.get("password", "")
                    if len(pw) < 10 or pw != f.get("confirm_password"):
                        abort(
                            400,
                            "Passwords must match and contain at least 10 characters",
                        )
                    hashed = generate_password_hash(pw)
                    c.execute(
                        "UPDATE wizard SET secret=? WHERE token=? AND secret=?",
                        (hashed, t, ""),
                    )
                    session["draft_auth"] = digest(hashed)

                cfg = route(base, r, d)
                if kind == "handbook" and not d.get("read_later"):
                    current = c.execute(
                        "select id from documents where kind='Handbook' and lang=? order by id desc limit 1",
                        (d.get("lang"),),
                    ).fetchone()
                    if (
                        not current
                        or str(current[0]) != f.get("document")
                        or f.get("ack") != "yes"
                        or not d.get("signature")
                    ):
                        abort(400, "Read and sign the current handbook")
                if step < len(cfg):
                    c.execute("UPDATE wizard SET step=? WHERE token=?", (step + 1, t))
                    return redirect(request.path)
                kinds = [
                    x["name"]
                    for a in cfg
                    if a["kind"] != "deposit" or d.get("direct_deposit") == "yes"
                    for x in a["docs"]
                ]
                for file in c.execute(
                    "select id,kind from wizard_files where token=?", (t,)
                ).fetchall():
                    if file["kind"] not in kinds:
                        c.execute("delete from wizard_files where id=?", (file["id"],))
                keep = [x["key"] for a in cfg for x in a["fields"]] + [
                    "lang",
                    "signature",
                    "ack",
                    "document",
                ]
                if any(a["kind"] == "deposit" for a in cfg):
                    keep += BANK + ["direct_deposit"]
                book = next(
                    (i + 1 for i, a in enumerate(cfg) if a["kind"] == "handbook"), None
                )
                if book and d.get("read_later")=="yes":
                    keep.append("read_later")
                if not book:
                    keep = [
                        k
                        for k in keep
                        if k not in ("lang", "signature", "ack", "document")
                    ]
                d = {k: v for k, v in d.items() if k in keep}
                c.execute("update wizard set data=? where token=?", (enc(d), t))
                if book and not d.get("read_later"):
                    doc = c.execute(
                        "SELECT id FROM documents WHERE kind='Handbook' AND lang=? ORDER BY id DESC LIMIT 1",
                        (d.get("lang", "en"),),
                    ).fetchone()
                    if (
                        not doc
                        or str(doc[0]) != d.get("document")
                        or not d.get("signature")
                        or d.get("ack") != "yes"
                    ):
                        c.execute("update wizard set step=? where token=?", (book, t))
                        return redirect(request.path)
                w = c.execute("select * from wizard where token=?", (t,)).fetchone()
                email = d["email"].strip().lower()
                if c.execute(
                    "SELECT 1 FROM profiles WHERE name=? COLLATE NOCASE UNION SELECT user FROM login_alias WHERE login=? COLLATE NOCASE",
                    (email, email),
                ).fetchone():
                    abort(409, "Account exists")
                c.execute("INSERT INTO users VALUES (?,?)", (email, w["secret"]))
                c.execute(
                    "INSERT INTO profiles VALUES (?,?,?,?,?,1)",
                    (
                        email,
                        d["first_name"] + " " + d["last_name"],
                        r["role"],
                        r["store"],
                        r["dept"],
                    ),
                )
                c.execute(
                    "INSERT INTO employee_records(user,hire_date) VALUES (?,?)",
                    (email, r["hire"]),
                )
                c.execute(
                    "INSERT INTO intake VALUES (?,?,?)",
                    (
                        email,
                        json.dumps(
                            {k: d.get(k, "") for k in PERSONAL if k != "dob"}
                            | {"direct_deposit": d.get("direct_deposit", "")}
                        ),
                        now(),
                    ),
                )
                if d.get("direct_deposit") == "yes":
                    from portal import submit_bank

                    submit_bank(c, email, d, enc, now)
                cert_names = {
                    x["name"] for a in cfg for x in a["docs"] if x.get("certificate")
                }
                for k in kinds:
                    if c.execute(
                        "SELECT 1 FROM wizard_files WHERE token=? AND kind=?", (t, k)
                    ).fetchone():
                        result = c.execute(
                            "INSERT INTO submissions(user,kind,status,stamp) VALUES (?,?,?,?)",
                            (email, k, "Pending Review", now()),
                        )
                        if k in cert_names:
                            c.execute(
                                "insert into cert_meta(sid,expires,source) values(?,?,'wizard')",
                                (result.lastrowid, dates.get(k) or None),
                            )
                if book and d.get("read_later"):
                    c.execute("insert into handbook_later(user,lang,stamp) values(?,?,?)",(email,d["lang"],now()))
                elif book:
                    c.execute(
                        "INSERT INTO submissions(user,kind,document,signature,status,stamp) VALUES (?,?,?,?,?,?)",
                        (email, "Handbook", doc[0], d["signature"], "Completed", now()),
                    )
                c.execute(
                    "UPDATE invitations SET status=?,email=? WHERE token=?",
                    ("Account Created", email, t),
                )
                c.execute(
                    "INSERT INTO wizard_done(user,token) VALUES (?,?)", (email, t)
                )
                session.clear()
                session.update(user=email, csrf=secrets.token_hex(24))
                return redirect("/first-hours")
            docs = c.execute(
                "SELECT id,kind,filename FROM wizard_files WHERE token=?", (t,)
            ).fetchall()
            lang = request.args.get("lang", d.get("lang", "en"))
            lang = lang if lang in ["en", "es"] else "en"
            doc = c.execute(
                "SELECT id FROM documents WHERE kind='Handbook' AND lang=? ORDER BY id DESC LIMIT 1",
                (lang,),
            ).fetchone()
        if doc and str(doc[0]) != d.get("document"):
            d.pop("ack", None)
            d.pop("signature", None)
        return page(
            cfg[step - 1]["title"],
            TEMPLATE,
            cfg=cfg,
            step=step,
            d=d,
            r=r,
            docs=docs,
            doc=doc,
            lang=lang,
            today=localdate(),
            needs_password=not w["secret"],
        )

    app.add_url_rule("/invite/<token>", "invite", invite, methods=["GET", "POST"])

    @app.get("/invite/<token>/attachment/<int:id>")
    def wizard_attachment(token, id):
        t = digest(token)
        if session.get("wizard_token") != t:
            abort(403)
        with db() as c:
            r = c.execute(
                "SELECT f.*,w.secret FROM wizard_files f JOIN invitations i ON i.token=f.token JOIN wizard w ON w.token=f.token WHERE f.token=? AND f.id=? AND i.status='Invited' AND i.expires>=?",
                (t, id, now()),
            ).fetchone()
        if not r:
            abort(404)
        if not r["secret"] or session.get("draft_auth") != digest(r["secret"]):
            abort(403)
        b = cipher().decrypt(r["content"])
        mime = (
            "application/pdf"
            if b.startswith(b"%PDF-")
            else "image/png" if b.startswith(b"\x89PNG") else "image/jpeg"
        )
        response = send_file(
            BytesIO(b), mimetype=mime, max_age=0, download_name=r["filename"]
        )
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/invite/<token>/handbook/<int:id>")
    def wizard_handbook(token, id):
        if session.get("wizard_token") != digest(token):
            abort(403)
        with db() as c:
            r = c.execute(
                "SELECT content FROM documents WHERE id=? AND kind='Handbook'", (id,)
            ).fetchone()
        if not r:
            abort(404)
        return send_file(BytesIO(r[0]), mimetype="application/pdf", max_age=0)

    @app.route("/first-hours", methods=["GET", "POST"])
    def first_hours():
        u = session["user"]
        with db() as c:
            if request.method == "POST":
                c.execute("BEGIN IMMEDIATE")
                pending = c.execute(
                    "select declared from wizard_done where user=?", (u,)
                ).fetchone()
                if not pending or pending[0]:
                    abort(409)
                if request.form.get("choice") not in ["yes", "no"]:
                    abort(400)
                if request.form["choice"] == "yes":
                    if (
                        not request.form.getlist("store")
                        or len(
                            {
                                len(request.form.getlist(k))
                                for k in ["store", "day", "start", "end", "meal"]
                            }
                        )
                        != 1
                    ):
                        abort(400)
                    for store, day, start, end, meal in zip(
                        *(
                            request.form.getlist(k)
                            for k in ["store", "day", "start", "end", "meal"]
                        )
                    ):
                        if (
                            store not in active_stores()
                            or not day
                            or not start
                            or not end
                        ):
                            abort(400)
                        try:
                            datetime.date.fromisoformat(day)
                            datetime.time.fromisoformat(start)
                            datetime.time.fromisoformat(end)
                        except ValueError:
                            abort(400, "Invalid shift date or time")
                        c.execute(
                            "INSERT INTO punches(user,store,day,kind,actual,reason,signature,stamp,status) VALUES (?,?,?,?,?,?,?,?,?)",
                            (
                                u,
                                store,
                                day,
                                "Missing Entire Shift",
                                start + " – " + end + "; meal: " + meal,
                                "Initial onboarding declaration",
                                u,
                                now(),
                                "Pending",
                            ),
                        )
                c.execute("UPDATE wizard_done SET declared=1 WHERE user=?", (u,))
                return redirect("/")
        return page(
            "Registration Successful!",
            """<section><h2>Unrecorded Work Hours</h2><form method="post"><input type="hidden" name="csrf" value="{{session.csrf}}"><label>Have you worked any hours not recorded in the time clock?</label><select name="choice" required onchange="document.getElementById('shifts').hidden=this.value!='yes';document.getElementById('shifts').disabled=this.value!='yes'"><option value="">Select</option><option value="yes">Yes</option><option value="no">No</option></select><fieldset id="shifts" hidden disabled><div id="rows"><div class="shift"><label>Store</label><select name="store">{% for s in stores %}<option {% if s==u.store %}selected{% endif %}>{{s}}</option>{% endfor %}</select><label>Work date</label><input type="date" name="day" required><label>Clock in</label><input type="time" name="start" required><label>Clock out</label><input type="time" name="end" required><label>Meal break</label><input name="meal" placeholder="Meal break start/end or none"></div></div><button type="button" onclick="let row=document.querySelector('.shift').cloneNode(true);row.querySelectorAll('input').forEach(e=>e.value='');document.getElementById('rows').append(row);row.querySelector('input[type=date]').dispatchEvent(new Event('change',{bubbles:true}))" style="background:white;color:#A33D36;border:1px solid #A33D36;border-radius:8px;margin:12px 0;width:100%">+ Add Another Shift</button></fieldset><button style="margin-top:12px;border-radius:8px;width:100%">Submit & Continue</button></form></section>""",
        )

    @app.before_request
    def wizard_gate():
        if request.endpoint in [
            "invite",
            "wizard_handbook",
            "wizard_attachment",
            "first_hours",
            "interface_script",
            "login",
            "logout",
            "static",
        ]:
            return
        if session.get("user"):
            with db() as c:
                r = c.execute(
                    "SELECT declared FROM wizard_done WHERE user=?", (session["user"],)
                ).fetchone()
            if r and not r[0]:
                return redirect("/first-hours")

    @app.get("/hr/onboarding-files")
    def wizard_admin():
        with db() as c:
            u = c.execute(
                "SELECT role FROM profiles WHERE name=?", (session.get("user"),)
            ).fetchone()
            if not u or u[0] != "Admin":
                abort(403)
            rows = c.execute(
                "SELECT w.user,f.id,f.kind,f.filename FROM wizard_done w JOIN wizard_files f ON f.token=w.token where f.kind not in ('Photo ID','SSN Card')"
            ).fetchall()
        return page(
            "Onboarding Documents",
            '{% for r in rows %}<section><a href="/hr/original/{{r.user|urlencode}}">{{r.user}}</a> · {{r.kind}} · <a href="/hr/onboarding-files/{{r.id}}">{{r.filename}}</a></section>{% endfor %}',
            rows=rows,
        )

    @app.get("/hr/onboarding-files/<int:id>")
    def wizard_download(id):
        with db() as c:
            u = c.execute(
                "SELECT role FROM profiles WHERE name=?", (session.get("user"),)
            ).fetchone()
            if not u or u[0] != "Admin":
                abort(403)
            r = c.execute(
                "SELECT f.* FROM wizard_files f JOIN wizard_done w ON w.token=f.token WHERE f.id=?",
                (id,),
            ).fetchone()
            if not r:
                abort(404)
        if r["kind"] in PRIVATE_DOCS:
            return redirect("/private-document/original/" + str(id))
        return send_file(
            BytesIO(cipher().decrypt(r["content"])),
            as_attachment=True,
            download_name=r["filename"],
            max_age=0,
        )


TEMPLATE = (
    """<style>body.public main{max-width:680px;padding:16px}body.public .shell{padding:12px}#wizard section{padding:16px;border-radius:12px;margin:12px 0}#wizard .grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 12px}#wizard .grid>div{min-width:0}#wizard .wide{grid-column:1/-1}#wizard label{font-size:13px}#wizard input:not([type=checkbox]):not([type=file]),#wizard select{height:40px;min-height:40px;padding:8px 12px;border-radius:8px;font-size:16px;margin:4px 0 10px}#wizard h2{font-size:16px;margin:12px 0 6px}body.public h1{font-size:22px}#wizard button{border-radius:8px;padding:10px 16px}#wizard .upload-row{border:1px solid #e2e2e2;border-radius:10px;padding:12px;margin:10px 0}#wizard .upload-action{display:inline-block;border:1px solid #ddd;border-radius:8px;padding:8px 12px;margin:4px 4px 0 0;color:#A33D36;cursor:pointer}#wizard .upload-action input{position:absolute;width:1px;height:1px;opacity:0;margin:0;padding:0}#wizard .upload-action:focus-within{outline:2px solid #A33D36}#wizard iframe{max-height:260px}#wizard progress{accent-color:#A33D36}#save-status{font-size:12px;color:#666}@media(max-width:380px){ #wizard .grid{grid-template-columns:1fr}}#wizard .nav-actions{display:flex;gap:12px}#wizard .nav-actions button:last-child{flex:1}#wizard .secondary{background:white;color:#666;border:1px solid #ddd}#wizard .attachment{display:flex;align-items:center;gap:8px;flex-wrap:wrap;background:#F7F5F4;padding:8px;margin:8px 0;border-radius:8px;font-size:13px}#wizard .attachment span{flex:1;overflow-wrap:anywhere;min-width:100px}#wizard .attachment img{width:48px;height:48px;object-fit:cover}#wizard .upload-action{margin-right:12px}progress{accent-color:#A33D36}progress::-webkit-progress-value{background:#A33D36}progress::-webkit-progress-bar{background:#E9E4E2}</style>{% set s=cfg[step-1] %}{% if preview %}<a href="?">← Builder</a> · All draft steps shown, including conditional and hidden steps.<p>{% for a in cfg %}<a href="?preview={{loop.index}}">{{loop.index}}. {{a.title}} · </a>{% endfor %}</p>{% endif %}
<p>Step {{step}} of {{cfg|length}}</p>{% if cfg[step-1].instructions %}<p>{{cfg[step-1].instructions}}</p>{% endif %}<progress value="{{step}}" max="{{cfg|length}}" style="width:100%"></progress><form id="wizard" method="post" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{{session.wizard_csrf}}"><input type=hidden name=_step value="{{step}}"><input type=hidden name=_full value=1><section>{% if step==1 %}<p>{{r.store}} · {{r.dept}} · {{r.hire}}</p>
{% endif %}<div class="grid">{% for x in s.fields %}<div class="{{'long-field' if x.key in ['address','email','dob','phone'] else ''}}"><label for="entry-{{x.key}}">{{'Date of Birth' if x.label=='Dob' else 'ZIP Code' if x.label=='Zip' else x.label}} {{'*' if x.required else ''}}</label>
{% if x.type=='select' %}<select id="entry-{{x.key}}" name="{{x.key}}" translate="no" {{'required' if x.required else ''}}><option value="">Select</option>{% for v in x.options.split(',') %}<option {{'selected' if d.get(x.key)==v.strip() else ''}}>{{v.strip()}}</option>{% endfor %}</select>
{% else %}<input id="entry-{{x.key}}" type="{{'tel' if x.key=='phone' and x.type=='text' else x.type}}" name="{{x.key}}" {% if x.key=='zip' %}inputmode="numeric"{% endif %} autocomplete="{{{'first_name':'given-name','last_name':'family-name','email':'email','address':'address-line1','unit':'address-line2','city':'address-level2','state':'address-level1','zip':'postal-code','phone':'tel','dob':'bday'}.get(x.key,'off')}}" value="{{d.get(x.key,'')}}" {{'required' if x.required else ''}}>{% endif %}</div>{% endfor %}</div>
{% if step==1 %}{% if needs_password %}<div class="account-block"><h2>Create Your Account</h2><small>Use at least 10 characters.</small>
{% for k,title in [('password','Password'),('confirm_password','Confirm Password')] %}
<label for="entry-{{k}}">{{title}}</label><div class="secret-line"><input id="entry-{{k}}" type="password" name="{{k}}" minlength="10" required autocomplete="new-password" enterkeyhint="{{'next' if k=='password' else 'done'}}"><button type=button aria-controls="entry-{{k}}" aria-pressed=false>Show</button></div>
{% endfor %}<small id="password-warning" role=status style="color:#962627"></small></div>{% endif %}{% elif s.kind=="deposit" %}<label>Direct deposit</label>{% for k in ['yes','no'] %}<label class="pay-choice"><input type="radio" required name="direct_deposit" value="{{k}}" {% if d.get('direct_deposit')==k %}checked{% endif %}>{{'Yes, I would like direct deposit.' if k=='yes' else 'No, I prefer to receive a paper check.'}}</label>{% endfor %}<fieldset id="bank">"""
    + FIELDS
    + """<label>Direct Deposit Signature<input name="dd_signature" autocomplete="off" value="{{d.get('dd_signature','')}}" required></label><label><input type="checkbox" required name="dd_ack" value="yes" {% if d.get('dd_ack') %}checked{% endif %}>I authorize voluntary direct deposit of my net pay.</label>{% endif %}
{% for x in s.docs %}{% set k=x.name %}{% set idx=loop.index0 %}<div class="upload-row"><h2>{{k}} {{'*' if x.required else ''}}</h2>{% if x.certificate %}<label>Expiration date<input type=date name="expiry_{{idx}}" value="{{d.get('_certificate_dates',{}).get(k,'')}}"></label><small>Required when a certificate is attached.</small>{% endif %}{% if x.template %}<a href="/form-template/{{x.template}}">Download template</a>{% endif %}<div class="attachments">{% for f in docs if f.kind==k %}<div class="attachment"><a href="{{request.path}}/attachment/{{f.id}}" target="_blank" rel="noopener">{% if f.filename.lower().endswith(('.jpg','.jpeg','.png')) %}<img src="{{request.path}}/attachment/{{f.id}}" alt="Photo">{% else %}PDF / File{% endif %}</a><span>{{f.filename}}</span><a href="{{request.path}}/attachment/{{f.id}}" target="_blank" rel="noopener">View</a><label class="upload-action">Replace<input type="file" data-replace="{{f.id}}" accept="application/pdf,image/jpeg,image/png"></label><button type="button" class="secondary" data-delete="{{f.id}}">Delete</button></div>{% endfor %}</div><div><input data-add-file type="file" name="upload_{{idx}}" accept="application/pdf,image/jpeg,image/png" multiple></div></div>{% endfor %}{% if s.kind=='deposit' %}</fieldset><script>function toggle(){const bank=document.getElementById("bank");bank.hidden=document.querySelector('input[name=direct_deposit]:checked')?.value!='yes';bank.disabled=bank.hidden}document.querySelectorAll('input[name=direct_deposit]').forEach(x=>x.addEventListener('change',toggle));toggle()</script>{% elif s.kind=='handbook' %}<small>Handbook language</small> <a href="?lang=en">English</a> · <a href="?lang=es">Español</a><input type="hidden" name="lang" value="{{lang}}">
<label class="defer-book"><input type="checkbox" value="yes" name="read_later" {% if d.get('read_later') %}checked{% endif %}><span>I will read and sign the Employee Handbook later.</span></label>
<small>You can sign later in My Onboarding.</small>
{% if doc %}<input type="hidden" name="document" value="{{doc[0]}}"><iframe title="Handbook" src="{{"/document" if preview else request.path+"/handbook"}}/{{doc[0]}}" style="width:100%;height:420px;border:1px solid #ddd"></iframe><p><a href="{{"/document" if preview else request.path+"/handbook"}}/{{doc[0]}}" target="_blank">Open PDF</a></p><fieldset id="sign-now"><label><input type="checkbox" name="ack" required value="yes" {% if d.get('ack') %}checked{% endif %}>I acknowledge receipt and reading of the handbook.</label><label>Electronic signature</label><input name="signature" required value="{{d.get('signature','')}}"><label>Date</label><input readonly value="{{today}}"></fieldset>{% else %}<p>Administrator must publish a handbook first.</p>{% endif %}
<script>
(()=>{
const later=document.querySelector('[name=read_later]'),nowBox=document.getElementById('sign-now');
function syncLater(){
 if(nowBox){
 nowBox.disabled=later.checked;
 if(later.checked){nowBox.querySelector('[name=ack]').checked=false;nowBox.querySelector('[name=signature]').value=''}
 }else later.required=true;
}
later.addEventListener('input',syncLater);syncLater();
})();
</script>{% endif %}</section>{% if preview %}</form>{% else %}<p id="save-status" role="status">Draft restored</p><div class="nav-actions">{% if step>1 %}<button class="secondary" name="action" value="back" formnovalidate>Back</button>{% endif %}<button name="action" value="next" >{{'Complete Registration' if step==cfg|length else 'Save & Continue'}}</button></div></form><script>const form=document.getElementById('wizard'),status=document.getElementById('save-status');let timer,queue=Promise.resolve(),busy=false,failed=false;
function data(){
 const fd=new FormData(form);
 for(const el of form.querySelectorAll('input[type=file]'))if(el.name)fd.delete(el.name);
 fd.delete('confirm_routing');fd.delete('confirm_account');fd.delete('password');fd.delete('confirm_password');fd.set('action','save');return fd
}
function send(fd,refresh=false){
 status.textContent='Saving…';
 queue=queue.then(async()=>{
 const res=await fetch(location.href,{method:'POST',body:fd});
 if(!res.ok||!(await res.json()).saved)throw Error();
 if(refresh){
 const page=await fetch(location.href);
 if(!page.ok)throw Error();
 const fresh=new DOMParser().parseFromString(await page.text(),'text/html');
 const lists=fresh.querySelectorAll('.attachments');
 form.querySelectorAll('.attachments').forEach((e,i)=>e.replaceWith(lists[i]))
 }
 if(!failed)status.textContent='All changes saved'
 }).catch(()=>{failed=true;status.textContent='Save failed. Reload to verify files (PDF/JPG/PNG, 10 MB each, 10 per document).'})
}
form.oninput=e=>{
 if(busy||e.target.type==='file'||['password','confirm_password'].includes(e.target.name))return;
 clearTimeout(timer);timer=setTimeout(()=>send(data()),450)
};
form.onchange=e=>{
 const el=e.target;if(busy||el.type!=='file'||!el.files.length)return;
 clearTimeout(timer);
 const files=Array.from(el.files);el.value='';
 for(const file of files){
 const fd=data();
 if(el.dataset.replace){fd.set('action','replace_file');fd.set('file_id',el.dataset.replace);fd.set('replacement',file)}
 else fd.append(el.name,file);
 send(fd,file===files.at(-1))
 }
};
form.onclick=e=>{
 const b=e.target.closest('[data-delete]');
 if(!busy&&b&&confirm('Delete attachment?')){
 const fd=data();fd.set('action','delete_file');fd.set('file_id',b.dataset.delete);send(fd,true)}
};
form.onsubmit=async e=>{
 e.preventDefault();if(busy)return;
 busy=true;clearTimeout(timer);form.inert=true;
 const fd=new FormData(form);fd.set('action',e.submitter?.value||'next');
 await queue;
 try{
 if(failed){status.textContent="Check uploads and reload before continuing";return}
 const res=await fetch(location.href,{method:'POST',body:fd});
 if(res.redirected){location.replace(res.url);return}
 status.textContent=new DOMParser().parseFromString(await res.text(),'text/html').querySelector('p')?.textContent||'Check required fields';
 }catch{status.textContent='Connection interrupted. Reload to check progress.'}
 finally{form.inert=false;busy=false}
};
</script>{% endif %}"""
)
