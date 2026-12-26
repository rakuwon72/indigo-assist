"""Prints the short first-person story of building Indigo Assist (4 pages) as a PDF with Chrome."""
import subprocess, tempfile
from pathlib import Path
import pymupdf
HERE = Path(__file__).parent
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
OUT = HERE.parent / "How I built Indigo Assist.pdf"

flow = lambda *boxes: '<div class="flow">' + "<b>→</b>".join(f'<span class="{k}">{t}</span>' for k, t in boxes) + "</div>"
step = lambda n, title, body, asha, extra="": f'<div class="step"><i>{n}</i><div><h2>{title}</h2>{body}{extra}<p class="asha"><b>For Asha:</b> {asha}</p></div></div>'

p1 = '''<header><h1>How I built Indigo Assist</h1><p>A chatbot for IndiGo passengers, built one step at a time</p></header>
<p>My assignment was to build a chatbot for an airline. I wanted one that answers questions with real rules, and can also book, change and cancel a flight without making costly mistakes.</p>
<p>To explain it, I will follow one invented customer. <b>Asha</b> wants to fly from Delhi to Goa for New Year and come back. She writes in a mix of Hindi and English, she worries about hidden charges, and later her plans go wrong. At each step I will say what I built and what it changes for her.</p>''' + \
step(1, "I gave it something true to read", "<p>A chatbot is only as good as what it knows. I collected IndiGo’s public pages on baggage, fees, refunds and check-in, and rewrote them as 10 policy documents with links to the source. I split these into 74 short sections, so the bot can pick out one rule instead of a whole page.</p><p>I could not use real bookings, so I made dummy ones: 1,848 flights with invented passengers, fares and delays.</p>",
     "the rules are IndiGo’s, as published when I read them. The flights are made up.") + \
step(2, "I taught it to find the right rule", "<p>People do not use the words in the policy. Asha may ask about a “phone charger battery” when the rule says “power bank”. So I search in two ways and merge the results: by <b>meaning</b>, using a small language model that runs on my computer, and by <b>exact words</b>, which is better for codes and names.</p><p>On 84 test questions, the right section was in the top 12 results 95% of the time. I also tried an extra re-sorting model, but it was over 30 times slower and no better at putting the right section first, so I left it out.</p>",
     "she can ask in her own words, in English, Hindi or Hinglish.")

p2 = step(3, "I made it think, search and check", "<p>I used Claude Haiku 5.5 as the brain, because it is fast and cheap. But I did not simply pass it the question. Each message goes through these stages:</p>",
     "she gets an answer with its source, or an honest “I don’t have reliable information”. She should not get a confident guess.",
     flow(("ai", "Understand the question"), ("", "Search the rules"), ("ai", "Good enough? If not, search again"), ("ai", "Write the answer"), ("", "Check every sentence"), ("good", "Show it")) +
     "<p>This is called <b>agentic RAG</b>: the bot looks things up before it answers, judges what it found, and tries again up to three times. In the last check, my code confirms that each source exists and that every rupee or kilogram figure appears in the evidence. If the answer fails twice, she never sees it.</p>") + \
step(4, "I let it act, but never alone", "<p>An AI that can cancel flights by mistake is dangerous. So I set one rule: <b>Claude proposes, code decides.</b> Claude can prepare a card with the details and the price. Only my code can change the booking, and only after these steps:</p>",
     "she sees the full price before she agrees. If she stops at any point before the end, nothing is booked.",
     flow(("ai", "Card with full price"), ("user", "Asha presses Confirm"), ("user", "Enters a one-time code"), ("user", "Pays, if money is due"), ("good", "Code saves the booking")) +
     "<p>To see or change an existing booking, she must first give the PNR and her last name or email. If she wants to cancel, the bot makes one honest offer to move the date instead, and then respects her answer.</p>") + \
step(5, "I made it handle a whole trip", "<p>At first it booked one flight at a time. Real trips have a way back, so I added return and multi-city trips of up to four flights. The bot offers only flights that fit together, and my code adds up the total. Either all the flights are booked or none are.</p>",
     "Delhi to Goa and back takes one request, one card, one code and one payment.")

p3 = step(6, "I made it quick and pleasant to use", "<p>The first version felt slow. I started the search while the message was still being understood, and let the bot write its first draft without a long thinking stage. The usual wait for the first words fell from <b>4.7 to 2.7 seconds</b>.</p><p>Then I designed the page in IndiGo’s blue, with an aeroplane made of dots that turns into a map of India. It works on a phone too.</p>",
     "less waiting, and clear cards and tickets instead of long text.") + \
step(7, "I tried to break it", "<p>I listed 85 things that could go wrong on Asha’s trip and checked how the bot copes with each one. Three examples:</p>" +
     '''<table><tr><th>What goes wrong</th><th>What the bot does</th></tr>
<tr><td>Someone else takes the last seat while she is paying</td><td>It checks the seats and price again before saving. If the seat has gone, nothing is booked and nothing is charged.</td></tr>
<tr><td>Her internet drops just after she cancels</td><td>It remembers the result and tells her what was done. Nothing is done twice.</td></tr>
<tr><td>IndiGo cancels her flight</td><td>It offers a free move or a full refund, and the choice is hers. She can ask for a person at any time.</td></tr></table>''' +
     "<p>This work found real mistakes. After a dropped connection, the bot used to say “nothing has changed” when the flight was already cancelled. It also let her move her first flight to after her return, with no warning. I fixed both and added tests for them.</p>",
     "when something breaks, she is told what really happened to her booking.")

p4 = '''<h1 class="h">Where it stands today</h1>
<div class="score"><div><b>62 of 62</b>automatic tests pass</div><div><b>59 of 69</b>test chats fully correct; 6 incomplete, 4 marked wrong</div><div><b>67 of 85</b>edge cases handled; 11 partly, 7 not yet</div></div>
<p class="small">The 69 chats were graded by Claude, not by people, and were run before I added one-time codes and trips. I have not repeated the full run since.</p>
<h2>What it cannot do yet</h2>
<p>It is ready for a supervised demo, but not for the public. The main gaps are:</p>
<ul><li><b>The one-time code is always 000000.</b> No real email or SMS is sent.</li><li><b>Payments, flights and human agents are simulated.</b> A handover creates a case, but nobody is waiting to read it.</li><li><b>There is no limit on messages per person,</b> and I have not tested it with many users at once.</li><li><b>Chats cannot be deleted by the customer,</b> and there is no privacy notice.</li><li><b>It does not send alerts.</b> Asha has to ask to learn that her flight is cancelled.</li></ul>
<h2>What I learned</h2>
<ul><li><b>Good data comes before a clever model.</b> If the rule is missing or unclear, no AI can answer well.</li><li><b>Let AI handle language, and let code handle money.</b> Prices, seats and permissions should never depend on a guess.</li><li><b>“I don’t know” is a good answer.</b> A wrong baggage rule costs a customer more than no answer.</li><li><b>Think like the customer to find the bugs.</b> Both mistakes in step 7 came from asking “what if this happens to Asha?”</li></ul>
<div class="end"><b>In one line</b><p>Indigo Assist looks up the rule before it answers, shows the price before it acts, and says so when it does not know.</p></div>
<p class="small">Student project with made-up flights and bookings. Not run by IndiGo. The full version, with flow charts and all 85 edge cases, is in “Indigo Assist case study.pdf”.</p>'''

CSS = '''@page{size:A4;margin:16mm 18mm 17mm}*{box-sizing:border-box;-webkit-print-color-adjust:exact}body{margin:0;font:11.8pt/1.52 "Segoe UI","Nirmala UI",sans-serif;color:#25304b}h1,h2,header p,.score b{font-family:Poppins,"Segoe UI",sans-serif;font-weight:600}
section+section{break-before:page}p{margin:0 0 6pt}header{background:linear-gradient(110deg,#00005c,#000099 55%,#0a6fc8);color:#fff;border-radius:10pt;padding:17pt 20pt;margin-bottom:13pt}header h1{font-size:25pt;line-height:1.15;margin:0 0 3pt}header p{font-weight:500;font-size:11.5pt;margin:0}.h{color:#000099;font-size:20pt;margin:0 0 9pt}
h2{font-size:13.5pt;line-height:1.3;color:#000099;margin:0 0 4pt}h2:not(.step h2){margin-top:13pt}.step{display:grid;grid-template-columns:25pt 1fr;gap:11pt;margin-top:15pt;break-inside:avoid}section>.step:first-child{margin-top:0}.step>i{width:25pt;height:25pt;border-radius:50%;background:#000099;color:#fff;font:600 12pt/25pt Poppins,sans-serif;text-align:center}
.asha{background:#eaf6fd;border-radius:6pt;padding:6pt 10pt;margin:7pt 0 0}.asha b{color:#000099}.flow{display:flex;align-items:stretch;gap:4pt;margin:7pt 0 9pt}.flow>b{align-self:center;color:#4b5772}.flow span{flex:1;display:flex;align-items:center;justify-content:center;text-align:center;font-size:9.3pt;line-height:1.28;border:1.1pt solid #8fa3bd;border-radius:5pt;padding:6pt 4pt}.flow .ai{background:#000099;border-color:#000099;color:#fff}.flow .user{background:#d8f1fc;border-color:#00aee5}.flow .good{background:#dff5e7;border-color:#1d8a4b}
.key{font-size:9.5pt;color:#4b5772;margin:12pt 0 0 36pt}table{width:100%;border-collapse:collapse;margin:3pt 0 9pt;font-size:10.5pt}th{text-align:left;color:#000099;border-bottom:1.3pt solid #000099;padding:3pt 8pt 3pt 0}td{border-bottom:1px solid #d3dfe9;padding:6pt 8pt 6pt 0;vertical-align:top}td:first-child{width:38%}
.score{display:flex;gap:8pt;margin-bottom:8pt}.score div{flex:1;background:#eaf6fd;border-radius:8pt;padding:9pt 11pt;font-size:10pt;line-height:1.35}.score b{display:block;font-size:18pt;color:#000099}.small{font-size:9.5pt;color:#4b5772}ul{margin:0 0 6pt;padding-left:15pt}li{margin-bottom:4pt}.end{background:#000099;color:#fff;border-radius:8pt;padding:11pt 14pt;margin:13pt 0 10pt}.end p{margin:2pt 0 0;font-size:12pt}'''
key = '<p class="key">In the diagrams: dark blue is Claude, white is my code, light blue is Asha, green is the result.</p>'
html = f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>How I built Indigo Assist</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Poppins:wght@500;600&display=block"><style>{CSS}</style></head><body>' + "".join(f"<section>{p}</section>" for p in (p1, p2 + key, p3, p4)) + "</body></html>"
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    src, raw = Path(tmp) / "s.html", Path(tmp) / "raw.pdf"; src.write_text(html, encoding="utf-8")
    subprocess.run([CHROME, "--headless", f"--user-data-dir={tmp}/profile", "--no-pdf-header-footer", "--virtual-time-budget=8000", f"--print-to-pdf={raw}", src.as_uri()], check=True, capture_output=True, timeout=120)
    doc = pymupdf.open(stream=raw.read_bytes(), filetype="pdf")
for n, p in enumerate(doc, 1): p.insert_textbox(pymupdf.Rect(0, p.rect.height - 30, p.rect.width, p.rect.height - 12), str(n), fontsize=9, align=1, color=(.29, .34, .45))
doc.set_metadata({"title": "How I built Indigo Assist", "subject": "A short first-person case study"})
doc.save(OUT, garbage=4, deflate=True)
print(len(doc), "pages")
