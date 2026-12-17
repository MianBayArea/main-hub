"""Run with python verify.py [directory containing original release]. Never uses production data."""

import os, tempfile, subprocess, sys, json, threading, logging, re
from io import BytesIO
from cryptography.fernet import Fernet
from werkzeug.serving import make_server
from werkzeug.security import generate_password_hash
from playwright.sync_api import sync_playwright

for key in (
    "ADMIN_RESET_VERSION",
    "ADMIN_RESET_PASSWORD",
    "RAILWAY_ENVIRONMENT_ID",
    "TOAST_CLIENT_SECRET",
    "TOAST_CLIENT_ID",
):
    os.environ.pop(key, None)
tmp = tempfile.TemporaryDirectory()
os.environ.update(
    DATA_DIR=tmp.name,
    SECRET_KEY="local-test",
    ADMIN_PASSWORD="test-password",
    ONBOARDING_ENCRYPTION_KEY=Fernet.generate_key().decode(),
)
if len(sys.argv) > 1:
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import app,os,json
from cryptography.fernet import Fernet
with app.db() as c:
 c.execute("insert into submissions(user,kind,status,stamp,content) values('legacy','ABC RBS','Completed','before',?)",(b'%PDF-old-cert',))
 c.execute("insert into profiles values('legacy' ,'Existing','Employee','Mian Cupertino','FOH',1)")
 c.execute("insert into toast_mapping values('Mian Cupertino','test-guid')")
 c.execute("insert into intake values('legacy','{}','before')")
 c.execute("insert into delivery_access values('legacy','Mian Milpitas')")
 c.execute("insert into invitations values(?,'old@example.org','Test User','Mian Cupertino','Employee','FOH','2026-01-01','2099','Invited','')",(app.digest('old'),))
 c.execute("insert into wizard values(?,?,?,1)",(app.digest('old'),'',Fernet(os.environ['ONBOARDING_ENCRYPTION_KEY']).encrypt(b'{}')))
 c.execute("insert into wizard_files values(91,?,'I-9','old.pdf',?)",(app.digest('old'),Fernet(os.environ['ONBOARDING_ENCRYPTION_KEY']).encrypt(b'%PDF-old')))
""",
        ],
        cwd=sys.argv[1],
        check=True,
    )
    subprocess.run([sys.executable, "-c", "import app"], check=True)
import app
from workflow import normalize

app.app.testing = True
db = app.db
store = app.active_stores()[0]
if len(sys.argv) > 1:
    with db() as c:
        assert (
            c.execute(
                "select guid from toast_mapping where store='Mian Cupertino'"
            ).fetchone()[0]
            == "test-guid"
        )
        assert (
            c.execute("select display from profiles where name='legacy'").fetchone()[0]
            == "Existing"
        )
        assert (
            c.execute(
                "select store from delivery_access where user='legacy'"
            ).fetchone()[0]
            == "Mian Milpitas"
        )
        assert c.execute(
            "select status,version from invitations join wizard_version_map using(token)"
        ).fetchone()[:] == ("Invited", 1)
        assert (
            Fernet(os.environ["ONBOARDING_ENCRYPTION_KEY"]).decrypt(
                c.execute("select content from wizard_files where id=91").fetchone()[0]
            )
            == b"%PDF-old"
        )
        assert (
            c.execute(
                "select stamp from intake_archive where user='legacy'"
            ).fetchone()[0]
            == "before"
        )
    with db() as c:
        assert c.execute(
            "select expires,source from cert_meta join submissions on id=sid where user='legacy'"
        ).fetchone()[:] == (None, "legacy")
    print("PASS previous database + two startups")
with db() as c:
    for name, role in [
        ("office", "Office Manager"),
        ("lead", "Store Lead"),
        ("other", "Employee"),
    ]:
        c.execute(
            "insert into profiles values(?,?,?,?,?,1)", (name, name, role, store, "FOH")
        )
        c.execute(
            "insert into users values(?,?)",
            (name, generate_password_hash("test-password")),
        )
    cfg = normalize(
        c.execute(
            "select config from wizard_versions order by id desc limit 1"
        ).fetchone()[0]
    )


def login(name, pw="test-password"):
    client = app.app.test_client()
    assert client.post("/login", data=dict(name=name, password=pw)).status_code == 302
    return client


def post(cl, url, status=302, **data):
    with cl.session_transaction() as s:
        data["csrf"] = s["csrf"]
    res = cl.post(url, data=data)
    assert res.status_code == status, (url, res.status_code, res.data[:250])
    return res


def pdf():
    return (BytesIO(b"%PDF-1.4\n%%EOF"), "sample.pdf")


admin = login("admin")
lead = login("lead")
office = login("office")
other = login("other")
assert b"Incorrect username" in other.post("/login", data={"name": "x"}).data
for uri in [
    "/delivery",
    "/delivery/new",
    "/settings/onboarding-builder",
    "/settings/delivery",
    "/payroll",
    "/hr/onboarding-files",
]:
    assert other.get(uri).status_code == 403, uri
assert lead.get("/delivery").status_code == 200
assert office.get("/payroll").status_code == 200
assert office.get("/settings/onboarding-builder").status_code == 403
assert other.post("/profile").status_code == 403
for who, cl, mode, code in [
    ("other", other, 1, 200),
    ("lead", lead, 0, 403),
    ("lead", lead, "default", 200),
]:
    post(admin, "/settings/delivery", user=who, mode=mode)
    assert cl.get("/delivery").status_code == code
print("PASS authentication, CSRF, delivery, roles")
post(admin, "/handbooks", lang="en", pdf=pdf())
url = "/settings/onboarding-builder"
cfg.insert(
    2,
    dict(
        kind="form",
        title="Uniform",
        instructions="test",
        fields=[
            dict(
                key="x_size",
                label="Size",
                required=True,
                type="select",
                options="S,M,L",
            )
        ],
        docs=[],
        when="dept",
        equals="FOH",
    ),
)
cfg.insert(3, dict(kind="form", title="Hidden", fields=[], docs=[], hidden=True))
cfg.insert(
    4,
    dict(kind="form", title="Only BOH", fields=[], docs=[], when="dept", equals="BOH"),
)
post(admin, url, config=json.dumps(cfg), action="draft", tpl5_0=pdf())
with db() as c:
    assert c.execute("select count(*) from wizard_versions").fetchone()[0] == 2
    raw = c.execute("select config from wizard_builder_draft").fetchone()[0]
for step in range(1, len(cfg) + 1):
    assert admin.get(url + "?preview=" + str(step)).status_code == 200
post(admin, url, config=raw, action="publish")
post(admin, url, restore=1)


def invite(name):
    r = post(
        admin,
        "/invitations",
        200,
        store=store,
        role="Employee",
        dept="FOH",
        email=name + "@example.org",
        display="Sample Person",
        hire="2026-12-17",
    )
    return re.search(r"/invite/[\w-]+", r.text)[0]


path = invite("person")
print("PASS draft, preview, publish, restore, invitation")
logging.getLogger("werkzeug").setLevel(logging.ERROR)
server = make_server("127.0.0.1", 0, app.app)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = "http://127.0.0.1:" + str(server.server_port)
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
        args=["--no-sandbox"],
    )
    p = browser.new_page(has_touch=True,viewport={"width": 390, "height": 844})
    p.set_default_timeout(4500)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on(
        "response",
        lambda r: print("HTTP", r.status, r.url) if r.status >= 400 else None,
    )

    def field(k):
        return p.locator('[name="' + k + '"]').first

    def nextstep(title):
        p.locator("button[value=next]").click()
        try:
            p.locator("h1").filter(has_text=title).wait_for()
        except:
            print(p.locator("body").inner_text()[:600], errors)
            raise

    def pick(name,value):
        y,m,_=value.split('-')
        p.locator('[name="'+name+'"] + .calendar-open').tap()
        p.locator('dialog .monthbar select').first.select_option(str(int(m)-1))
        p.locator('dialog .monthbar select').last.select_option(y)
        p.locator('[data-day="'+value+'"]').tap()
        assert field(name).input_value()==value
        assert not p.locator('dialog[open]').count()
    def fits():
        issues=p.evaluate("""()=>[...document.querySelectorAll('main input,main select,main textarea,main .calendar-open')].filter(el=>{
        let box=el.closest('.upload-row,.shift,section')||el.parentElement;
        let b=box.getBoundingClientRect(),r=el.getBoundingClientRect();
        return r.width&&r.height&&el.type!=='file'&&(r.right>b.right+1||r.left<b.left-1||r.right>innerWidth+1)
        }).map(el=>el.name||el.className)""")
        assert not issues,issues
    p.goto(base + path)
    for width,height in [(320,700),(375,812),(430,932),(844,390),(390,844)]:
        p.set_viewport_size(dict(width=width,height=height))
        fits()
        if width<500:assert field('address').bounding_box()['width']>width*.74
    pick('dob','1990-01-01')
    for k, v in dict(
        phone="1234567890",
        address="123 Test",
        city="Test",
        state="CA",
        zip="94000",
        password="test-password",
        confirm_password="test-password",
    ).items():
        field(k).fill(v)
    field("password").focus()
    p.evaluate("""()=>{Object.defineProperty(visualViewport,'height',{configurable:true,value:295});visualViewport.dispatchEvent(new Event('resize'))}""")
    p.wait_for_timeout(420)
    for key in ['password','confirm_password']:
        field(key).focus()
        p.wait_for_timeout(180)
        r=field(key).bounding_box()
        assert 15<r['y'] and r['y']+r['height']<285,r
    p.locator('.secret-line button').last.tap()
    assert field('confirm_password').get_attribute('type')=='text'
    p.locator('.secret-line button').last.tap()
    assert field('confirm_password').get_attribute('type')=='password'
    p.evaluate("""()=>{delete visualViewport.height;visualViewport.dispatchEvent(new Event('resize'))}""")
    field("confirm_password").focus()
    nextstep("Direct Deposit")
    assert p.locator("#ui-language").input_value() == "en"
    p.locator("[name=direct_deposit][value=yes]").check()
    assert (
        p.locator(".pay-choice").first.evaluate(
            "e=>parseFloat(getComputedStyle(e).columnGap)"
        )
        >= 12
    )
    assert field("account_type").locator("option").all_text_contents() == [
        "Select account type",
        "Checking",
        "Savings",
    ]
    assert p.locator('input[data-number][type=text]').count()==4
    field("account_type").select_option("Checking")
    field("routing").fill("01234567")
    assert not field("routing").evaluate("e=>e.checkValidity()")
    field("routing").fill("012345678")
    field("confirm_routing").fill("012345679")
    assert not field("confirm_routing").evaluate("e=>e.checkValidity()")
    field("confirm_routing").fill("012345678")
    assert field("confirm_routing").evaluate("e=>e.checkValidity()")
    field("account").fill("123456")
    field("confirm_account").fill("123457")
    assert not field("confirm_account").evaluate("e=>e.checkValidity()")
    field("confirm_account").fill("123456")
    field("bank").fill("Sample Bank")
    field("holder").fill("Sample Person")
    field("dd_signature").fill("Sample Person")
    field("dd_ack").check()
    assert p.locator("#wizard").evaluate("e=>e.checkValidity()")
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    p.select_option("#ui-language", "zh-CN")
    assert "银行名称" in p.locator("body").inner_text()
    p.select_option("#ui-language", "es")
    assert "Nombre del banco" in p.locator("body").inner_text()
    assert field("account_type").input_value() == "Checking"
    assert field("routing").input_value() == "012345678"
    p.select_option("#ui-language", "en")
    p.wait_for_function(
        "document.querySelector('#save-status').textContent==='All changes saved'"
    )
    p.reload()
    assert field("routing").input_value() == "012345678"
    assert (
        field("confirm_routing").input_value()
        == field("confirm_account").input_value()
        == ""
    )
    assert not p.locator("#wizard").evaluate("e=>e.checkValidity()")
    p.locator("[value=no]").check()
    nextstep("Uniform")
    field("x_size").select_option("M")
    nextstep("Employment")
    assert p.locator('a[href^="/form-template"]').count() == 1

    def file(n):
        return dict(
            name=n + ".pdf", mimeType="application/pdf", buffer=b"%PDF-1.4\n%%EOF"
        )

    def upload(j, names):
        p.locator("input[multiple][name=upload_" + str(j) + "]").set_input_files(
            [file(n) for n in names]
        )

    def choose(j,source,files):
        p.locator('.mian-upload').nth(j).tap()
        assert p.locator('dialog .source').count()==3
        with p.expect_file_chooser() as fc:
            p.locator('dialog button[data-source="'+str(source)+'"]').tap()
        if source==0:assert fc.value.element.get_attribute('capture')=='environment'
        fc.value.set_files(files)
    assert not p.get_by_text("Add Photo",exact=True).count()
    choose(0,2,[file('one'),file('two')])
    p.get_by_text("two.pdf", exact=True).wait_for()
    assert (
        p.request.get(base + p.locator(".attachment a").first.get_attribute("href"))
        .body()
        .startswith(b"%PDF")
    )
    p.locator("[data-replace]").first.set_input_files(file("replaced"))
    p.get_by_text("replaced.pdf", exact=True).wait_for()
    p.on("dialog", lambda d: d.accept())
    p.locator("[data-delete]").last.click()
    p.get_by_text("two.pdf", exact=True).wait_for(state="detached")
    upload(1, ["three"])
    upload(2, ["four", "five"])
    nextstep("Training & Certificates")
    upload(0, ["safety"])
    fits()
    p.screenshot(path='/tmp/certs125.png',full_page=True)
    pick("expiry_0","2031-04-30")
    nextstep("Other Document")
    choose(0,0,[dict(name='id.jpg',mimeType='image/jpeg',buffer=b'\xff\xd8\xffphoto')])
    choose(1,1,[dict(name='ssn.png',mimeType='image/png',buffer=b'\x89PNG\r\n\x1a\ncard')])
    nextstep("Employee Handbook")
    field('signature').fill('discarded')
    field('read_later').check()
    assert field('signature').is_disabled() and field('signature').input_value()=='' 
    nextstep("Registration Successful")
    field("choice").select_option("yes")
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    fits()
    p.screenshot(path='/tmp/hours125.png',full_page=True)
    pick('day','2026-12-16')
    for k, v in dict(start="09:00", end="13:00", meal="none").items():
        field(k).fill(v)
    p.get_by_text("Submit & Continue").click()
    p.wait_for_url(base + "/")
    assert p.locator('main > :first-child').get_attribute('id')=='my-progress'
    assert p.locator('#my-progress .action').count()==1
    assert p.locator('#my-progress .review').count()>=3
    assert p.locator('#my-progress .optional').count()>=2
    p.screenshot(path='/tmp/home125.png',full_page=True)
    print('PASS 320–430px, landscape, simulated keyboard, progress first and status groups')
    assert 'Signature required' in p.locator('body').inner_text()
    with db() as c:
        assert c.execute("select count(*) from submissions where kind='Handbook'").fetchone()[0]==0
        assert c.execute("select count(*) from handbook_later where signed is null").fetchone()[0]==1
    assert "Pending signature" in admin.get('/people').text
    p.locator('a.notice[href*="onboarding"]').click()
    field('ack').check()
    field('signature').fill('Sample Person')
    p.get_by_role('button',name='Sign & submit').click()
    p.wait_for_load_state()
    assert 'Signature required' not in p.locator('body').inner_text()
    with db() as c:
        assert c.execute('select signed from handbook_later').fetchone()[0]
    print('PASS touch calendar, three file sources, defer, pending, then sign')
    p.goto(base + "/onboarding")
    assert "replaced.pdf" in p.locator("body").inner_text()
    p.goto(base + "/deposit")
    p.locator("[name=direct_deposit][value=yes]").check()
    assert p.locator("input[data-number][type=text]").count()==4
    field("account_type").select_option("Savings")
    field("routing").fill("1234567890")
    assert not field("routing").evaluate("e=>e.checkValidity()")
    p.select_option("#ui-language", "zh-CN")
    p.reload()
    assert p.locator("#ui-language").input_value() == "zh-CN"
    p.goto(base + "/profile")
    assert "登录用户名" in p.locator("body").inner_text()
    p.select_option("#ui-language", "en")
    p.goto(base + "/logout")
    field("name").fill("admin")
    field("password").fill("test-password")
    p.locator("button").first.click()
    p.wait_for_url(base + "/")
    p.goto(base+'/progress')
    assert not p.locator('#account-menu').is_visible()
    p.locator('#menu-button').tap()
    assert p.locator('#account-menu').is_visible()
    p.goto(base + "/people")
    assert p.locator(".sheet tbody tr").count() >= 4
    assert p.locator(".sheet").evaluate("e=>e.scrollWidth>e.clientWidth")
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    p.set_viewport_size({"width": 1400, "height": 850})
    p.locator("input[name=q]").fill("person@example.org")
    p.get_by_role("button", name="Filter").click()
    p.wait_for_url("**/people?**")
    assert p.locator(".sheet tbody tr").count() == 1
    assert "2031-04-30" in p.locator(".sheet").inner_text()
    assert p.locator("tbody td").count() == p.locator("thead th").count()
    p.locator('.sheet a[href*="certificates"]').first.click()
    p.locator("button[value=Completed]").wait_for()
    p.goto(base + url)
    p.locator("#addStep").click()
    assert p.locator("#steps section").count() == 6
    p.locator("#editFlow button[value=preview]").click()
    p.wait_for_url("**builder?preview=1")
    assert not errors, errors
    browser.close()
server.shutdown()
print(
    "PASS Chromium end-to-end, multi-upload, replace, delete, immediate one-click continue, first hours, builder"
)
emp = login("person@example.org")
with db() as c:
    files = c.execute(
        "select id,filename from wizard_files where token=?",
        (app.digest(path.split("/")[-1]),),
    ).fetchall()
    assert len(files) == 7 and sum(r[1].startswith("document-") for r in files) == 2
    assert {r[1] for r in files if not r[1].startswith("document-")} == {
        "replaced.pdf",
        "three.pdf",
        "four.pdf",
        "five.pdf",
        "safety.pdf",
    }
    assert c.execute("select count(*) from punches").fetchone()[0] == 1
    initial = c.execute(
        "select data from wizard join wizard_done using(token)"
    ).fetchone()[0]
    assert (
        c.execute(
            "select version from wizard_version_map join wizard_done using(token)"
        ).fetchone()[0]
        == 3
    )
fileurl = "/my-file/wizard/" + str(files[0][0])
assert (
    emp.get(fileurl).data.startswith(b"%PDF") and other.get(fileurl).status_code == 404
)
assert emp.get(path).status_code == 410
post(admin, "/handbooks", lang="en", pdf=pdf())
assert b"Signature required" in emp.get("/").data
post(
    emp, "/onboarding", 409, kind="Handbook", ack="yes", signature="Sample", document=1
)
post(emp, "/onboarding", kind="Handbook", ack="yes", signature="Sample", document=2)
assert b"Signature required" not in emp.get("/").data
print("PASS file isolation, invitation closure, handbook re-sign")
bank = dict(
    direct_deposit="yes",
    bank="Test",
    holder="Sample",
    account_type="Checking",
    routing="123456789",
    confirm_routing="123456789",
    confirm_account="987654321",
    account="987654321",
    dd_ack="yes",
    dd_signature="Sample",
    password="test-password",
)
post(emp, "/deposit", 400, **dict(bank, routing="1"))
for change in [
    dict(routing="12345678", confirm_routing="12345678"),
    dict(routing="1234567890", confirm_routing="1234567890"),
    dict(confirm_routing="999999999"),
    dict(confirm_account="1111"),
    dict(confirm_account=""),
    dict(account_type="Other"),
]:
    post(emp, "/deposit", 400, **dict(bank, **change))
post(emp, "/deposit", **bank)
for cl in (office, admin):
    assert b"1 pending payroll" in cl.get("/").data
    assert b"987654321" in cl.get("/payroll?view=1").data
assert b"987654321" not in emp.get("/deposit").data
post(office, "/payroll", id=1, action="Approved")
post(admin, "/payroll", id=1, action="Active")
post(emp, "/deposit", **dict(bank, direct_deposit="no"))
post(admin, "/payroll", id=2, action="Returned")
post(
    emp,
    "/profile",
    login="newlogin",
    old="test-password",
    new="changed-password",
    confirm="changed-password",
)
emp = login("newlogin", "changed-password")
assert b"replaced.pdf" in emp.get("/onboarding").data
with db() as c:
    assert c.execute("select count(*) from bank_events").fetchone()[0] == 5
    assert (
        c.execute("select data from wizard join wizard_done using(token)").fetchone()[0]
        == initial
    )
    assert (
        c.execute("select count(*) from submissions where kind='Handbook'").fetchone()[
            0
        ]
        == 2
    )
    assert c.execute("pragma integrity_check").fetchone()[0] == "ok"
print(
    "PASS payroll lifecycle, notifications, audit, original unchanged, account change, integrity"
)
# Reordered flow: sign first, skip optional screens, submit bank details last.
assert admin.get("/hr/original/person@example.org").status_code == 200
assert other.get("/hr/original/person@example.org").status_code == 403
assert b"Size" in emp.get("/onboarding").data
assert admin.get("/form-template/1").data.startswith(b"%PDF")
assert other.get("/form-template/1").status_code == 403
assert (
    b"Incorrect username"
    in app.app.test_client()
    .post("/login", data=dict(name="person@example.org", password="changed-password"))
    .data
)
post(admin, "/settings/delivery", user="lead", mode="0")
assert b"Delivery Notes" not in lead.get("/").data
labels = [
    "My Training",
    "Time Punch Correction",
    "Delivery Notes",
    "Store Fact Sheet",
    "My Onboarding",
    "My Profile",
]
home = other.get("/").text.split("<main>")[1]
assert [home.index(x) for x in labels] == sorted(home.index(x) for x in labels)
short = [cfg[0], cfg[-1], cfg[1]]
short[2]["fields"] = [
    dict(
        key="x_note",
        type="text",
        label="Note",
        required=True,
        when="dept",
        equals="FOH",
    )
]
post(admin, url, action="publish", config=json.dumps(short))
path = invite("second")
guest = app.app.test_client()
assert guest.get(path).status_code == 200
post(admin, url, action="publish", config=raw)


def wiz(step, code=302, action="next", **kw):
    with guest.session_transaction() as s:
        token = s["wizard_csrf"]
    res = guest.post(
        path, data=dict(csrf=token, _step=step, _full=1, action=action, **kw)
    )
    assert res.status_code == code, (res.status_code, res.data[:200])


wiz(1, 200, action="save", city="Saved City")
assert b"Saved City" in guest.get(path).data
wiz(
    1,
    phone="1234567890",
    address="Street",
    state="CA",
    zip="90000",
    dob="1990-01-01",
    password="test-password",
    confirm_password="test-password",
)
guest = app.app.test_client()
assert b"Resume Onboarding" in guest.get(path).data
wiz(2, 403, resume="bad")
wiz(2, resume="test-password")
assert b"Employee Handbook" in guest.get(path).data
wiz(2, lang="en", signature="Test", document=2, ack="yes")
assert b"Direct Deposit" in guest.get(path).data
wiz(3, 400, **bank)
wiz(3, 400, x_note="test note", **dict(bank, confirm_account="0000"))
wiz(3, 400, x_note="test note", **dict(bank, confirm_routing="000000000"))
wiz(3, x_note="test note", **dict(bank, account_type="Savings"))
post(guest, "/first-hours", choice="no")
assert b"test note" in guest.get("/onboarding").data
assert b"1 pending payroll" in office.get("/").data
with db() as c:
    assert (
        c.execute("select count(*) from wizard_done where declared=1").fetchone()[0]
        == 2
    )
    assert (
        c.execute(
            "select count(*) from bank_payload where instr(data,'987654321')>0"
        ).fetchone()[0]
        == 0
    )
    assert (
        c.execute(
            "select version from wizard_version_map where token=?",
            (app.digest(path.split("/")[-1]),),
        ).fetchone()[0]
        == 4
    )
print(
    "PASS order, disabled dashboard, template, autosave, password resume, required field, version pin, reordered handbook, deposit yes"
)

print(
    "PASS bilingual switching, English default, persistence, dual entry and numeric validation"
)
import certificates as cert
from datetime import date, timedelta
import csv
from io import StringIO

assert cert.warning_start(date(2028, 3, 31)) == date(2028, 2, 29)
assert cert.warning_start(date(2027, 3, 31)) == date(2027, 2, 28)
assert cert.warning_start(date(2027, 1, 31)) == date(2026, 12, 31)
assert cert.state("2027-03-31", date(2027, 2, 27)) == "Current"
assert cert.state("2027-03-31", date(2027, 2, 28)) == "Due soon"
assert cert.state("2027-03-31", date(2027, 3, 31)) == "Due soon"
assert cert.state("2027-03-31", date(2027, 4, 1)) == "Expired"
person = "person@example.org"
center = "/certificates?employee=" + person
otherdocs = "/other-document?employee=" + person
with db() as c:
    c.execute(
        "insert into profiles values('away','Away','Store Lead','Other store','FOH',1)"
    )
    c.execute(
        "insert into users values(?,?)",
        ("away", generate_password_hash("test-password")),
    )
    ids = {
        x["kind"]: x["id"]
        for x in c.execute(
            "select f.* from wizard_files f join wizard_done w using(token) where user=?",
            (person,),
        )
    }
    sid = c.execute(
        "select id from submissions where user=? and kind='Food Handler'", (person,)
    ).fetchone()[0]
    assert (
        c.execute("select expires from cert_meta where sid=?", (sid,)).fetchone()[0]
        == "2031-04-30"
    )
away = login("away")
assert other.get("/people?export=csv").status_code == 403
assert "private-ssn" not in emp.get("/onboarding").text
assert "private-id" not in admin.get("/hr/onboarding-files").text
assert admin.get("/progress").status_code == 200
assert admin.get("/people/" + person).status_code == 200
assert lead.get("/people/" + person).status_code == 200
assert "Date needed" in admin.get("/").text if len(sys.argv) > 1 else True
assert person not in away.get("/people?export=csv").text
for cl in (other, office, away):
    assert cl.get(center).status_code == 403
    assert cl.get("/cert-file/%s/%s" % (sid, ids["Food Handler"])).status_code == 403
for cl in (admin, lead, emp):
    assert cl.get("/cert-file/%s/%s" % (sid, ids["Food Handler"])).data.startswith(
        b"%PDF"
    )
    assert cl.get("/cert-file/%s/%s" % (sid, ids["SSN Card"])).status_code == 404
for kind in ["Photo ID", "SSN Card"]:
    file_path = "/private-document/original/" + str(ids[kind])
    for cl in (lead, other, office, away):
        assert cl.get(file_path).status_code == 403
        assert cl.get(otherdocs).status_code == 403
    for cl in (emp, admin):
        assert cl.get(otherdocs).status_code == 200
        assert cl.get(file_path).data.startswith((b'\xff', b'\x89PNG'))
post(lead, otherdocs, 403, kind="Photo ID", files=pdf())
post(
    emp,
    otherdocs,
    kind="Photo ID",
    files=(BytesIO(b"\xff\xd8\xffprivate-photo"), "sensitive.jpg"),
)
post(
    admin,
    otherdocs,
    kind="SSN Card",
    files=(BytesIO(b"\x89PNG\r\n\x1a\nprivate-card"), "card.png"),
)
assert admin.get("/private-document/added/1").data.endswith(b"private-photo")
assert emp.get("/private-document/added/2").data.endswith(b"private-card")
assert lead.get("/private-document/added/2").status_code == 403
with db() as c:
    for r in c.execute("select content from private_docs"):
        assert b"private-" not in r[0]
    assert (
        c.execute(
            "select count(*) from employee_audit where action='document' and user=?",
            (person,),
        ).fetchone()[0]
        >= 6
    )
report = lead.get("/people?export=csv&q=person@example.org").data.decode("utf-8-sig")
rows = list(csv.reader(StringIO(report)))
assert len(rows) == 2 and len(rows[0]) == len(rows[1])
assert rows[1][rows[0].index("SSN Card")] == "Submitted"
assert (
    "private-" not in report
    and "987654321" not in report
    and "Direct Deposit" not in report
)
print(
    "PASS employee register, scoped CSV, original and supplemental ID documents, encryption and access restrictions"
)
due = (cert.today() + timedelta(days=10)).isoformat()
future = (cert.today() + timedelta(days=180)).isoformat()
args = dict(kind="Food Handler", sid=sid)
post(emp, center, 403, **args, action="date", expires=due, previous="2031-04-30")
post(lead, center, **args, action="date", expires=due, previous="2031-04-30")
post(lead, center, **args, action="Completed")
for cl in (emp, admin, lead):
    assert "Due soon" in cl.get("/").text
assert "Due soon" not in away.get("/").text
assert person in admin.get("/people?cert=Due+soon&active=1&export=csv").text
post(emp, center, 400, kind="Food Handler", action="upload", files=pdf())
post(emp, center, kind="Food Handler", action="upload", expires=future, files=pdf())
assert "Due soon" in emp.get("/").text
with db() as c:
    new = c.execute(
        "select max(id) from submissions where user=? and kind='Food Handler'",
        (person,),
    ).fetchone()[0]
    assert new != sid
post(admin, center, kind="Food Handler", sid=new, action="Completed")
assert "Due soon" not in emp.get("/").text
assert emp.get("/cert-file/%s/1" % new).data.startswith(b"%PDF")
assert due in emp.get(center).text and future in emp.get(center).text
post(
    admin,
    center,
    kind="ABC RBS",
    action="upload",
    expires=(cert.today() - timedelta(days=1)).isoformat(),
    files=pdf(),
)
assert "Expired" in emp.get("/").text
assert person in admin.get("/people?cert=Expired&export=csv").text
print(
    "PASS calendar month, leap year, correction, approval, pending renewal, history, employee and manager alerts"
)

# Deferring a non-final handbook must advance without satisfying later required fields.
post(admin,url,config=json.dumps(short),action='publish')
path=invite('deferred')
guest=app.app.test_client()
assert guest.get(path).status_code==200
wiz(1, phone='1234567890',address='Example',city='Example',state='CA',zip='90000',dob='1991-01-01',password='test-password',confirm_password='test-password')
wiz(2,400,lang='en',document=2)
wiz(2,lang='en',document=2,read_later='yes',signature='Ignore me',ack='yes')
assert 'Direct Deposit' in guest.get(path).text
wiz(3,400,direct_deposit='no')
wiz(3,direct_deposit='no',x_note='done')
post(guest,'/first-hours',choice='no')
with db() as c:
    assert not c.execute("select 1 from submissions where user='deferred@example.org' and kind='Handbook'").fetchone()
    assert c.execute("select count(*) from handbook_later where signed is null").fetchone()[0]==1
post(admin,'/handbooks',lang='en',pdf=pdf())
post(guest,'/onboarding',409,kind='Handbook',ack='yes',signature='Example',document=2)
post(guest,'/onboarding',kind='Handbook',ack='yes',signature='Example',document=3)
assert b'Signature required' not in guest.get('/').data
print('PASS reordered defer, downstream validation and later signing latest edition')
