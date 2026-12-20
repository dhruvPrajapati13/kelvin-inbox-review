# Kelvin inbox review

Kelvin wants every email answered automatically by Monday. My recommendation is to start with a review queue. One ticket explains why.

Three emails ask about the technician for **SR-40112**. The last one arrived at 12:22, with 38 minutes left in the appointment window. The only record we have is a 7 am schedule. What would we tell the customer about where the technician is?

I'd ask dispatch to check. For simpler questions, like the date of a future appointment, the queue prepares a draft for an agent to verify. Nothing gets sent and no ticket is changed.

[Client note](CLIENT_NOTE.md) · [All 24 decisions](results.json) · [27-second walkthrough using browser captures](walkthrough.mp4)

![Kelvin review queue with the microwave safety report selected and the review actions visible](preview.png)

## Run it

From the project folder, with Python 3.10 or newer, run

```sh
python3 run.py
```

Open **index.html** in a browser using the printed file link. The generated page also works offline as supplied. No server, packages, model, API keys or network access are needed. Running again replaces `index.html` and `results.json` using the supplied fictional `client-inbox.json` and the `review.html` template.

## What happened to the 24 emails

| Queue | Emails | What an agent does |
| --- | ---: | --- |
| Urgent | 3 | Start with the microwave hazard, then investigate repeat repair and conduct complaints. |
| Needs review | 10 | Check dispatch, refunds, documents, ticket references, cancellation and other requests manually. |
| Drafts | 8 | Check six future appointments and two status-only updates against the live system. |
| Related | 3 | Compare earlier requests with later messages before combining any replies. |

Every row in `results.json` has a reason, next step, related message IDs and a draft or null. Times are in IST. This is a replay of **11 December 2026** using the 07:00 export and message timestamps, independent of today's date. The two closed tickets in the “open” export both have complaints. Neither qualifies for a status reply.

## Try a review

1. Open **m11**. The product safety case comes first. Select **Escalate** and add a note. This records a decision locally. An agent still needs to contact the safety lead.
2. Select **Drafts** and open **m05**. Compare the reply with the ticket, change the wording and select **Needs correction**. In **m22**, follow the link to **m12** to see why there's only one proposed reply.
3. Switch to **All messages** and search for **SR-40112**. Three emails mention the same visit. The last was received at 12:22 during the booked window. A morning schedule can't tell the customer when the technician will arrive.
4. Choose **Export review** before reloading. It saves a local JSON file with all decisions, notes and edited drafts keyed by message ID. Compare it with `results.json` for the original suggestions. There is no shared state or automatic learning.

Use the arrows beside search to sort by priority, time or pending reviews. Press `/` to search, `J` or `K` to move between messages, and `?` to see all shortcuts. On a phone, open the menu to change queues and tap **Inbox** to return from a message.

## Why use rules for the first version?

For the eight drafts in this sample, the facts needed for a reply are already in the ticket export. A template makes it easy to check exactly where a date or time came from. I'd want to see which real requests the rules miss before adding a model.

[run.py](run.py) checks for hazards, complaints, sensitive content and requests outside service status. It normalizes references like `sr 40133`, requires one distinct five-digit SR number and looks for exactly one ticket. It never completes the short reference in m14 or substitutes another ticket for m21.

Only narrow English and Hinglish status patterns qualify for templates. Dates and slots come directly from the export. Same-day visits go to dispatch. Missing evidence, unsupported phrasing or conflicting information goes to a person. Repeated references are linked across this batch. Earlier routine requests stay visible and mixed cases suppress routine drafts. Verify sender and thread before acting, since neither identifier is provided.

The rules can miss unusual hazard descriptions and overflag keywords. The report hides the sample identity document message and masks the callback number. This is limited pattern matching. The original sample is fictional and unchanged. Never publish a real inbox, generated page or review export with customer data.

## Check it

```sh
python3 -m unittest -v
```

The tests check coverage, ticket dates, incomplete and duplicate references, sensitive data, mixed requests, and repeat messages in reversed input order. They exercise changed inputs as well as the sample. These checks don't measure performance on unseen mail.

## At 1,800 emails a week

The local rules incur **$0 in model fees**. For a pilot on an existing workstation I'd budget $0 in additional hosting. A small private worker could be budgeted at roughly $10–30/month as a planning assumption, excluding integration, monitoring and support.

If this day's mix repeated, about 600 emails per week would get drafts. At 30 seconds per draft check and 60 seconds to triage each of the other 1,200 emails, that's **25 staff-hours/week** across three agents, before investigations and follow-up. At an illustrative ₹400/hour, review costs ₹10,000/week. Actual savings need a timed comparison with current handling.

## What I'd change next

I'd connect the queue to live tickets and verified sender and thread details, with read-only access. Then I'd run it alongside the team's normal inbox for a week. My first question would be whether it missed anything urgent. After that, I'd compare how often agents corrected a draft and how long each reply took.
