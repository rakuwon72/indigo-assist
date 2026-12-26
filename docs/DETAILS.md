# Indigo Assist: technical details

The short story is in the [README](../README.md). In brief: a chatbot for IndiGo passengers that answers policy questions with sources, and looks up, books, changes and cancels made-up bookings. Not affiliated with IndiGo.

## Run it
1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` and put your Anthropic API key in it. Or sign in with `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`
3. **First run on a new computer:** add the line `HF_HUB_OFFLINE=0` to `.env` so the search model (multilingual-e5-small, 471 MB) can download. Remove the line after the first start.
4. `python -m uvicorn app.server:app --host 127.0.0.1 --port 8000`
5. Open http://localhost:8000 for the chat and http://localhost:8000/console for the agent console.

Set `SPEND_CAP_USD=1` in `.env` to stop calling Claude after one dollar. Delete `runtime/` to reset all chats and bookings.

## How a message is handled
| Guide layer | File | What happens |
|---|---|---|
| 1 Ingestion | `app/ingest.py` | One chunk per policy section, with source link and conflict notes. Only changed files are re-indexed. Sections with instructions aimed at the bot are held back |
| 2 Index | `app/retrieval.py` | Meaning search and keyword search, merged by rank |
| 3 Understanding | `app/assistant.py`, `app/prompts.py` | Haiku 5.5 rewrites the message as standalone English questions and labels intent, language and safety flags |
| 4 Agentic retrieval | `app/retrieval.py` | The first search starts while the message is being understood. Grade the results with Haiku, reword and try again. At most 3 rounds or 6 seconds, and always a named reason for stopping |
| 5 Assembly | `app/retrieval.py` | At most 5 sections, shared across the parts of the question |
| 6 Answer | `app/assistant.py` | Haiku 5.5 with tools. Each sentence is checked before it is shown: cited sources must exist, and every INR or kg figure must appear in the evidence. One rewrite, then an honest refusal |
| 7 Memory | `app/store.py` | Recent turns, a running summary, verified bookings, the latest lookups and the open card |
| 8 Guardrails | `app/assistant.py`, `app/airline.py` | Human handover, card numbers removed, identity checks with a lockout, confirmation and a one-time code before every change |

The model cannot change a booking. It can only prepare a card. The change runs in `airline.apply()` after the customer presses Confirm or types it and then enters a one-time code. Anything that costs money also needs the payment page.

### Return and multi-city trips
- 2 to 4 flights in one request, searched together. Only flights that fit together are offered, and code adds up the trip total.
- One card, one code and one payment for the whole trip. All flights are booked, or none.
- Each flight gets its own PNR, so it can be changed or cancelled on its own. Real airlines often put a whole trip under one PNR.
- Each flight must leave at least 2 hours (4 if international) after the one before it lands. This gap is our choice, not an IndiGo rule.
- Return fares are one-way fares added up; the data has no return discount.

### One-time codes
- Needed for every booking change: book, change, cancel, check-in, extras, assistance and bag reports. Complaints and handovers need none.
- The code goes to the email and phone on the booking, or the ones typed for a new booking. Valid 10 minutes, one use, 5 tries per chat, 3 sends per request. `airline.apply()` refuses any change without an accepted code.
- **For now the code is always `000000` and nothing is really sent.** For real codes, set `FIXED_OTP=""` in `.env` and connect an email or SMS service in `airline.deliver()`. Without a service, nobody would receive the code.

To update a policy, edit a file in `knowledge_base/` and press "Update policy index" in the console.

## Tests
- `python -m unittest discover -s tests`: free, no key. Claude is replaced by a stand-in.
- `python eval/run_retrieval.py`: free. Search quality on 84 labelled questions; fails if it drops below the saved baseline.
- `python eval/edge_chats.py`: **costs money**, about $0.02. 29 tricky conversations to read by eye.
- `python eval/run_eval.py`: **uses your API key and costs money**. 69 conversations; stops at $1.00 across all runs.

### Results with Haiku 5.5, 25 Dec 2026
Measured before one-time codes, payment messages and trips were added. The full set has not been run again since.

| Set | Correct | Incomplete | Wrong |
|---|---|---|---|
| Main set, 69 conversations (used for tuning) | 59 | 6 | 4 |
| 45 other FAQs, first run before any fix aimed at them | 35 | not split | not split |
| 45 other FAQs, after fixes | 35 | 10 | 0 |

- Haiku also did the grading, so read `eval/results.json` and `eval/results_faqs.json` before quoting these. Scores move by a few between runs.
- Two of the four "wrong" are test mistakes: B04 (the date offer appears once, on the card, as intended) and A01 (the reply said "one flight", the check looked for "1"). The other two are E005 (Flying Solo, answered "no, unless") and E018 (BluChips for seats, not answered plainly).
- **Speed**, with 4 chats at once. First words still miss the BRD target.

| | Before | Now | BRD target |
|---|---|---|---|
| First words, median | 4.7 s | 2.7 s | none |
| First words, 95th percentile | 7.4 s | 4.2 s | 2 s |
| Policy answers, 95th percentile | 8.2 s | 4.0 s | 5 s |
| Live-data answers, 95th percentile | 8.0 s | 6.0 s | 8 s |

- What made it faster: answers are written without extended thinking (a rejected draft is still rewritten with it), and one policy search runs on the customer's own words while the message is being understood.
- A full run of the main set costs about $0.06.

## The guide
`docs/How Indigo Assist works.pdf` explains everything in simple English. To change it, edit the parts in `docs/source/` and run `python docs/source/build_guide.py` (needs Chrome and `pip install pymupdf`).

## The case study
`docs/Indigo Assist case study.pdf` follows one customer through a whole trip: a journey map, six flow charts, 85 edge cases with their status, and the gaps that remain. To change it, edit and run `python docs/source/build_case_study.py`.
`docs/How I built Indigo Assist.pdf` is the 4-page version, told step by step. To change it, edit and run `python docs/source/build_short_story.py`.

## The look
- Colours come from goindigo.in: indigo `#000099`, sky `#00aee5`, ink `#25304b`. The font is Poppins, loaded from Google Fonts; offline it falls back to a system font. No IndiGo logo or artwork is used.
- `app/static/stage.js` draws the dotted aircraft and the map. The coastline is an approximate hand-drawn one, land and sea only, with no country borders. The airports and routes are copied from the demo database, so update them there if the dataset changes.

## Not ready for the public
Fine for a supervised demo. Before any public launch it needs:
- IndiGo's permission to use its name and policy text, and its real flight, booking and payment systems.
- A sign-in for the console, which shows chats and bookings to anyone who opens it.
- Real one-time codes, sent by email or SMS. Today the code is always `000000`, and the five-try lockouts reset with a new chat.
- Limits on messages per person and on spending.
- Staff behind the handover. Today a handover, including one for a suicidal customer, only creates a case that nobody is watching.
- A privacy notice, consent, encryption and deletion rules. Chats are stored as plain text.
- Real servers, HTTPS, backups, monitoring, a load test, an independent security test and accuracy graded by people.

## Simplified or simulated
- Flights, bookings, payments, notifications and human agents. No agent is online; handovers become cases in the console.
- The console has no staff sign-in, so the app listens only on this computer.
- The clock is fixed at 25 Dec 2026, 12:00 IST, to match the dummy flights.
- Infants, groups over 9, name corrections and children flying alone go to a human.
- Not built: voice, WhatsApp, other languages, changing only some passengers on a booking.

## Assumptions to check
- If the new flight on a date change is cheaper, the difference is not refunded. IndiGo's pages did not say.
- After IndiGo cancels a flight, the customer can still rebook for free until the refund is paid.
- Adding a wheelchair or oxygen concentrator needs 48 hours' notice; later requests go to a human.

## Search choices, measured
| Method | Right section in top 12 | Right section first | Time |
|---|---|---|---|
| Meaning only | 96% | 63% | 22 ms |
| Keywords only | 85% | 48% | 1 ms |
| Both merged (used) | 95% | 66% | 21 ms |
| Both plus MiniLM reranker | 96% | 62% | 771 ms |

The reranker was dropped: slower, with no better first result. These are the customers' raw words, before Haiku rewrites them.

# The dataset

Real IndiGo policy content plus synthetic operational data. Not affiliated with IndiGo. Policies were read on 2026-12-25 and can change.

### Real and dummy
| Folder or file | Real or dummy | Contents |
|---|---|---|
| `knowledge_base/` | Real, reworded | 10 policy documents with source links, plus `99_source_conflicts.md` |
| `data/policy_*.csv` | Real | Change and cancellation fees, excess baggage, baggage allowance, other fees |
| `data/faqs.jsonl`, `data/kb_chunks.jsonl` | Real, reworded | 70 FAQs; the knowledge base split into 74 sections for retrieval |
| `sources/` | Real, original text | 69 page snapshots and 6 PDFs, listed in `source_index.csv` |
| `data/flights.csv` | **Dummy** | 1,848 flights, 20 Dec 2026 to 10 Jan 2027. Flight numbers, times, fares and statuses are invented |
| `data/customers, bookings, passengers, booking_addons, refunds, baggage_claims, loyalty_accounts` | **Dummy** | Invented people, `example.com` emails, unusable phone numbers |
| `data/intent_utterances.csv` | Written for this project | 255 example messages in English and Hinglish |
| `data/evaluation_set.jsonl` | Written for this project | 54 test questions with expected answers |
| `data/indigo_chatbot.db` | Both | SQLite copy of all CSV tables and the FAQs |

`airports.csv` uses real airports with approximate coordinates.

### Using it
- **Policy questions:** search `kb_chunks.jsonl` and show `source_urls`.
- **Flight, booking, refund and baggage questions:** query the database.
- **Fee questions:** look up `policy_change_cancel_fees` by `fare_type` and `fee_zone` (0 is domestic). Do not let the model do this from memory.
- **Current time:** treat it as `2026-12-25T12:00:00+05:30`. Flight statuses and refunds are built around that moment.

### Rules the bot should follow
1. Show booking details only after the PNR and the last name or email match.
2. Ask for confirmation before any cancellation or change.
3. Never ask for card numbers, CVV or a bank OTP. The app's own one-time code goes only in its code box.
4. Do not judge medical fitness to fly.
5. Say so when the answer is not in the data, and offer 0124-6173838.

### Assumptions in the dummy data
- One booking covers one flight. A return or multi-city trip is several bookings, paid for together.
- Customer refunds are (fare + taxes - cancellation fee) per person. Convenience fee and add-ons are not refunded.
- The cancellation fee is capped at the base fare plus fuel.
- When IndiGo cancels, the full amount paid is refunded.
- Taxes are a simplified formula, not real tax rates.

### Not included
- The November 2026 in-flight menu PDF (180 MB): https://www.goindigo.in/content/dam/s6web/in/en/assets/static-pages/add-on-services/food-menu/6E_Menu_November_24-10-2026_Final_P_7681.pdf
- The 2026 DGCA refund rule itself. The 48-hour rule comes from IndiGo's own pages.
- The tariff sheet PDF is included, but its extracted text has misaligned rows. Do not use `sources/pdfs/text/indigo_tariff_sheet.txt` for fares.

### Rebuild
Needs the `sources/` folder, which is not shared. `python scripts/build_dataset.py`, then `python scripts/validate_dataset.py`. No packages needed.

The submission zip and the Git repository leave out `sources/`; the chatbot and its tests do not need it. `sources/` holds IndiGo's and others' copyrighted text. Keep it for private study and leave it out of any public repository.
