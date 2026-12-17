"""Employee register and versioned certificate review."""

import calendar, csv, datetime as dt, json
from zoneinfo import ZoneInfo
from io import BytesIO, StringIO
from urllib.parse import urlencode
from flask import abort, request, session, redirect, send_file, url_for, Response
from workflow import normalize, STANDARD_CERTS


def today():
    return dt.datetime.now(ZoneInfo("America/Los_Angeles")).date()


def expiry(value):
    try:
        parsed = dt.date.fromisoformat(value)
        if parsed.isoformat() != value or parsed.year < 1900:
            raise ValueError
        return parsed
    except (ValueError, TypeError):
        abort(400, "Enter an expiration date.")


def warning_start(end):
    year = end.year - (end.month == 1)
    month = end.month - 1 or 12
    return dt.date(year, month, min(end.day, calendar.monthrange(year, month)[1]))


def state(value, day):
    if not value:
        return "Date needed"
    end = expiry(value)
    return (
        "Expired"
        if end < day
        else "Due soon" if warning_start(end) <= day else "Current"
    )


def allowed(u, p):
    return (
        u["name"] == p["name"]
        or u["role"] == "Admin"
        or (
            u["role"] == "Store Lead"
            and p["store"] == u["store"]
            and p["role"] != "Admin"
        )
    )


def types(c):
    raw = c.execute(
        "select config from wizard_versions order by id desc limit 1"
    ).fetchone()[0]
    return list(
        dict.fromkeys(
            [
                *STANDARD_CERTS,
                *[
                    x["name"]
                    for s in normalize(raw)
                    for x in s["docs"]
                    if x.get("certificate")
                ],
                *[
                    r[0]
                    for r in c.execute(
                        "select distinct kind from submissions join cert_meta on sid=id order by kind"
                    )
                ],
            ]
        )
    )


def registry(c, u, person=None):
    cond, params = "1", []
    if person is not None:
        cond, params = "p.name=?", [person]
    elif u["role"] == "Store Lead":
        cond, params = "p.store=? and p.role!='Admin'", [u["store"]]
    elif u["role"] != "Admin":
        cond, params = "p.name=?", [u["name"]]
    day = today()
    records = {}
    for r in c.execute(
        """select s.user,s.id,s.kind,s.status,s.stamp,s.reviewer,m.expires,m.source,
          s.content is not null or exists(select 1 from cert_files f where f.sid=s.id)
          or (m.source='wizard' and exists(select 1 from wizard_done w join wizard_files f using(token) where w.user=s.user and f.kind=s.kind)) as present
          from submissions s join cert_meta m on m.sid=s.id join profiles p on p.name=s.user where """
        + cond
        + " order by s.id desc",
        params,
    ):
        row = dict(r)
        row["state"] = state(r["expires"], day) if r["present"] else "Missing"
        records.setdefault((r["user"], r["kind"]), []).append(row)
    out = {}
    for key, history in records.items():
        latest = history[0]
        effective = next(
            (x for x in history if x["status"] == "Completed" and x["present"]), latest
        )
        flags = {latest["state"], latest["status"], effective["state"]}
        out[key] = dict(
            latest=latest, effective=effective, history=history, flags=flags
        )
    return out


def install(app, db, page, now, cipher, validated):
    with db() as c:
        c.executescript("""
        create table if not exists cert_meta(sid integer primary key,expires text,source text);
        create table if not exists cert_files(id integer primary key,sid integer,filename text,content blob);
        create index if not exists cert_by_submission on cert_files(sid);
        create index if not exists cert_by_token on wizard_files(token,kind);
        create index if not exists sub_by_employee on submissions(user,kind,id);
        """)
        c.execute(
            """insert or ignore into cert_meta(sid,source)
          select id,case when content is not null then 'legacy' else 'wizard' end from submissions
          where kind in (?,?,?)""",
            STANDARD_CERTS,
        )
        # Pre-builder workflows used a fixed training step at index 3.
        for r in c.execute(
            """select distinct v.config,m.token,z.user from wizard_version_map m join wizard_versions v on m.version=v.id join wizard_done z on z.token=m.token where exists(select 1 from submissions s where s.user=z.user and s.content is null and s.document is null and not exists(select 1 from cert_meta where sid=s.id))"""
        ):
            for s in normalize(r["config"]):
                for x in s["docs"]:
                    if x.get("certificate"):
                        c.execute(
                            """insert or ignore into cert_meta(sid,source) select id,'wizard' from submissions where user=? and kind=? and content is null and document is null""",
                            (r["user"], x["name"]),
                        )

    def actor(c):
        u = c.execute(
            "select * from profiles where name=? and active=1", (session.get("user"),)
        ).fetchone()
        if not u:
            abort(403)
        return u

    @app.context_processor
    def cert_alert():
        if not session.get("user") or request.endpoint in ("invite", "login"):
            return {}
        with db() as c:
            u = actor(c)
            active = {
                r[0] for r in c.execute("select name from profiles where active=1")
            }
            states = [
                x["flags"] for (name, k), x in registry(c, u).items() if name in active
            ]
            target = (
                "/people?active=1&cert="
                if u["role"] in ("Admin", "Store Lead")
                else "/certificates?show="
            )
            return dict(
                cert_alerts=[
                    (
                        label,
                        sum(label in flags for flags in states),
                        target + label.replace(" ", "+"),
                    )
                    for label in ["Expired", "Due soon", "Date needed"]
                ]
            )

    def owner(c, name):
        u = actor(c)
        p = c.execute("select * from profiles where name=?", (name,)).fetchone()
        if not p or not allowed(u, p):
            abort(403)
        return u, p

    @app.get("/cert-file/<int:sid>/<int:fid>")
    def cert_file(sid, fid):
        with db() as c:
            row = c.execute(
                "select s.user,s.kind,m.source from submissions s join cert_meta m on m.sid=s.id where s.id=?",
                (sid,),
            ).fetchone()
            if not row:
                abort(404)
            owner(c, row["user"])
            if row["source"] == "wizard":
                f = c.execute(
                    "select f.filename,f.content from wizard_files f join wizard_done z using(token) where z.user=? and kind=? and f.id=?",
                    (row["user"], row["kind"], fid),
                ).fetchone()
            elif row["source"] == "legacy" and fid == 0:
                f = c.execute(
                    "select 'certificate.pdf',content from submissions where id=?",
                    (sid,),
                ).fetchone()
            else:
                f = c.execute(
                    "select filename,content from cert_files where sid=? and id=?",
                    (sid, fid),
                ).fetchone()
            if not f or not f[1]:
                abort(404)
            b = f[1] if row["source"] == "legacy" else cipher().decrypt(f[1])
            mime = (
                "application/pdf"
                if b.startswith(b"%PDF")
                else "image/png" if b.startswith(b"\x89PNG") else "image/jpeg"
            )
            return send_file(BytesIO(b), mimetype=mime, download_name=f[0])

    @app.route("/certificates", methods=["GET", "POST"])
    def certificate_center():
        with db() as c:
            if request.method == "POST":
                c.execute("begin immediate")
            u, p = owner(c, request.args.get("employee", session["user"]))
            name = p["name"]
            manage = u["role"] in ("Admin", "Store Lead") and u["name"] != name
            kinds = types(c)
            k = request.values.get("kind") or kinds[0]
            if k not in kinds:
                abort(400)
            data = registry(c, u, name)
            if request.method == "POST":
                f = request.form
                action = f["action"]
                if action == "upload":
                    files = [
                        file for file in request.files.getlist("files") if file.filename
                    ]
                    if not 1 <= len(files) <= 10:
                        abort(400, "Attach 1–10 files")
                    end = expiry(f.get("expires")).isoformat()
                    sid = c.execute(
                        "insert into submissions(user,kind,status,stamp,signature) values(?,?,'Pending Review',?,?)",
                        (name, k, now(), u["display"]),
                    ).lastrowid
                    c.execute("insert into cert_meta values(?,?,'renewal')", (sid, end))
                    for file in files:
                        c.execute(
                            "insert into cert_files(sid,filename,content) values(?,?,?)",
                            (
                                sid,
                                file.filename[:200],
                                cipher().encrypt(validated(file)),
                            ),
                        )
                    detail = f"{k} #{sid} · uploaded · {end}"
                else:
                    if not manage:
                        abort(403)
                    entry = data.get((name, k))
                    if not entry:
                        abort(404)
                    row = next(
                        (x for x in entry["history"] if str(x["id"]) == f.get("sid")),
                        None,
                    )
                    if not row or not row["present"]:
                        abort(404)
                    sid = row["id"]
                    if action == "date":
                        end = expiry(f.get("expires")).isoformat()
                        if (row["expires"] or "") != f.get("previous", ""):
                            abort(409, "Date changed. Reload first.")
                        c.execute(
                            "update cert_meta set expires=? where sid=?", (end, sid)
                        )
                        detail = f"{k} #{sid} · {row['expires'] or '—'} → {end}"
                    elif action in ("Completed", "Returned"):
                        if row != entry["latest"] or row["status"] != "Pending Review":
                            abort(409)
                        if action == "Completed" and (
                            not row["expires"] or row["state"] == "Expired"
                        ):
                            abort(400, "Check expiration date before approval")
                        c.execute(
                            "update submissions set status=?,reviewer=? where id=?",
                            (action, u["name"], sid),
                        )
                        detail = f"{k} #{sid} · {action}"
                    else:
                        abort(400)
                c.execute(
                    "insert into employee_audit(user,action,detail,stamp,editor) values(?,'certificate',?,?,?)",
                    (name, detail, now(), u["name"]),
                )
                return redirect(url_for("certificate_center", employee=name, kind=k))
            history = data.get((name, k), {}).get("history", [])
            if request.args.get("show") and not request.args.get("kind"):
                k = next(
                    (
                        key
                        for key in kinds
                        if request.args["show"]
                        in data.get((name, key), {}).get("flags", set())
                    ),
                    k,
                )
                history = data.get((name, k), {}).get("history", [])
            for r in history:
                if r["source"] == "wizard":
                    r["files"] = c.execute(
                        "select f.id,f.filename from wizard_files f join wizard_done z using(token) where z.user=? and f.kind=?",
                        (name, k),
                    ).fetchall()
                elif r["source"] == "legacy":
                    r["files"] = [(0, "certificate.pdf")]
                else:
                    r["files"] = c.execute(
                        "select id,filename from cert_files where sid=?", (r["id"],)
                    ).fetchall()
        return page(
            "Certificates",
            CENTER,
            p=p,
            manage=manage,
            kinds=kinds,
            kind=k,
            history=history,
            data=data,
        )


CENTER = """<p>{% if u.role in ['Admin','Store Lead'] %}<a href="/people">‹ Employees</a>{% else %}<a href="/onboarding">‹ My Onboarding</a>{% endif %}</p>
<section><b translate=no>{{p.display}} · {{p.store}}</b><div class=compact>{% for k in kinds %}{% set item=data.get((p.name,k)) %}<a class="line" href="{{url_for('certificate_center',employee=p.name,kind=k)}}"><b>{{k}}</b><br>{% if item %}{{item.latest.status}} · {{item.latest.expires or 'Date needed'}}<br>{{item.latest.state}}{% if item.latest.id!=item.effective.id %}<br>Approved · {{item.effective.expires or 'Date needed'}} · {{item.effective.state}}{% endif %}{% else %}Missing{% endif %}</a>{% endfor %}</div></section>
<h2>{{kind}}</h2>
{% for r in history %}<section><b>#{{r.id}} · {{r.status}} · {{r.state}}</b><p>{{r.stamp}} · {{r.reviewer or ''}}</p>
{% for id,filename in r.files %}<p><a target=_blank rel=noopener translate=no href="/cert-file/{{r.id}}/{{id}}">{{filename}}</a></p>{% endfor %}
<label>Expiration date</label>
{% if manage and r.present %}<form method=post><input type=hidden name=csrf value="{{session.csrf}}"><input type=hidden name=kind value="{{kind}}"><input type=hidden name=sid value="{{r.id}}"><input type=hidden name=previous value="{{r.expires or ''}}"><input type=date name=expires value="{{r.expires or ''}}" required><button name=action value=date>Save date</button></form>
{% if loop.first and r.status=='Pending Review' %}<form method=post><input type=hidden name=csrf value="{{session.csrf}}"><input type=hidden name=kind value="{{kind}}"><input type=hidden name=sid value="{{r.id}}">{% if r.expires and r.state!='Expired' %}<button name=action value=Completed>Approve</button>{% endif %}<button name=action value=Returned>Return</button></form>{% endif %}
{% else %}{{r.expires or 'Date needed'}}{% endif %}</section>{% endfor %}
<section><h2>Upload or renew</h2><form method=post enctype="multipart/form-data"><input type=hidden name=csrf value="{{session.csrf}}"><input type=hidden name=kind value="{{kind}}"><label>Expiration date<input type=date name=expires required></label><label>PDF / JPG / PNG<input type=file multiple name=files accept="application/pdf,image/jpeg,image/png" required></label><button name=action value=upload>Submit for review</button></form></section>"""
