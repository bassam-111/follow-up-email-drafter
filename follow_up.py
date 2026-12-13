#!/usr/bin/env python3
"""Follow-up Email Drafter — an operations helper.

Reads a CSV of pending follow-ups and generates polite, ready-to-send
email drafts for the ones that are overdue or due soon. It never sends
email: it only prints drafts and optionally writes them to files, so
the user can review and edit each one before sending.

Usage:
    python3 follow_up.py [--input followups.csv] [--output drafts.md]
                         [--eml-dir DIR] [--as-of YYYY-MM-DD]
                         [--due-within DAYS] [--sender NAME]
                         [--escalate-after DAYS] [--template FILE]
                         [--only overdue|due-soon] [--company NAME]

CSV columns (header row required):
    id, contact_name, contact_email, company, topic,
    last_contact_date, due_date, status, notes

Dates use ISO format (YYYY-MM-DD). Rows with status "done",
"completed" or "cancelled" are skipped. Rows without a valid email
address are reported and skipped instead of producing a broken draft.

The ``notes`` column is internal only: it is never copied into a draft
and is not available as a template placeholder.
"""

import argparse
import csv
import os
import re
import sys
from datetime import date, timedelta
from email.message import EmailMessage
from pathlib import Path
from string import Template

DEFAULT_SENDER = "Bassam Zafar"
SENDER_ENV_VAR = "FOLLOWUP_SENDER"
CLOSED_STATUSES = {"done", "completed", "cancelled"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TEMPLATE_FIELDS = (
    "first_name", "contact_name", "company", "topic", "last_contact_date",
    "due_date", "category", "days", "days_text", "sender",
)


def parse_date(text, field, row_id):
    """Parse an ISO date, raising a clear error for bad input."""
    try:
        return date.fromisoformat(text.strip())
    except (ValueError, AttributeError):
        raise ValueError(
            f"Row {row_id}: invalid {field} date {text!r} "
            "(expected YYYY-MM-DD)"
        ) from None


def load_followups(path):
    """Load follow-up rows from a CSV file."""
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        required = {
            "id", "contact_name", "contact_email", "company", "topic",
            "last_contact_date", "due_date", "status", "notes",
        }
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(
                f"Missing CSV columns: {', '.join(sorted(missing))}"
            )
        return list(reader)


def is_valid_email(address):
    """Return True if ``address`` looks like a usable email address."""
    return bool(EMAIL_RE.match(address or ""))


def classify(row, as_of, due_within):
    """Return 'overdue', 'due-soon', 'upcoming', or 'skip' for a row."""
    if (row.get("status") or "").strip().lower() in CLOSED_STATUSES:
        return "skip"
    due = parse_date(row["due_date"], "due_date", row["id"])
    if due < as_of:
        return "overdue"
    if due <= as_of + timedelta(days=due_within):
        return "due-soon"
    return "upcoming"


def days_text(due, as_of):
    """Describe how far ``due`` is from ``as_of``, e.g. 'overdue by 3 days'."""
    delta = (due - as_of).days
    if delta < 0:
        n = -delta
        return f"overdue by {n} day{'s' if n != 1 else ''}"
    if delta == 0:
        return "due today"
    return f"due in {delta} day{'s' if delta != 1 else ''}"


def load_template(path):
    """Read a template file and check it only uses known placeholders.

    The first line must be ``Subject: ...``; everything after the next
    line is the body. Placeholders use ``$name`` or ``${name}`` syntax.
    """
    text = Path(path).read_text(encoding="utf-8")
    first = text.partition("\n")[0]
    if not first.lower().startswith("subject:"):
        raise ValueError(
            f"Template {path}: first line must start with 'Subject:'"
        )
    template = Template(text)
    unknown = sorted(
        {
            m.group("named") or m.group("braced")
            for m in Template.pattern.finditer(text)
            if (m.group("named") or m.group("braced"))
        } - set(TEMPLATE_FIELDS)
    )
    if unknown:
        raise ValueError(
            f"Template {path}: unknown placeholder(s) {', '.join(unknown)}; "
            f"allowed: {', '.join(TEMPLATE_FIELDS)}"
        )
    return template


def is_escalated(row, category, as_of, escalate_after):
    """True if an overdue row is late enough to get the firmer wording."""
    if category != "overdue" or escalate_after is None:
        return False
    due = parse_date(row["due_date"], "due_date", row.get("id"))
    return (as_of - due).days >= escalate_after


def draft_email(row, category, as_of, sender=DEFAULT_SENDER,
                escalate_after=None, template=None):
    """Build the To line, subject line and body for one follow-up row."""
    name = (row.get("contact_name") or "").strip()
    company = (row.get("company") or "").strip()
    topic = (row.get("topic") or "").strip()
    last = (row.get("last_contact_date") or "").strip()
    due = (row.get("due_date") or "").strip()
    # Validate dates so a malformed row fails clearly, not in a draft.
    parse_date(last, "last_contact_date", row.get("id"))
    due_date = parse_date(due, "due_date", row.get("id"))
    # row["notes"] is internal only and must never appear in a draft.

    first_name = name.split()[0] if name else "there"
    to_line = f"To: {(row.get('contact_email') or '').strip()}"
    escalated = is_escalated(row, category, as_of, escalate_after)

    if template is not None:
        n_days = abs((due_date - as_of).days)
        values = {
            "first_name": first_name, "contact_name": name,
            "company": company, "topic": topic,
            "last_contact_date": last, "due_date": due,
            "category": "escalated" if escalated else category,
            "days": str(n_days), "days_text": days_text(due_date, as_of),
            "sender": sender,
        }
        rendered = template.substitute(values).rstrip("\n")
        return f"{to_line}\n{rendered}"

    subject = f"Follow-up: {topic}" + (f" — {company}" if company else "")
    if escalated:
        late = (as_of - due_date).days
        subject = "Second follow-up: " + subject[len("Follow-up: "):]
        opener = (
            f"I am following up again on {topic}, which was due on {due} "
            f"and is now {late} days past that date."
        )
        ask = (
            "Could you share an update, or a new expected date, by the end "
            "of this week? If it would help, I am happy to set up a short "
            "call to resolve anything that is blocking it."
        )
    elif category == "overdue":
        opener = (
            f"I hope you are well. I am following up on {topic}, "
            f"which we last discussed on {last}."
        )
        ask = (
            "I wanted to check whether there is an update, or anything "
            "you need from my side to move it forward."
        )
    else:  # due-soon
        when = days_text(due_date, as_of).replace("due ", "", 1)
        opener = (
            f"I hope you are well. I am checking in ahead of {due} ({when}) "
            f"on {topic}, which we last discussed on {last}."
        )
        ask = (
            "Could you let me know if the current timeline still works, "
            "or if anything has changed on your side?"
        )

    lines = [
        to_line,
        f"Subject: {subject}",
        "",
        f"Hi {first_name},",
        "",
        opener,
        ask,
        "",
        "Thanks for your time, and please let me know a good time "
        "to reconnect if that helps.",
        "",
        "Best regards,",
        sender,
    ]
    return "\n".join(lines)


def to_eml(draft):
    """Convert a text draft (To/Subject/blank/body) into an unsent .eml."""
    to_line, subject_line, *rest = draft.split("\n")
    if rest and rest[0] == "":
        rest = rest[1:]
    msg = EmailMessage()
    msg["To"] = to_line.partition(":")[2].strip()
    msg["Subject"] = subject_line.partition(":")[2].strip()
    msg["X-Unsent"] = "1"  # mail clients open it as an editable draft
    msg.set_content("\n".join(rest) + "\n")
    return msg.as_bytes()


def safe_filename(row_id):
    """Make a row id safe to use in a file name."""
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(row_id)).strip("_") or "row"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--input", default="followups.csv",
                        help="Input CSV file (default: followups.csv)")
    parser.add_argument("--output", default=None,
                        help="Optional Markdown file to write drafts to")
    parser.add_argument("--eml-dir", default=None,
                        help="Optional folder to write one unsent .eml "
                             "file per draft into")
    parser.add_argument("--as-of", default=None,
                        help="Reference date YYYY-MM-DD (default: today)")
    parser.add_argument("--due-within", type=int, default=3,
                        help="Days ahead that count as due soon (default: 3)")
    parser.add_argument("--sender", default=None,
                        help="Name to sign drafts with (default: "
                             f"${SENDER_ENV_VAR} or {DEFAULT_SENDER!r})")
    parser.add_argument("--escalate-after", type=int, default=None,
                        help="Use firmer 'second follow-up' wording once a "
                             "row is this many days overdue (default: off)")
    parser.add_argument("--template", default=None,
                        help="Text file with a custom 'Subject:' line and "
                             "body using $placeholders")
    parser.add_argument("--only", choices=("overdue", "due-soon"),
                        default=None,
                        help="Only draft rows in this category")
    parser.add_argument("--company", default=None,
                        help="Only draft rows for this company "
                             "(case-insensitive exact match)")
    args = parser.parse_args(argv)

    try:
        as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
    except ValueError:
        parser.error(f"invalid --as-of date {args.as_of!r} (expected YYYY-MM-DD)")
    if args.due_within < 0:
        parser.error("--due-within must be 0 or more")
    if args.escalate_after is not None and args.escalate_after < 1:
        parser.error("--escalate-after must be 1 or more")
    sender = (args.sender or os.environ.get(SENDER_ENV_VAR)
              or DEFAULT_SENDER).strip() or DEFAULT_SENDER

    try:
        template = load_template(args.template) if args.template else None
        rows = load_followups(args.input)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    company_filter = (args.company or "").strip().lower() or None

    candidates = []
    skipped = []
    for row in rows:
        if not any((v or "").strip() for v in row.values()):
            continue  # skip blank lines
        try:
            category = classify(row, as_of, args.due_within)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        if category == "skip":
            skipped.append((row["id"], "already closed"))
            continue
        if category == "upcoming":
            skipped.append((row["id"], "not due yet"))
            continue
        if args.only and category != args.only:
            skipped.append((row["id"], f"excluded by --only {args.only}"))
            continue
        if company_filter and (row.get("company") or "").strip().lower() != company_filter:
            skipped.append((row["id"], f"excluded by --company {args.company}"))
            continue
        email = (row.get("contact_email") or "").strip()
        if not email:
            skipped.append((row["id"], "no email address — draft not made"))
            continue
        if not is_valid_email(email):
            skipped.append((row["id"],
                            f"invalid email address {email!r} — draft not made"))
            continue
        candidates.append((row, category))

    # Most urgent first: earliest due date at the top (stable for ties).
    candidates.sort(key=lambda item: parse_date(
        item[0]["due_date"], "due_date", item[0]["id"]))

    drafts = []
    for row, category in candidates:
        try:
            draft = draft_email(row, category, as_of, sender=sender,
                                escalate_after=args.escalate_after,
                                template=template)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        except KeyError as exc:  # defensive: template placeholder missing
            print(f"Error: template placeholder {exc} has no value",
                  file=sys.stderr)
            return 1
        due = parse_date(row["due_date"], "due_date", row["id"])
        label = category
        if is_escalated(row, category, as_of, args.escalate_after):
            label += ", escalated"
        drafts.append((row["id"], category, label,
                       days_text(due, as_of), draft))

    overdue = sum(1 for d in drafts if d[1] == "overdue")
    due_soon = len(drafts) - overdue

    output_lines = [
        f"# Follow-up drafts — as of {as_of.isoformat()}",
        "",
        f"{overdue} overdue, {due_soon} due soon, "
        f"{len(skipped)} skipped"
        + (" (see Skipped below)." if skipped else "."),
        "",
    ]
    for row_id, _category, label, when, draft in drafts:
        output_lines += [f"## Draft {row_id} ({label})", "",
                         f"_{when[0].upper() + when[1:]}_", "",
                         draft, "", "---", ""]

    if skipped:
        output_lines += ["## Skipped", ""]
        output_lines += [f"- Row {row_id}: {reason}" for row_id, reason in skipped]
        output_lines.append("")

    text = "\n".join(output_lines)
    print(text)

    try:
        if args.output:
            Path(args.output).write_text(text, encoding="utf-8")
            print(f"Wrote {len(drafts)} draft(s) to {args.output}")
        if args.eml_dir:
            out_dir = Path(args.eml_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            for row_id, _c, _l, _w, draft in drafts:
                (out_dir / f"draft-{safe_filename(row_id)}.eml").write_bytes(
                    to_eml(draft))
            print(f"Wrote {len(drafts)} .eml draft(s) to {args.eml_dir}")
    except OSError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Summary: {overdue} overdue, {due_soon} due soon, "
          f"{len(skipped)} skipped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
