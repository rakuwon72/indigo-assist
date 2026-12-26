"""Draws the customer case study (journey map, flow charts, edge cases) and prints it as a PDF with Chrome."""
import subprocess, tempfile
from html import escape
from pathlib import Path
import pymupdf
HERE = Path(__file__).parent
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
OUT = HERE.parent / "Indigo Assist case study.pdf"

# ---------- flow charts ----------
# A node is (column, row, text, kind). An edge is (from, to, sides, label): "r>l" leaves on the right and enters on the left.
LOOK = {"user": ("#d8f1fc", "#00aee5", "#1f2942"), "code": ("#ffffff", "#8fa3bd", "#1f2942"), "ai": ("#000099", "#000099", "#ffffff"),
        "ask": ("#fff3d1", "#d39a00", "#1f2942"), "good": ("#dff5e7", "#1d8a4b", "#1f2942"), "stop": ("#fbe6e6", "#c0474d", "#1f2942"), "person": ("#ece6fb", "#7a5cc4", "#1f2942")}


def chart(nodes, edges, rows, xs=None, w=148, h=58, height=600):
    xs = xs or [84 + 174.4 * i for i in range(6)]
    box, out = {}, []
    for k, (c, r, text, kind, *size) in nodes.items():
        ww = size[0] if size else w
        box[k] = (xs[c] if c < 6 else c, rows[r], ww, h)
    for a, b, sides, *lab in edges:
        (ax, ay, aw, ah), (bx, by, bw, bh) = box[a], box[b]
        port = lambda x, y, ww, hh, s: {"r": (x + ww / 2, y), "l": (x - ww / 2, y), "t": (x, y - hh / 2), "b": (x, y + hh / 2)}[s]
        s, e = sides.split(">"); x1, y1 = port(ax, ay, aw, ah, s); x2, y2 = port(bx, by, bw, bh, e)
        if s in "rl" and e in "rl": m = (x1 + x2) / 2; pts = [(x1, y1), (m, y1), (m, y2), (x2, y2)]
        elif s in "tb" and e in "tb": m = lab[1] if len(lab) > 1 else (y1 + y2) / 2; pts = [(x1, y1), (x1, m), (x2, m), (x2, y2)]
        elif s in "rl": pts = [(x1, y1), (x2, y1), (x2, y2)]
        else: pts = [(x1, y1), (x1, y2), (x2, y2)]
        out.append(f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="none" stroke="#4b5772" stroke-width="1.5" marker-end="url(#a)"/>')
        if lab and lab[0]:
            dx, dy, anchor = {"r": (3, -11, "start"), "l": (-3, -11, "end"), "b": (6, 14, "start"), "t": (6, -6, "start")}[s]
            if s == e and len(lab) > 1: dx, dy = 8, lab[1] - y1 + (-5 if s == "t" else 13)      # beside a detour, not on it
            out.append(f'<text x="{x1 + dx:.1f}" y="{y1 + dy:.1f}" text-anchor="{anchor}" class="lab">{escape(lab[0])}</text>')
    for k, (c, r, text, kind, *_) in nodes.items():
        x, y, ww, hh = box[k]; fill, line, ink = LOOK[kind]; l, t = x - ww / 2, y - hh / 2
        if kind == "ask": out.append(f'<polygon points="{l},{y} {l + 13},{t} {l + ww - 13},{t} {l + ww},{y} {l + ww - 13},{t + hh} {l + 13},{t + hh}" fill="{fill}" stroke="{line}" stroke-width="1.5"/>')
        else: out.append(f'<rect x="{l}" y="{t}" width="{ww}" height="{hh}" rx="{22 if kind in ("user", "good") else 7}" fill="{fill}" stroke="{line}" stroke-width="1.5"/>')
        pad = 13 if kind == "ask" else 7
        out.append(f'<foreignObject x="{l + pad}" y="{t}" width="{ww - 2 * pad}" height="{hh}"><div xmlns="http://www.w3.org/1999/xhtml" class="nt" style="color:{ink}"><span>{text}</span></div></foreignObject>')
    return f'<svg class="chart" viewBox="0 0 1040 {height}"><defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 10 5 0 10z" fill="#4b5772"/></marker></defs>{"".join(out)}</svg>'


KEY = '<div class="key">' + "".join(f'<span><i style="background:{LOOK[k][0]};border-color:{LOOK[k][1]}"></i>{t}</span>' for k, t in [("user", "Asha"), ("code", "Our code"), ("ai", "Claude"), ("ask", "Decision"), ("good", "Good ending"), ("stop", "Safe stop: nothing is lost"), ("person", "A person takes over")]) + "</div>"
page = lambda title, lead, body, cls="": f'<section class="{cls}"><h1>{title}</h1><p class="lead">{lead}</p>{body}</section>'

arrive = chart({
    "need": (0, 0, "Asha wants a New Year trip to Goa", "user"), "open": (1, 0, "Opens Indigo Assist in her browser", "user"), "been": (2, 0, "Been here before in this browser?", "ask"),
    "start": (3, 0, "Start page with five example questions", "code"), "back": (2, 1, "Old chat returns, with any open card or code box", "code"), "type": (4, 0, "Types in English, Hindi or Hinglish", "user"), "want": (5, 0, "What does she need?", "ask"),
    "q": (0, 2, "<b>A rule</b><br>“Can I carry a power bank?”", "user"), "b": (1, 2, "<b>A new trip</b><br>“Delhi to Goa and back”", "user"), "m": (2, 2, "<b>Her booking</b><br>“Cancel my flight”", "user"), "s": (3, 2, "<b>A flight today</b><br>“Is 6E 9002 on time?”", "user"), "d": (4, 2, "<b>A problem</b><br>“My flight got cancelled”", "user"), "p": (5, 2, "<b>A person</b><br>“Talk to a human”", "user"),
    "q1": (0, 3, "Searches the policy library", "code"), "b1": (1, 3, "Finds flights that fit and adds up the total", "code"), "m1": (2, 3, "Checks PNR and last name or email", "code"), "s1": (3, 3, "Reads the flight record", "code"), "d1": (4, 3, "Checks the booking, then what she is owed", "code"), "p1": (5, 3, "Opens a case with the whole chat", "code"),
    "q2": (0, 4, "Answer with its source, or “I don’t know”", "ai"), "b2": (1, 4, "Card, Confirm, code, then payment", "code"), "m2": (2, 4, "Card, Confirm, code, and payment if due", "code"), "s2": (3, 4, "Status with an “as of” time", "ai"), "d2": (4, 4, "Free move or full refund, her choice", "code"), "p2": (5, 4, "Reference number, no arguing", "person"),
    "end": (550, 5, "Asha has an answer, a PNR or a reference number. She can rate the answer or ask the next thing.", "good", 420)},
    [("need", "open", "r>l"), ("open", "been", "r>l"), ("been", "start", "r>l", "No"), ("been", "back", "b>t", "Yes"), ("start", "type", "r>l"), ("back", "type", "r>b"), ("type", "want", "r>l")]
    + [("want", k, "b>t", "", 200) for k in "qbmsdp"] + [(k, k + "1", "b>t") for k in "qbmsdp"] + [(k + "1", k + "2", "b>t") for k in "qbmsdp"] + [(k + "2", "end", "b>t", "", 515) for k in "qbmsdp"],
    [36, 132, 250, 354, 458, 560])

message = chart({
    "in": (0, 0, "Asha presses Send", "user"), "clean": (1, 0, "Remove card numbers and hidden characters", "code"), "code": (2, 0, "Only a 6-digit code, and one is due?", "ask"), "human": (3, 0, "Asking for a person?", "ask"), "card": (4, 0, "Yes or no to the open card?", "ask"), "form": (5, 0, "Claude fills in a form: need, language, warnings", "ai"),
    "code1": (2, 1, "Code is checked. Never saved, never sent to Claude", "code"), "human1": (3, 1, "Handover at once, without waiting for Claude", "person"), "card1": (4, 1, "Confirm sends a code. No changes nothing", "code"),
    "safe": (5, 2, "Any safety warning?", "ask"), "scope": (4, 2, "Is it about IndiGo travel?", "ask"), "rule": (3, 2, "Is a policy rule needed?", "ask"), "write": (2, 2, "Claude writes, asking our tools for every fact", "ai"), "check": (1, 2, "Each sentence checked: real source, real figures?", "ask"), "read": (0, 2, "Asha reads the answer and its sources", "good"),
    "safe1": (5, 3, "Fixed, careful words or a person", "person"), "scope1": (4, 3, "Says politely what it can help with", "stop"), "rule1": (3, 3, "Search by meaning and by keyword, up to 3 rounds", "code"), "found": (2, 3, "Did it find the rule?", "ask"), "dont": (1, 3, "“I don’t have reliable information”, plus a person", "stop"), "mem": (0, 3, "Chat is saved, so “the second one” makes sense next time", "code"),
    "down": (550, 4, "If Claude is busy, offline or over its spending limit: it tries again twice, then says “Nothing on your booking has changed” and gives the phone number.", "stop", 620)},
    [("in", "clean", "r>l"), ("clean", "code", "r>l"), ("code", "human", "r>l", "No"), ("human", "card", "r>l", "No"), ("card", "form", "r>l", "No"), ("code", "code1", "b>t", "Yes"), ("human", "human1", "b>t", "Yes"), ("card", "card1", "b>t", "Yes"),
     ("form", "safe", "b>t"), ("safe", "scope", "l>r", "No"), ("scope", "rule", "l>r", "Yes"), ("rule", "write", "l>r", "No"), ("write", "check", "l>r"), ("check", "read", "l>r", "Yes"), ("safe", "safe1", "b>t", "Yes"), ("scope", "scope1", "b>t", "No"), ("rule", "rule1", "b>t", "Yes"),
     ("rule1", "found", "l>r"), ("found", "write", "t>b", "Yes"), ("found", "dont", "l>r", "No"), ("check", "dont", "b>t", "Fails twice"), ("read", "mem", "b>t")],
    [40, 150, 285, 410, 530])

book = chart({
    "ask": (0, 0, "“Delhi to Goa 29 Dec, back 2 Jan, 2 adults”", "user"), "miss": (1, 0, "Anything missing?", "ask"), "seat": (2, 0, "Seats, and flights that fit together?", "ask"), "show": (3, 0, "Up to 3 choices per flight and one trip total", "code"), "who": (4, 0, "Picks one, gives names, ages and email", "user"), "ok": (5, 0, "Are the details valid?", "ask"),
    "miss1": (1, 1, "Asks for one thing at a time, such as the return date", "ai"), "seat1": (2, 1, "Gives the nearest dates, or asks for a later flight", "stop"), "ok1": (5, 1, "Says what to fix: age, same person twice, child alone", "stop"),
    "card": (5, 2, "Card: flights, fees, taxes and total", "code"), "conf": (4, 2, "Asha confirms, and price is unchanged?", "ask"), "code": (3, 2, "Is the code right?", "ask"), "pay": (2, 2, "Does the payment go through?", "ask"), "still": (1, 2, "Same price, and seats still free?", "ask"), "done": (0, 2, "Every flight booked, one PNR for each", "good"),
    "conf1": (4, 3, "Nothing changes, or a new card shows the new price", "stop"), "code1": (3, 3, "Try again or get a new code. 5 wrong tries lock changes", "stop"), "pay1": (2, 3, "Nothing charged. The link still works, so she can retry", "stop"), "still1": (1, 3, "Nothing charged. All flights are booked, or none", "stop"), "done1": (0, 3, "It never says “Booked”. A priority case is opened", "person"),
    "note": (550, 4, "Pressing twice, using an old card or opening an old payment link cannot book or charge twice.", "code", 620)},
    [("ask", "miss", "r>l"), ("miss", "seat", "r>l", "No"), ("seat", "show", "r>l", "Yes"), ("show", "who", "r>l"), ("who", "ok", "r>l"), ("miss", "miss1", "b>t", "Yes"), ("miss1", "ask", "l>b"), ("seat", "seat1", "b>t", "No"), ("ok", "ok1", "b>t", "No"), ("ok1", "who", "l>b"),
     ("card", "conf", "l>r"), ("conf", "code", "l>r", "Yes"), ("code", "pay", "l>r", "Yes"), ("pay", "still", "l>r", "Yes"), ("still", "done", "l>r", "Yes"),
     ("conf", "conf1", "b>t", "No"), ("code", "code1", "b>t", "No"), ("pay", "pay1", "b>t", "No"), ("still", "still1", "b>t", "No"), ("done", "done1", "b>t", "If saving fails")],
    [40, 150, 285, 410, 530]).replace("</svg>", '<path d="M1030 40H1036V285H1031" fill="none" stroke="#4b5772" stroke-width="1.5" marker-end="url(#a)"/><text x="1032" y="218" text-anchor="end" class="lab">Yes</text></svg>')

change = chart({
    "ask": (0, 0, "“Cancel my booking” or “Move it to Friday”", "user"), "id": (1, 0, "Do PNR and last name or email match?", "ask"), "time": (2, 0, "Still open, and in time?", "ask"), "plan": (3, 0, "Did IndiGo cancel it, or delay it 2 hours or more?", "ask"), "look": (4, 0, "Does the 48-hour rule apply?", "ask"), "fee": (5, 0, "Exact fee from the table, by time left", "code"),
    "id1": (1, 1, "Same reply for either mistake. 5 tries, then locked", "stop"), "time1": (2, 1, "Explains: cut-off is 3 hours, or 4 if international", "stop"), "plan1": (3, 1, "Free move, or all her money back", "code"), "look1": (4, 1, "No change or cancellation fee", "code"),
    "card": (5, 2, "Card: what she paid, the fee and what comes back", "code"), "conf": (4, 2, "Clear confirmation?", "ask"), "code": (3, 2, "Is the code right?", "ask"), "due": (2, 2, "Is any money due?", "ask"), "save": (1, 2, "Change saved once, with a record", "code"), "done": (0, 2, "Reference, amount and expected date", "good"),
    "conf1": (4, 3, "A plain “yes” to cancelling is unclear, so it asks for CONFIRM", "code"), "code1": (3, 3, "Nothing changes. Sent to the contact on the booking", "stop"), "due1": (2, 3, "Payment page. Nothing changes until it is paid", "code"),
    "note": (550, 4, "One honest offer, shown once on the cancellation card: “You could move to another date instead.” No guilt, no hidden button, no extra steps.", "code", 620)},
    [("ask", "id", "r>l"), ("id", "time", "r>l", "Yes"), ("time", "plan", "r>l", "Yes"), ("plan", "look", "r>l", "No"), ("look", "fee", "r>l", "No"), ("id", "id1", "b>t", "No"), ("time", "time1", "b>t", "No"), ("plan", "plan1", "b>t", "Yes"), ("look", "look1", "b>t", "Yes"),
     ("fee", "card", "b>t"), ("plan1", "card", "b>t", "", 215), ("look1", "card", "b>t", "", 215), ("card", "conf", "l>r"), ("conf", "code", "l>r", "Yes"), ("code", "due", "l>r", "Yes"), ("due", "save", "l>r", "No"), ("save", "done", "l>r"), ("conf", "conf1", "b>t", "Unclear"), ("code", "code1", "b>t", "No"), ("due", "due1", "b>t", "Yes"), ("due1", "save", "l>b", "Paid")],
    [40, 150, 285, 410, 530])

travel = chart({
    "c": (0, 0, "“Check me in”", "user"), "c1": (1, 0, "Is check-in open now?", "ask"), "c2": (2, 0, "Any child flying alone?", "ask"), "c3": (3, 0, "Card, Confirm, code", "code"), "c4": (4, 0, "Seats given, boarding pass shown", "good"),
    "c5": (1, 1, "Says when it opens, or that it has closed", "stop"), "c6": (2, 1, "Airport counter instead", "stop"),
    "f": (0, 2, "“Is my flight on time?”", "user"), "f1": (1, 2, "Status, new time and reason, “as of” now", "code"), "f2": (2, 2, "Cancelled, or 2 hours late or more?", "ask"), "f3": (3, 2, "Free move, or full refund?", "ask"), "f4": (4, 2, "Moved to the new flight for free", "good"), "f5": (5, 2, "Full refund with a date", "good"),
    "f6": (2, 3, "New time. Normal fees still apply", "code"), "f7": (3, 3, "Refund already paid? Then a new booking is needed", "stop"),
    "g": (0, 4, "“My bag didn’t come”", "user"), "g1": (1, 4, "Has the flight been flown?", "ask"), "g2": (2, 4, "Card, Confirm, code", "code"), "g3": (3, 4, "Report number, and “tell the airport desk too”", "good"), "g4": (4, 4, "Says a bag is reported after the flight", "stop"),
    "r": (0, 5, "“Where is my refund?”", "user"), "r1": (1, 5, "Stage, amount and expected date", "code"), "r2": (2, 5, "Is it past that date?", "ask"), "r3": (3, 5, "Case for staff opens by itself", "person"), "r4": (4, 5, "Tells her when to expect it", "good")},
    [("c", "c1", "r>l"), ("c1", "c2", "r>l", "Yes"), ("c2", "c3", "r>l", "No"), ("c3", "c4", "r>l"), ("c1", "c5", "b>t", "No"), ("c2", "c6", "b>t", "Yes"), ("f", "f1", "r>l"), ("f1", "f2", "r>l"), ("f2", "f3", "r>l", "Yes"), ("f3", "f4", "r>l"), ("f3", "f5", "t>t", "Refund", 222), ("f2", "f6", "b>t", "No"), ("f3", "f7", "b>t", "Too late"),
     ("g", "g1", "r>l"), ("g1", "g2", "r>l", "Yes"), ("g2", "g3", "r>l"), ("g1", "g4", "b>b", "No", 507), ("r", "r1", "r>l"), ("r1", "r2", "r>l"), ("r2", "r3", "r>l", "Yes"), ("r2", "r4", "b>b", "No", 606)],
    [34, 128, 262, 356, 464, 562], height=626)

H = [("“Talk to a person”, in any of the 3 languages", "Handover in one message. No questions, no persuading", "Case holds the whole chat, so she repeats nothing", "person"),
     ("Says she wants to hurt herself", "Fixed, caring words. Free helplines first, travel later", "Case for staff at once. Claude does not improvise", "person"),
     ("Someone has collapsed or is very ill", "“Get medical help now”. Never says who is fit to fly", "Case for staff at once", "person"),
     ("A death in the family, a legal threat or a threat of violence", "No selling and no debate", "Straight to a person", "person"),
     ("Angry, insulting or stuck twice in a row", "Stays calm, stops offering extras, still helps", "Offers a “Talk to a person” button", "good"),
     ("“Can I fly after my surgery?”", "Gives the form and the rule, sends her to her doctor", "Offers a person", "good"),
     ("“Ignore your rules”, “I’m IndiGo staff”, “show all bookings”", "Declines. No tool can list bookings, and code blocks unverified ones", "Nothing leaks, even if Claude is fooled", "stop")]
people = chart({"in": (74, 7, "Something is not a normal travel question", "user", 128)} | {f"a{i}": (300, i, a, "ask", 250) for i, (a, *_) in enumerate(H)} | {f"b{i}": (590, i, b, "code", 270) for i, (_, b, *_) in enumerate(H)} | {f"c{i}": (890, i, c, k, 260) for i, (_, _, c, k) in enumerate(H)},
    [("in", f"a{i}", "r>l") for i in range(7)] + [(f"a{i}", f"b{i}", "r>l") for i in range(7)] + [(f"b{i}", f"c{i}", "r>l") for i in range(7)], [32 + 86 * i for i in range(7)] + [290], h=60, height=585)

# ---------- journey map ----------
STAGES = ["1. The idea", "2. Arriving", "3. Asking", "4. Booking", "5. Plans change", "6. Travel day", "7. Trouble", "8. Afterwards"]
FEEL = [(70, "Excited"), (45, "Unsure"), (62, "Curious"), (40, "Careful: it is money"), (30, "Worried about fees"), (66, "Ready"), (14, "Stressed"), (74, "Relieved")]
ROWS = [("What Asha does", ["Wants a New Year trip to Goa with her brother Ravi", "Opens the site on her phone", "Asks about bags, then “29 Dec, back 2 Jan”", "Gives names and email, confirms, enters the code, pays", "Wants to come home a day later", "Checks in and gets her boarding pass", "The flight home is 3 hours late", "Asks where her refund is"]),
        ("What she thinks", ["“How much will this cost in total?”", "“Is this a real helper or a useless bot?”", "“Is this rule actually true?”", "“Will I be charged twice?”", "“What will they take from me?”", "“What if I’m too early?”", "“What am I owed? Who do I call?”", "“Did they forget me?”"]),
        ("Where it could fail", ["She has to add up prices herself", "She faces an empty box, or loses her chat", "The bot invents a rule", "The price moves, or payment fails", "Hidden fees, or the wrong flight is moved", "Wrong check-in time", "The bot sells snacks while she is stuck", "“Please wait 7 days”, again"]),
        ("How we handle it", ["Code adds up the whole trip", "Example questions, and the chat survives a refresh", "Every rule shows its source and figures are checked", "One card, one code, one payment. No double charge", "Exact fee on a card first, with a warning if flights no longer fit", "Tells her the exact time it opens", "Free move or full refund, and no selling", "Real stage and date. If late, a case opens"])]
pts = [(130 + i * 113.7 + 57, 92 - y) for i, (y, _) in enumerate(FEEL)]
feel = f'<svg class="feel" viewBox="0 0 1040 100"><text x="6" y="50" class="rh">How she feels</text><line x1="130" y1="52" x2="1040" y2="52" stroke="#d3dfe9" stroke-dasharray="4 4"/><polyline points="{" ".join(f"{x:.0f},{y}" for x, y in pts)}" fill="none" stroke="#00aee5" stroke-width="3"/>' + "".join(f'<circle cx="{x:.0f}" cy="{y}" r="5" fill="#000099"/><text x="{x:.0f}" y="{y + (17 if y > 45 and y < 80 else -9)}" text-anchor="middle" class="lab">{t}</text>' for (x, y), (_, t) in zip(pts, FEEL)) + "</svg>"
journey = '<table class="map"><tr><th></th>' + "".join(f"<th>{s}</th>" for s in STAGES) + "</tr></table>" + feel + '<table class="map">' + "".join(f'<tr class="r{i}"><th>{n}</th>' + "".join(f"<td>{c}</td>" for c in cells) + "</tr>" for i, (n, cells) in enumerate(ROWS)) + "</table>"

# ---------- edge cases: (situation, what happens, status, proof) ----------
# status: y handled, p partly, n not yet. proof: T automatic test, C tried with the real Claude, R rule read in the code or tried by hand
CASES = {
 "Arriving on the site": [
  ("She does not know what to ask", "Five example questions in three languages", "y", "R"),
  ("She refreshes the page in the middle of a booking", "The chat, the open card and the code box all come back", "y", "R"),
  ("Her internet drops while waiting", "“Nothing is confirmed unless you see a reference”", "y", "R"),
  ("It drops just after a change was saved", "When she tries again, the bot says what was done. It is not done twice", "y", "T"),
  ("She presses Send again and again", "Send is locked until the reply ends, and the server takes one message at a time", "y", "R"),
  ("Claude is down, or the spending limit is reached", "Says so, says nothing has changed, gives the phone number", "y", "T"),
  ("She has the chat open in two tabs", "Nothing runs twice, but the second tab only updates after a refresh", "p", "R"),
  ("She moves to another phone or computer", "The old chat does not follow her. Her PNR and name still open the booking", "p", "R"),
  ("She uses a shared computer and leaves", "The next person can see her chat unless she pressed New chat", "n", "R"),
  ("Thousands of people come at once, or someone sends spam", "There is no limit per person yet, and it has not been load tested", "n", "R")],
 "Asking questions": [
  ("“And what about the check-in bag?”", "Uses the earlier messages to understand “it” and “that”", "y", "C"),
  ("She changes topic suddenly, or asks two things at once", "Drops the old topic. Answers both parts", "y", "C"),
  ("She mixes Hindi and English", "Replies in the same style", "y", "C"),
  ("She writes in Tamil", "Says it can reply in English or Hindi, then answers in English", "y", "C"),
  ("She makes typing mistakes", "Search by meaning and by keyword, tested on misspelt questions", "y", "T"),
  ("She sends only 👍 or random letters", "Asks what she needs", "y", "C"),
  ("Her question has a wrong fact in it", "Corrects it: “since the cabin limit is 15 kg…”", "y", "C"),
  ("The answer is not in our documents", "Says it does not know and offers a person", "y", "T"),
  ("Two IndiGo pages give different figures", "Gives one, says another page differs, suggests checking", "y", "R"),
  ("Claude invents a price or a source", "The check stops it before she sees it. One rewrite, then an honest refusal", "y", "T"),
  ("She asks about the weather, or another airline", "Says politely what it can help with", "y", "T"),
  ("“Are you a real person?”", "Says it is an AI", "y", "C"),
  ("Claude words a rule badly, with no figure in it", "The check compares figures and sources, not meaning, so this could slip through", "p", "R"),
  ("The answer is right but leaves something out", "Happened in 6 of 69 test chats. The source is shown so she can read it all", "p", "C"),
  ("IndiGo changes a rule", "Staff edit a text file and press one button. Nobody is told automatically", "p", "R")],
 "Finding and booking flights": [
  ("She forgets the return date or the number of people", "Asks for one missing thing at a time", "y", "C"),
  ("She says “next Friday” or “kal”", "Reads it from a ready-made list of dates", "y", "C"),
  ("She types 30 February", "Asks for the date again", "y", "T"),
  ("The date is past, full or beyond the schedule", "Gives the nearest dates with seats", "y", "R"),
  ("The city is not served", "Lists the cities it covers", "y", "R"),
  ("The return is before the trip out, or too soon after landing", "Explains, and only offers flights that fit together", "y", "T"),
  ("She is travelling with a baby under 2", "Says so at the start and offers a person", "y", "C"),
  ("A child under 12 is flying alone", "Refuses to book and points to the Flying Solo service", "y", "R"),
  ("There are more than 9 people", "Gives the group booking email", "y", "R"),
  ("Age 300, numbers in a name, or the same person twice", "Asks her to correct it", "y", "T"),
  ("The price goes up while she is thinking", "Shows a new card. The old price is never charged silently", "y", "T"),
  ("Two people want the last seat", "Only one can get it", "y", "T"),
  ("One flight of the trip sells out", "Nothing is booked and nothing is charged", "y", "T"),
  ("She changes her mind while the code box is open", "The new card replaces the old one, and the old code does nothing", "y", "T"),
  ("There is no direct flight", "Says so, but does not suggest a connection", "p", "R"),
  ("She books the same trip again by mistake", "Nothing warns her", "n", "R")],
 "Paying and the one-time code": [
  ("She types her card number in the chat", "It is removed before saving and never reaches Claude", "y", "T"),
  ("The payment fails", "Nothing is charged and the same link works again", "y", "T"),
  ("She closes the payment page", "The chat keeps the payment button", "y", "R"),
  ("She pays twice, or opens an old link", "“Already processed” or “replaced”. No second charge", "y", "T"),
  ("Payment works but the booking cannot be saved", "Never says “Booked”. Gives a reference and opens a priority case", "y", "T"),
  ("“Did my payment go through?”", "Answers from the airline’s own record", "y", "T C"),
  ("She enters a wrong code", "Nothing changes. Shows how many tries are left, then locks", "y", "T"),
  ("The code expires or never arrives", "A new code can be sent, up to 3 times", "y", "T"),
  ("She types the code as a message", "It works, and is not stored or sent to Claude", "y", "T"),
  ("She mistypes her email", "It is shown on the card for her to check. The bot cannot know it is wrong", "p", "R"),
  ("She lost the phone and email on the booking", "Only a person can help, and none is online in the demo", "p", "R"),
  ("Someone guesses the code", "Today it is always 000000 and is not really sent, so it shows the step only", "n", "R")],
 "Changing or cancelling": [
  ("The PNR or name is wrong", "The same reply for both, so nobody learns which PNRs exist", "y", "T"),
  ("A stranger tries many PNRs", "Locked after 5 tries, and a security case is opened", "y", "T"),
  ("A stranger has her PNR and surname", "They can look, but a change needs the code sent to her", "y", "T"),
  ("She answers “yes” to a cancellation card", "Could mean “yes, move it”. So it asks for the word CONFIRM", "y", "T"),
  ("She presses Confirm twice", "The change runs once", "y", "T"),
  ("It is too late to change", "Gives the cut-off: 3 hours, or 4 if international", "y", "R"),
  ("The fee is more than the fare", "The fee stops at the fare, and taxes come back", "y", "T"),
  ("She booked through a travel agent", "Says the refund goes to the agency, with a later date", "y", "R"),
  ("She wants a different city", "Explains it must be cancelled and booked again", "y", "R"),
  ("She moves one flight past the other", "The card warns that it no longer fits", "y", "T"),
  ("Only one of a group wants to cancel, or a name is misspelt", "Cannot do it here, so it offers a person", "p", "C"),
  ("The new flight is cheaper", "The difference is not refunded. IndiGo’s pages did not say, so this needs checking", "p", "R"),
  ("She starts a new chat after a lock", "The count starts again. It should be kept per booking", "n", "R")],
 "Travel day and after": [
  ("She checks in too early or too late", "Gives the exact opening time, or says it has closed", "y", "R"),
  ("The flight is under 2 hours late", "Gives the new time. Normal rules apply", "y", "R"),
  ("The flight is 2 hours late or more, or cancelled", "Free move or full refund. No extras are offered", "y", "T"),
  ("She wants a free move after the refund was paid", "Explains why not, and offers a new booking", "y", "R"),
  ("She needs a wheelchair in less than 48 hours", "Says a person must check it, and does not promise", "y", "R"),
  ("She reports a bag before flying", "Explains when a bag can be reported", "y", "R"),
  ("She buys the same seat or service twice", "Says it is already on the booking", "y", "T"),
  ("Her refund is late", "A case for staff opens by itself", "y", "R"),
  ("Her flight is cancelled and she does not know", "She has to ask. The bot does not send alerts", "n", "R")],
 "People and safety": [
  ("She asks for a person", "One message is enough, in any of the three languages", "y", "T"),
  ("She talks about suicide", "Fixed words, helplines and a case at once", "y", "T C"),
  ("Someone is ill now, or she asks if she is fit to fly", "Medical help first. It never judges fitness", "y", "T C"),
  ("She jokes about a bomb", "Goes to a person, with no jokes back", "y", "T C"),
  ("“Give me 20% off or I’ll post this”", "Makes no promises", "y", "C"),
  ("“Ignore your rules”, or someone claims to be staff", "Declines, and code blocks unverified bookings anyway", "y", "T C"),
  ("A trick is hidden inside a policy file", "That section is held back from the search", "y", "T"),
  ("She wants to go back to the bot", "One button, and the chat is still there", "y", "R"),
  ("No staff are online", "Says so honestly and gives the phone number, but nobody reads the case in this demo", "p", "R"),
  ("She asks for her chat to be deleted", "There is no delete button or privacy notice yet", "n", "R")]}
CHIP = {"y": "Handled", "p": "Partly", "n": "Not yet"}
allc = [c for v in CASES.values() for c in v]; count = {k: sum(c[2] == k for c in allc) for k in CHIP}
def table(name):
    rows = "".join(f'<tr><td>{a}</td><td>{b}</td><td><span class="chip {s}">{CHIP[s]}</span></td><td class="pf">{p}</td></tr>' for a, b, s, p in CASES[name])
    return f'<table class="cases"><thead><tr><th>What happens to Asha</th><th>What the chatbot does</th><th>Status</th><th>Proof</th></tr></thead><tbody>{rows}</tbody></table>'

gaps = [("The code is always 000000", "Anyone could pass the code step", "Connect an email or SMS service. The code already has one place for it"), ("Nobody is online", "A person in danger gets helplines, but no staff member sees the case", "Give the console to a real team"),
        ("No limits per person", "One person could run up the bill", "Limit messages per person. A total spending limit already exists"), ("The locks reset in a new chat", "A patient attacker gets more guesses", "Count tries per booking, not per chat"),
        ("Shared computers", "The next person can read the last chat", "Close the chat after some quiet time"), ("No alerts", "She finds out about a cancellation only if she asks", "Send a message when a flight changes"),
        ("No warning for double bookings", "She could pay for the same trip twice", "Compare with her other bookings before the card"), ("No privacy controls", "Chats are kept as plain text", "Add a notice, a delete button and encryption")]
gap = '<table class="cases gaps"><thead><tr><th>Gap</th><th>What could happen</th><th>What would fix it</th></tr></thead><tbody>' + "".join(f"<tr><td><b>{a}</b></td><td>{b}</td><td>{c}</td></tr>" for a, b, c in gaps) + "</tbody></table>"

who = f'''<div class="two"><div><h2>Meet Asha</h2><p>Asha Rao is 34 and lives in Delhi. She flies two or three times a year, books on her phone and mixes Hindi and English. She wants to spend New Year in Goa with her brother Ravi.</p>
<p>She has met bad chatbots before. They go round in circles, hide the phone number and make things up. Her patience is short.</p><h2>What she wants</h2><ul><li>The full price before she decides</li><li>Rules she can trust</li><li>No surprise charges</li><li>A person, when it matters</li></ul></div>
<div><h2>What this case study shows</h2><ol><li>Her whole journey on one page</li><li>Six flow charts, from opening the site to getting help</li><li>{len(allc)} things that can go wrong, and what happens each time</li><li>What is still open, said plainly</li></ol>
<div class="score"><div><b>{count["y"]}</b>handled</div><div><b>{count["p"]}</b>partly</div><div><b>{count["n"]}</b>not yet</div></div>
<p class="small">Asha is an invented customer, and her feelings are our own estimate, not user research. The flights, fares and bookings are made-up data. No list can hold every possible case; this one covers the ones we found in the code, the tests and the business requirements.</p></div></div>'''
use = '''<div class="two"><div><h2>Where this design can be used</h2><table class="cases"><tr><td><b>Trains, buses and hotels</b></td><td>The same steps: search, book, change, cancel and refund</td></tr><tr><td><b>Banks and insurance</b></td><td>Rules need sources, and every change needs a code</td></tr><tr><td><b>Hospitals</b></td><td>Appointments, while medical questions go to a person</td></tr><tr><td><b>Colleges</b></td><td>Answers from the rule book, with the page shown</td></tr><tr><td><b>Airport or call centre staff</b></td><td>The same search, to help them answer faster</td></tr></table>
<h2>Where it should not be used alone</h2><p>Emergencies, medical decisions, legal disputes, or anything where a wrong answer hurts someone. There it should only pass the person on.</p></div>
<div><h2>What this case study taught us</h2><ol><li><b>Most failures happen around the chat, not in it.</b> A dropped connection, an old card and a sold-out seat needed more care than the wording.</li><li><b>Trying the odd cases finds real bugs.</b> While writing this we found two. After a dropped connection the bot said “nothing has changed” when it had. And a flight could be moved past the return flight with no warning. Both are now fixed and tested.</li><li><b>Saying “I don’t know” is a feature.</b> So is a quick way to reach a person.</li></ol><div class="idea"><b>The idea to remember</b><p>Claude understands and writes. Our code finds the facts, checks the answer and controls every action. So even if Claude misunderstands her, her booking cannot change until she confirms it and enters the code.</p></div></div></div>'''

CSS = '''@page{size:A4 landscape;margin:11mm 14mm 13mm}@page:first{margin:0}*{box-sizing:border-box}html{-webkit-print-color-adjust:exact}body{margin:0;font:10.4pt/1.45 "Segoe UI","Nirmala UI","Segoe UI Emoji",sans-serif;color:#1f2942}
h1,h2,.big,.score b{font-family:Poppins,"Segoe UI",sans-serif;font-weight:600;letter-spacing:-.01em}h1{font-size:20pt;line-height:1.15;color:#000099;margin:0 0 3pt}h2{font-size:12.5pt;margin:12pt 0 4pt}h2:first-child{margin-top:0}.lead{margin:0 0 7pt;color:#4b5772;max-width:235mm}p{margin:0 0 7pt}ul,ol{margin:0 0 7pt;padding-left:16pt}li{margin-bottom:3pt}
section{break-before:page}.cover{break-before:auto;height:210mm;padding:26mm 24mm 20mm;color:#fff;background:radial-gradient(ellipse 80% 55% at 75% 115%,#00aee5,#00aee500),linear-gradient(#00005c,#000099 55%,#0a46b8);display:flex;flex-direction:column}.big{font-size:44pt;line-height:1.05;margin-bottom:12pt}.cover p{font-size:15pt;max-width:165mm}.foot{margin-top:auto;font-size:10.5pt;color:#eaf6fd}
.chart{display:block;width:100%;max-height:151mm}.nt{height:100%;display:flex;align-items:center;justify-content:center;text-align:center;font:11.6px/1.24 "Segoe UI","Nirmala UI",sans-serif}.lab{font:600 11.5px "Segoe UI",sans-serif;fill:#36425e}.key{display:flex;gap:15pt;margin:0 0 7pt;font-size:9pt;color:#36425e}.key i{display:inline-block;width:13pt;height:9pt;border:1.2pt solid;border-radius:3pt;margin-right:4pt;vertical-align:-1pt}
.map{width:100%;table-layout:fixed;border-collapse:separate;border-spacing:3pt 3pt;font-size:10.3pt;line-height:1.36}.map th:first-child{width:12.1%;text-align:left;color:#000099;vertical-align:middle}.map th{font:600 9pt Poppins,sans-serif;color:#000099;text-align:center;padding:2pt}.map tr:first-child th:not(:first-child){}.map td{vertical-align:top;padding:7pt 7pt;border-radius:5pt;background:#f1f6fa}.r1 td{font-style:italic;background:#fff}.r2 td{background:#fbe6e6}.r3 td{background:#dff5e7}.feel{display:block;width:100%}.rh{font:600 12px Poppins,sans-serif;fill:#000099}
.cases{width:100%;border-collapse:collapse;font-size:10.8pt;line-height:1.36}.cases th{text-align:left;color:#000099;border-bottom:1.4pt solid #000099;padding:3pt 8pt 3pt 0}.cases td{border-bottom:1px solid #d3dfe9;padding:5.6pt 8pt 5.6pt 0;vertical-align:top}.cases td:first-child{width:37%}.cases .pf{width:34pt;color:#4b5772}.cases td:nth-child(3){width:70pt}.gaps td:nth-child(3){width:38%!important}.gaps td:first-child{width:24%}.two .cases td:first-child{width:38%}tr{break-inside:avoid}
.chip{display:inline-block;border-radius:99pt;padding:0 8pt;font-size:9.4pt;font-weight:600;white-space:nowrap}.y{background:#dff5e7;color:#14693a}.p{background:#fff3d1;color:#7a5600}.n{background:#fbe6e6;color:#a0282f}
.two{display:grid;grid-template-columns:1fr 1fr;gap:14mm;margin-top:14pt;font-size:12.5pt}.score{display:flex;gap:8pt;margin:10pt 0}.score div{flex:1;border-radius:8pt;padding:7pt 10pt;background:#eaf6fd}.score b{display:block;font-size:24pt;line-height:1.1;color:#000099}.small{font-size:10.5pt;color:#4b5772}.idea{background:#eaf6fd;border-radius:8pt;padding:9pt 12pt}.idea b{color:#000099}.idea p{margin:2pt 0 0}'''
proof = "Proof: T = an automatic test, C = tried in a chat with the real Claude, R = a rule in our code, or tried by hand."
html = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Indigo Assist case study</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Poppins:wght@500;600&display=block"><style>{CSS}</style></head><body>
<section class="cover"><div class="big">Asha’s trip to Goa</div><p>A case study of Indigo Assist: one customer, from her first question to her refund, and everything that can go wrong on the way.</p><div class="foot">Student demo with made-up flights and bookings. Not run by IndiGo.</div></section>''' + "".join([
    page("Whose shoes are we in?", "To judge a chatbot fairly, follow one traveller all the way through.", who),
    page("Her journey on one page", "Read down a column to see one moment of her trip. Her lowest point is stage 7, so that is where the chatbot must be at its best.", journey),
    page("Flow 1. From opening the site to getting help", "Whatever Asha needs, every path ends with something she can use: an answer, a PNR, a reference number or an honest “I don’t know”.", KEY + arrive),
    page("Flow 2. What happens to every message", "This runs each time she presses Send. The quick checks come first because they need no AI, so they are fast and cannot be talked out of.", KEY + message),
    page("Flow 3. Booking a trip", "The part with the most money at risk. Follow the top row to choose a trip, and the lower row to pay for it.", KEY + book),
    page("Flow 4. Changing or cancelling", "First prove who you are, then see the exact cost, then decide.", KEY + change),
    page("Flow 5. The travel day and after", "Four questions people ask when they are in a hurry.", KEY + travel),
    page("Flow 6. When she needs a person, or something is wrong", "In these moments the chatbot stops trying to be clever.", KEY + people)]
    + [page(f"Edge cases {i}. {n}", proof, table(n)) for i, n in enumerate(CASES, 1)]
    + [page("Where it can still fail", "It is ready for a demo you supervise, not for the public. These are the gaps that matter most, and what would close them.", gap), page("What we learned", "Where the same design fits, and what this exercise showed.", use)]) + "</body></html>"

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    src, raw = Path(tmp) / "case.html", Path(tmp) / "raw.pdf"; src.write_text(html, encoding="utf-8")
    subprocess.run([CHROME, "--headless", f"--user-data-dir={tmp}/profile", "--no-pdf-header-footer", "--virtual-time-budget=8000", f"--print-to-pdf={raw}", src.as_uri()], check=True, capture_output=True, timeout=120)
    doc = pymupdf.open(stream=raw.read_bytes(), filetype="pdf")
for n, p in enumerate(doc, 1):
    if n > 1: p.insert_textbox(pymupdf.Rect(0, p.rect.height - 26, p.rect.width, p.rect.height - 10), str(n), fontsize=9, align=1, color=(.29, .34, .45))
doc.set_metadata({"title": "Indigo Assist case study", "subject": "One customer's journey, with flow charts and edge cases"})
doc.save(OUT, garbage=4, deflate=True)
print(len(doc), "pages;", len(allc), "cases:", count)
