# How I built Indigo Assist

**A chatbot for IndiGo passengers, built one step at a time.** Student project with made-up flights and bookings. Not run by IndiGo.

[This page as a PDF](<docs/How I built Indigo Assist.pdf>) · [Run it](#run-it) · [Full case study](<docs/Indigo Assist case study.pdf>) · [How the code works](<docs/How Indigo Assist works.pdf>) · [Technical details](docs/DETAILS.md)

My assignment was to build a chatbot for an airline. I wanted one that answers questions with real rules, and can also book, change and cancel a flight without making costly mistakes.

To explain it, I will follow one invented customer. **Asha** wants to fly from Delhi to Goa for New Year and come back. She writes in a mix of Hindi and English, she worries about hidden charges, and later her plans go wrong. At each step I will say what I built and what it changes for her.

## 1. I gave it something true to read

A chatbot is only as good as what it knows. I collected IndiGo's public pages on baggage, fees, refunds and check-in, and rewrote them as 10 policy documents with links to the source. I split these into 74 short sections, so the bot can pick out one rule instead of a whole page.

I could not use real bookings, so I made dummy ones: 1,848 flights with invented passengers, fares and delays.

> **For Asha:** the rules are IndiGo's, as published when I read them. The flights are made up.

## 2. I taught it to find the right rule

People do not use the words in the policy. Asha may ask about a "phone charger battery" when the rule says "power bank". So I search in two ways and merge the results: by **meaning**, using a small language model that runs on my computer, and by **exact words**, which is better for codes and names.

On 84 test questions, the right section was in the top 12 results 95% of the time. I also tried an extra re-sorting model, but it was over 30 times slower and no better at putting the right section first, so I left it out.

> **For Asha:** she can ask in her own words, in English, Hindi or Hinglish.

## 3. I made it think, search and check

I used Claude Haiku 5.5 as the brain, because it is fast and cheap. But I did not simply pass it the question. Each message goes through these stages:

```mermaid
flowchart LR
    A[Understand the question] --> B[Search the rules] --> C{Good enough?}
    C -- No, search again --> B
    C -- Yes --> D[Write the answer] --> E[Check every sentence] --> F([Show it])
    classDef ai fill:#000099,stroke:#000099,color:#fff
    classDef code fill:#fff,stroke:#8fa3bd,color:#25304b
    classDef good fill:#dff5e7,stroke:#1d8a4b,color:#25304b
    class A,C,D ai
    class B,E code
    class F good
```

This is called **agentic RAG**: the bot looks things up before it answers, judges what it found, and tries again up to three times. In the last check, my code confirms that each source exists and that every rupee or kilogram figure appears in the evidence. If the answer fails twice, she never sees it.

> **For Asha:** she gets an answer with its source, or an honest "I don't have reliable information". She should not get a confident guess.

## 4. I let it act, but never alone

An AI that can cancel flights by mistake is dangerous. So I set one rule: **Claude proposes, code decides.** Claude can prepare a card with the details and the price. Only my code can change the booking, and only after these steps:

```mermaid
flowchart LR
    A[Card with full price] --> B[Asha presses Confirm] --> C[Enters a one-time code] --> D[Pays, if money is due] --> E([Code saves the booking])
    classDef ai fill:#000099,stroke:#000099,color:#fff
    classDef user fill:#d8f1fc,stroke:#00aee5,color:#25304b
    classDef good fill:#dff5e7,stroke:#1d8a4b,color:#25304b
    class A ai
    class B,C,D user
    class E good
```

*In the diagrams: dark blue is Claude, white is my code, light blue is Asha, green is the result.*

To see or change an existing booking, she must first give the PNR and her last name or email. If she wants to cancel, the bot makes one honest offer to move the date instead, and then respects her answer.

> **For Asha:** she sees the full price before she agrees. If she stops at any point before the end, nothing is booked.

## 5. I made it handle a whole trip

At first it booked one flight at a time. Real trips have a way back, so I added return and multi-city trips of up to four flights. The bot offers only flights that fit together, and my code adds up the total. Either all the flights are booked or none are.

> **For Asha:** Delhi to Goa and back takes one request, one card, one code and one payment.

## 6. I made it quick and pleasant to use

The first version felt slow. I started the search while the message was still being understood, and let the bot write its first draft without a long thinking stage. The usual wait for the first words fell from **4.7 to 2.7 seconds**.

Then I designed the page in IndiGo's blue, with an aeroplane made of dots that turns into a map of India. It works on a phone too.

> **For Asha:** less waiting, and clear cards and tickets instead of long text.

## 7. I tried to break it

I listed 85 things that could go wrong on Asha's trip and checked how the bot copes with each one. Three examples:

| What goes wrong | What the bot does |
|---|---|
| Someone else takes the last seat while she is paying | It checks the seats and price again before saving. If the seat has gone, nothing is booked and nothing is charged. |
| Her internet drops just after she cancels | It remembers the result and tells her what was done. Nothing is done twice. |
| IndiGo cancels her flight | It offers a free move or a full refund, and the choice is hers. She can ask for a person at any time. |

This work found real mistakes. After a dropped connection, the bot used to say "nothing has changed" when the flight was already cancelled. It also let her move her first flight to after her return, with no warning. I fixed both and added tests for them.

> **For Asha:** when something breaks, she is told what really happened to her booking.

## Where it stands today

| Result | |
|---|---|
| **62 of 62** | automatic tests pass |
| **59 of 69** | test chats fully correct; 6 incomplete, 4 marked wrong |
| **67 of 85** | edge cases handled; 11 partly, 7 not yet |

The 69 chats were graded by Claude, not by people, and were run before I added one-time codes and trips. I have not repeated the full run since.

### What it cannot do yet

It is ready for a supervised demo, but not for the public. The main gaps are:

- **The one-time code is always `000000`.** No real email or SMS is sent.
- **Payments, flights and human agents are simulated.** A handover creates a case, but nobody is waiting to read it.
- **There is no limit on messages per person,** and I have not tested it with many users at once.
- **Chats cannot be deleted by the customer,** and there is no privacy notice.
- **It does not send alerts.** Asha has to ask to learn that her flight is cancelled.

### What I learned

- **Good data comes before a clever model.** If the rule is missing or unclear, no AI can answer well.
- **Let AI handle language, and let code handle money.** Prices, seats and permissions should never depend on a guess.
- **"I don't know" is a good answer.** A wrong baggage rule costs a customer more than no answer.
- **Think like the customer to find the bugs.** Both mistakes in step 7 came from asking "what if this happens to Asha?"

**In one line:** Indigo Assist looks up the rule before it answers, shows the price before it acts, and says so when it does not know.

## Run it

You need Python and an Anthropic API key. Chats use the key and cost a little money.

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` and put your key in it. Never share that file.
3. First run only: add the line `HF_HUB_OFFLINE=0` to `.env`, so the search model (471 MB) can download. Remove the line afterwards.
4. `python -m uvicorn app.server:app --host 127.0.0.1 --port 8000`
5. Open http://localhost:8000 for the chat, or http://localhost:8000/console for the agent console.

To run the free tests, which need no key: `python -m unittest discover -s tests`

Settings, test results, the dataset and known limits are in [docs/DETAILS.md](docs/DETAILS.md).
