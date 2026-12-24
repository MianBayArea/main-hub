"""Toast Standard API bridge for main-hub (Flask blueprint, stdlib only).

Drop into main-hub and register:
    from toast_bridge import toast_bp
    app.register_blueprint(toast_bp)

Railway env vars (William fills these in the Railway dashboard; never in chat):
    TOAST_CLIENT_ID, TOAST_CLIENT_SECRET          (BV credential)
    TOAST_GUID_BV
    TOAST_CLIENT_ID_2, TOAST_CLIENT_SECRET_2      (Mian_Data credential,
                                                   activated 2026-12-17 for
                                                   CU / MP / 3540 Homestead)
    TOAST_GUID_MP, TOAST_GUID_CU
    DASHBOARD_TOKEN          (any long random string; protects this endpoint)

BV and MP/CU sit under different Toast credentials, so one client pair
cannot read all three stores; MP/CU use the _2 pair when it is set.

Endpoint:
    GET /api/toast/today?date=YYYY-MM-DD   (date optional, default today PT)
    Header: Authorization: Bearer <DASHBOARD_TOKEN>

Returns per-store aggregates. Calibrated against Toast Web Sales Summary
for BV on 2026-12-16: net_sales = payments_total - tax - deferred_amount
($5,474.75 - $477.15 - $100.00 = $4,897.60, exact match); orders, cash,
clock-in and OT also matched. The *_est components stay in the payload so
future days can be re-checked against Toast Web.
"""
import hmac
import re as _re
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask import Blueprint, jsonify, request

toast_bp = Blueprint("toast_bridge", __name__)
BASE = "https://ws-api.toasttab.com"
PT = ZoneInfo("America/Los_Angeles")
_token_cache = {}  # client_id -> (access_token, expires_at)


def _credentials(code):
    """Per-store credential: TOAST_CLIENT_ID_<CODE> wins, then _2 pair."""
    cid = os.environ.get(f"TOAST_CLIENT_ID_{code}")
    if cid:
        return cid, os.environ[f"TOAST_CLIENT_SECRET_{code}"]
    if code in ("MP", "CU") and os.environ.get("TOAST_CLIENT_ID_2"):
        return (os.environ["TOAST_CLIENT_ID_2"],
                os.environ["TOAST_CLIENT_SECRET_2"])
    return (os.environ["TOAST_CLIENT_ID"],
            os.environ["TOAST_CLIENT_SECRET"])


def _toast_token(code):
    client_id, client_secret = _credentials(code)
    now = datetime.now(timezone.utc).timestamp()
    cached = _token_cache.get(client_id)
    if cached and now < cached[1] - 60:
        return cached[0]
    body = json.dumps({
        "clientId": client_id,
        "clientSecret": client_secret,
        "userAccessType": "TOAST_MACHINE_CLIENT",
    }).encode()
    req = urllib.request.Request(
        BASE + "/authentication/v1/authentication/login", data=body,
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    token = data["token"]
    _token_cache[client_id] = (token["accessToken"],
                               now + int(token.get("expiresIn", 1800)))
    return token["accessToken"]


def _get(path, code, guid, params):
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + _toast_token(code),
        "Toast-Restaurant-External-ID": guid,
    })
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def _parse_dt(s):
    if not s:
        return None
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%f%z")


def aggregate_orders(orders):
    net = gross = tax = tips = cash_payments = 0.0
    check_discounts = selection_discounts = 0.0
    selections_gross = selections_voided = deferred = 0.0
    refunds = amount_due = payment_tips = cash_tips = 0.0
    payments_by_type = defaultdict(float)
    items_by_name = {}
    # Calibration diagnostics (2026-12-17): MP/CU net_sales and cash both
    # ran over Toast Web by the same amount (MP +$21.43, CU +$10.80 on
    # 2026-12-16; BV exact, cash $0), so the gap sits inside cash payments.
    # These fields identify it on the next read without changing net_sales.
    refund_amount = tip_refund_amount = cash_refund_amount = 0.0
    voided_payments = voided_cash = cash_tendered = 0.0
    payments_on_open_checks = cash_on_open_checks = 0.0
    # Hidden cash tips, per check (2026-12-19 fix): a cash payment's
    # amount includes the cash tip (tipAmount=0), so on a cash-paid
    # check sum(amount+tipAmount)-totalAmount is that check's cash tip.
    # The old global version (payments_total+payment_tips-gross) also
    # swept in excess from non-cash checks (e.g. BV 2026-12-19 raw
    # excess $1,336.67 with only $227.19 cash payments, CU 2026-12-19
    # $37.41 vs $5.00 real, MP 2026-12-18 $64.56 vs $17.59 real),
    # clamping to cash_payments and zeroing/understating Toast Cash.
    # Attribute excess only to checks that actually took cash.
    cash_check_excess = noncash_check_excess = 0.0
    excess_checks = []  # (excess, payment types, check total)
    count = 0
    for order in orders or []:
        if order.get("voided") or order.get("deleted"):
            continue
        count += 1
        for check in order.get("checks") or []:
            if check.get("voided") or check.get("deleted"):
                continue
            total = float(check.get("totalAmount") or 0)
            tax_amt = float(check.get("taxAmount") or 0)
            tip_amt = float(check.get("tipAmount") or 0)
            gross += total
            tax += tax_amt
            tips += tip_amt
            net += total - tax_amt - tip_amt
            amount_due += float(check.get("amountDue") or 0)
            for disc in check.get("appliedDiscounts") or []:
                check_discounts += float(disc.get("discountAmount") or 0)
            for sel in check.get("selections") or []:
                amt = float(sel.get("price") or 0)  # price is line total
                if sel.get("voided"):
                    selections_voided += amt
                    continue
                selections_gross += amt
                iname = sel.get("displayName") or ""
                if iname:
                    it = items_by_name.setdefault(
                        iname, {"items": 0.0, "amount": 0.0})
                    it["items"] += float(sel.get("quantity") or 0)
                    it["amount"] += amt - sum(
                        float(d.get("discountAmount") or 0)
                        for d in sel.get("appliedDiscounts") or [])
                if sel.get("deferred"):
                    deferred += amt
                for disc in sel.get("appliedDiscounts") or []:
                    selection_discounts += float(disc.get("discountAmount") or 0)
            check_pay_total = check_pay_tips = check_cash = 0.0
            check_pay_types = set()
            for pay in check.get("payments") or []:
                amt = float(pay.get("amount") or 0)
                if pay.get("voided"):
                    voided_payments += amt
                    if pay.get("type") == "CASH":
                        voided_cash += amt
                    continue
                refund = pay.get("refund") or {}
                refund_amount += float(refund.get("refundAmount") or 0)
                tip_refund_amount += float(refund.get("tipRefundAmount") or 0)
                if pay.get("type") == "CASH":
                    cash_refund_amount += float(refund.get("refundAmount") or 0)
                    cash_tendered += float(pay.get("amountTendered") or 0)
                if float(check.get("amountDue") or 0) > 0:
                    payments_on_open_checks += amt
                    if pay.get("type") == "CASH":
                        cash_on_open_checks += amt
                payments_by_type[pay.get("type") or "UNKNOWN"] += amt
                check_pay_total += amt
                check_pay_tips += float(pay.get("tipAmount") or 0)
                check_pay_types.add(pay.get("type") or "UNKNOWN")
                if pay.get("type") == "CASH":
                    check_cash += amt
                payment_tips += float(pay.get("tipAmount") or 0)
                if pay.get("type") == "CASH":
                    cash_tips += float(pay.get("tipAmount") or 0)
                if pay.get("type") == "CASH":
                    cash_payments += amt
                if pay.get("refundStatus"):
                    refunds += amt
            check_excess = check_pay_total + check_pay_tips - total
            if abs(check_excess) > 0.005:
                excess_checks.append((round(check_excess, 2),
                                      sorted(check_pay_types),
                                      round(total, 2)))
            if check_cash > 0:
                cash_check_excess += max(check_excess, 0.0)
            else:
                noncash_check_excess += check_excess
    payments_total = sum(payments_by_type.values())
    excess_checks.sort(key=lambda x: -abs(x[0]))
    return {"orders": count,
            "payments_total": round(payments_total, 2),
            # Calibrated 2026-12-16 all stores vs Toast Web: check totals
            # include tips; cash payment amount includes cash tips (whose
            # tipAmount field is 0), hence the hidden-cash-tip term below.
            "net_sales": round(gross - tax - payment_tips - deferred, 2),
            "hidden_cash_tips": round(max(0.0, min(
                cash_payments, cash_check_excess)), 2),
            "hidden_cash_tips_global": round(max(0.0, min(
                cash_payments, payments_total + payment_tips - gross)), 2),
            "cash_check_excess": round(cash_check_excess, 2),
            "noncash_check_excess": round(noncash_check_excess, 2),
            "top_excess_checks": [
                {"excess": e, "pay_types": t, "check_total": tot}
                for e, t, tot in excess_checks[:5]],
            "payment_tips": round(payment_tips, 2),
            "cash_tips": round(cash_tips, 2),
            "net_sales_est": round(net, 2),
            "net_sales_est_v2": round(net - check_discounts, 2),
            "gross_checks": round(gross, 2), "tax": round(tax, 2),
            "tips": round(tips, 2), "cash_payments": round(cash_payments, 2),
            "check_discounts": round(check_discounts, 2),
            "selection_discounts": round(selection_discounts, 2),
            "selections_gross": round(selections_gross, 2),
            "selections_voided_amount": round(selections_voided, 2),
            "deferred_amount": round(deferred, 2),
            "refunds": round(refunds, 2),
            "amount_due": round(amount_due, 2),
            "payments_by_type": {k: round(v, 2)
                                  for k, v in payments_by_type.items()},
            "items_by_name": {k: {"items": v["items"],
                                  "amount": round(v["amount"], 2)}
                              for k, v in sorted(items_by_name.items())},
            "refund_amount": round(refund_amount, 2),
            "tip_refund_amount": round(tip_refund_amount, 2),
            "cash_refund_amount": round(cash_refund_amount, 2),
            "voided_payments": round(voided_payments, 2),
            "voided_cash": round(voided_cash, 2),
            "cash_tendered": round(cash_tendered, 2),
            "payments_on_open_checks": round(payments_on_open_checks, 2),
            "cash_on_open_checks": round(cash_on_open_checks, 2),
            # Candidates to compare against Toast Web on a closed day;
            # whichever matches MP and CU (and keeps BV exact) becomes
            # net_sales / expected cash.
            "net_sales_minus_cash_tips": round(
                payments_total - tax - deferred - cash_tips, 2),
            "net_sales_minus_refunds": round(
                payments_total - tax - deferred - refund_amount, 2)}


def aggregate_cash(entries):
    by_type = defaultdict(float)
    for e in entries or []:
        by_type[e.get("type") or "UNKNOWN"] += float(e.get("amount") or 0)
    excl_collected = sum(v for k, v in by_type.items() if k != "CASH_COLLECTED")
    return {"entries_by_type": {k: round(v, 2) for k, v in by_type.items()},
            "entries_excl_collected": round(excl_collected, 2)}


def aggregate_labor(entries, now=None, names=None):
    names = names or {}
    """Combine one person's punches before judging OT (William's rule)."""
    now = now or datetime.now(timezone.utc)
    people = {}
    for e in entries or []:
        if e.get("deleted"):
            continue
        emp = (e.get("employeeReference") or {}).get("guid") or "unknown"
        p = people.setdefault(emp, {"hours": 0.0, "punches": 0,
                                    "open_since": None, "open_hours": 0.0,
                                    "zero_hour": 0,
                                    "missing_in": 0, "missing_out": 0,
                                    "segments": []})  # (start, hours, wage)
        p["punches"] += 1
        start, end = _parse_dt(e.get("inDate")), _parse_dt(e.get("outDate"))
        if start and end:
            hrs = (end - start).total_seconds() / 3600
            for b in e.get("breaks") or []:
                if not b.get("paid"):
                    bs, be = _parse_dt(b.get("inDate")), _parse_dt(b.get("outDate"))
                    if bs and be:
                        hrs -= (be - bs).total_seconds() / 3600
            p["hours"] += max(hrs, 0)
            p["segments"].append((start, max(hrs, 0), e.get("hourlyWage")))
            if hrs <= 0:
                p["zero_hour"] += 1
        elif start:
            p["open_since"] = start
            p["missing_out"] += 1
            open_hrs = max((now - start).total_seconds() / 3600, 0)
            for b in e.get("breaks") or []:
                if not b.get("paid"):
                    bs, be = _parse_dt(b.get("inDate")), _parse_dt(b.get("outDate"))
                    if bs and be:
                        open_hrs -= (be - bs).total_seconds() / 3600
            open_hrs = max(open_hrs, 0)
            p["open_hours"] = open_hrs
            p["hours"] += open_hrs
            p["segments"].append((start, open_hrs, e.get("hourlyWage")))
        elif end:
            p["missing_in"] += 1
    ot = [{"employee_guid": g, "name": names.get(g),
           "hours": round(p["hours"], 2),
           "ot_hours": round(p["hours"] - 8, 2)}
          for g, p in people.items() if p["hours"] > 8]
    # segment_hours = this single open punch only (超6小时口径);
    # total_hours / hours_so_far = whole-day combined (OT口径).
    open_punches = [{"employee_guid": g, "name": names.get(g),
                     "clocked_in_pt": p["open_since"].astimezone(PT).isoformat(),
                     "segment_hours": round(p["open_hours"], 2),
                     "total_hours": round(p["hours"], 2),
                     "hours_so_far": round(p["hours"], 2)}
                    for g, p in people.items() if p["open_since"]]
    missed = [{"employee_guid": g, "name": names.get(g),
               "detail": ("忘打上班卡" if p["missing_in"] else
                          "忘打下班卡" if p["missing_out"] else "零工时记录"),
               "hours": round(p["hours"], 2)}
              for g, p in people.items()
              if p["missing_in"] or p["missing_out"] or p["zero_hour"]]
    # Labor cost: TimeEntry.hourlyWage (null = salaried / no wage on file).
    # Combine punches per person first (William's rule): first 8h regular,
    # beyond 8h at 1.5x, segments in chronological order so a person with
    # two jobs/wages is priced per segment. People with hours but no wage
    # are counted, never priced by guessing.
    labor_cost = 0.0
    missing_wage_people = 0
    employees = []
    for g, p in people.items():
        cost, remaining_regular, has_wage = 0.0, 8.0, False
        for _start, hrs, wage in sorted(p["segments"],
                                        key=lambda seg: seg[0]):
            if wage is None:
                continue
            has_wage = True
            regular = min(hrs, remaining_regular)
            remaining_regular -= regular
            cost += regular * float(wage) + (hrs - regular) * float(wage) * 1.5
        if p["hours"] > 0 and not has_wage:
            missing_wage_people += 1
        labor_cost += cost
        employees.append({"employee_guid": g, "name": names.get(g),
                          "hours": round(p["hours"], 2),
                          "ot_hours": round(max(p["hours"] - 8, 0), 2),
                          "labor_cost": round(cost, 2) if has_wage else None})
    employees.sort(key=lambda e: -e["hours"])
    return {"clocked_in_people": len(people), "ot_people": len(ot),
            "total_hours": round(sum(p["hours"] for p in people.values()), 2),
            "labor_cost": round(labor_cost, 2),
            "labor_cost_missing_people": missing_wage_people,
            "employees": employees,
            "missed_punches": missed,
            "ot_hours": round(sum(o["ot_hours"] for o in ot), 2),
            "ot": ot, "still_clocked_in": open_punches,
            "zero_hour_entries": sum(p["zero_hour"] for p in people.values())}


def store_summary(code, guid, business_date):
    orders, page = [], 1
    while True:
        batch = _get("/orders/v2/ordersBulk", code, guid,
                     {"businessDate": business_date, "pageSize": 100,
                      "page": page})
        orders.extend(batch or [])
        if not batch or len(batch) < 100:
            break
        page += 1
    cash = _get("/cashmgmt/v1/entries", code, guid, {"businessDate": business_date})
    labor = _get("/labor/v1/timeEntries", code, guid, {"businessDate": business_date})
    summary = aggregate_orders(orders)
    summary.update(aggregate_cash(cash))
    summary["expected_cash_est"] = round(
        summary["cash_payments"] - summary.get("hidden_cash_tips", 0)
        + summary["entries_excl_collected"], 2)
    names = {}
    try:
        for emp in _get("/labor/v1/employees", code, guid, {}) or []:
            full = " ".join(x for x in [emp.get("firstName"),
                                        emp.get("lastName")] if x)
            if emp.get("guid") and full:
                names[emp["guid"]] = full
            if emp.get("v2EmployeeGuid") and full:
                names[emp["v2EmployeeGuid"]] = full
    except Exception:
        pass
    summary.update(aggregate_labor(labor, names=names))
    return summary


@toast_bp.route("/api/toast/today")
def toast_today():
    expected = os.environ.get("DASHBOARD_TOKEN", "")
    supplied = request.headers.get("Authorization", "").removeprefix("Bearer ")
    if not expected or not hmac.compare_digest(supplied, expected):
        return jsonify({"error": "unauthorized"}), 401
    date_str = request.args.get("date") or datetime.now(PT).strftime("%Y-%m-%d")
    business_date = date_str.replace("-", "")
    stores = {}
    for code in ("BV", "MP", "CU"):
        guid = os.environ.get(f"TOAST_GUID_{code}")
        if not guid:
            stores[code] = {"status": "not_configured"}
            continue
        try:
            stores[code] = store_summary(code, guid, business_date)
        except urllib.error.HTTPError as exc:
            stores[code] = {"status": "error", "http": exc.code}
        except Exception as exc:  # keep other stores usable
            stores[code] = {"status": "error", "detail": type(exc).__name__}
    return jsonify({"business_date": business_date, "stores": stores})



# ---------------------------------------------------------------------------
# Lark closing data pushed from Mian Dashboard (main-hub has no Lark
# session). POST /api/toast/closing, Bearer DASHBOARD_TOKEN.
# Body: {"records": [{"store": "MP"|"CU"|"BV", "date": "YYYY-MM-DD",
#         "lark_cash": 328.00, "cash_tips": 9.00}, ...]}
# Stored in memory + a JSON file beside this module. Railway redeploys
# wipe the file; the Dashboard re-pushes the last 14 days on every
# refresh (manual + nightly), so it self-heals.
# ---------------------------------------------------------------------------
import threading as _threading

_closing_lock = _threading.Lock()
_closing_data = {}   # (store, date) -> {"lark_cash": x|None, "cash_tips": y|None}
_CLOSING_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "closing_data.json")


def _closing_load():
    try:
        with open(_CLOSING_FILE) as fh:
            raw = json.load(fh)
        for key, val in raw.items():
            store, _, day = key.partition("|")
            _closing_data[(store, day)] = val
    except Exception:
        pass


_closing_load()


def _closing_save():
    try:
        raw = {f"{k[0]}|{k[1]}": v for k, v in _closing_data.items()}
        with open(_CLOSING_FILE, "w") as fh:
            json.dump(raw, fh)
    except Exception:
        pass


def _closing_get(store, day):
    return _closing_data.get((store, day.isoformat()))


@toast_bp.route("/api/toast/closing", methods=["POST"])
def toast_closing_push():
    expected = os.environ.get("DASHBOARD_TOKEN", "")
    supplied = request.headers.get("Authorization", "").removeprefix("Bearer ")
    if not expected or not hmac.compare_digest(supplied, expected):
        return jsonify({"error": "unauthorized"}), 401
    body = request.get_json(silent=True) or {}
    records = body.get("records") or []
    saved = 0
    with _closing_lock:
        for r in records:
            store = str(r.get("store") or "").upper()
            if store == "MTV":
                store = "BV"
            day = str(r.get("date") or "")
            if store not in ("MP", "CU", "BV") or not _re.fullmatch(
                    r"\d{4}-\d{2}-\d{2}", day):
                continue
            def _num(v):
                try:
                    return round(float(v), 2) if v is not None else None
                except (TypeError, ValueError):
                    return None
            filer = (r.get("filer") or r.get("filled_by")
                     or r.get("name"))
            _closing_data[(store, day)] = {
                "lark_cash": _num(r.get("lark_cash")),
                "cash_tips": _num(r.get("cash_tips")),
                "filer": str(filer).strip() if filer else None}
            saved += 1
        _closing_save()
    return jsonify({"ok": True, "saved": saved})


# ---------------------------------------------------------------------------
# Lark Base API read-only pull (replaces browser closing reads).
# Custom app "Mian Dashboard Data" (bitable readonly scopes); credentials
# in Railway env LARK_APP_ID / LARK_APP_SECRET, never in chat. The app
# must be a collaborator (Can view) on each Base it reads.
#   GET /api/lark/closing?days=14   Bearer DASHBOARD_TOKEN
#   GET /api/lark/media?file_token=<ft>&extra=<bitablePerm json>
#   GET /api/lark/base?app_token=..&table=<name or table_id>
# ---------------------------------------------------------------------------
LARK_BASE = "https://open.larksuite.com/open-apis"
CLOSING_APP_TOKEN = "IgPcbPwbdaCmLosLtAquPwmktye"
_lark_token_cache = {}  # app_id -> (tenant_access_token, expires_at)


class _LarkError(Exception):
    def __init__(self, code, msg):
        super().__init__(f"lark {code}: {msg}")
        self.code = code
        self.msg = msg


def _lark_token():
    app_id = os.environ.get("LARK_APP_ID", "")
    app_secret = os.environ.get("LARK_APP_SECRET", "")
    if not app_id or not app_secret:
        raise _LarkError("not_configured",
                         "LARK_APP_ID/LARK_APP_SECRET not set in Railway")
    now = datetime.now(timezone.utc).timestamp()
    cached = _lark_token_cache.get(app_id)
    if cached and now < cached[1] - 120:
        return cached[0]
    body = json.dumps({"app_id": app_id, "app_secret": app_secret}).encode()
    req = urllib.request.Request(
        LARK_BASE + "/auth/v3/tenant_access_token/internal", data=body,
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    if data.get("code") != 0:
        raise _LarkError(data.get("code"), data.get("msg", ""))
    token = data["tenant_access_token"]
    _lark_token_cache[app_id] = (token, now + int(data.get("expire", 7200)))
    return token


def _lark_get(path, params=None):
    url = LARK_BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url, headers={"Authorization": "Bearer " + _lark_token()})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.load(resp)
    if data.get("code") != 0:
        raise _LarkError(data.get("code"), data.get("msg", ""))
    return data.get("data") or {}


def _lark_tables(app_token):
    data = _lark_get(f"/bitable/v1/apps/{app_token}/tables",
                     {"page_size": 100})
    return data.get("items") or []


def _lark_records(app_token, table_id, cap=5000):
    records, page_token = [], None
    while len(records) < cap:
        params = {"page_size": 500}
        if page_token:
            params["page_token"] = page_token
        data = _lark_get(
            f"/bitable/v1/apps/{app_token}/tables/{table_id}/records",
            params)
        records.extend(data.get("items") or [])
        if not data.get("has_more"):
            break
        page_token = data.get("page_token")
        if not page_token:
            break
    return records


def _lark_text(v):
    """Normalize a Lark field value to plain text (or None)."""
    if v is None:
        return None
    if isinstance(v, str):
        return v.strip() or None
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, dict):
        return _lark_text(v.get("text") or v.get("name") or v.get("value"))
    if isinstance(v, list):
        parts = [_lark_text(x) for x in v]
        parts = [p for p in parts if p]
        return ", ".join(parts) if parts else None
    return None


def _lark_num(v):
    """Number field: unfilled -> None, filled 0 stays 0."""
    if v is None or v == "":
        return None
    if isinstance(v, list):
        v = v[0] if v else None
        if isinstance(v, dict):
            v = v.get("text")
    try:
        return round(float(str(v).replace(",", "").replace("$", "")), 2)
    except (TypeError, ValueError):
        return None


def _lark_date(v):
    """Date/datetime field -> PT calendar date (YYYY-MM-DD) or None."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)) or (isinstance(v, str)
                                       and v.strip().isdigit()):
        ts = float(v)
        if ts > 1e11:  # milliseconds
            ts /= 1000
        return datetime.fromtimestamp(ts, PT).strftime("%Y-%m-%d")
    text = _lark_text(v)
    if not text:
        return None
    m = _re.search(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})", text)
    if m:
        return "%04d-%02d-%02d" % (int(m.group(1)), int(m.group(2)),
                                   int(m.group(3)))
    return None


def _bridge_authed():
    expected = os.environ.get("DASHBOARD_TOKEN", "")
    supplied = request.headers.get("Authorization", "").removeprefix("Bearer ")
    return bool(expected) and hmac.compare_digest(supplied, expected)


# table name -> (store code, cash field, tips field, filer field,
#                closing-type filter value or None)
_CLOSING_TABLES = {
    "MIAN Milpitas": ("MP", "Cash Today", "Total tips", "Name",
                      "Final Closing"),
    "MIAN Cupertino": ("CU", "Today's Cash", "Total Tips", "Name", None),
    "BV Mountain View": ("BV", "Cash", "Total Tips", "Name.", None),
}


def _fetch_lark_closing(days=14):
    """Return (records, errors, cutoff); raises on table-list failure."""
    from datetime import timedelta
    cutoff = (datetime.now(PT).date()
              - timedelta(days=days - 1)).isoformat()
    tables = {t.get("name"): t.get("table_id")
              for t in _lark_tables(CLOSING_APP_TOKEN)}
    records, errors = [], {}
    for name, (store, cash_f, tips_f, filer_f, type_filter) \
            in _CLOSING_TABLES.items():
        table_id = tables.get(name)
        if not table_id:
            # Fuzzy match: table names may carry extra spaces/suffixes.
            key = {"MP": "milpitas", "CU": "cupertino",
                   "BV": "mountain"}[store]
            for tname, tid in tables.items():
                if tname and key in tname.lower():
                    table_id = tid
                    break
        if not table_id:
            errors[store] = (f"table not found: {name}; "
                             f"available: {sorted(t for t in tables if t)}")
            continue
        try:
            rows = _lark_records(CLOSING_APP_TOKEN, table_id)
        except _LarkError as exc:
            errors[store] = str(exc)
            continue
        except Exception as exc:
            errors[store] = type(exc).__name__
            continue
        by_date = {}
        for row in rows:
            fields = row.get("fields") or {}
            if type_filter and _lark_text(
                    fields.get("Closing Type")) != type_filter:
                continue
            day = None
            for _dk in ("Date", "Date/time", "Date/Time", "date",
                        "Closing Date", "日期"):
                if _dk in fields:
                    day = _lark_date(fields[_dk])
                    if day:
                        break
            if not day:  # any field whose name contains 'date'
                for _dk, _dv in fields.items():
                    if "date" in _dk.lower():
                        day = _lark_date(_dv)
                        if day:
                            break
            if not day or day < cutoff:
                continue
            def _field(primary, *alts):
                for key in (primary,) + alts:
                    if key in fields:
                        return fields[key]
                return None
            # Later record for the same day wins (re-filed closing).
            by_date[day] = {
                "store": store,
                "date": day,
                "lark_cash": _lark_num(_field(
                    cash_f, "Cash Today", "Today's Cash", "Cash")),
                "cash_tips": _lark_num(_field(
                    tips_f, "Total tips", "Total Tips")),
                "filer": _lark_text(_field(filer_f, "Name", "Name.")),
            }
        if not by_date:
            sample_fields = sorted((rows[0].get("fields") or {}).keys()) \
                if rows else []
            errors[store] = (f"no records kept (rows={len(rows)}, "
                             f"fields={sample_fields})")
        records.extend(by_date[d] for d in sorted(by_date))
    records.sort(key=lambda r: (r["date"], r["store"]))
    return records, errors, cutoff


_closing_refresh_at = [0.0]


def _refresh_closing_from_lark():
    """Best-effort: share page pulls Lark closing itself (5-min cache)
    so filer/Lark Cash stay fresh even between Dashboard pushes.
    Never overwrites a pushed value with None."""
    if _time.time() - _closing_refresh_at[0] < 300:
        return
    _closing_refresh_at[0] = _time.time()
    try:
        records, _errors, _cutoff = _fetch_lark_closing(14)
    except Exception:
        return
    with _closing_lock:
        for r in records:
            key = (r["store"], r["date"])
            cur = _closing_data.get(key) or {}
            _closing_data[key] = {
                "lark_cash": (r.get("lark_cash")
                              if r.get("lark_cash") is not None
                              else cur.get("lark_cash")),
                "cash_tips": (r.get("cash_tips")
                              if r.get("cash_tips") is not None
                              else cur.get("cash_tips")),
                "filer": r.get("filer") or cur.get("filer")}
        _closing_save()


@toast_bp.route("/api/lark/closing")
def lark_closing():
    if not _bridge_authed():
        return jsonify({"error": "unauthorized"}), 401
    try:
        days = max(1, min(60, int(request.args.get("days", 14))))
    except ValueError:
        days = 14
    try:
        records, errors, cutoff = _fetch_lark_closing(days)
    except _LarkError as exc:
        return jsonify({"ok": False, "error": str(exc),
                        "code": exc.code}), 502
    except Exception as exc:
        return jsonify({"ok": False,
                        "error": type(exc).__name__}), 502
    return jsonify({"ok": not errors, "days": days, "cutoff": cutoff,
                    "records": records, "errors": errors})


@toast_bp.route("/api/lark/base")
def lark_base():
    if not _bridge_authed():
        return jsonify({"error": "unauthorized"}), 401
    app_token = request.args.get("app_token", "")
    table = request.args.get("table", "")
    if not app_token or not table:
        return jsonify({"error": "app_token and table required"}), 400
    try:
        tables = _lark_tables(app_token)
        match = next((t for t in tables
                      if t.get("name") == table
                      or t.get("table_id") == table), None)
        if not match:
            return jsonify({"ok": False, "error": "table not found",
                            "tables": [t.get("name") for t in tables]}), 404
        rows = _lark_records(app_token, match["table_id"])
    except _LarkError as exc:
        return jsonify({"ok": False, "error": str(exc),
                        "code": exc.code}), 502
    except Exception as exc:
        return jsonify({"ok": False,
                        "error": type(exc).__name__}), 502
    out = []
    for row in rows:
        fields = {}
        photos = []
        for key, val in (row.get("fields") or {}).items():
            if isinstance(val, (int, float)) or val is None:
                fields[key] = val
            else:
                fields[key] = _lark_text(val)
            # Attachment fields: keep file_token + the bitablePerm extra
            # from the attachment URL so /api/lark/media can download it.
            if isinstance(val, list):
                for item in val:
                    if isinstance(item, dict) and item.get("file_token"):
                        extra = None
                        for link in (item.get("url"), item.get("tmp_url")):
                            if link and "extra=" in link:
                                qs = urllib.parse.urlparse(link).query
                                extra = urllib.parse.parse_qs(qs).get(
                                    "extra", [None])[0]
                                if extra:
                                    break
                        photos.append({
                            "field": key,
                            "file_token": item.get("file_token"),
                            "name": item.get("name"),
                            "size": item.get("size"),
                            "type": item.get("type"),
                            "extra": extra,
                        })
        out.append({"record_id": row.get("record_id"), "fields": fields,
                    "photos": photos})
    return jsonify({"ok": True, "table": match.get("name"),
                    "table_id": match["table_id"],
                    "count": len(out), "records": out})


# ---------------------------------------------------------------------------
# Lark media download proxy (2026-12-23, goods-receipt photos).
#   GET /api/lark/media?file_token=<ft>&extra=<bitablePerm json>
#   Bearer DASHBOARD_TOKEN. Streams the attachment bytes back; the Lark
#   tenant token never leaves the bridge. Tries the medias download API
#   first, then batch_get_tmp_download_url + fetch of the temporary link.
# ---------------------------------------------------------------------------
def _lark_media_bytes(file_token, extra):
    """Return (bytes, content_type) or raise _LarkError with Lark's code."""
    headers = {"Authorization": "Bearer " + _lark_token()}
    params = {"extra": extra} if extra else {}
    # Path 1: direct download.
    url = (LARK_BASE + "/drive/v1/medias/"
           + urllib.parse.quote(file_token, safe="") + "/download")
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            ctype = resp.headers.get("Content-Type", "")
            body = resp.read()
        if body and "json" not in ctype:
            return body, ctype or "application/octet-stream"
        # JSON body on a 200 means an error envelope, not media bytes.
        try:
            data = json.loads(body)
        except Exception:
            return body, ctype or "application/octet-stream"
        raise _LarkError(data.get("code"), data.get("msg", "download"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        try:
            data = json.loads(detail)
            raise _LarkError(data.get("code"),
                             data.get("msg", detail[:200]))
        except _LarkError:
            raise
        except Exception:
            raise _LarkError(exc.code, detail[:200])


def _lark_media_tmp(file_token, extra):
    """Fallback: temporary download link, then fetch it without auth."""
    params = {"file_tokens": file_token}
    if extra:
        params["extra"] = extra
    data = _lark_get("/drive/v1/medias/batch_get_tmp_download_url", params)
    links = data.get("tmp_download_urls") or []
    link = None
    for entry in links:
        if entry.get("file_token") == file_token:
            link = entry.get("tmp_download_url")
            break
    if not link and links:
        link = links[0].get("tmp_download_url")
    if not link:
        raise _LarkError("no_tmp_url", "batch_get_tmp_download_url empty")
    with urllib.request.urlopen(link, timeout=60) as resp:
        return resp.read(), resp.headers.get(
            "Content-Type", "application/octet-stream")


@toast_bp.route("/api/lark/media")
def lark_media():
    if not _bridge_authed():
        return jsonify({"error": "unauthorized"}), 401
    file_token = request.args.get("file_token", "")
    extra = request.args.get("extra") or None
    if not file_token or not _re.fullmatch(r"[A-Za-z0-9_\-]+", file_token):
        return jsonify({"error": "file_token required"}), 400
    errors = []
    for fetch in (_lark_media_bytes, _lark_media_tmp):
        try:
            body, ctype = fetch(file_token, extra)
            from flask import Response
            return Response(body, content_type=ctype,
                            headers={"Cache-Control": "private, max-age=86400"})
        except _LarkError as exc:
            errors.append({"code": exc.code, "msg": exc.msg})
        except Exception as exc:  # noqa: BLE001 - report type only
            errors.append({"code": type(exc).__name__, "msg": str(exc)[:200]})
    return jsonify({"ok": False, "errors": errors}), 502


# ---------------------------------------------------------------------------
# Read-only share page: GET /share (PIN protected, auto-updating)
#
# PIN: env DASHBOARD_SHARE_PIN overrides the default below. After a correct
# PIN an httpOnly cookie (HMAC-signed with DASHBOARD_TOKEN, 30 days) keeps
# the visitor in. Changing the PIN invalidates existing cookies.
# Data comes from the bridge's own store_summary()/orders aggregation --
# no HTTP self-call, no credentials or token ever reach the browser.
# ---------------------------------------------------------------------------
import hashlib
import html as _html
import re as _re
import time as _time
from datetime import date as _date, timedelta as _timedelta

from flask import make_response, redirect

_SHARE_DEFAULT_PIN = "550094"
_SHARE_COOKIE = "mian_share"
_share_cache = {}   # (code, business_date, full) -> (fetched_at, summary)
_share_fails = {}   # ip -> [fail timestamps]
_SHARE_CACHE_TTL = 300

_STORE_LABELS = {"BV": "Bloom & Vine", "MP": "MP Milpitas",
                 "CU": "CU Cupertino"}

# MP 面点 mapping (validated against Toast report MP_面点销量 2026-12-17).
# (product, exact displayNames, keyword fallback, pieces per portion)
_MIANDIAN = [
    # keyword fallback: list of alternatives, each a tuple of substrings
    # that must ALL appear (real Toast names vary in word order/punctuation)
    ("虾三鲜", ["Shrimp Chive Pork 12pcs", "Frozen Pork Shrimp Chive 30pcs"],
     [("shrimp", "chive")], 12),
    ("猪肉白菜", ["Steamed Napa Pork 6pcs", "Frozen Napa Cabbage Pork 30pcs"],
     [("napa",)], 6),
    ("素饺", ["Five-Ingredient Vegetable 12pcs"],
     [("five", "vegetable"), ("vegetable", "dumpling")], 12),
    ("和牛洋葱", ["Frozen Wagyu Onion 30pcs"], [("wagyu", "froz")], 30),
    ("鸡肉玉米", ["Froze Chicken Corn 30pcs", "Frozen Chicken Corn 30pcs"],
     [("chicken", "corn", "froz")], 30),
    ("虾饺", ["HK Har Gow 4pcs"], [("har gow",), ("hargow",)], 4),
    ("烧麦", ["HK Siu Mai 4pcs"],
     [("siu mai",), ("shu mai",), ("shao mai",), ("shumai",)], 4),
    ("叉烧包", ["Steamed BBQ Pork Bao 3pcs"],
     [("bbq pork",), ("char siu",)], 3),
]
# Outside the MP_面点销量 report filter: never counted.
_MIANDIAN_EXCLUDE = ("shanghai", "glutinous", "sticky rice", "糯米",
                     "crab roe soup", "xiao long bao", "xlb", "cucumber",
                     "wonton", "peeled chili", "shepherd")


def _share_pin():
    return os.environ.get("DASHBOARD_SHARE_PIN") or _SHARE_DEFAULT_PIN


def _share_cookie_value(expiry):
    pin_hash = hashlib.sha256(_share_pin().encode()).hexdigest()
    sig = hmac.new(os.environ.get("DASHBOARD_TOKEN", "").encode(),
                   f"share:{expiry}:{pin_hash}".encode(),
                   hashlib.sha256).hexdigest()
    return f"{expiry}.{sig}"


def _share_authed():
    raw = request.cookies.get(_SHARE_COOKIE, "")
    if "." not in raw or not os.environ.get("DASHBOARD_TOKEN"):
        return False
    expiry, _, _sig = raw.partition(".")
    if not expiry.isdigit() or int(expiry) < _time.time():
        return False
    return hmac.compare_digest(raw, _share_cookie_value(int(expiry)))


def _share_locked(ip):
    now = _time.time()
    fails = [t for t in _share_fails.get(ip, []) if now - t < 300]
    _share_fails[ip] = fails
    return len(fails) >= 5


def _orders_only(code, guid, business_date):
    orders, page = [], 1
    while True:
        batch = _get("/orders/v2/ordersBulk", code, guid,
                     {"businessDate": business_date, "pageSize": 100,
                      "page": page})
        orders.extend(batch or [])
        if not batch or len(batch) < 100:
            break
        page += 1
    return aggregate_orders(orders)


def _store_day(code, day, full=False):
    """Cached per store/day. full=True adds cash + labor (selected day)."""
    guid = os.environ.get(f"TOAST_GUID_{code}")
    if not guid:
        return {"status": "not_configured"}
    key = (code, day.strftime("%Y%m%d"), full)
    hit = _share_cache.get(key)
    # Historical orders-only days (面点周均的过往完整周) cache 6h;
    # everything else keeps the 5-minute TTL.
    ttl = (_SHARE_CACHE_TTL if full or day >= datetime.now(PT).date()
           else 6 * 3600)
    if hit and _time.time() - hit[0] < ttl:
        return hit[1]
    try:
        summary = (store_summary(code, guid, key[1]) if full
                   else _orders_only(code, guid, key[1]))
    except urllib.error.HTTPError as exc:
        summary = {"status": "error", "http": exc.code}
    except Exception as exc:
        summary = {"status": "error", "detail": type(exc).__name__}
    if "status" not in summary:
        _share_cache[key] = (_time.time(), summary)
    return summary


def _miandian_totals(items_by_name):
    totals = {name: {"portions": 0.0, "pieces": 0.0, "amount": 0.0}
              for name, _exact, _kw, _pcs in _MIANDIAN}
    exact_map = {}
    for name, exact, _kw, pcs in _MIANDIAN:
        for display in exact:
            exact_map[display.lower()] = (name, pcs)
    for display, data in (items_by_name or {}).items():
        low = display.lower()
        if any(x in low for x in _MIANDIAN_EXCLUDE):
            continue
        hit = exact_map.get(low)
        if not hit:
            for name, _exact, keywords, pcs in _MIANDIAN:
                if any(all(k in low for k in alt) for alt in keywords):
                    hit = (name, pcs)
                    break
        if not hit:
            continue
        name, default_pcs = hit
        m = _re.search(r"(\d+)\s*pcs?\b", low)
        pcs = int(m.group(1)) if m else default_pcs
        qty = float(data.get("items") or 0)
        totals[name]["portions"] += qty
        totals[name]["pieces"] += qty * pcs
        totals[name]["amount"] += float(data.get("amount") or 0)
    return totals



# 面点过往 7 个完整周 (8 周窗口不含本周): 周均 + 按星期几逐周实际.
# 49 天 x MP/CU 订单拉取太慢, 不能同步算 (冷加载超 worker 超时).
# 后台线程计算 + 文件缓存跨 worker 共享, 6h 有效; 页面先渲染
# (计算中占位), 算好后刷新即显示. 无数据周/日跳过并标注样本数.
# 口径: CU 只水饺类, 汇总港式只 MP.
_MD_HIST_FILE = "/tmp/mian_md_hist.json"
_MD_HIST_LOCK = "/tmp/mian_md_hist.lock"
_MD_DAYS_FILE = "/tmp/mian_md_days.json"
_MD_HIST_DIAG = {}
_HK_PRODUCTS = ("虾饺", "烧麦", "叉烧包")


def _miandian_day_pieces(code, day):
    """{product: pieces} for one day, or None on fetch failure."""
    summary = _store_day(code, day, full=False)
    if "status" in summary:
        key = str(summary.get("http") or summary.get("detail")
                  or summary["status"])
        _MD_HIST_DIAG[key] = _MD_HIST_DIAG.get(key, 0) + 1
        return None
    pieces = {name: 0.0 for name, _e, _k, _p in _MIANDIAN}
    for name, vals in _miandian_totals(
            summary.get("items_by_name")).items():
        if code == "CU" and name in _HK_PRODUCTS:
            continue
        pieces[name] += vals["pieces"]
    return pieces


def _compute_md_hist(monday):
    from concurrent.futures import ThreadPoolExecutor
    _MD_HIST_DIAG.clear()
    hist_weeks = [[monday - _timedelta(days=7 * w - i) for i in range(7)]
                  for w in range(1, 8)]
    jobs = [(code, d) for code in ("MP", "CU")
            for wk in hist_weeks for d in wk]
    # Per-day pieces file cache: historical days are immutable, so
    # retries only refetch the days that failed last time.
    try:
        with open(_MD_DAYS_FILE) as fh:
            day_cache = json.load(fh)
    except (OSError, ValueError):
        day_cache = {}
    results = [day_cache.get(f"{code}|{d.isoformat()}")
               for code, d in jobs]

    def fetch(idxs, workers):
        with ThreadPoolExecutor(max_workers=workers) as pool:
            fetched = list(pool.map(
                lambda i: _miandian_day_pieces(jobs[i][0], jobs[i][1]),
                idxs))
        for i, pieces in zip(idxs, fetched):
            if pieces is not None:
                results[i] = pieces
                day_cache[f"{jobs[i][0]}|{jobs[i][1].isoformat()}"] = pieces

    missing = [i for i, r in enumerate(results) if r is None]
    if missing:
        fetch(missing, 8)
    missing = [i for i, r in enumerate(results) if r is None]
    if missing:  # one slower retry pass for transient failures
        _time.sleep(20)
        fetch(missing, 4)
    try:
        tmp = _MD_DAYS_FILE + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(day_cache, fh)
        os.replace(tmp, _MD_DAYS_FILE)
    except OSError:
        pass
    per_day = {"MP": results[:49], "CU": results[49:]}
    all_products = tuple(n for n, _e, _k, _p in _MIANDIAN)
    dumpling = tuple(n for n in all_products if n not in _HK_PRODUCTS)

    def week_pieces(code, w):
        days = per_day[code][w * 7:(w + 1) * 7]
        if any(d is None for d in days):
            return None
        return {n: sum(d[n] for d in days) for n in all_products}

    hist = {c: [week_pieces(c, w) for w in range(7)]
            for c in ("MP", "CU")}

    def avg_of(weeks, products):
        counted = [w for w in weeks if w is not None
                   and sum(w[n] for n in products) > 0]
        if not counted:
            return {"avg": None, "weeks": 0}
        return {"avg": {n: sum(w[n] for w in counted) / len(counted)
                        for n in products},
                "weeks": len(counted)}

    combined = [None if a is None or b is None else
                {n: a[n] + b[n] for n in all_products}
                for a, b in zip(hist["MP"], hist["CU"])]
    tabs = {"all": avg_of(combined, all_products),
            "mp": avg_of(hist["MP"], all_products),
            "cu": avg_of(hist["CU"], dumpling)}

    # 按星期几逐周实际: 每周每天 MP+CU 颗数 (全部 + 每产品),
    # 不做平均. 拉取失败的日子为 None (显示 —), 0 颗照实显示.
    weeks = []
    for w in range(7):
        series = []
        for name in (None,) + all_products:
            vals = []
            for i in range(7):
                idx = w * 7 + i
                mp, cu = per_day["MP"][idx], per_day["CU"][idx]
                if mp is None or cu is None:
                    vals.append(None)
                elif name is None:
                    vals.append(sum(mp[n] + cu[n] for n in all_products))
                else:
                    vals.append(mp[name] + cu[name])
            series.append(("全部" if name is None else name, vals))
        weeks.append({"monday": hist_weeks[w][0].isoformat(),
                      "series": series})
    weeks.reverse()  # oldest -> most recent complete week
    return {"tabs": tabs, "weeks": weeks}


def _md_hist_refresh_async(monday):
    import threading

    def run():
        try:
            try:
                fd = os.open(_MD_HIST_LOCK,
                             os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
            except FileExistsError:
                # Steal the lock if its owner died (deploy) or it is
                # older than any plausible compute.
                try:
                    with open(_MD_HIST_LOCK) as fh:
                        owner = int(fh.read() or 0)
                    os.kill(owner, 0)
                    alive = owner != os.getpid()
                except (OSError, ValueError):
                    alive = False
                if alive and _time.time() - os.path.getmtime(
                        _MD_HIST_LOCK) < 600:
                    return
                with open(_MD_HIST_LOCK, "w") as fh:
                    fh.write(str(os.getpid()))
            data = _compute_md_hist(monday)
            # All-empty means the fetch failed wholesale (e.g. Toast
            # rate limit after repeated bursts): do not cache it as
            # real 无数据 for 6h. Mark failed, retry after cooldown.
            if not any(info["weeks"] for info in data["tabs"].values()):
                data = {"failed": True, "diag": dict(_MD_HIST_DIAG)}
            elif min(info["weeks"]
                     for info in data["tabs"].values()) < 7:
                # Partial (some weeks failed): serve it, but keep
                # retrying the missing days after cooldown.
                data["partial"] = True
                data["diag"] = dict(_MD_HIST_DIAG)
            tmp = _MD_HIST_FILE + ".tmp"
            with open(tmp, "w") as fh:
                json.dump({"monday": monday.isoformat(),
                           "at": _time.time(), "data": data}, fh)
            os.replace(tmp, _MD_HIST_FILE)
        except Exception:
            pass
        finally:
            try:
                os.remove(_MD_HIST_LOCK)
            except OSError:
                pass

    threading.Thread(target=run, daemon=True).start()


def _md_hist_cached(monday):
    """Computed hist data dict, or None while first compute runs."""
    try:
        with open(_MD_HIST_FILE) as fh:
            cached = json.load(fh)
    except (OSError, ValueError):
        cached = None
    if cached and cached.get("monday") == monday.isoformat():
        age = _time.time() - cached.get("at", 0)
        if cached["data"].get("failed"):
            if age >= 600:  # cooldown over: retry in background
                _md_hist_refresh_async(monday)
            return {"failed": True,
                    "diag": cached["data"].get("diag") or {}}
        if age >= 6 * 3600 or "weeks" not in cached["data"]:
            _md_hist_refresh_async(monday)  # stale/old format: refresh
        elif cached["data"].get("partial") and age >= 600:
            _md_hist_refresh_async(monday)  # fill missing weeks
        return cached["data"]
    _md_hist_refresh_async(monday)
    return None


def _money(v):
    return f"${float(v or 0):,.2f}"


def _delta(cur, prev, money=True, invert=False, hours=False):
    # invert=True for cost metrics （人工/工时）: increase is bad (red).
    if prev is None:
        return '<span class="muted">上周无数据</span>'
    diff = cur - prev
    pct = (diff / prev * 100) if prev else 0.0
    good = diff <= 0 if invert else diff >= 0
    cls = "up" if good else "down"
    arrow = "▲" if diff >= 0 else "▼"
    if money:
        val = _money(abs(diff))
    elif hours:
        val = f"{abs(diff):,.1f}h"
    else:
        val = f"{abs(diff):,.0f}"
    sign = "+" if diff >= 0 else "−"
    return (f'<span class="{cls}">{arrow} {sign}{val} '
            f'({sign}{abs(pct):.1f}%)</span>')


_SHARE_CSS = """
*{box-sizing:border-box}body{margin:0;background:linear-gradient(180deg,#fdf0ec,#fbe9e4);color:#16181d;
font:15px/1.5 system-ui,-apple-system,sans-serif}
.wrap{max-width:720px;margin:0 auto;padding:20px 16px 40px}
h1{font-size:22px;margin:0 0 2px;text-align:center}h2{font-size:16px;margin:0 0 10px;color:#35746e}
.muted{color:#606672;font-size:13px}.card{background:#fff;border:1px solid #e0e2e8;
border-radius:16px;padding:16px;margin:12px 0;box-shadow:0 1px 3px rgba(22,24,29,.06)}
.big{font-size:28px;font-weight:700}.row{display:flex;justify-content:space-between;
gap:12px;padding:5px 0}.row span:first-child{color:#606672}
.up{color:#3c7e44}.down{color:#ca3a31}
.nav{display:flex;justify-content:space-between;align-items:center;margin:12px 0}
.nav a{color:#35746e;text-decoration:none;background:#fff;border:1px solid #e0e2e8;
padding:8px 14px;border-radius:999px}
table{width:100%;border-collapse:collapse}td,th{padding:6px 4px;text-align:right}
td:first-child,th:first-child{text-align:left}th{color:#606672;font-weight:500;
border-bottom:1px solid #e0e2e8}tr.total td{border-top:1px solid #e0e2e8;font-weight:700}
input{width:100%;font-size:24px;letter-spacing:.4em;text-align:center;padding:14px;
border-radius:12px;border:1px solid #e0e2e8;background:#fff;color:#16181d}
button{width:100%;margin-top:12px;padding:14px;font-size:16px;border:0;border-radius:12px;
background:#ca3a31;color:#fff;font-weight:700;cursor:pointer}
.err{color:#ca3a31;text-align:center}.pinbox{max-width:340px;margin:18vh auto 0}

.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:8px 0}
.grid3 .lab{color:#606672;font-size:13px}
.grid3 .val{font-size:19px;font-weight:700}
.grid3 .sub{color:#606672;font-size:12px}
.compare{background:#f7f3f2;border:1px solid #ececf0;border-radius:12px;padding:10px 12px;margin:10px 0}
.compare .lab{color:#606672;font-size:13px}
.compare .val{font-size:17px;font-weight:700}
.warn{color:#b45309}.bad{color:#ca3a31}
.stillbox{background:#f7f3f2;border:1px solid #ececf0;border-radius:12px;
padding:10px 12px;margin:10px 0}
.stillbox.warnbox{background:#fdf0e2;border-color:#f3d9bd}
.stillbox .stitle{color:#606672;font-size:13px;margin-bottom:4px}
.stillbox.warnbox .stitle{color:#9a5a1e}
.stillbox .sperson{padding:3px 0}
.stillbox .sname{font-weight:700}
.stillbox .sdetail{color:#606672;font-size:13px}
.pill{display:inline-block;font-size:12px;font-weight:700;color:#fff;
background:#d97706;border-radius:999px;padding:0 8px;margin-left:6px;
vertical-align:1px}
.compare .ctitle{display:flex;gap:6px;align-items:baseline}
.compare .filer{font-weight:300;color:#606672;font-size:13px}
.badge{display:inline-block;color:#fff;font-size:12px;font-weight:700;
padding:2px 9px;border-radius:999px;vertical-align:2px;margin-right:8px}
.b-MP{background:#35746e}.b-CU{background:#a85923}.b-BV{background:#7859bc}
.card h2 .store{color:#16181d}
.nav a.refresh{background:#ca3a31;border-color:#ca3a31;color:#fff;font-weight:700}
.tblwrap{overflow-x:auto}
table.week{width:100%;min-width:720px;border-collapse:collapse}
table.week th,table.week td{padding:7px 8px;text-align:center;white-space:nowrap;vertical-align:middle}
table.week thead th{text-align:center;vertical-align:middle;white-space:nowrap}
table.week td:first-child{text-align:center;position:sticky;left:0;background:#fff;white-space:nowrap}
table.week tbody tr:nth-child(even) td{background:#f6f6f7}
table.week tbody tr:nth-child(even) td:first-child{background:#f6f6f7}
table.week tr.total td{border-top:1px solid #e0e2e8;font-weight:700}
table.week .sub{color:#606672;font-size:12px;font-weight:400;white-space:nowrap}
table.week thead th.cmp{text-align:center;vertical-align:middle}
.tabs{display:flex;gap:8px;margin:0 0 10px}
.tabs button{width:auto;margin:0;padding:7px 16px;font-size:14px;
background:linear-gradient(180deg,#fdf0ec,#fbe9e4);color:#606672;border:1px solid #e0e2e8;border-radius:999px}
.tabs button.on{background:#35746e;border-color:#35746e;color:#fff}
td.cmp{text-align:left}
.cmpblock{margin:10px 0 2px}
.cmplab{color:#606672;font-size:13px;margin-bottom:4px}
.cmpgrid{display:grid;grid-template-columns:repeat(2,1fr);gap:4px 16px}
.cmpgrid.wide{grid-template-columns:repeat(4,1fr)}
@media(max-width:560px){.cmpgrid.wide{grid-template-columns:repeat(2,1fr)}}
.cmpitem{display:flex;align-items:baseline;gap:6px;white-space:nowrap}
.cmpitem .mname{color:#606672;font-size:12px}
.cmpitem .mdiff{font-weight:700}
.cmpitem .mpct{color:#9aa0aa;font-size:12px}
.wdbtns{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0}
.wdbtns button{width:auto;margin:0;padding:5px 12px;font-size:13px;
background:linear-gradient(180deg,#fdf0ec,#fbe9e4);color:#606672;border:1px solid #e0e2e8;border-radius:999px}
.wdbtns button.on{background:#35746e;border-color:#35746e;color:#fff}
.wdchart{display:flex;align-items:flex-end;gap:6px;height:170px;
padding-top:8px}
.wdcol{flex:1;display:flex;flex-direction:column;align-items:center;
justify-content:flex-end;height:100%}
.wdval{font-size:12px;color:#606672;margin-bottom:4px;white-space:nowrap}
.wdval.hot{color:#35746e;font-weight:700}
.wdbar{width:70%;max-width:38px;background:#c9d6d3;border-radius:6px 6px 0 0}
.wdbar.hot{background:#35746e}
.wdlab{font-size:13px;color:#606672;margin-top:6px;white-space:nowrap}
.wdlab.hot{color:#35746e;font-weight:700}
"""


def _share_page(body, title="MIÀN Dashboard"):
    return ("<!doctype html><html lang=\"zh\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{title}</title><style>{_SHARE_CSS}</style></head>"
            f"<body><div class=\"wrap\">{body}</div></body></html>")


def _pin_page(error=""):
    err = f'<p class="err">{_html.escape(error)}</p>' if error else ""
    return _share_page(
        '<div class="pinbox"><h1 style="text-align:center">MIÀN Dashboard</h1>'
        '<p class="muted" style="text-align:center">请输入 PIN 查看</p>'
        f'{err}<form method="post" action="/share">'
        '<input name="pin" type="password" inputmode="numeric" '
        'autocomplete="off" autofocus placeholder="PIN">'
        '<button type="submit">查看</button></form></div>')


@toast_bp.route("/share", methods=["GET", "POST"])
def share_page():
    if request.method == "POST":
        ip = request.headers.get("X-Forwarded-For", request.remote_addr or "")
        ip = ip.split(",")[0].strip()
        if _share_locked(ip):
            return _pin_page("尝试次数过多，请 5 分钟后再试"), 429
        if hmac.compare_digest(request.form.get("pin", ""), _share_pin()):
            _share_fails.pop(ip, None)
            resp = make_response(redirect("/share"))
            resp.set_cookie(_SHARE_COOKIE,
                            _share_cookie_value(int(_time.time()) + 30 * 86400),
                            max_age=30 * 86400, httponly=True,
                            samesite="Lax",
                            secure=bool(os.environ.get("RAILWAY_ENVIRONMENT_ID")))
            return resp
        _share_fails.setdefault(ip, []).append(_time.time())
        return _pin_page("PIN 不对"), 401
    if not _share_authed():
        return _pin_page()

    today = datetime.now(PT).date()
    try:
        day = _date.fromisoformat(request.args.get("date") or "")
    except ValueError:
        day = today
    if day > today:
        day = today
    _refresh_closing_from_lark()
    monday = day - _timedelta(days=day.weekday())
    week_days = [monday + _timedelta(days=i)
                 for i in range((day - monday).days + 1)]
    prev_days = [d - _timedelta(days=7) for d in week_days]

    def week_totals(days, full=False):
        per_store = {}
        for code in _STORE_LABELS:
            agg = {"net_sales": 0.0, "orders": 0.0, "cash": 0.0,
                   "labor_cost": 0.0, "total_hours": 0.0,
                   "cash_tips": 0.0, "tips_days": 0,
                   "lark_cash": 0.0, "lark_days": 0}
            ok = True
            for d in days:
                s = _store_day(code, d, full=full or d == day)
                if "status" in s:
                    ok = False
                    break
                agg["net_sales"] += s.get("net_sales") or 0
                agg["orders"] += s.get("orders") or 0
                if full or d == day:
                    agg["cash"] += s.get("expected_cash_est") or 0
                    agg["labor_cost"] += s.get("labor_cost") or 0
                    agg["total_hours"] += s.get("total_hours") or 0
                closing = _closing_get(code, d)
                if closing and closing.get("cash_tips") is not None:
                    agg["cash_tips"] += closing["cash_tips"]
                    agg["tips_days"] += 1
                if closing and closing.get("lark_cash") is not None:
                    agg["lark_cash"] += closing["lark_cash"]
                    agg["lark_days"] += 1
            per_store[code] = agg if ok else None
        return per_store

    # Prefetch everything in parallel: a Thu/Fri view needs ~8 days x 3
    # stores and sequential Toast calls exceed the worker timeout.
    # Both weeks full: last week also needs labor_cost/total_hours for
    # the 人工/工时同期对比.
    from concurrent.futures import ThreadPoolExecutor
    prev_day = day - _timedelta(days=7)
    jobs = {(code, d, True) for code in _STORE_LABELS
            for d in week_days + prev_days + [prev_day]}
    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(lambda j: _store_day(j[0], j[1], full=j[2]), jobs))

    cur_week = week_totals(week_days, full=True)
    prev_week = week_totals(prev_days, full=True)
    updated = datetime.now(PT).strftime("%m/%d %H:%M")

    parts = [f"<h1>MIÀN Dashboard</h1>"
             f"<div class=\"muted\" style=\"text-align:center\">{day.isoformat()} · 更新于 {updated} PT"
             f"（只读）</div>"]
    prev_link = (day - _timedelta(days=1)).isoformat()
    next_link = (day + _timedelta(days=1)).isoformat()
    nav = f'<div class="nav"><a href="/share?date={prev_link}">← 前一天</a>'
    nav += (f'<a href="/share">今天</a>'
            f'<a href="/share?date={next_link}">后一天 →</a>'
            if day < today else '<span></span>')
    nav += (f'<a class="refresh" href="/share?date={day.isoformat()}">'
            f'刷新</a></div>')
    parts.append(nav)

    def grid(cells):
        # cells: list of (label, value_html, sub_html)
        labs = "".join(f'<div class="lab">{c[0]}</div>' for c in cells)
        vals = "".join(f'<div class="val">{c[1]}</div>' for c in cells)
        subs = "".join(f'<div class="sub">{c[2]}</div>' for c in cells)
        return (f'<div class="grid3">{labs}{vals}'
                + (subs if any(c[2] for c in cells) else "") + "</div>")

    def _md(d):
        return f"{d.month}/{d.day}"

    def _range(a, b):
        return _md(a) if a == b else f"{_md(a)}–{_md(b)}"

    def cmp_item(name, cur, prev, money=True, invert=False, hours=False):
        # 指标名小字 + 差额加粗 + 百分比小而淡无括号;
        # 人工/工时 invert: 涨红跌绿.
        if prev is None or cur is None:
            return (f'<div class="cmpitem"><span class="mname">{name}</span>'
                    f'<span class="muted">上周无数据</span></div>')
        diff = cur - prev
        pct = (diff / prev * 100) if prev else 0.0
        good = diff <= 0 if invert else diff >= 0
        cls = "up" if good else "down"
        arrow = "▲" if diff >= 0 else "▼"
        if money:
            val = _money(abs(diff))
        elif hours:
            val = f"{abs(diff):,.1f}h"
        else:
            val = f"{abs(diff):,.0f}"
        sign = "+" if diff >= 0 else "−"
        return (f'<div class="cmpitem"><span class="mname">{name}</span>'
                f'<span class="mdiff {cls}">{arrow} {sign}{val}</span>'
                f'<span class="mpct">{sign}{abs(pct):.1f}%</span></div>')

    def cmp_block(label, cur, prev, wide=False):
        # cur/prev: agg dicts (net_sales/orders/labor_cost/total_hours)
        # or None when unavailable.
        def g(agg, k):
            return agg.get(k) if agg else None
        items = (
            cmp_item("销售额", g(cur, "net_sales"), g(prev, "net_sales"))
            + cmp_item("订单", g(cur, "orders"), g(prev, "orders"),
                       money=False)
            + cmp_item("人工", g(cur, "labor_cost"), g(prev, "labor_cost"),
                       invert=True)
            + cmp_item("工时", g(cur, "total_hours"),
                       g(prev, "total_hours"), money=False,
                       invert=True, hours=True))
        grid_cls = "cmpgrid wide" if wide else "cmpgrid"
        return (f'<div class="cmpblock"><div class="cmplab">{label}</div>'
                f'<div class="{grid_cls}">{items}</div></div>')

    def day_agg(s):
        if not s or "status" in s:
            return None
        return {"net_sales": s.get("net_sales") or 0,
                "orders": s.get("orders") or 0,
                "labor_cost": s.get("labor_cost"),
                "total_hours": s.get("total_hours")}

    def store_title(code, label):
        return (f'<span class="badge b-{code}">{code}</span>'
                f'<span class="store">{label}</span>')


    # 三店合计同期对比 (同日 + 本周), 桌面四列 / 手机两列.
    def _sum_aggs(aggs):
        if any(a is None for a in aggs):
            return None
        out = {}
        for k in ("net_sales", "orders", "labor_cost", "total_hours"):
            vals = [a.get(k) for a in aggs]
            out[k] = None if any(v is None for v in vals) else sum(vals)
        return out

    _tot_day = _sum_aggs([day_agg(_store_day(c, day, full=True))
                           for c in _STORE_LABELS])
    _tot_prev_day = _sum_aggs(
        [day_agg(_store_day(c, prev_day, full=True))
         for c in _STORE_LABELS])
    _tot_week = _sum_aggs([cur_week.get(c) for c in _STORE_LABELS])
    _tot_prev_week = _sum_aggs([prev_week.get(c) for c in _STORE_LABELS])
    if _tot_day or _tot_week:
        parts.append(
            '<div class="card">'
            + cmp_block(f"三店同日 vs {_md(prev_day)}",
                        _tot_day, _tot_prev_day, wide=True)
            + cmp_block(
                f"三店本周 {_range(monday, day)} vs "
                f"{_range(prev_days[0], prev_days[-1])}",
                _tot_week, _tot_prev_week, wide=True)
            + "</div>")

    for code, label in _STORE_LABELS.items():
        s = _store_day(code, day, full=True)
        if "status" in s:
            parts.append(f'<div class="card"><h2>{store_title(code, label)}</h2>'
                         f'<div class="muted">数据暂不可用</div></div>')
            continue
        closing = _closing_get(code, day) or {}
        lark_cash = closing.get("lark_cash")
        cash_tips = closing.get("cash_tips")
        toast_cash = s.get("expected_cash_est") or 0
        if lark_cash is None:
            diff_html = '<span class="muted">未填</span>'
            lark_html = '<span class="muted">未填</span>'
        else:
            diff = lark_cash - toast_cash
            cls = "bad" if abs(diff) >= 50 else ("warn" if diff else "")
            sign = "+" if diff > 0 else ("−" if diff < 0 else "")
            diff_html = (f'<span class="{cls}">{sign}'
                         f'{_money(abs(diff))}</span>')
            lark_html = _money(lark_cash)
        tips_html = (_money(cash_tips) if cash_tips is not None
                     else '<span class="muted">未填</span>')
        labor = s.get("labor_cost")
        labor_html = _money(labor) if labor is not None else "待更新"
        # 仍在打卡 (Dashboard 口径): 人数在标题后, 一人一行;
        # 超6小时只看单次打卡 segment_hours, OT 看全天 total_hours>8;
        # 任一命中整块橙色警告, 否则灰色.
        still_lines, still_warn = [], False
        for o in s.get("still_clocked_in") or []:
            name = _html.escape(o.get("name") or "未知")
            seg = o.get("segment_hours")
            if seg is None:  # old cached payload fallback
                seg = o.get("hours_so_far") or 0
            tot = o.get("total_hours")
            if tot is None:
                tot = o.get("hours_so_far") or 0
            since = ""
            try:
                since = datetime.fromisoformat(
                    o.get("clocked_in_pt") or "").strftime("%H:%M")
            except ValueError:
                since = ""
            pills = ""
            if seg > 6:
                pills += '<span class="pill">超6小时</span>'
                still_warn = True
            if tot > 8:
                pills += '<span class="pill">OT</span>'
                still_warn = True
            detail = " · ".join(x for x in (
                f"{since} 上班" if since else "",
                f"已连续 {seg:.1f} 小时",
                f"全天 {tot:.1f} 小时") if x)
            still_lines.append(
                f'<div class="sperson"><span class="sname">{name}</span>'
                f'{pills}<br><span class="sdetail">{detail}</span></div>')
        still_names = {o.get("name") for o in s.get("still_clocked_in") or []}
        for m in s.get("missed_punches") or []:
            if m.get("detail") == "忘打下班卡" and m.get("name") in still_names:
                continue
            still_lines.append(
                f'<div class="sperson"><span class="sname">'
                f'{_html.escape(m.get("name") or "未知")}</span><br>'
                f'<span class="sdetail">'
                f'{_html.escape(m.get("detail") or "")}</span></div>')
        still_html = (
            f'<div class="stillbox{" warnbox" if still_warn else ""}">'
            f'<div class="stitle">仍在打卡 {len(still_lines)}人</div>'
            + ("".join(still_lines)
               or '<div class="sdetail">无</div>')
            + "</div>")
        cw, pw = cur_week.get(code), prev_week.get(code)
        week_row = (
            cmp_block(f"同日 vs {_md(prev_day)}", day_agg(s),
                      day_agg(_store_day(code, prev_day, full=True)))
            + cmp_block(
                f"本周 {_range(monday, day)} vs "
                f"{_range(prev_days[0], prev_days[-1])}", cw, pw))
        parts.append(
            f'<div class="card"><h2>{store_title(code, label)}</h2>'
            + grid([("净销售额", _money(s.get("net_sales")), ""),
                    ("订单数", f'{s.get("orders", 0)}', ""),
                    ("打卡人数", f'{s.get("clocked_in_people", 0)}', "")])
            + grid([("OT", f'{s.get("ot_people", 0)} 人',
                     f'{s.get("ot_hours", 0)} 小时'),
                    ("Cash Tips", tips_html, ""),
                    ("当日人工", labor_html,
                     f'总工时 {s.get("total_hours", 0)} 小时')])
            + '<div class="compare"><div class="ctitle">'
              '<span><b>Cash 对比</b></span>'
            + (f'<span class="filer">（'
               f'{_html.escape(str(closing.get("filer")))}）</span>'
               if closing.get("filer") else "")
            + "</div>"
            + grid([("Lark Cash", lark_html, ""),
                    ("Toast Cash", _money(toast_cash), ""),
                    ("差额", diff_html, "")])
            + "</div>"
            + still_html
            + week_row + "</div>")

    # 周汇总 Excel 表格 (铺满, 每店一行 + 三店合计)
    def week_row_html(code, label, agg, prev, total=False):
        denom = len(week_days) * (len(_STORE_LABELS) if total else 1)
        if not agg:
            return (f'<tr><td>{label}</td>'
                    f'<td colspan="7" class="muted">数据暂不可用</td></tr>')
        tips_sub = (f'<div class="sub">已填 {agg["tips_days"]}/'
                    f'{denom} 天</div>')
        lark_sub = (f'<div class="sub">已填 {agg["lark_days"]}/'
                    f'{denom} 天</div>')
        lark_cell = (_money(agg["lark_cash"]) if agg["lark_days"]
                     else '<span class="muted">未填</span>')
        def sub_delta(cur, prev, **kw):
            return (f'<div class="sub">'
                    f'{_delta(cur, prev, **kw)}</div>')
        pv = prev or {}
        cls = ' class="total"' if total else ""
        first = label if total else store_title(code, label)
        return (f'<tr{cls}><td>{first}</td>'
                f'<td>{_money(agg["net_sales"])}'
                f'{sub_delta(agg["net_sales"], pv.get("net_sales"))}</td>'
                f'<td>{agg["orders"]:,.0f}'
                f'{sub_delta(agg["orders"], pv.get("orders"), money=False)}</td>'
                f'<td>{lark_cell}{lark_sub}</td>'
                f'<td>{_money(agg["cash"])}</td>'
                f'<td>{_money(agg["cash_tips"])}{tips_sub}</td>'
                f'<td>{_money(agg["labor_cost"])}'
                f'{sub_delta(agg["labor_cost"], pv.get("labor_cost"), invert=True)}</td>'
                f'<td>{agg["total_hours"]:,.1f}h'
                f'{sub_delta(agg["total_hours"], pv.get("total_hours"), money=False, invert=True, hours=True)}</td>'
                f'</tr>')

    rows = "".join(week_row_html(code, label, cur_week.get(code),
                                 prev_week.get(code))
                   for code, label in _STORE_LABELS.items())
    if all(cur_week.values()):
        tot = {k: sum(v[k] for v in cur_week.values())
               for k in cur_week["MP"]}
        prev_tot = ({k: sum(v[k] for v in prev_week.values())
                     for k in prev_week["MP"]}
                    if all(prev_week.values()) else None)
        rows += week_row_html("ALL", "三店合计", tot, prev_tot, total=True)
    parts.append(
        f'<div class="card"><h2>周汇总（{monday.isoformat()} 起，'
        f'已计 {len(week_days)} 天）</h2>'
        f'<div class="muted">数字下小字为较上周同期对比</div>'
        f'<div class="tblwrap">'
        f'<table class="week"><thead><tr><th>门店</th><th>净销售额</th>'
        f'<th>订单</th><th>Lark Cash</th><th>Toast Cash</th>'
        f'<th>Cash Tips</th><th>人工</th>'
        f'<th>工时</th></tr></thead>'
        f'<tbody>{rows}</tbody></table></div></div>')

    # 本周面点 MP+CU (Mon to selected day), 三页签: 汇总/MP/CU,
    # 份/颗/金额 + 上周同期对比 (颗/金额). CU 只计水饺类 5 产品,
    # 不含港式 (虾饺/烧麦/叉烧包); 汇总港式只含 MP.
    _HK = ("虾饺", "烧麦", "叉烧包")
    _DUMPLING = tuple(n for n, _e, _k, _p in _MIANDIAN if n not in _HK)

    def miandian_week(code, days, full=True):
        md = {name: {"portions": 0.0, "pieces": 0.0, "amount": 0.0}
              for name, _e, _k, _p in _MIANDIAN}
        ok = True
        for d in days:
            s = _store_day(code, d, full=full)
            if "status" in s:
                ok = False
                continue
            for name, vals in _miandian_totals(
                    s.get("items_by_name")).items():
                if code == "CU" and name in _HK:
                    continue
                for k in md[name]:
                    md[name][k] += vals[k]
        return md if ok else None

    def md_sum(a, b):
        if a is None or b is None:
            return None
        return {name: {k: a[name][k] + b[name][k] for k in a[name]}
                for name in a}

    md_cur = {c: miandian_week(c, week_days) for c in ("MP", "CU")}
    md_prev = {c: miandian_week(c, prev_days) for c in ("MP", "CU")}
    _ALL_PRODUCTS = tuple(n for n, _e, _k, _p in _MIANDIAN)

    # 近7周周均 + 按星期几走后台计算 + 文件缓存 (_md_hist_cached).
    md_hist_data = _md_hist_cached(monday)
    md_hist_diag = ""
    if md_hist_data and md_hist_data.get("failed"):
        if md_hist_data.get("diag"):
            md_hist_diag = "（拉取失败 " + "、".join(
                f"{k}×{v}" for k, v in md_hist_data["diag"].items()) + "）"
        md_hist_data = None
    if md_hist_data:
        md_avgs = {tab: (info.get("avg"), info.get("weeks", 0))
                   for tab, info in md_hist_data["tabs"].items()}
    else:
        md_avgs = {tab: ("pending", 0) for tab in ("all", "mp", "cu")}
    md_tabs = [("all", "MP+CU 汇总",
                md_sum(md_cur["MP"], md_cur["CU"]),
                md_sum(md_prev["MP"], md_prev["CU"]), _ALL_PRODUCTS,
                md_avgs["all"]),
               ("mp", "MP", md_cur["MP"], md_prev["MP"], _ALL_PRODUCTS,
                md_avgs["mp"]),
               ("cu", "CU", md_cur["CU"], md_prev["CU"], _DUMPLING,
                md_avgs["cu"])]

    def md_table(cur, prev, products, avg_info=(None, 0)):
        if cur is None:
            return '<div class="muted">数据暂不可用</div>'

        def cmp_cell(v, pv):
            if pv is None:
                return '<span class="muted">上周无数据</span>'
            return (f'颗 {_delta(v["pieces"], pv["pieces"], money=False)}'
                    f'<br>金额 {_delta(v["amount"], pv["amount"])}')

        avg, avg_weeks = avg_info

        def avg_cell(name):
            if avg == "pending":
                return '<span class="muted">计算中</span>'
            if not avg:
                return '<span class="muted">无数据</span>'
            return f"{avg[name]:,.0f}"

        rows = "".join(
            f"<tr><td>{name}</td><td>{v['portions']:,.0f}</td>"
            f"<td>{v['pieces']:,.0f}</td><td>{avg_cell(name)}</td>"
            f"<td>{_money(v['amount'])}</td>"
            f'<td class="cmp">{cmp_cell(v, prev[name] if prev else None)}'
            f"</td></tr>"
            for name in products
            for v in (cur[name],))
        tot = {k: sum(cur[n][k] for n in products)
               for k in ("portions", "pieces", "amount")}
        ptot = ({k: sum(prev[n][k] for n in products) for k in tot}
                if prev else None)
        avg_tot = (sum(avg.values())
                   if isinstance(avg, dict) and avg else None)
        if avg == "pending":
            avg_label = ('<div class="muted">近7周周均 计算中…'
                         f'{md_hist_diag}</div>')
        elif avg:
            avg_label = (f'<div class="muted">近{avg_weeks}周周均 '
                         f'{avg_tot:,.0f}颗/周</div>')
        else:
            avg_label = '<div class="muted">近7周周均 无数据</div>'
        return ('<div class="tblwrap"><table><tr><th>产品</th><th>份数</th>'
                '<th>颗数</th><th>周均（颗）</th><th>金额</th>'
                '<th style="text-align:left">上周同期对比</th></tr>'
                f'{rows}<tr class="total"><td>合计{avg_label}</td>'
                f'<td>{tot["portions"]:,.0f}</td>'
                f'<td>{tot["pieces"]:,.0f}</td>'
                f'<td>{f"{avg_tot:,.0f}" if avg_tot else "—"}</td>'
                f'<td>{_money(tot["amount"])}</td>'
                f'<td class="cmp">{cmp_cell(tot, ptot)}</td></tr>'
                '</table></div>')

    tab_btns = "".join(
        f'<button type="button" id="mdtab-{tid}"'
        f'{" class=\"on\"" if i == 0 else ""}'
        f' onclick="mdShow(\'{tid}\')">{label}</button>'
        for i, (tid, label, _c, _p, _pr, _a) in enumerate(md_tabs))
    tab_panes = "".join(
        f'<div id="mdpane-{tid}"'
        f'{" style=\"display:none\"" if i else ""}>'
        f'{md_table(cur, prev, products, avg)}</div>'
        for i, (tid, _label, cur, prev, products, avg)
        in enumerate(md_tabs))
    parts.append(
        f'<div class="card"><h2>本周面点销量'
        f'（{monday.isoformat()} 起）</h2>'
        f'<div class="tabs">{tab_btns}</div>{tab_panes}'
        '<script>function mdShow(t){'
        '["all","mp","cu"].forEach(function(x){'
        'document.getElementById("mdpane-"+x).style.display='
        'x===t?"":"none";'
        'document.getElementById("mdtab-"+x).className='
        'x===t?"on":"";});}</script></div>')

    # 面点按星期几逐周实际 (不要平均): 上一周/下一周/周选择器,
    # 默认最近完整周; 本周至今未到天显示 —. 全部 + 每产品切换,
    # 最高天高亮. 口径 MP+CU 汇总 (CU 只水饺类, 港式只 MP).
    _WD = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")

    def wd_chart(values):
        vals = [v for v in values if v is not None]
        if not vals or max(vals) <= 0:
            return '<div class="muted">无数据</div>'
        top = max(vals)
        cols = ""
        for i, v in enumerate(values):
            if v is None:
                cols += (f'<div class="wdcol"><div class="wdval">—</div>'
                         f'<div class="wdbar" style="height:2%"></div>'
                         f'<div class="wdlab">{_WD[i]}</div></div>')
                continue
            hot = v == top
            h = max(2.0, v / top * 78) if v else 2.0
            cols += (
                f'<div class="wdcol">'
                f'<div class="wdval{" hot" if hot else ""}">'
                f'{v:,.0f}</div>'
                f'<div class="wdbar{" hot" if hot else ""}" '
                f'style="height:{h:.0f}%"></div>'
                f'<div class="wdlab{" hot" if hot else ""}">'
                f'{_WD[i]}</div></div>')
        best = "、".join(_WD[i] for i, v in enumerate(values)
                          if v is not None and v == top)
        return (f'<div class="wdchart">{cols}</div>'
                f'<div class="muted">最高：{best}，{top:,.0f} 颗</div>')

    if not md_hist_data or "weeks" not in md_hist_data:
        parts.append(
            '<div class="card"><h2>面点按星期几销量</h2>'
            '<div class="muted">过往周数据计算中…稍后刷新查看</div></div>')
        return _share_page("".join(parts))

    # 本周至今逐日实际 (已预取缓存), 未到天 None.
    cur_series = []
    for name in (None,) + _ALL_PRODUCTS:
        vals = []
        for i in range(7):
            d = monday + _timedelta(days=i)
            if d > day:
                vals.append(None)
                continue
            total = 0.0
            ok = True
            for code in ("MP", "CU"):
                pieces = _miandian_day_pieces(code, d)
                if pieces is None:
                    ok = False
                    break
                total += (sum(pieces.values()) if name is None
                          else pieces[name])
            vals.append(total if ok else None)
        cur_series.append(("全部" if name is None else name, vals))
    wd_weeks = list(md_hist_data["weeks"]) + [
        {"monday": monday.isoformat(), "series": cur_series}]
    default_wk = len(wd_weeks) - 2  # 最近完整周
    prod_labels = [label for label, _v in wd_weeks[0]["series"]]

    def wk_label(wk, idx):
        mon = _date.fromisoformat(wk["monday"])
        sun = mon + _timedelta(days=6)
        tag = ("本周" if idx == len(wd_weeks) - 1 else
               "上周" if idx == len(wd_weeks) - 2 else "")
        return f"{tag} {_md(mon)}–{_md(sun)}".strip()

    wk_opts = "".join(
        f'<option value="{i}"{" selected" if i == default_wk else ""}>'
        f'{wk_label(wk, i)}</option>'
        for i, wk in enumerate(wd_weeks))
    wd_btns = "".join(
        f'<button type="button" id="wdtab-{i}"'
        f'{" class=\"on\"" if i == 0 else ""}'
        f' onclick="wdProd({i})">{label}</button>'
        for i, label in enumerate(prod_labels))
    wd_panes = "".join(
        f'<div id="wdpane-{w}-{pi}" style="display:none">'
        f'{wd_chart(values)}</div>'
        for w, wk in enumerate(wd_weeks)
        for pi, (_label, values) in enumerate(wk["series"]))
    parts.append(
        '<div class="card"><h2>面点按星期几销量</h2>'
        '<div class="muted">逐周实际每天颗数 · MP+CU 汇总口径'
        '（CU 只水饺类，港式只 MP）</div>'
        '<div class="wdbtns" style="align-items:center">'
        '<button type="button" id="wdprev" onclick="wdStep(-1)">'
        '← 上一周</button>'
        f'<select id="wdsel" onchange="wdWeek(+this.value)" '
        f'style="font-size:14px;padding:6px 10px;border-radius:999px;'
        f'border:1px solid #e0e2e8;background:linear-gradient(180deg,#fdf0ec,#fbe9e4)">{wk_opts}</select>'
        '<button type="button" id="wdnext" onclick="wdStep(1)">'
        '下一周 →</button></div>'
        f'<div class="wdbtns">{wd_btns}</div>{wd_panes}'
        '<script>var wdW=' + str(default_wk) + ',wdP=0,wdN='
        + str(len(wd_weeks)) + ',wdM=' + str(len(prod_labels)) + ';'
        'function wdRender(){for(var w=0;w<wdN;w++)for(var p=0;p<wdM;p++)'
        'document.getElementById("wdpane-"+w+"-"+p).style.display='
        '(w===wdW&&p===wdP)?"":"none";'
        'document.getElementById("wdsel").value=wdW;'
        'document.getElementById("wdprev").disabled=wdW<=0;'
        'document.getElementById("wdnext").disabled=wdW>=wdN-1;'
        'for(var p=0;p<wdM;p++)document.getElementById("wdtab-"+p)'
        '.className=p===wdP?"on":"";}'
        'function wdWeek(w){wdW=w;wdRender();}'
        'function wdStep(d){wdW=Math.min(wdN-1,Math.max(0,wdW+d));'
        'wdRender();}'
        'function wdProd(p){wdP=p;wdRender();}'
        'wdRender();</script></div>')

    return _share_page("".join(parts))
    wd_btns = "".join(
        f'<button type="button" id="wdtab-{i}"'
        f'{" class=\"on\"" if i == 0 else ""}'
        f' onclick="wdShow({i})">{label}</button>'
        for i, (label, _v) in enumerate(wd_series))
    wd_panes = "".join(
        f'<div id="wdpane-{i}"'
        f'{" style=\"display:none\"" if i else ""}>'
        f'{wd_chart(values)}</div>'
        for i, (_label, values) in enumerate(wd_series))
    parts.append(
        f'<div class="card"><h2>面点按星期几销量</h2>'
        f'<div class="muted">{wd_note}</div>'
        f'<div class="wdbtns">{wd_btns}</div>{wd_panes}'
        '<script>function wdShow(t){'
        f'for(var i=0;i<{len(wd_series)};i++){{'
        'document.getElementById("wdpane-"+i).style.display='
        'i===t?"":"none";'
        'document.getElementById("wdtab-"+i).className='
        'i===t?"on":"";}}</script></div>')

    return _share_page("".join(parts))
