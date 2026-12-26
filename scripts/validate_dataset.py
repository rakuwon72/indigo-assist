"""Consistency checks on data/indigo_chatbot.db. Exits non-zero if any check fails."""
import sqlite3, json, os, sys, re
P = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); c = sqlite3.connect(P + '/data/indigo_chatbot.db'); bad = 0
def zero(name, sql):
    global bad
    n = c.execute(f'select count(*) from ({sql})').fetchone()[0]; bad += n > 0; print('ok  ' if n == 0 else 'FAIL', name, n or '')
J = 'bookings b join flights f using(flight_id)'
zero('duplicate PNR', 'select pnr from bookings group by pnr having count(*)>1')
zero('booking without flight', 'select 1 from bookings where flight_id not in (select flight_id from flights)')
zero('booking without customer', 'select 1 from bookings where customer_id not in (select customer_id from customers)')
zero('passenger count mismatch', 'select 1 from bookings b where passengers<>(select count(*) from passengers p where p.pnr=b.pnr)')
zero('duplicate seat on a flight', "select 1 from passengers p join bookings b using(pnr) where seat<>'' group by flight_id,seat having count(*)>1")
zero('total paid mismatch', 'select 1 from bookings where total_paid_inr<>(base_fare_and_fuel_per_pax+taxes_per_pax+convenience_fee_per_pax)*passengers+addons_total')
zero('flown but flight not departed', f"select 1 from {J} where b.status='Flown' and f.status not in ('Landed','Departed')")
zero('no-show but flight not departed', f"select 1 from {J} where b.status='No-show' and f.status not in ('Landed','Departed')")
zero('active booking on departed or cancelled flight', f"select 1 from {J} where b.status in ('Confirmed','Checked-in') and f.status in ('Landed','Departed','Cancelled')")
zero('cancelled flight not reflected', f"select 1 from {J} where f.status='Cancelled' and b.status<>'Cancelled by airline'")
zero('cancelled booking without refund', "select 1 from bookings where status like 'Cancelled%' and pnr not in (select pnr from refunds)")
zero('refund exceeds payment', 'select 1 from refunds r join bookings b using(pnr) where refund_amount_inr>total_paid_inr or refund_amount_inr<0')
zero('booked after departure', f'select 1 from {J} where julianday(booked_at)>=julianday(scheduled_departure)')
zero('refund before booking', 'select 1 from refunds r join bookings b using(pnr) where julianday(requested_at)<=julianday(booked_at)')
zero('refund requested in the future', "select 1 from refunds where julianday(requested_at)>julianday('2026-12-25T12:00:00+05:30')")
zero('open refund past due', "select 1 from refunds where status<>'Completed' and expected_by<'2026-12-25'")
zero('Stretch fare on other aircraft', f"select 1 from {J} where fare_type like 'Stretch%' and aircraft not like '%Stretch%'")
zero('arrival not after departure', 'select 1 from flights where julianday(scheduled_arrival)<=julianday(scheduled_departure)')
zero('real-looking contact data', "select 1 from customers where email not like '%@example.com' or phone not like '+91-00000-%'")
for n in ('faqs', 'kb_chunks', 'evaluation_set'):
    r = [json.loads(l) for l in open(f'{P}/data/{n}.jsonl', encoding='utf-8')]; ok = all(all(v not in ('', None) for v in x.values()) for x in r); bad += not ok; print('ok  ' if ok else 'FAIL', n, len(r))
sys.exit(bad > 0)
