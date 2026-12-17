"""Scoped spreadsheet-style directory. Filtering, sorting and export share a query."""

import csv, json
from io import StringIO
from urllib.parse import urlencode
from flask import request, Response, url_for
from certificates import registry, types
from workflow import PRIVATE_DOCS


def safe(value):
    text = str(value or "")
    return (
        "'" + text
        if text.lstrip().startswith(("=", "+", "-", "@"))
        or text.startswith(("\t", "\n", "\r"))
        else text
    )


def render(db, page, u, rows):
    a = request.args
    admin = u["role"] == "Admin"
    scope = sorted({r["store"] for r in rows})
    with db() as c:
        kinds = types(c)
        certificates = registry(c, u)
        meta = {
            r["name"]: r
            for r in c.execute(
                """select p.name,e.id,e.position,e.employment_type,e.hire_date,i.data,
        coalesce(l.login,b.name) as login,w.declared from profiles p left join employee_records e on e.user=p.name
        left join intake i on i.user=p.name left join users b on b.name=p.name left join login_alias l on l.user=p.name
        left join wizard_done w on w.user=p.name where p.role!='Admin' and (? or p.store=?)""",
                (admin, u["store"]),
            )
        }
        docs = {
            (r[0], r[1])
            for r in c.execute(
                """select user,kind from private_docs union select w.user,f.kind from wizard_files f join wizard_done w using(token) where f.kind in (?,?)""",
                PRIVATE_DOCS,
            )
        }
        submissions = {
            (r[0], r[1]): r[2]
            for r in c.execute("select user,kind,status from submissions order by id")
        }
        signatures = {
            r[0]: r[1]
            for r in c.execute("select user,count(*) from signatures group by user")
        }
        pay = (
            {
                r[0]: r[1]
                for r in c.execute(
                    "select user,status from deposit_requests order by id"
                )
            }
            if admin
            else {}
        )
        handbook = {
            r[0]: r[1]
            for r in c.execute(
                """select s.user,case when s.document=(select max(id) from documents where kind='Handbook' and lang=d.lang) then 'Signed' else 'Re-sign' end from submissions s join documents d on d.id=s.document where s.kind='Handbook' order by s.id"""
            )
        }
        for pending in c.execute("select user from handbook_later where signed is null"):
            handbook.setdefault(pending[0],"Pending signature")
    # Each cell stores (display text, link, sort key, visual state).
    result = []
    export_cells = {}
    opts = [
        "Due soon",
        "Expired",
        "Date needed",
        "Missing",
        "Current",
        "Pending Review",
        "Returned",
        "Completed",
    ]
    titles = (
        ["Employee Name", "Store", "Status"]
        + kinds
        + list(PRIVATE_DOCS)
        + [
            "Employee ID",
            "Job Position",
            "Department",
            "Role",
            "Employment type",
            "Hire Date",
            "Preferred Name",
            "Phone",
            "Email",
            "First Name",
            "Middle Name",
            "Last Name",
            "Address",
            "Unit",
            "City",
            "State",
            "Zip",
            "Emergency Contact",
            "Emergency Phone",
            "Login username",
            "Employee Handbook",
            "W-4",
            "I-9",
            "DE 4",
            "Training signatures",
            "First hours",
        ]
        + (
            [
                "Direct Deposit",
                "Original record",
                "Compensation",
                "Disciplinary",
                "Performance",
            ]
            if admin
            else []
        )
    )
    for p in rows:
        name = p["name"]
        m = meta.get(name)
        if not m:
            continue
        data = json.loads(m["data"] or "{}")
        profile = url_for("employee_detail", name=name)
        cells = []
        extra = []

        def add(value, link="", key=None, tone=""):
            cells.append(
                (
                    str(value if value not in ("", None) else "—"),
                    link,
                    str(value if key is None else key),
                    tone,
                )
            )

        invited = m["declared"] is not None
        status = (
            "Inactive"
            if not p["active"]
            else (
                "Onboarding"
                if invited
                and (
                    not m["declared"]
                    or handbook.get(name) != "Signed"
                    or any(
                        submissions.get((name, k)) != "Completed"
                        for k in ("W-4", "I-9")
                    )
                )
                else "Active"
            )
        )
        add(p["display"], profile)
        add(p["store"])
        add(status)
        matched = False
        for k in kinds:
            item = certificates.get((name, k))
            flags = item["flags"] if item else {"Missing"}
            if (not a.get("kind") or a["kind"] == k) and (
                not a.get("cert") or a["cert"] in flags
            ):
                matched = True
            link = url_for("certificate_center", employee=name, kind=k)
            if item:
                latest = item["latest"]
                effective = item["effective"]
                extra.extend(
                    [
                        "Yes" if latest["present"] else "No",
                        latest["status"],
                        latest["expires"],
                        latest["state"],
                        (
                            effective["expires"]
                            if effective["status"] == "Completed"
                            else ""
                        ),
                    ]
                )
            else:
                extra.extend(["No", "", "", "Missing", ""])
            if not item:
                add("Missing", link, "9999", "missing")
                continue
            current = item["effective"]
            latest = item["latest"]
            text = (
                ("Yes" if latest["present"] else "Missing")
                + " · "
                + latest["status"]
                + "\n"
                + (latest["expires"] or "Date needed")
                + " · "
                + latest["state"]
            )
            if current != latest:
                text += (
                    "\nApproved · "
                    + (current["expires"] or "Date needed")
                    + " · "
                    + current["state"]
                )
            tone = (
                "late"
                if "Expired" in flags
                else (
                    "soon"
                    if flags & {"Due soon", "Date needed"}
                    else "ok" if latest["status"] == "Completed" else "review"
                )
            )
            add(text, link, current["expires"] or "9999", tone)
        if not matched:
            continue
        for k in PRIVATE_DOCS:
            present = (name, k) in docs
            add(
                "Submitted" if present else "Missing",
                (
                    url_for("identity_center", employee=name)
                    if admin or name == u["name"]
                    else ""
                ),
                tone="ok" if present else "missing",
            )
        add(
            "EMP-" + str(m["id"]) if m["id"] else "",
            profile,
            str(m["id"] or 0).zfill(12),
        )
        for v in (
            m["position"],
            p["dept"],
            p["role"],
            m["employment_type"],
            m["hire_date"],
        ):
            add(v, profile + "?tab=Employment")
        for (
            key
        ) in "preferred_name phone email first_name middle_name last_name address unit city state zip emergency_contact emergency_phone".split():
            add(data.get(key, ""), profile + "?tab=Personal")
        add(m["login"] or "No login")
        add(handbook.get(name, "Missing"), profile + "?tab=Documents")
        for k in ["W-4", "I-9", "DE 4"]:
            add(submissions.get((name, k), "Missing"), profile + "?tab=Documents")
        add(signatures.get(name, 0), profile + "?tab=Training")
        add("Completed" if m["declared"] else "Pending" if invited else "")
        if admin:
            add(
                pay.get(
                    name, "Paper check" if data.get("direct_deposit") == "no" else ""
                ),
                "/payroll",
            )
            add("View", url_for("hr_original", name=name))
            for tab in ("Compensation", "Disciplinary", "Performance"):
                add("View", profile + "?tab=" + tab)
        if a.get("active") == "1" and not p["active"]:
            continue
        if a.get("store") and p["store"] != a["store"]:
            continue
        if a.get("status") and status != a["status"]:
            continue
        if (
            a.get("q", "").strip().casefold()
            not in (" ".join(x[0] for x in cells) + " " + name).casefold()
        ):
            continue
        result.append(cells)
        export_cells[profile] = extra
    col = max(0, min(len(titles) - 1, a.get("sort", 0, type=int)))
    desc = a.get("dir") == "desc"
    result.sort(key=lambda r: r[col][2].casefold(), reverse=desc)

    def link(**changes):
        return "/people?" + urlencode({**a.to_dict(), **changes})

    if a.get("export") == "csv":
        stream = StringIO()
        writer = csv.writer(stream)
        cert_headers = [
            k + " · " + label
            for k in kinds
            for label in [
                "On file",
                "Review",
                "Expiration date",
                "Date status",
                "Approved expiration",
            ]
        ]
        writer.writerow(
            [
                safe(x)
                for x in titles[:3]
                + cert_headers
                + titles[3 + len(kinds) : (-4 if admin else None)]
            ]
        )
        for row in result:
            fields = [x[0] for x in row]
            writer.writerow(
                [
                    safe(v)
                    for v in fields[:3]
                    + export_cells[row[0][1]]
                    + fields[3 + len(kinds) : (-4 if admin else None)]
                ]
            )
        return Response(
            "\ufeff" + stream.getvalue(),
            content_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=MIAN-Employees.csv"},
        )
    return page(
        "Employees",
        GRID,
        items=result,
        cols=titles,
        scopes=scope,
        opts=opts,
        kinds=kinds,
        link=link,
        col=col,
        desc=desc,
        a=a,
        total=len(rows),
    )


GRID = """<style>
main:has(.sheet){max-width:100%;min-width:0;width:100%}.sheet{max-width:100%;overflow:auto;max-height:68vh;border:1px solid #e1d7d6;border-radius:10px;background:white;isolation:isolate}
.sheet table{margin:0;width:max-content;min-width:100%;border-collapse:separate;border-spacing:0;font-size:13px}
.sheet th,.sheet td{border-right:1px solid #ebe4e2;border-bottom:1px solid #ebe4e2;white-space:pre;padding:9px 12px;text-align:left;line-height:1.45}
.sheet th{position:sticky;top:0;z-index:2;background:#862e2c}.sheet th a{color:white}
.sheet td{background:white}.sheet td:first-child,.sheet th:first-child{position:sticky;left:0;z-index:1;max-width:210px;white-space:normal;min-width:150px;box-shadow:2px 0 4px #5222}.sheet th:first-child{z-index:3}
.sheet tr:nth-child(even) td{background:#faf8f7}.sheet tr:hover td{background:#fff3ee}
.sheet td a{display:block;color:inherit;font-weight:400}.sheet td:first-child a{font-weight:650;color:#852c2c}
.sheet .late{color:#a01b21;background:#fff1f0!important}.sheet .soon{color:#895000;background:#fff6db!important}.sheet .ok{color:#13634d}.sheet .missing{color:#746e6d}.sheet .review{color:#24567d}
.roster-tools{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:10px 0}.roster-tools select,.roster-tools input{width:auto;flex:1 1 125px;max-width:100%}
@media(max-width:600px){.sheet td:first-child,.sheet th:first-child{min-width:104px;max-width:124px}.roster-tools select,.roster-tools input{min-width:0;flex:1 1 40%}}
</style>
<div class=roster-tools><b>{{items|length}} / {{total}}</b><a href="/people?add=1">+ Add Existing Employee</a><a href="/invitations">+ Invite Employee</a><a href="{{link(export='csv')}}">Export CSV</a></div>
<form class=roster-tools><input name=q placeholder="Search employees" value="{{a.get('q','')}}">
{% for key,title,values in [('store','All accessible stores',scopes),('status','All statuses',['Active','Onboarding','Inactive']),('kind','All certificates',kinds),('cert','Certificate status',opts)] %}
<select name="{{key}}" aria-label="{{title}}"><option value="">{{title}}</option>{% for v in values %}<option value="{{v}}" {{'selected' if a.get(key)==v else ''}}>{{v}}</option>{% endfor %}</select>{% endfor %}
{% if a.active=='1' %}<input type=hidden name=active value=1>{% endif %}<button>Filter</button><a href="/people">Reset</a></form>
<div class=sheet tabindex=0><table><thead><tr>{% for t in cols %}<th><a href="{{link(sort=loop.index0,dir='asc' if col==loop.index0 and desc else 'desc' if col==loop.index0 else 'asc')}}">{{t}}{{(' ↓' if desc else ' ↑') if col==loop.index0 else ''}}</a></th>{% endfor %}</tr></thead>
<tbody>{% for row in items %}<tr>{% for text,href,key,tone in row %}<td class="{{tone}}" {% if loop.index>3+kinds|length+2 or loop.index<=2 %}translate=no{% endif %}>{% if href %}<a href="{{href}}">{{text}}</a>{% else %}{{text}}{% endif %}</td>{% endfor %}</tr>{% else %}<tr><td colspan="{{cols|length}}">No employees found.</td></tr>{% endfor %}</tbody></table></div>"""
