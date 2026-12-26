"""Dummy airline systems: flights, bookings, refunds, payments, cases.

Reads are plain functions. Every change is split in two: a quote_* function that works out the exact
effect and changes nothing, and apply(), which only assistant.py calls, and only after the customer confirms.
"""
import csv, json, re, secrets, shutil, sqlite3
from itertools import product
from datetime import datetime, timedelta
from . import config

FARES = ["Lite", "Saver", "Flexi Plus", "UpFront", "Stretch", "Stretch+"]
MULT = dict(zip(FARES, [.93, 1, 1.13, 1.45, 2.6, 3]))        # same pricing as scripts/build_dataset.py
ALIAS = {"bombay": "BOM", "bangalore": "BLR", "madras": "MAA", "calcutta": "CCU", "new delhi": "DEL", "dilli": "DEL", "cochin": "COK", "vizag": "VTZ",
         "banaras": "VNS", "benares": "VNS", "gurgaon": "DEL", "noida": "DEL", "kl": "KUL", "दिल्ली": "DEL", "मुंबई": "BOM", "गोवा": "GOI", "पुणे": "PNQ"}
PLAN_B_MINUTES = 120
MAX_LEGS = 4      # flights in one return or multi-city trip


class Problem(Exception):
    """A rule or lookup says no. The message is safe to show and is a fact the assistant may state."""


def reset():
    shutil.copy(config.SEED_DB, config.LIVE_DB)
    with db() as c:
        c.executescript("""
        create table cases(ref text primary key, kind text, session text, pnr text, detail text, status text, created_at text);
        create table payments(token text primary key, session text, action_id text, kind text, payload text, amount integer, status text, created_at text);
        create table audit(action_id text primary key, session text, turn integer, kind text, pnr text, payload text, confirmation text, result text, at text);
        create table if not exists otps(action_id text primary key, session text, kind text, pnr text, email text, phone text, code text, status text, sends integer, sent_at text);""")


class _DB:
    def __enter__(self):
        self.c = sqlite3.connect(config.LIVE_DB, timeout=10); self.c.row_factory = sqlite3.Row
        return self.c

    def __exit__(self, kind, *_):
        self.c.rollback() if kind else self.c.commit()
        self.c.close()


def db():
    return _DB()


if not config.LIVE_DB.exists():
    reset()

with db() as _c:
    _c.execute("create table if not exists otps(action_id text primary key, session text, kind text, pnr text, email text, phone text, code text, status text, sends integer, sent_at text)")
    AIRPORTS = {r["iata"]: dict(r) for r in _c.execute("select * from airports")}
now = lambda: config.NOW
iso = lambda d: d.isoformat(timespec="seconds")
money = lambda n: f"INR {n:,}"
span = lambda a, b: f"{money(a)} per person" if a == b else f"{money(a)} to {money(b)} per person, higher closer to departure"


def new_ref(prefix):
    return f"{prefix}-{secrets.token_hex(3).upper()}"


def code(place):
    p = (place or "").strip().lower()
    for iata, a in AIRPORTS.items():
        if p in (iata.lower(), a["city"].lower()): return iata
    if p in ALIAS: return ALIAS[p]
    raise Problem(f"No airport called '{place}' in the flight data. Cities covered: {', '.join(a['city'] for a in AIRPORTS.values())}.")


def when(text):
    d = datetime.fromisoformat(text)
    return dict(date=d.strftime("%a %d %b %Y"), time=d.strftime("%H:%M"))


def dep(f): return datetime.fromisoformat(f["estimated_departure"] or f["scheduled_departure"])
def hours_left(f): return (dep(f) - now()).total_seconds() / 3600
def domestic(f): return f["fee_zone"] == 0


def flight(c, flight_id):
    f = c.execute("select * from flights where flight_id=?", (flight_id,)).fetchone()
    if not f: raise Problem(f"No flight with id {flight_id}. Search for flights first and use an id from the results.")
    return f


def flight_view(f):
    out = dict(flight_id=f["flight_id"], flight=f["flight_number"], route=f"{AIRPORTS[f['origin']]['city']} ({f['origin']}) to {AIRPORTS[f['destination']]['city']} ({f['destination']})",
               departs=when(f["scheduled_departure"]), arrives=when(f["scheduled_arrival"]), status=f["status"], aircraft=f["aircraft"], times="local time at each airport")
    if f["delay_minutes"]:
        h, m = divmod(f["delay_minutes"], 60)
        out.update(delay=f"{f['delay_minutes']} minutes ({h} h {m} min)", new_departure=when(f["estimated_departure"]), new_arrival=when(f["estimated_arrival"]))
    if f["disruption_reason"]: out["reason"] = f["disruption_reason"]
    if f["gate"]: out["gate"] = f["gate"]
    if f["status"] == "Cancelled" or (f["status"] == "Delayed" and f["delay_minutes"] >= PLAN_B_MINUTES):
        out["plan_b"] = "Eligible: free rebooking on another IndiGo flight, or a full refund."
    return out


# ---------- reads that need no identity ----------
def flight_status(flight_number=None, date=None, origin=None, destination=None):
    date = date or str(now().date())
    sql, args = "select * from flights where substr(scheduled_departure,1,10)=?", [date]
    if flight_number:
        digits = re.sub(r"\D", "", flight_number.upper().replace("6E", "", 1))
        sql += " and flight_number=?"; args.append(f"6E {digits}")
    elif origin and destination:
        sql += " and origin=? and destination=?"; args += [code(origin), code(destination)]
    else:
        raise Problem("Need a flight number, or both cities.")
    with db() as c:
        rows = [flight_view(f) for f in c.execute(sql + " order by scheduled_departure", args)]
        lo, hi = c.execute("select min(substr(scheduled_departure,1,10)), max(substr(scheduled_departure,1,10)) from flights").fetchone()
    if not rows: raise Problem(f"No matching flight on {date}. The schedule covers {lo} to {hi}.")
    return dict(source="IndiGo flight status feed (demo data)", as_of=now().strftime("%d %b %Y, %H:%M IST"), flights=rows)


def price(f, fare, pax):
    base = round(f["saver_base_fare_inr"] * MULT[fare])
    tax = round(base * (.18 if fare.startswith("Stretch") else .05)) + (620 if domestic(f) else 2400)
    conv = 299 if domestic(f) else 699
    return dict(base=base, tax=tax, conv=conv, total=(base + tax + conv) * pax)


def fares_on(f):
    return [x for x in FARES if not x.startswith("Stretch") or "Stretch" in f["aircraft"]]


def fee_row(c, fare, zone):
    r = c.execute("select * from policy_change_cancel_fees where fare_type=? and zone=?", (fare, zone)).fetchone()
    if not r: raise Problem(f"The fee table has no row for {fare} on this route. A human agent needs to quote it.")
    return r


def lead_hours(f): return 2 if domestic(f) else 4


def sellable(f, pax):
    return f["status"] in ("Scheduled", "On time", "Delayed") and f["seats_available"] >= pax and hours_left(f) >= lead_hours(f)


def follows(a, b):
    """Can flight b be taken after flight a? Compared as real moments, so time zones are handled."""
    return dep(b) - datetime.fromisoformat(a["estimated_arrival"] or a["scheduled_arrival"]) >= timedelta(hours=lead_hours(b))


def _day(origin, destination, date, passengers, fare_type, sort):
    """Every bookable flight on one date, best first, with the fee row for the route."""
    o, d, pax = code(origin), code(destination), int(passengers)
    if fare_type not in FARES: raise Problem(f"Fare types are {', '.join(FARES)}.")
    if not 1 <= pax <= 9: raise Problem("This assistant books 1 to 9 passengers. Larger parties use group booking: groups@goindigo.in.")
    try: datetime.fromisoformat(date)
    except ValueError: raise Problem(f"'{date}' is not a real date. Ask the customer for the date again.")
    with db() as c:
        rows = [f for f in c.execute("select * from flights where origin=? and destination=?", (o, d)) if sellable(f, pax) and fare_type in fares_on(f)]
        rule = fee_row(c, fare_type, rows[0]["fee_zone"]) if rows else None
    day = [f for f in rows if f["scheduled_departure"][:10] == date]
    if not day:
        near = sorted({f["scheduled_departure"][:10] for f in rows}, key=lambda x: abs((datetime.fromisoformat(x) - datetime.fromisoformat(date)).days))[:3]
        raise Problem(f"No {fare_type} seats for {pax} from {AIRPORTS[o]['city']} to {AIRPORTS[d]['city']} on {date}. " + (f"Nearest dates with seats: {', '.join(sorted(near))}." if near else "There is no direct flight between them in the data."))
    return sorted(day, key=(lambda f: price(f, fare_type, pax)["total"]) if sort == "cheapest" else dep), rule


def _options(day, rule, fare_type, pax):
    out = []
    for f in day[:3]:
        p = price(f, fare_type, pax)
        out.append(dict(flight_view(f), fare_type=fare_type, total_payable=money(p["total"]), per_passenger=money(p["total"] // pax), passengers=pax, seats_left=f["seats_available"]))
    return dict(options=out, more_flights_that_day=len(day) - len(out), other_fares_on_first_option={x: money(price(day[0], x, pax)["total"]) for x in fares_on(day[0])},
                fare_rules=f"{fare_type}: change fee {money(rule['change_fee_72h_plus'])} (72 hours or more before) or {money(rule['change_fee_within_72h'])} (later); cancel fee {money(rule['cancel_fee_72h_plus'])} (72 hours or more before) or up to {money(rule['cancel_fee_under_24h'])} (later). Per person.",
                note="Total includes taxes and the convenience fee.")


def search_flights(origin, destination, date, passengers=1, fare_type="Saver", sort="cheapest"):
    return _options(*_day(origin, destination, date, passengers, fare_type, sort), fare_type, int(passengers))


def search_trip(legs, passengers=1, fare_type="Saver", sort="cheapest"):
    """Return or multi-city. Only shows flights that fit together, and adds up the best combination so Claude never has to."""
    if not 2 <= len(legs) <= MAX_LEGS: raise Problem(f"A trip here has 2 to {MAX_LEGS} flights. Use search_flights for one flight; a human agent can arrange longer trips.")
    pax, days, rules = int(passengers), [], []
    for i, x in enumerate(legs, 1):
        if i > 1 and x["date"] < legs[i - 2]["date"]: raise Problem(f"Flight {i} is dated {x['date']}, before flight {i - 1} on {legs[i - 2]['date']}. Ask the customer to check the dates.")
        try: day, rule = _day(x["origin"], x["destination"], x["date"], pax, fare_type, sort)
        except Problem as e: raise Problem(f"Flight {i}: {e}")
        days.append(day); rules.append(rule)
    fits = [t for t in product(*days) if all(follows(a, b) for a, b in zip(t, t[1:]))]
    if not fits: raise Problem("There are seats on each flight, but none of them connect: each flight must leave at least 2 hours (4 hours if international) after the one before it lands. Suggest a later date for the next flight.")
    total = lambda t: sum(price(f, fare_type, pax)["total"] for f in t)
    best = min(fits, key=total if sort == "cheapest" else lambda t: [dep(f) for f in t])
    out = [dict(flight_number_in_trip=i + 1, **_options([f for f in days[i] if any(t[i]["flight_id"] == f["flight_id"] for t in fits)], rules[i], fare_type, pax)) for i in range(len(legs))]
    return dict(flights=out, suggested=dict(why=sort, flight_ids=[f["flight_id"] for f in best], flights=[f"{f['flight_number']} on {when(f['scheduled_departure'])['date']} at {when(f['scheduled_departure'])['time']}" for f in best], trip_total=money(total(best)), passengers=pax),
                note="trip_total covers every flight and passenger, with taxes and convenience fees. Return fares are the one-way fares added up; there is no return discount.")


def flight_stats(origin=None, destination=None, date_from=None, date_to=None):
    """Counting questions go to SQL, never to document search."""
    sql, args = "from flights where substr(scheduled_departure,1,10) between ? and ?", [date_from or str(now().date()), date_to or date_from or str(now().date())]
    if origin: sql += " and origin=?"; args.append(code(origin))
    if destination: sql += " and destination=?"; args.append(code(destination))
    with db() as c:
        n = c.execute("select count(*) " + sql, args).fetchone()[0]
        by = {r[0]: r[1] for r in c.execute("select status, count(*) " + sql + " group by 1", args)}
        first = c.execute("select * " + sql + " order by scheduled_departure limit 1", args).fetchone()
        last = c.execute("select * " + sql + " order by scheduled_departure desc limit 1", args).fetchone()
        cheap = [f for f in c.execute("select * " + sql, args) if sellable(f, 1)] if destination and origin else []
    out = dict(period=args[:2], flights=n, by_status=by, source="demo schedule")
    if n: out.update(earliest=flight_view(first), latest=flight_view(last))
    if cheap:
        f = min(cheap, key=lambda f: f["saver_base_fare_inr"]); out["cheapest_saver"] = dict(flight_view(f), total_payable_one_adult=money(price(f, "Saver", 1)["total"]))
    return out


def fee_lookup(topic, fare_type=None, city=None, service=None):
    """Exact rows from the published fee tables, so amounts are never recalled from memory."""
    with db() as c:
        if topic in ("change_cancel", "baggage_allowance") and fare_type and fare_type not in FARES:
            raise Problem(f"Fare types are {', '.join(FARES)}.")
        if topic == "change_cancel":
            zone = AIRPORTS[code(city)]["fee_zone"] if city else 0
            rows = [fee_row(c, x, zone) for x in ([fare_type] if fare_type else FARES) if fare_type or c.execute("select 1 from policy_change_cancel_fees where fare_type=? and zone=?", (x, zone)).fetchone()]
            data = [dict(fare=r["fare_type"], region=r["region"], change_within_72h=money(r["change_fee_within_72h"]), change_72h_or_more=money(r["change_fee_72h_plus"]), cancel_under_24h=money(r["cancel_fee_under_24h"]),
                         cancel_24_to_72h=money(r["cancel_fee_24_72h"]), cancel_72h_or_more=money(r["cancel_fee_72h_plus"]), per="person per sector") for r in rows]
        elif topic == "baggage_allowance":
            rows = c.execute("select * from policy_baggage_allowance where lower(destination)=lower(?) or lower(iata)=lower(?)", (city or "Domestic India",) * 2).fetchall()
            if not rows and city and code(city) and AIRPORTS[code(city)]["fee_zone"] == 0: rows = c.execute("select * from policy_baggage_allowance where iata=''").fetchall()
            data = [dict(destination=r["destination"], Saver_and_Flexi_Plus=f"{r['standard_kg']} kg", UpFront=f"{r['upfront_kg']} kg", Stretch=f"{r['stretch_kg']} kg", Stretch_plus=f"{r['stretch_plus_kg']} kg", Lite="no free check-in bag") for r in rows]
        elif topic == "excess_baggage":
            key = "Domestic India" if not city or city.lower() in ("domestic", "india") or (city.strip().upper() in AIRPORTS or city.lower() in [a["city"].lower() for a in AIRPORTS.values()]) and AIRPORTS[code(city)]["fee_zone"] == 0 else city
            rows = c.execute("select * from policy_excess_baggage_prepaid where sector=? or sector like ? or sector like ?", (key, f"Ex-India to {key}%", f"{key}%to India")).fetchall()
            data = [dict(sector=r["sector"], **{f"{k} kg prepaid": money(int(r[f"prepaid_{k}kg"])) if str(r[f"prepaid_{k}kg"]).isdigit() else r[f"prepaid_{k}kg"] or "not offered" for k in (3, 5, 10, 15, 20)}) for r in rows]
        elif topic == "other":
            rows = c.execute("select * from policy_other_fees").fetchall()
            words = set(re.findall(r"\w+", (service or "").lower())); hit = [r for r in rows if words & set(re.findall(r"\w+", r["service"].lower()))] or rows
            data = [dict(service=r["service"], domestic=f"INR {r['domestic_inr']}", international=f"INR {r['international_inr']}" if r["international_inr"][:1].isdigit() else r["international_inr"], notes=r["notes"]) for r in hit]
        else: raise Problem("topic must be change_cancel, baggage_allowance, excess_baggage or other.")
    if not data: raise Problem("No matching row in the fee tables.")
    return dict(rows=data, source_url=rows[0]["source_url"], retrieved="2026-12-25")


# ---------- reads that need a verified booking ----------
def check_identity(pnr, who):
    """True only when the PNR and the last name or email match. The caller must not say which part was wrong."""
    with db() as c:
        b = c.execute("select contact_last_name n, contact_email e from bookings where pnr=?", ((pnr or "").strip().upper(),)).fetchone()
    return bool(b and (who or "").strip().lower() in (b["n"].lower(), b["e"].lower()))


def booking(c, pnr):
    b = c.execute("select * from bookings where pnr=?", (pnr.strip().upper(),)).fetchone()
    if not b: raise Problem("Booking not found.")
    return b, flight(c, b["flight_id"])


def plan_b(f):
    return f["status"] == "Cancelled" or (f["status"] == "Delayed" and f["delay_minutes"] >= PLAN_B_MINUTES)


def get_booking(pnr):
    with db() as c:
        b, f = booking(c, pnr)
        pax = [dict(passenger_id=p["passenger_id"], name=f"{p['first_name']} {p['last_name']}", type=p["passenger_type"], seat=p["seat"] or "not assigned", assistance=p["special_service"] or "none")
               for p in c.execute("select * from passengers where pnr=?", (b["pnr"],))]
        adds = [f"{a['service']} x{a['passengers']}" for a in c.execute("select * from booking_addons where pnr=?", (b["pnr"],))]
        loy = c.execute("select l.* from customers u join loyalty_accounts l on l.bluchip_number=u.bluchip_number where u.customer_id=?", (b["customer_id"],)).fetchone()
    out = dict(pnr=b["pnr"], status=b["status"], fare_type=b["fare_type"], flight=flight_view(f), passengers=pax, extras=adds or "none",
               checkin_baggage="no free check-in bag" if not b["checkin_baggage_kg_per_pax"] else f"{b['checkin_baggage_kg_per_pax']} kg per person", total_paid=money(b["total_paid_inr"]), booked_through=b["booking_channel"])
    if loy: out["bluchip"] = dict(tier=loy["tier"], balance=loy["bluchip_balance"])
    return out


def refund_status(pnr):
    with db() as c:
        b, _ = booking(c, pnr)
        rows = c.execute("select * from refunds where pnr=? order by requested_at desc", (b["pnr"],)).fetchall()
        if not rows: raise Problem(f"There is no refund on this booking. Its status is {b['status']}.")
        out = []
        for r in rows:
            item = dict(refund_id=r["refund_id"], stage=r["status"], amount=money(r["refund_amount_inr"]), total_paid=money(b["total_paid_inr"]), fee_deducted=money(r["fee_deducted_inr"]), not_refundable_convenience_fee_extras_or_fare=money(max(0, b["total_paid_inr"] - r["fee_deducted_inr"] - r["refund_amount_inr"])), paid_to=r["refund_to"], expected_by=r["expected_by"], reason=r["reason"], note=r["note"])
            if r["status"] not in ("Completed", "Withdrawn") and r["expected_by"] < str(now().date()):
                item["overdue_case"] = open_case(c, "refund_overdue", "", b["pnr"], dict(refund=r["refund_id"]))
            out.append(item)
    return dict(pnr=b["pnr"], refunds=out, source="refund records (demo data)", as_of=now().strftime("%d %b %Y, %H:%M IST"))


def baggage_claims(pnr):
    with db() as c:
        rows = [dict(r) for r in c.execute("select claim_id, issue, bag_tag, bag_description, reported_at, airport, status from baggage_claims where pnr=?", (pnr.upper(),))]
    if not rows: raise Problem("There is no baggage report on this booking.")
    return dict(claims=rows)


def open_case(c, kind, session, pnr, detail):
    old = c.execute("select ref from cases where kind=? and coalesce(pnr,'')=? and session=? and status='open'", (kind, pnr or "", session)).fetchone()
    if old: return old["ref"]
    ref = new_ref({"handover": "HUM", "complaint": "CMP", "payment_exception": "PAY", "assistance": "SSR"}.get(kind, "CAS"))
    c.execute("insert into cases values(?,?,?,?,?,?,?)", (ref, kind, session, pnr or "", json.dumps(detail, ensure_ascii=False), "open", iso(now())))
    return ref


# ---------- quotes: exact effect, nothing changed yet ----------
def workdays(d, n):
    while n:
        d += timedelta(days=1); n -= d.weekday() < 5
    return d


def look_in(b, f):
    booked = datetime.fromisoformat(b["booked_at"])
    return b["booking_channel"] in ("IndiGo website", "Indigo Assist") and now() - booked <= timedelta(hours=48) and dep(f) - booked >= timedelta(days=7 if domestic(f) else 15)


def _open_booking(c, pnr, doing):
    b, f = booking(c, pnr)
    if doing == "changed" and b["status"] == "Cancelled by airline":     # Plan B: rebook free while the refund has not been paid out
        if c.execute("select 1 from refunds where pnr=? and status='Completed'", (b["pnr"],)).fetchone(): raise Problem("The refund for this cancelled flight has already been paid, so it cannot be rebooked for free. The customer can make a new booking.")
        return b, f
    if b["status"] not in ("Confirmed", "Checked-in"): raise Problem(f"This booking cannot be {doing}: its status is {b['status']}.")
    limit = 3 if domestic(f) else 4
    if hours_left(f) < (0 if plan_b(f) else limit): raise Problem(f"It is too late to have this booking {doing}: the cut-off is {limit} hours before departure.")
    return b, f


def quote_cancel(pnr, refund_to="original"):
    with db() as c:
        b, f = _open_booking(c, pnr, "cancelled")
        n, h, r = b["passengers"], hours_left(f), None
        if plan_b(f):
            fee, refund, why = 0, b["total_paid_inr"], "Plan B: the flight is delayed by 2 hours or more, so the refund is full"
        elif look_in(b, f):
            fee, refund, why = 0, (b["base_fare_and_fuel_per_pax"] + b["taxes_per_pax"]) * n, "48-hour look-in: no cancellation fee"
        else:
            r = fee_row(c, b["fare_type"], f["fee_zone"])
            one = r["cancel_fee_under_24h"] if h < 24 else r["cancel_fee_24_72h"] if h < 72 else r["cancel_fee_72h_plus"]
            capped = min(one, b["base_fare_and_fuel_per_pax"]); fee = capped * n
            refund = (b["base_fare_and_fuel_per_pax"] + b["taxes_per_pax"]) * n - fee
            why = f"{b['fare_type']} fare, {'less than 24 hours' if h < 24 else '24 to 72 hours' if h < 72 else '72 hours or more'} before departure" + (", capped at the base fare" if capped < one else "")
        alt = None
        if not plan_b(f) and not look_in(b, f):
            one = r["change_fee_within_72h"] if h < 72 else r["change_fee_72h_plus"]
            alt = f"You could move to another date instead for {money(one * n)} plus any fare difference." if one else "You could move to another date instead with no change fee, paying only any fare difference."
    dest = "credit shell for future travel" if refund_to == "credit_shell" else "travel agency" if b["booking_channel"] == "Travel agent" else b["payment_method"]
    due = workdays(now().date(), 14 if b["booking_channel"] == "Travel agent" else 21 if b["payment_method"].startswith("American") else 7)
    lost = b["total_paid_inr"] - refund - fee
    return dict(kind="cancel", pnr=b["pnr"], fee=fee, refund=refund, refund_to=dest, expected_by=str(due), alternative=alt, title=f"Cancel booking {b['pnr']}",
                lines=[["Flight", f"{f['flight_number']} {f['origin']} to {f['destination']}, {when(f['scheduled_departure'])['date']}"], ["Passengers", str(n)], ["You paid", money(b["total_paid_inr"])], ["Cancellation fee", money(fee)]]
                + ([["Not refundable (extras and convenience fee)", money(lost)]] if lost else []) + [["You get back", money(refund)], ["Paid to", dest], ["Expected by", str(due)], ["Why this fee", why]])


def out_of_order(c, b, old, new):
    """Does this move break the order of the customer's other flights? Says yes or no only: the other booking was not verified here."""
    rows = c.execute("select f.* from bookings x join flights f using(flight_id) where x.contact_email=? and x.contact_last_name=? and x.pnr<>? and x.status in ('Confirmed','Checked-in')", (b["contact_email"], b["contact_last_name"], b["pnr"])).fetchall()
    return any((follows(old, o) and not follows(new, o)) or (follows(o, old) and not follows(o, new)) for o in rows)


def quote_change(pnr, new_flight_id):
    with db() as c:
        b, f = _open_booking(c, pnr, "changed"); g = flight(c, new_flight_id); n = b["passengers"]
        if (g["origin"], g["destination"]) != (f["origin"], f["destination"]): raise Problem("The origin and destination cannot be changed. The customer would need to cancel and make a new booking.")
        if g["flight_id"] == f["flight_id"]: raise Problem("The booking is already on that flight.")
        if not sellable(g, n) or b["fare_type"] not in fares_on(g): raise Problem(f"That flight cannot take {n} passenger(s) on a {b['fare_type']} fare.")
        new = price(g, b["fare_type"], n); diff = max(0, new["base"] + new["tax"] - b["base_fare_and_fuel_per_pax"] - b["taxes_per_pax"]) * n
        if plan_b(f): fee, diff, why = 0, 0, "Plan B: free because IndiGo " + ("cancelled your flight. Your refund is stopped" if f["status"] == "Cancelled" else "delayed your flight by 2 hours or more")
        elif look_in(b, f): fee, why = 0, "48-hour look-in: no change fee"
        else:
            r = fee_row(c, b["fare_type"], f["fee_zone"]); fee = n * (r["change_fee_within_72h"] if hours_left(f) < 72 else r["change_fee_72h_plus"])
            why = f"{b['fare_type']} fare, {'less than 72 hours' if hours_left(f) < 72 else '72 hours or more'} before departure"
        clash = out_of_order(c, b, f, g)
    show = lambda x: f"{x['flight_number']}, {when(x['scheduled_departure'])['date']} at {when(x['scheduled_departure'])['time']}"
    return dict(kind="change", pnr=b["pnr"], new_flight_id=g["flight_id"], amount=fee + diff, title=f"Change booking {b['pnr']}",
                lines=[["From", show(f)], ["To", show(g)], ["Passengers", str(n)], ["Change fee", money(fee)], ["Fare difference", money(diff)], ["To pay now", money(fee + diff)], ["Why this fee", why]]
                + ([["Seats", "Your current seats are released"]] if b["status"] == "Checked-in" else [])
                + ([["Please check", "This no longer fits with another flight you have booked"]] if clash else []))


def quote_checkin(pnr):
    with db() as c:
        b, f = booking(c, pnr); h, dom = hours_left(f), domestic(f)
        if b["status"] == "Checked-in": raise Problem("This booking is already checked in.")
        if b["status"] != "Confirmed": raise Problem(f"Check-in is not possible: the booking status is {b['status']}.")
        opens, closes = (48, 60) if dom else (24, 75)
        if h > opens: raise Problem(f"Web check-in is not open yet. It opens {opens} hours before departure, on {(dep(f) - timedelta(hours=opens)).strftime('%d %b %Y at %H:%M')}.")
        if h * 60 < closes: raise Problem(f"Web check-in has closed. It closes {closes} minutes before departure.")
        pax = c.execute("select * from passengers where pnr=?", (b["pnr"],)).fetchall()
        if any(p["special_service"] == "UMNR" for p in pax): raise Problem("Unaccompanied minors cannot use web check-in. They check in at the airport counter.")
    return dict(kind="checkin", pnr=b["pnr"], title=f"Web check-in for {b['pnr']}", lines=[["Flight", f"{f['flight_number']}, {when(f['scheduled_departure'])['date']} at {when(f['estimated_departure'])['time']}"],
                ["Passengers", ", ".join(f"{p['first_name']} {p['last_name']}" for p in pax)], ["Seats", "Assigned free of charge"], ["Cost", "Free"]])


EXTRAS = ["Prepaid snack (veg)", "Prepaid snack (non-veg)", "Standard seat", "Fast Forward", "Lite 15 kg check-in bag", "Excess baggage 3 kg", "Excess baggage 5 kg", "Excess baggage 10 kg", "Excess baggage 15 kg", "Excess baggage 20 kg"]


def quote_extra(pnr, service):
    if service not in EXTRAS: raise Problem(f"Extras on sale here: {', '.join(EXTRAS)}.")
    with db() as c:
        b, f = booking(c, pnr); dom = domestic(f); n = b["passengers"]
        if b["status"] not in ("Confirmed", "Checked-in"): raise Problem(f"Extras cannot be added: the booking status is {b['status']}.")
        if service in ("Standard seat", "Fast Forward", "Lite 15 kg check-in bag") and c.execute("select 1 from booking_addons where pnr=? and service=?", (b["pnr"], service)).fetchone(): raise Problem(f"{service} is already on this booking.")
        if service == "Lite 15 kg check-in bag" and b["fare_type"] != "Lite": raise Problem("That bag is only for Lite fares.")
        if service.startswith("Prepaid snack"): one, limit = (400 if "(veg" in service else 500), 24
        elif service == "Standard seat": one, limit = 350, 1 if dom else 2
        elif service == "Fast Forward": one, limit = 650 if dom else 1000 if f["fee_zone"] == 7 else 850, 1 if dom else 2
        elif service.startswith("Lite"): one, limit = 2000 if dom else 3500, 1 if dom else 2
        else:
            limit, kg = 1 if dom else 2, re.search(r"(\d+) kg", service)[1]
            sector = "Domestic India" if dom else f"Ex-India to {AIRPORTS[f['destination']]['city']}" if AIRPORTS[f["origin"]]["fee_zone"] == 0 else f"{AIRPORTS[f['origin']]['city']} to India"
            r = c.execute("select * from policy_excess_baggage_prepaid where sector=?", (sector,)).fetchone()
            if not r or not str(r[f"prepaid_{kg}kg"]).isdigit(): raise Problem(f"No prepaid price for {kg} kg on this route.")
            one = int(r[f"prepaid_{kg}kg"])
        if hours_left(f) < limit: raise Problem(f"{service} can only be bought up to {limit} hour(s) before departure.")
    return dict(kind="extra", pnr=b["pnr"], service=service, each=one, amount=one * n, title=f"Add {service}", lines=[["Booking", b["pnr"]], ["Extra", service], ["Price", f"{money(one)} x {n} passenger(s)"], ["To pay now", money(one * n)]])


def quote_booking(flight_id, fare_type, passengers, email, phone=""):
    if fare_type not in FARES: raise Problem(f"Fare types are {', '.join(FARES)}.")
    clean = []
    for p in passengers:
        first, last, age = str(p.get("first_name", "")).strip(), str(p.get("last_name", "")).strip(), int(p.get("age", -1))
        if not first or not last or age < 0: raise Problem("Each passenger needs a first name, last name and age as on their ID. Someone without a surname repeats the first name.")
        if age > 120: raise Problem(f"The age {age} does not look right. Ask for it again.")
        if re.search(r"[\d<>{}@_/\\]", first + last): raise Problem("Names can only contain letters, as on the ID. Ask for the name again.")
        if age < 2: raise Problem("Infants under 2 cannot be booked here. A human agent can add an infant.")
        clean.append(dict(first_name=first[:40], last_name=last[:40], age=age, type="Child" if age < 12 else "Adult"))
    if len({(p["first_name"].lower(), p["last_name"].lower(), p["age"]) for p in clean}) < len(clean): raise Problem("The same passenger is listed twice. Check the names.")
    if not 1 <= len(clean) <= 9: raise Problem("1 to 9 passengers per booking.")
    if min(p["age"] for p in clean) < 12 and not any(p["age"] >= 18 for p in clean): raise Problem("Children under 12 must travel with an adult aged 18 or over, or use the Flying Solo service, which a human agent arranges.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email or ""): raise Problem("A valid contact email is needed.")
    with db() as c:
        f = flight(c, flight_id); n = len(clean)
        if not sellable(f, n) or fare_type not in fares_on(f): raise Problem("That flight and fare is no longer available for this many passengers.")
        p, r = price(f, fare_type, n), fee_row(c, fare_type, f["fee_zone"])
    return dict(kind="book", pnr="", flight_id=flight_id, fare_type=fare_type, passengers=clean, email=email.strip().lower(), phone=str(phone)[:20], price=p, amount=p["total"], title="Book this flight",
                lines=[["Flight", f"{f['flight_number']} {AIRPORTS[f['origin']]['city']} to {AIRPORTS[f['destination']]['city']}"], ["Departs", f"{when(f['scheduled_departure'])['date']} at {when(f['scheduled_departure'])['time']}"],
                       ["Passengers", ", ".join(f"{x['first_name']} {x['last_name']} ({x['age']})" for x in clean)], ["Fare", fare_type], ["Fare and fuel", money(p["base"] * n)], ["Taxes", money(p["tax"] * n)], ["Convenience fee", money(p["conv"] * n)],
                       ["Total to pay", money(p["total"])], ["Change fee", span(r['change_fee_72h_plus'], r['change_fee_within_72h'])], ["Cancel fee", span(r['cancel_fee_72h_plus'], r['cancel_fee_under_24h'])], ["Contact email", email]] + ([["Contact phone", str(phone)[:20]]] if phone else []))


def quote_trip(flights, passengers, email, phone=""):
    """Several flights on one card, with one code and one payment. Each flight becomes its own booking, so each can be changed or cancelled alone."""
    if not 2 <= len(flights) <= MAX_LEGS: raise Problem(f"A trip here has 2 to {MAX_LEGS} flights.")
    legs = [quote_booking(x["flight_id"], x["fare_type"], passengers, email, phone) for x in flights]
    with db() as c: rows = [flight(c, q["flight_id"]) for q in legs]
    for i, (a, b) in enumerate(zip(rows, rows[1:]), 2):
        if not follows(a, b): raise Problem(f"Flight {i} ({b['flight_number']}) must leave at least {lead_hours(b)} hours after flight {i - 1} ({a['flight_number']}) lands. Pick a later one.")
    n, total, lines = len(legs[0]["passengers"]), sum(q["amount"] for q in legs), []
    for i, (q, f) in enumerate(zip(legs, rows), 1):
        d = dict(q["lines"])
        lines += [[f"Flight {i}", d["Flight"]], [f"Flight {i} departs", d["Departs"]], [f"Flight {i} fare", f"{q['fare_type']}, {money(q['amount'])}"]]       # labels must differ: Claude gets them as a dict
    for k in ("Change fee", "Cancel fee"):
        fees = [dict(q["lines"])[k] for q in legs]
        lines += [[f"{k}, each flight", fees[0]]] if len(set(fees)) == 1 else [[f"{k}, flight {i}", x] for i, x in enumerate(fees, 1)]
    add = lambda k: money(sum(q["price"][k] for q in legs) * n)
    lines += [["Passengers", dict(legs[0]["lines"])["Passengers"]], ["Fare and fuel", add("base")], ["Taxes", add("tax")], ["Convenience fees", add("conv")], ["Total to pay", money(total)], ["Contact email", email]] + ([["Contact phone", str(phone)[:20]]] if phone else [])
    back = len(rows) == 2 and (rows[0]["origin"], rows[0]["destination"]) == (rows[1]["destination"], rows[1]["origin"])
    return dict(kind="book", pnr="", legs=legs, passengers=legs[0]["passengers"], email=legs[0]["email"], phone=legs[0]["phone"], amount=total, title="Book this return trip" if back else "Book this trip", lines=lines)


ASSIST = {"wheelchair": ("WCHR", 48), "portable_oxygen_concentrator": ("POXY", 48)}


def quote_assistance(pnr, passenger_name, service):
    if service not in ASSIST: raise Problem("Only wheelchair and portable oxygen concentrator requests can be logged here. A human agent handles the rest.")
    with db() as c:
        b, f = booking(c, pnr); ssr, limit = ASSIST[service]
        if b["status"] not in ("Confirmed", "Checked-in"): raise Problem(f"Assistance cannot be added: the booking status is {b['status']}.")
        if hours_left(f) < limit: raise Problem(f"This needs {limit} hours' notice and the flight leaves sooner. A human agent must check whether it can still be arranged.")
        pax = c.execute("select * from passengers where pnr=?", (b["pnr"],)).fetchall()
        want = (passenger_name or "").lower().strip(); hit = [p for p in pax if want in (p["first_name"].lower(), f"{p['first_name']} {p['last_name']}".lower())]
        if len(hit) != 1: raise Problem(f"Which passenger? On this booking: {', '.join(p['first_name'] + ' ' + p['last_name'] for p in pax)}.")
    return dict(kind="assistance", pnr=b["pnr"], passenger_id=hit[0]["passenger_id"], ssr=ssr, title="Request assistance", lines=[["Booking", b["pnr"]], ["Passenger", f"{hit[0]['first_name']} {hit[0]['last_name']}"], ["Request", service.replace("_", " ")], ["Note", "Subject to availability"], ["Cost", "Free"]])


def quote_bag_report(pnr, issue, description):
    if issue not in ("Delayed", "Damaged"): raise Problem("The issue must be Delayed or Damaged.")
    with db() as c:
        b, f = booking(c, pnr)
        if b["status"] != "Flown": raise Problem(f"A bag can only be reported after the flight. The booking status is {b['status']}.")
    return dict(kind="bag_report", pnr=b["pnr"], issue=issue, description=str(description)[:200], airport=f["destination"], title="Report a bag", lines=[["Booking", b["pnr"]], ["Problem", issue], ["Bag", str(description)[:200]], ["Airport", f["destination"]]])


# ---------- one-time codes ----------
def contacts(q):
    """Where the code goes: the email and phone on the booking, or the ones just given for a new booking."""
    if q["kind"] == "book": return q["email"], q["phone"]
    with db() as c: r = c.execute("select b.contact_email, u.phone from bookings b left join customers u using(customer_id) where b.pnr=?", (q["pnr"],)).fetchone()
    return r["contact_email"] or "", r["phone"] or ""


def hidden(email, phone):
    """Enough for the owner to recognise, not enough to give away."""
    return ", ".join(x for x in (f"{email[0]}***@{email.split('@')[-1]}" if email else "", f"******{phone[-4:]}" if phone else "") if x)


def deliver(email, phone, code):
    """Demo: nothing leaves this computer. Call a real email or SMS service here."""


def send_otp(q, action_id, session):
    """Send a code for one confirmed card. Returns the masked address, or raises when too many were sent."""
    email, phone = contacts(q); code_ = config.FIXED_OTP or f"{secrets.randbelow(10 ** 6):06d}"
    if not email and not phone: raise Problem("There is no email or phone on this booking to send a code to. A human agent can help.")
    with db() as c:
        c.execute("begin immediate")
        old = c.execute("select sends from otps where action_id=?", (action_id,)).fetchone(); n = old["sends"] if old else 0
        if n >= config.OTP_SENDS: raise Problem(f"A code can be sent {config.OTP_SENDS} times per request.")
        c.execute("insert or replace into otps values(?,?,?,?,?,?,?,?,?,?)", (action_id, session, q["kind"], q["pnr"], email, phone, code_, "sent", n + 1, iso(datetime.now())))
    deliver(email, phone, code_)
    return hidden(email, phone)


def check_otp(action_id, typed):
    """'ok', 'wrong' or 'expired'. A code works once, for the one change it was sent for."""
    with db() as c:
        c.execute("begin immediate")
        r = c.execute("select * from otps where action_id=?", (action_id,)).fetchone()
        if not r or r["status"] != "sent" or datetime.now() - datetime.fromisoformat(r["sent_at"]) > timedelta(minutes=config.OTP_MINUTES): return "expired"
        if not secrets.compare_digest(r["code"].encode(), typed.encode()): return "wrong"
        c.execute("update otps set status='verified' where action_id=?", (action_id,))
    return "ok"


# ---------- the only code that changes a booking ----------
def requote(q):
    k = q["kind"]
    if q.get("legs"): return quote_trip(q["legs"], q["passengers"], q["email"], q["phone"])
    return (quote_cancel(q["pnr"], "credit_shell" if "credit shell" in q["refund_to"] else "original") if k == "cancel" else quote_change(q["pnr"], q["new_flight_id"]) if k == "change" else quote_checkin(q["pnr"]) if k == "checkin"
            else quote_extra(q["pnr"], q["service"]) if k == "extra" else quote_booking(q["flight_id"], q["fare_type"], q["passengers"], q["email"], q["phone"]) if k == "book"
            else quote_assistance(q["pnr"], next(v for a, v in q["lines"] if a == "Passenger"), next(s for s, (x, _) in ASSIST.items() if x == q["ssr"])) if k == "assistance" else quote_bag_report(q["pnr"], q["issue"], q["description"]))


def start_payment(session, action_id, q):
    with db() as c:
        old = c.execute("select token from payments where action_id=?", (action_id,)).fetchone()
        if old: return old["token"]
        token = secrets.token_urlsafe(16)
        c.execute("insert into payments values(?,?,?,?,?,?,?,?)", (token, session, action_id, q["kind"], json.dumps(q), q["amount"], "waiting", iso(now())))
    return token


def record(session):
    """What really happened in this chat, for Claude to rely on: finished changes, and payment links still open."""
    with db() as c:
        done = [json.loads(r["result"])["message"] for r in c.execute("select result from audit where session=? order by rowid", (session,))][-6:]
        unpaid = [f"{json.loads(r['payload'])['title']}, {money(r['amount'])}" for r in c.execute("select payload, amount from payments where session=? and status='waiting'", (session,))]
    return done, unpaid


def finished(action_id, session):
    """The saved result, if this card's change was already made."""
    with db() as c: r = c.execute("select result from audit where action_id=? and session=?", (action_id, session)).fetchone()
    return json.loads(r["result"]) if r else None


def replace_payments(session, kind, pnr):
    """A newer card replaces an unpaid one, so a customer cannot pay for both the old and the new version."""
    with db() as c: c.execute("update payments set status='replaced' where session=? and kind=? and status='waiting' and json_extract(payload,'$.pnr')=?", (session, kind, pnr))


def _take_seats(c, f, n):
    if c.execute("update flights set seats_available=seats_available-? where flight_id=? and seats_available>=?", (n, f["flight_id"], n)).rowcount != 1: raise Problem("The seats were sold in the meantime.")


def _write_booking(c, q):
    """One new booking for one flight, inside the caller's transaction."""
    f, n, p = flight(c, q["flight_id"]), len(q["passengers"]), q["price"]; _take_seats(c, f, n); lead = next((x for x in q["passengers"] if x["type"] == "Adult"), q["passengers"][0])
    pnr = next(x for x in ("X" + "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(5)) for _ in range(50)) if not c.execute("select 1 from bookings where pnr=?", (x,)).fetchone())
    cid = "W" + secrets.token_hex(4); c.execute("insert into customers values(?,?,?,?,?,?,?)", (cid, lead["first_name"], lead["last_name"], q["email"], q["phone"], "", ""))
    other = AIRPORTS[f["destination"]] if AIRPORTS[f["destination"]]["fee_zone"] else AIRPORTS[f["origin"]]
    a = c.execute("select * from policy_baggage_allowance where iata=?", ("" if domestic(f) else other["iata"],)).fetchone()
    kg = 0 if q["fare_type"] == "Lite" or not a else a[{"UpFront": "upfront_kg", "Stretch": "stretch_kg", "Stretch+": "stretch_plus_kg"}.get(q["fare_type"], "standard_kg")]
    c.execute("insert into bookings values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (pnr, cid, lead["last_name"], q["email"], f["flight_id"], "Confirmed", q["fare_type"], n, "Indigo Assist", "Card or UPI", iso(now()), p["base"], p["tax"], p["conv"], 0, p["total"], kg, 0))
    for i, x in enumerate(q["passengers"], 1): c.execute("insert into passengers values(?,?,?,?,?,?,?,?)", (f"{pnr}-{i}", pnr, x["first_name"], x["last_name"], x["type"], x["age"], "", ""))
    return pnr, f, lead["last_name"]


def apply(q, action_id, session, turn, confirmation):
    """Runs one confirmed change in one transaction. The same action_id can never run twice."""
    with db() as c:
        c.execute("begin immediate")
        done = c.execute("select result from audit where action_id=?", (action_id,)).fetchone()
        if done: return json.loads(done["result"])
        if not c.execute("select 1 from otps where action_id=? and status='verified'", (action_id,)).fetchone(): raise Problem("This change was not verified with a one-time code.")
        k, pnr, out = q["kind"], q["pnr"], {}
        if k == "cancel":
            b, f = _open_booking(c, pnr, "cancelled")
            rid = new_ref("RF")
            c.execute("update bookings set status='Cancelled by customer', bluchips_expected_or_earned=0 where pnr=?", (pnr,)); c.execute("update passengers set seat='' where pnr=?", (pnr,))
            c.execute("update flights set seats_available=seats_available+? where flight_id=?", (b["passengers"], f["flight_id"]))
            c.execute("insert into refunds values(?,?,?,?,?,?,?,?,?,?,?)", (rid, pnr, "Cancelled by customer", iso(now()), round(hours_left(f), 1), q["fee"], q["refund"], q["refund_to"], "Initiated", q["expected_by"], "Cancelled in chat"))
            out = dict(reference=rid, message=f"Booking {pnr} is cancelled. Refund {rid}: {money(q['refund'])} to {q['refund_to']}, expected by {q['expected_by']}.")
        elif k == "change":
            b, f = _open_booking(c, pnr, "changed"); g = flight(c, q["new_flight_id"]); _take_seats(c, g, b["passengers"])
            new = price(g, b["fare_type"], b["passengers"])
            if b["status"] == "Cancelled by airline": c.execute("update refunds set status='Withdrawn', note='Rebooked under Plan B' where pnr=? and status<>'Completed'", (pnr,))
            else: c.execute("update flights set seats_available=seats_available+? where flight_id=?", (b["passengers"], f["flight_id"]))
            c.execute("update bookings set flight_id=?, status='Confirmed', base_fare_and_fuel_per_pax=max(base_fare_and_fuel_per_pax,?), taxes_per_pax=max(taxes_per_pax,?), total_paid_inr=total_paid_inr+? where pnr=?", (g["flight_id"], new["base"], new["tax"], q["amount"], pnr))
            c.execute("update passengers set seat='' where pnr=?", (pnr,))
            out = dict(reference=pnr, message=f"Booking {pnr} is moved to {g['flight_number']} on {when(g['scheduled_departure'])['date']} at {when(g['scheduled_departure'])['time']}. Web check-in opens {48 if domestic(g) else 24} hours before departure.")
        elif k == "checkin":
            b, f = booking(c, pnr)
            if b["status"] != "Confirmed": raise Problem("This booking can no longer be checked in.")
            taken = {r[0] for r in c.execute("select seat from passengers p join bookings b using(pnr) where b.flight_id=? and seat<>''", (f["flight_id"],))}
            stretch, atr = b["fare_type"].startswith("Stretch"), f["aircraft"].startswith("ATR")
            rows, cols = (range(1, 4), "ACDF") if stretch else (range(3, 19), "ACDF") if atr else (range(6, 30), "ABCDEF")
            free = (f"{r}{x}" for r in rows for x in cols if f"{r}{x}" not in taken); seats = []
            for p in c.execute("select passenger_id from passengers where pnr=? order by passenger_id", (pnr,)).fetchall():
                s = next(free, None)
                if not s: raise Problem("No seats could be assigned. Please use the airport counter.")
                seats.append(s); c.execute("update passengers set seat=? where passenger_id=?", (s, p["passenger_id"]))
            c.execute("update bookings set status='Checked-in' where pnr=?", (pnr,))
            out = dict(reference=pnr, boarding_pass=True, message=f"You are checked in on {f['flight_number']}. Seats: {', '.join(seats)}. The gate closes 25 minutes before departure.")
        elif k == "extra":
            b, _ = booking(c, pnr); c.execute("insert into booking_addons values(?,?,?,?)", (pnr, q["service"], q["each"], b["passengers"]))
            c.execute("update bookings set addons_total=addons_total+?, total_paid_inr=total_paid_inr+? where pnr=?", (q["amount"], q["amount"], pnr))
            out = dict(reference=pnr, message=f"{q['service']} is added to booking {pnr}.")
        elif k == "book":
            made = [_write_booking(c, x) for x in q.get("legs") or [q]]       # one transaction: every flight is booked, or none
            pnr, (f, name) = ", ".join(x[0] for x in made), made[0][1:]
            leaves = lambda f: f"{f['flight_number']} leaves on {when(f['scheduled_departure'])['date']} at {when(f['scheduled_departure'])['time']}"
            if len(made) == 1: out = dict(reference=pnr, new_pnrs=[pnr], message=f"Booked. Your PNR is {pnr}, last name {name}. {leaves(f)}. Paid {money(q['amount'])}.")
            else: out = dict(reference=pnr, new_pnrs=[x[0] for x in made], message=f"Booked. Your trip has {len(made)} PNRs, one for each flight, all under the last name {name}.\n" + "\n".join(f"- {x[0]}: {AIRPORTS[x[1]['origin']]['city']} to {AIRPORTS[x[1]['destination']]['city']}, {leaves(x[1])}." for x in made) + f"\nPaid {money(q['amount'])} in total.")
        elif k == "assistance":
            c.execute("update passengers set special_service=? where passenger_id=?", (q["ssr"], q["passenger_id"]))
            ref = open_case(c, "assistance", session, pnr, dict(passenger=q["passenger_id"], ssr=q["ssr"])); out = dict(reference=ref, message=f"Assistance is requested for booking {pnr}. Reference {ref}. It is subject to availability.")
        elif k == "bag_report":
            ref = new_ref("BAG"); c.execute("insert into baggage_claims values(?,?,?,?,?,?,?,?,?)", (ref, pnr, "", q["issue"], "", q["description"], iso(now()), q["airport"], "Reported"))
            out = dict(reference=ref, message=f"Your bag report is logged. Reference {ref}. If you are still at the airport, also report it at the IndiGo desk in the arrival hall before you leave.")
        c.execute("insert into audit values(?,?,?,?,?,?,?,?,?)", (action_id, session, turn, k, pnr, json.dumps(q), confirmation, json.dumps(out), iso(datetime.now())))
    return out


def settle_payment(token, success):
    """Called by the simulated payment page. Never reports success unless the booking was really written."""
    with db() as c:
        c.execute("begin immediate")
        p = c.execute("select * from payments where token=?", (token,)).fetchone()
        if not p: raise Problem("This payment link is not valid.")
        if p["status"] in ("replaced", "expired"): return dict(status=p["status"], session=p["session"], message="This payment link has been replaced by a newer request. Nothing was charged. Please use the latest one in the chat.")
        if p["status"] != "waiting": return dict(status=p["status"], session=p["session"], message="This payment was already processed.")
        if not success: return dict(status="failed", session=p["session"], message="The payment did not go through and nothing was charged. Your selection is kept, so you can try again.")
        q = json.loads(p["payload"])
    try:
        fresh = requote(q)
        if fresh["amount"] != q["amount"]:
            with db() as c: c.execute("update payments set status='expired' where token=?", (token,))
            return dict(status="price_changed", session=p["session"], message=f"The price is now {money(fresh['amount'])}, not {money(q['amount'])}. Nothing was charged. Please ask for a new quote.")
        with db() as c:
            if c.execute("update payments set status='paid' where token=? and status='waiting'", (token,)).rowcount != 1: raise Problem("Already processed.")
    except Problem as e:
        return dict(status="failed", session=p["session"], message=f"Nothing was charged. {e}")
    try:
        out = apply(q, p["action_id"], p["session"], 0, "confirmed, entered the code, then paid on the payment page")
        return dict(out, status="paid", session=p["session"], kind=q["kind"])
    except Exception as e:
        with db() as c: ref = open_case(c, "payment_exception", p["session"], q["pnr"], dict(token=token, amount=q["amount"], error=str(e), quote=q))
        return dict(status="exception", session=p["session"], message=f"Your payment of {money(q['amount'])} was received but the booking was not completed. This is with our team as a priority. Your reference is {ref}.")
