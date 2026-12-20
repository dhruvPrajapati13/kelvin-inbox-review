"""Replay Kelvin's inbox locally. No mail transport or external services."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
IST = timezone(timedelta(hours=5, minutes=30))
REFERENCE = re.compile(r"\bsr(?:\s*-\s*|\s+)?(\d+)\b", re.I)
LONG_NUMBER = re.compile(r"\+?\d(?:[ -]?\d){9,}")
PRIVATE = re.compile(r"\baadha+r\b|\baadhar\b|\bpan card\b|(?<!\d)\d{4}[ -]?\d{4}[ -]?\d{4}(?!\d)", re.I)

# Match the entire request. A new instruction after a status question should
# fall through to a person, even if there is a perfectly good ticket match.
STATUS_SUBJECT = re.compile(
    r"(?:status(?: of my service request| update needed| please)?|service request(?: status)?"
    r"|technician (?:visit|kab aayega)|when will my service happen|service date"
    r"|where is my technician|ticket|visit|ref)(?: ref)?"
)
STATUS_BODY = re.compile(
    r"(?:(?:hi|hello|bhaiya) )?"
    r"(?:(?:mera (?:fridge|ac|washing machine) repair ka )?(?:my service |ticket )?ref (?:hai |again )?)?"
    r"(?:please )?"
    r"(?:"
    r"(?:(?:can|could) you (?:share|tell me) )?(?:the )?(?:status(?: of ref)?|any update)"
    r"|(?:can you tell me )?when (?:is (?:the visit|ref(?: scheduled)?)|ref is scheduled)"
    r"|confirm the date|is it (?:confirmed for )?tomorrow(?: or not)?"
    r"|when will (?:the |my )?technician (?:come|arrive)(?: for ref)?"
    r"|(?:technician )?kab (?:aayega|hoga)"
    r")"
    r"(?: please(?: batao)?| thanks| i need to take leave from work| kal se wait kar rahe hain)?"
)


def local_time(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("Timestamps must specify a time zone")
    return stamp.astimezone(IST)


def normalized(text):
    text = REFERENCE.sub(" ref ", text.lower())
    return " ".join(re.sub(r"[.,!?:-]", " ", text).split())


def schedule(ticket):
    """Return a date only for a complete, ordered, valid visit window."""
    try:
        start, end = ticket["slot"].split("-")
        for clock in (start, end):
            if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", clock):
                return None
        if start < end:
            return date.fromisoformat(ticket["visit_date"])
    except (AttributeError, KeyError, TypeError, ValueError):
        pass
    return None


def decide(message, text, refs, ticket, received, exported, private):
    """Return queue, owner/topic, evidence, next step and optional draft."""
    if re.search(r"\b(burn\w*|smok\w*|fire|spark\w*|shock|gas leak|unsafe|safe to use)\b", text):
        return ("Urgent", "Product safety", "Potential appliance hazard.",
                "Alert the safety lead immediately. Use the approved incident procedure.", None)
    if private:
        return ("Review", "Restricted documents", "Possible identity document. Message hidden.",
                "Use the restricted warranty workflow. Check the original securely before responding.", None)
    if re.search(r"\b(rude|cash|behaviour|harass\w*|misconduct)\b", text):
        return ("Urgent", "Conduct complaint", "Possible staff misconduct or disputed charge.",
                "Escalate to a supervisor for investigation, even if the ticket is closed.", None)
    if re.search(r"\b(consumer forum|leaking|third visit|legal action)\b", text):
        return ("Urgent", "Service escalation", "Repeat fault or formal complaint.",
                "Ask a service lead to check repair history and arrange personal follow-up.", None)
    if re.search(r"\bcancel\w*\b", text):
        return ("Review", "Cancellation", "The customer wants to change a booking.",
                "Verify the requester and check live dispatch before making any change.", None)
    if re.search(r"\b(refund\w*|money back)\b", text):
        return ("Review", "Refunds", "The service export has no refund ledger.",
                "Verify the order and check the returns and payment systems.", None)
    if "invoice" in text and "payment" in text:
        return ("Review", "Accounts payable", "Possible supplier invoice.",
                "Route to accounts for vendor and invoice checks.", None)
    if "partnership" in text or "support platform" in text:
        return ("Review", "Sales outreach", "Possible sales pitch.",
                "Move to the vendor inbox after review.", None)
    if "installation" in text:
        return ("Review", "New installation", "Booking policy is unavailable.",
                "Check installation eligibility and the approved booking process.", None)
    if len(refs) != 1 or any(len(number) != 5 for number in refs):
        return ("Review", "Check reference", "Expected one distinct five-digit SR number.",
                "Verify the complete reference. Never infer missing digits.", None)
    if ticket is None:
        return ("Review", "Missing ticket", "No unique exact match in this export.",
                "Check the live system and requester details before replying.", None)
    if received < exported or received.date() != exported.date():
        return ("Review", "Refresh data", "Ticket snapshot is outside the replay day.",
                "Look up the current record.", None)

    status = ticket["status"]
    day = schedule(ticket)
    if status == "scheduled" and day == received.date():
        return ("Review", "Dispatch", "Same-day booking. The schedule cannot establish arrival.",
                "Check with dispatch now and coordinate one update after verifying the thread.", None)
    subject = re.sub(r"^(?:re:\s*)+", "", message["subject"].lower())
    if not (REFERENCE.search(message["body"]) and STATUS_SUBJECT.fullmatch(normalized(subject)) and
            STATUS_BODY.fullmatch(normalized(message["body"]))):
        return ("Review", "General support", "Request outside the routine status patterns.",
                "Read the original and determine the right response.", None)

    ref = ticket["ticket"]
    hinglish = "kab " in text
    stamp = exported.strftime("%d %b %Y, %H:%M IST")
    if status == "scheduled" and day and day > received.date():
        if "tomorrow" in text and day != received.date() + timedelta(days=1):
            return ("Review", "Date mismatch", "The requested day differs from the schedule.",
                    "Verify the date with dispatch before answering.", None)
        when = f"{day:%d %b %Y}, {ticket['slot']} IST"
        draft = (f"Namaste, {stamp} ke record ke mutabik, {ref} ki visit {when} ke liye scheduled hai."
                 if hinglish else
                 f"Hello, as of {stamp}, your service visit for {ref} was scheduled for {when}.")
        reason = "A future visit and complete time window are on file."
    elif status in ("unassigned", "awaiting_part") and not ticket.get("visit_date") and not ticket.get("slot"):
        if status == "unassigned":
            draft = (f"Namaste, {stamp} ke record ke mutabik, {ref} ke liye technician assign nahi hua tha. Visit ka time tay nahi tha."
                     if hinglish else
                     f"Hello, as of {stamp}, no technician or visit time had been assigned to {ref}.")
        else:
            draft = f"Hello, as of {stamp}, we were waiting for a part for {ref}. No visit date was listed."
        reason = "The ticket has a status but no visit date."
    else:
        return ("Review", "Check status", "Unsupported status or unreliable visit details.",
                "Verify the live ticket and appointment window.", None)
    return ("Drafts", "Service status", reason,
            "Verify the sender, live ticket and wording before replying in your mail system.", draft)


def replay(data):
    source = data["open_tickets_export"]
    exported = local_time(source["exported_at"])
    tickets = defaultdict(list)
    fields = ("ticket", "product", "status", "visit_date", "slot")
    for ticket in source["tickets"]:
        tickets[ticket["ticket"]].append({key: ticket.get(key) for key in fields})

    rows, groups = [], defaultdict(list)
    seen = set()
    for message in sorted(data["inbox"], key=lambda item: local_time(item["received"])):
        mid = message["id"]
        if mid in seen:
            raise ValueError(f"Repeated message ID {mid}")
        seen.add(mid)
        received = local_time(message["received"])
        text = (message["subject"] + "\n" + message["body"]).lower()
        refs = set(REFERENCE.findall(text))
        number = next(iter(refs)) if len(refs) == 1 else None
        ref = "SR-" + number if number and len(number) <= 5 else None
        matches = tickets.get(ref, [])
        ticket = matches[0] if len(matches) == 1 else None
        private = bool(PRIVATE.search(text))
        queue, topic, reason, action, draft = decide(
            message, text, refs, ticket, received, exported, private)
        row = dict(id=mid, received=received.isoformat(), queue=queue, topic=topic,
                   subject="Sensitive message" if private else LONG_NUMBER.sub("[hidden]", message["subject"]),
                   body="Open the original in the restricted inbox." if private else LONG_NUMBER.sub("[hidden]", message["body"]),
                   reference=ref, ticket=ticket, reason=reason, action=action, draft=draft, related=[])
        rows.append(row)
        # A message naming multiple tickets should block a routine draft
        # on each of them, without exposing an ambiguous ticket match.
        for number in sorted(refs):
            key = "SR-" + number
            if len(number) == 5 and len(tickets.get(key, [])) == 1:
                groups[key].append(row)

    # Batch review only. A shared reference suggests context, never identity.
    for group in groups.values():
        if len(group) < 2:
            continue
        latest = group[-1]
        simple = all(r["queue"] == "Drafts" or r["topic"] == "Dispatch" for r in group)
        for row in group:
            row["related"].extend(other["id"] for other in group
                                  if other is not row and other["id"] not in row["related"])
            if simple and row is not latest:
                row.update(queue="Related", topic="Earlier request", draft=None,
                           reason=f"A later message ({latest['id']}) mentions this ticket.",
                           action="Check sender and thread before combining replies. Keep this message open until verified.")
            elif not simple and row["queue"] == "Drafts":
                row.update(queue="Review", topic="Mixed requests", draft=None,
                           reason="Other requests mention this ticket.",
                           action="Resolve the other issues and verify the thread before drafting.")
    return {"exported_at": exported.isoformat(), "counts": dict(Counter(r["queue"] for r in rows)),
            "messages": rows}


def main():
    report = replay(json.loads((ROOT / "client-inbox.json").read_text(encoding="utf-8")))
    output = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    (ROOT / "results.json").write_text(output, encoding="utf-8")
    template = (ROOT / "review.html").read_text(encoding="utf-8")
    page = template.replace("/*REPORT*/", output.replace("<", r"\u003c"))
    (ROOT / "index.html").write_text(page, encoding="utf-8")
    print(f"{len(report['messages'])} messages | " + " | ".join(f"{k} {n}" for k, n in report["counts"].items()))
    print("No emails sent. Results in results.json. Open", (ROOT / "index.html").as_uri())


if __name__ == "__main__":
    main()
