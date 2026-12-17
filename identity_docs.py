"""Private employee documents. No binary data is selected for the roster."""

from io import BytesIO
import json
from flask import request, session, abort, redirect, url_for, send_file
from workflow import normalize, PRIVATE_DOCS


def extend(raw):
    steps = normalize(raw)
    names = {x["name"] for s in steps for x in s["docs"]}
    missing = [dict(name=k, required=False) for k in PRIVATE_DOCS if k not in names]
    if missing:
        index = next(
            (i for i, s in enumerate(steps) if s["kind"] == "handbook"), len(steps)
        )
        steps.insert(
            index,
            dict(
                kind="form",
                title="Other Document",
                instructions="Upload only the documents requested by HR.",
                fields=[],
                docs=missing,
            ),
        )
    return json.dumps(steps)


def install(app, db, page, now, cipher, validated):
    with db() as c:
        c.executescript("""
          create table if not exists private_docs(id integer primary key,user text,kind text,content blob,stamp text,uploaded_by text);
          create table if not exists document_upgrades(version text primary key);
          create index if not exists private_by_user on private_docs(user,kind);
        """)
        if c.execute(
            "insert or ignore into document_upgrades values('1.12.3')"
        ).rowcount:
            raw = c.execute(
                "select config from wizard_versions order by id desc limit 1"
            ).fetchone()[0]
            c.execute(
                "insert into wizard_versions(config,stamp) values(?,?)",
                (extend(raw), now()),
            )
            draft = c.execute(
                "select config from wizard_builder_draft where id=1"
            ).fetchone()
            if draft:
                c.execute(
                    "update wizard_builder_draft set config=? where id=1",
                    (extend(draft[0]),),
                )

    def authorize(c, name):
        u = c.execute(
            "select * from profiles where name=? and active=1", (session["user"],)
        ).fetchone()
        if not u or (name != u["name"] and u["role"] != "Admin"):
            abort(403)
        row = c.execute("select display from profiles where name=?", (name,)).fetchone()
        if not row:
            abort(404)
        return row[0]

    @app.route("/other-document", methods=["GET", "POST"])
    def identity_center():
        name = request.args.get("employee", session["user"])
        with db() as c:
            label = authorize(c, name)
            if request.method == "POST":
                k = request.form.get("kind")
                if k not in PRIVATE_DOCS:
                    abort(400)
                files = [f for f in request.files.getlist("files") if f.filename]
                if not 1 <= len(files) <= 10:
                    abort(400, "Choose 1–10 files.")
                for file in files:
                    b = validated(file)
                    c.execute(
                        "insert into private_docs(user,kind,content,stamp,uploaded_by) values(?,?,?,?,?)",
                        (name, k, cipher().encrypt(b), now(), session["user"]),
                    )
                c.execute(
                    "insert into employee_audit(user,action,detail,stamp,editor) values(?,'document',?,?,?)",
                    (name, "Uploaded " + k, now(), session["user"]),
                )
                return redirect(url_for("identity_center", employee=name))
            files = c.execute(
                """select 'added' as source,id,kind,stamp from private_docs where user=?
              union all select 'original',f.id,f.kind,'Onboarding' from wizard_files f join wizard_done w using(token)
              where w.user=? and f.kind in (?,?) order by id desc""",
                (name, name, *PRIVATE_DOCS),
            ).fetchall()
        return page(
            "Other Document", DOCS, files=files, kinds=PRIVATE_DOCS, label=label
        )

    @app.get("/private-document/<source>/<int:fid>")
    def private_document(source, fid):
        with db() as c:
            if source == "original":
                table = "wizard_files f join wizard_done w using(token)"
            elif source == "added":
                table = "private_docs f"
            else:
                abort(404)
            r = c.execute(
                "select user,kind from " + table + " where f.id=?", (fid,)
            ).fetchone()
            if not r or r["kind"] not in PRIVATE_DOCS:
                abort(404)
            authorize(c, r["user"])
            b = cipher().decrypt(
                c.execute(
                    "select f.content from " + table + " where f.id=?", (fid,)
                ).fetchone()[0]
            )
            c.execute(
                "insert into employee_audit(user,action,detail,stamp,editor) values(?,'document',?,?,?)",
                (r["user"], "Viewed " + r["kind"], now(), session["user"]),
            )
        mime = (
            "image/jpeg"
            if b.startswith(b"\xff")
            else "image/png" if b.startswith(b"\x89") else "application/pdf"
        )
        return send_file(BytesIO(b), mimetype=mime, max_age=0)


DOCS = """<a href="{{'/people' if u.role=='Admin' else '/onboarding'}}">‹ Back</a>
<section><b translate=no>{{label}}</b><p>Only the employee and Admin can view these files.</p></section>
{% for k in kinds %}<section><h2>{{k}}</h2>
{% for f in files if f.kind==k %}<p>{{f.stamp}} · <a target="_blank" rel="noopener" href="/private-document/{{f.source}}/{{f.id}}">View</a></p>{% else %}<p>Missing</p>{% endfor %}
<form method=post enctype="multipart/form-data"><input type=hidden name=csrf value="{{session.csrf}}"><input type=hidden name=kind value="{{k}}">
<label>Add Photo<input type=file accept="image/jpeg,image/png" capture="environment" name=files></label>
<label>Add File<input type=file multiple accept="image/jpeg,image/png,application/pdf" name=files></label>
<button>Upload</button></form></section>{% endfor %}"""
