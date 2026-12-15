# Follow-up Email Drafter

A small, runnable operations tool for Bassam Zafar (Operations Executive, BS AI).
It reads a CSV of pending follow-ups and generates polite, ready-to-review
email drafts for the items that are overdue or due soon.
It is stdlib-only and has no external dependencies.

**It never sends email.** It only drafts, so every message can be reviewed
and edited before it goes out — the same review-first habit used for
operations follow-ups and vendor coordination.

## What it does

- Reads `followups.csv`: contact, company, topic, last contact date, due date, status, notes
  (notes are internal only and are never copied into a draft)
- Classifies each row as **overdue**, **due soon** (within 3 days by default),
  **upcoming**, or **closed**
- Skips closed rows, rows not due yet, rows with a missing or invalid email
  address, and rows excluded by a filter — and lists each skipped row with
  its reason in a "Skipped" section
- Generates a subject line and a short, polite follow-up body for each draft,
  referencing the topic and last contact date (never the internal notes)
- Shows how late or how close each item is ("Overdue by 3 days", "Due in 2 days")
- Puts the most urgent drafts first (earliest due date at the top)
- Optionally switches to firmer "second follow-up" wording for items that
  are badly overdue
- Prints drafts to the terminal and, with `--output`, saves them as Markdown;
  with `--eml-dir`, also saves each one as an unsent `.eml` draft

## How to run

Requires Python 3.10+ only — no external packages to install.

```bash
python3 follow_up.py --as-of 2027-01-16 --output drafts.md
```

Options:

- `--input followups.csv` — a different CSV file
- `--output drafts.md` — also write drafts to a Markdown file
- `--eml-dir drafts/` — also write one `.eml` file per draft (see below)
- `--as-of YYYY-MM-DD` — reference date (defaults to today)
- `--due-within 3` — how many days ahead counts as "due soon"
- `--sender "Your Name"` — name to sign drafts with. Falls back to the
  `FOLLOWUP_SENDER` environment variable, then to "Bassam Zafar"
- `--escalate-after 7` — once a row is this many days overdue, use firmer
  "Second follow-up" wording (off by default)
- `--template templates/friendly.txt` — use your own wording (see below)
- `--only overdue` or `--only due-soon` — draft just one category
- `--company "Northwind Traders"` — draft only rows for one company
  (case-insensitive)

### Opening drafts in your mail client

`--eml-dir DIR` writes `draft-<id>.eml` files marked `X-Unsent: 1`.
Outlook and Thunderbird open these as editable drafts, so you can review
and send them from your normal mailbox. The tool itself still never sends
anything.

### Custom templates

A template is a text file. The first line must be `Subject: ...`, then a
blank line, then the body. Placeholders use `$name` or `${name}` (write
`$$` for a literal dollar sign):

`$first_name`, `$contact_name`, `$company`, `$topic`, `$last_contact_date`,
`$due_date`, `$category` (`overdue`, `due-soon` or `escalated`), `$days`,
`$days_text` (e.g. "overdue by 3 days"), `$sender`

Internal `notes` are deliberately **not** available, and an unknown
placeholder is reported as an error before any draft is made. See
[templates/friendly.txt](templates/friendly.txt) for an example:

```bash
python3 follow_up.py --template templates/friendly.txt --sender "Your Name"
```

## Sample data

`followups.csv` includes 5 sample rows covering every case as of
2027-01-16: one overdue, one due soon, one upcoming, one already
closed, and one with no email address. The dates are fixed, so use
`--as-of 2027-01-16` to reproduce that mix on a later date.

## Sample output

```
# Follow-up drafts — as of 2027-01-16

1 overdue, 1 due soon, 3 skipped (see Skipped below).

## Draft 1 (overdue)

_Overdue by 3 days_

To: ayesha@example.com
Subject: Follow-up: Delivery schedule confirmation — Northwind Traders

Hi Ayesha,

I hope you are well. I am following up on Delivery schedule confirmation,
which we last discussed on 2027-01-04.
I wanted to check whether there is an update, or anything you need from
my side to move it forward.
...
## Skipped

- Row 3: not due yet
- Row 4: already closed
- Row 5: no email address — draft not made

Summary: 1 overdue, 1 due soon, 3 skipped.
```

## Test result

Tested with (sample dates refreshed 2026-12-15):

```bash
python3 follow_up.py --as-of 2027-01-16 --output drafts.md
```

Exit code 0. Output: 1 overdue draft, 1 due-soon draft, 3 skipped
(1 closed, 1 not due yet, 1 no email address), and `drafts.md` written
with 2 drafts.

## Skills used

Python (standard library only), CSV handling, CLI design — all within
the resume's stated skills. No external services, no claimed expertise
beyond that.

## Tests

Runtime is standard-library only; pytest is needed only to run the tests:

```bash
pip install -r requirements.txt
python -m pytest -q
```

GitHub Actions runs the tests on Python 3.10–3.13 for every push to `main`
and every pull request (see `.github/workflows/tests.yml`).

## License

MIT — see [LICENSE](LICENSE).
