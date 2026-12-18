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
                amt = float(sel.get("price") or 0) * float(sel.get("quantity") or 0)
                if sel.get("voided"):
                    selections_voided += amt
                    continue
                selections_gross += amt
                iname = sel.get("displayName") or ""
                if iname:
                    it = items_by_name.setdefault(
                        iname, {"items": 0.0, "amount": 0.0})
                    it["items"] += float(sel.get("quantity") or 0)
                    it.setdefault("raw", []).append(
                        {k: sel.get(k) for k in
                         ("price", "quantity", "tax", "deferred")})
                    it["amount"] += amt - sum(
                        float(d.get("discountAmount") or 0)
                        for d in sel.get("appliedDiscounts") or [])
                if sel.get("deferred"):
                    deferred += amt
                for disc in sel.get("appliedDiscounts") or []:
                    selection_discounts += float(disc.get("discountAmount") or 0)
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
                payment_tips += float(pay.get("tipAmount") or 0)
                if pay.get("type") == "CASH":
                    cash_tips += float(pay.get("tipAmount") or 0)
                if pay.get("type") == "CASH":
                    cash_payments += amt
                if pay.get("refundStatus"):
                    refunds += amt
    payments_total = sum(payments_by_type.values())
    return {"orders": count,
            "payments_total": round(payments_total, 2),
            # Calibrated 2026-12-16 all stores vs Toast Web: check totals
            # include tips; cash payment amount includes cash tips (whose
            # tipAmount field is 0), hence the hidden-cash-tip term below.
            "net_sales": round(gross - tax - payment_tips - deferred, 2),
            "hidden_cash_tips": round(max(0.0, min(
                cash_payments, payments_total + payment_tips - gross)), 2),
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
                                  "amount": round(v["amount"], 2),
                                  "raw": v.get("raw", [])}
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
                                    "open_since": None, "zero_hour": 0,
                                    "missing_in": 0, "missing_out": 0})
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
            if hrs <= 0:
                p["zero_hour"] += 1
        elif start:
            p["open_since"] = start
            p["missing_out"] += 1
            p["hours"] += max((now - start).total_seconds() / 3600, 0)
        elif end:
            p["missing_in"] += 1
    ot = [{"employee_guid": g, "name": names.get(g),
           "hours": round(p["hours"], 2),
           "ot_hours": round(p["hours"] - 8, 2)}
          for g, p in people.items() if p["hours"] > 8]
    open_punches = [{"employee_guid": g, "name": names.get(g),
                     "clocked_in_pt": p["open_since"].astimezone(PT).isoformat(),
                     "hours_so_far": round(p["hours"], 2)}
                    for g, p in people.items() if p["open_since"]]
    missed = [{"employee_guid": g, "name": names.get(g),
               "detail": ("忘打上班卡" if p["missing_in"] else
                          "忘打下班卡" if p["missing_out"] else "零工时记录"),
               "hours": round(p["hours"], 2)}
              for g, p in people.items()
              if p["missing_in"] or p["missing_out"] or p["zero_hour"]]
    return {"clocked_in_people": len(people), "ot_people": len(ot),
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
