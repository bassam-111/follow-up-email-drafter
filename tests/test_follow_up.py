import textwrap

import follow_up


def test_email_drafting_for_sample_follow_up(tmp_path, capsys):
    csv_path = tmp_path / "followups.csv"
    csv_path.write_text(
        textwrap.dedent(
            """\
            id,contact_name,contact_email,company,topic,last_contact_date,due_date,status,notes
            1,Ayesha Khan,ayesha@example.com,Northwind Traders,Delivery schedule confirmation,2026-10-15,2026-10-20,open,Waiting on final delivery slots
            """
        ),
        encoding="utf-8",
    )

    exit_code = follow_up.main(
        ["--input", str(csv_path), "--as-of", "2026-10-27"]
    )

    assert exit_code == 0
    stdout = capsys.readouterr().out
    assert "# Follow-up drafts — as of 2026-10-27" in stdout
    assert "## Draft 1 (overdue)" in stdout
    assert "To: ayesha@example.com" in stdout
    assert (
        "Subject: Follow-up: Delivery schedule confirmation — Northwind Traders"
        in stdout
    )
    assert "Summary: 1 overdue, 0 due soon, 0 skipped." in stdout


from datetime import date

HEADER = ("id,contact_name,contact_email,company,topic,"
          "last_contact_date,due_date,status,notes\n")


def _row(**overrides):
    row = {"id": "1", "contact_name": "Ayesha Khan",
           "contact_email": "ayesha@example.com", "company": "Northwind",
           "topic": "Delivery slots", "last_contact_date": "2026-10-15",
           "due_date": "2026-10-30", "status": "open", "notes": ""}
    row.update(overrides)
    return row


def test_classify_boundaries_and_closed_statuses():
    as_of = date(2026, 10, 27)
    assert follow_up.classify(_row(due_date="2026-10-26"), as_of, 3) == "overdue"
    assert follow_up.classify(_row(due_date="2026-10-27"), as_of, 3) == "due-soon"
    assert follow_up.classify(_row(due_date="2026-10-30"), as_of, 3) == "due-soon"
    assert follow_up.classify(_row(due_date="2026-10-31"), as_of, 3) == "upcoming"
    for status in ("done", "Completed", "cancelled"):
        assert follow_up.classify(
            _row(status=status, due_date="2026-10-01"), as_of, 3) == "skip"


def test_main_skips_closed_upcoming_and_no_email_and_writes_output(tmp_path, capsys):
    csv_path = tmp_path / "followups.csv"
    csv_path.write_text(
        HEADER
        + "1,Ayesha Khan,ayesha@example.com,Northwind,Slots,2026-10-15,2026-10-29,open,\n"
        + "2,Ben Lee,ben@example.com,Globex,Invoice,2026-10-15,2026-10-20,done,\n"
        + "3,Cid Ray,cid@example.com,Initech,Plan,2026-10-15,2026-12-01,open,\n"
        + "4,Dee Fox,,Umbrella,Quote,2026-10-15,2026-10-20,open,\n",
        encoding="utf-8")
    out_path = tmp_path / "drafts.md"
    assert follow_up.main(["--input", str(csv_path), "--as-of", "2026-10-27",
                           "--output", str(out_path)]) == 0
    stdout = capsys.readouterr().out
    assert "Summary: 0 overdue, 1 due soon, 3 skipped." in stdout
    assert "checking in ahead of 2026-10-29" in stdout
    written = out_path.read_text(encoding="utf-8")
    assert "## Draft 1 (due-soon)" in written
    assert "ben@example.com" not in written


def test_skip_reasons_are_listed_in_output(tmp_path, capsys):
    csv_path = tmp_path / "followups.csv"
    csv_path.write_text(
        HEADER
        + "2,Ben Lee,ben@example.com,Globex,Invoice,2026-10-15,2026-10-20,done,\n"
        + "3,Cid Ray,cid@example.com,Initech,Plan,2026-10-15,2026-12-01,open,\n"
        + "4,Dee Fox,,Umbrella,Quote,2026-10-15,2026-10-20,open,\n",
        encoding="utf-8")
    out_path = tmp_path / "drafts.md"
    assert follow_up.main(["--input", str(csv_path), "--as-of", "2026-10-27",
                           "--output", str(out_path)]) == 0
    stdout = capsys.readouterr().out
    written = out_path.read_text(encoding="utf-8")
    for text in (stdout, written):
        assert "## Skipped" in text
        assert "- Row 2: already closed" in text
        assert "- Row 3: not due yet" in text
        assert "- Row 4: no email address — draft not made" in text


def test_no_skipped_section_when_nothing_skipped(tmp_path, capsys):
    csv_path = tmp_path / "followups.csv"
    csv_path.write_text(
        HEADER
        + "1,Ayesha Khan,ayesha@example.com,Northwind,Slots,2026-10-15,2026-10-20,open,\n",
        encoding="utf-8")
    assert follow_up.main(["--input", str(csv_path), "--as-of", "2026-10-27"]) == 0
    assert "## Skipped" not in capsys.readouterr().out


def test_main_missing_columns_returns_error(tmp_path, capsys):
    csv_path = tmp_path / "bad.csv"
    csv_path.write_text("id,topic\n1,Slots\n", encoding="utf-8")
    assert follow_up.main(["--input", str(csv_path)]) == 1
    assert "Missing CSV columns" in capsys.readouterr().err


def test_internal_notes_never_appear_in_draft(tmp_path, capsys):
    secret = "INTERNAL-ONLY: client is difficult, do not mention pricing"
    row = _row(notes=secret)
    draft = follow_up.draft_email(row, "overdue", date(2026, 10, 27))
    assert secret not in draft
    assert "INTERNAL-ONLY" not in draft
    assert "Context:" not in draft

    csv_path = tmp_path / "followups.csv"
    csv_path.write_text(
        HEADER
        + "1,Ayesha Khan,ayesha@example.com,Northwind,Slots,"
          f"2026-10-15,2026-10-20,open,\"{secret}\"\n",
        encoding="utf-8")
    out_path = tmp_path / "drafts.md"
    assert follow_up.main(["--input", str(csv_path), "--as-of", "2026-10-27",
                           "--output", str(out_path)]) == 0
    assert secret not in capsys.readouterr().out
    assert secret not in out_path.read_text(encoding="utf-8")


def test_bad_as_of_and_negative_due_within_are_usage_errors():
    import pytest
    with pytest.raises(SystemExit):
        follow_up.main(["--as-of", "bogus"])
    with pytest.raises(SystemExit):
        follow_up.main(["--due-within", "-1"])


def test_malformed_row_date_is_error_not_traceback(tmp_path, capsys):
    csv_path = tmp_path / "bad.csv"
    csv_path.write_text(
        "id,contact_name,contact_email,company,topic,last_contact_date,due_date,status,notes\n"
        "1,Ben,ben@example.com,Globex,Invoice,not-a-date,2026-10-20,open,INTERNAL\n",
        encoding="utf-8")
    assert follow_up.main(["--input", str(csv_path), "--as-of", "2026-10-27"]) == 1
    assert "INTERNAL" not in capsys.readouterr().out


# --- sender name -----------------------------------------------------------

def _csv(tmp_path, *lines):
    path = tmp_path / "followups.csv"
    path.write_text(HEADER + "".join(line + "\n" for line in lines),
                    encoding="utf-8")
    return path


OVERDUE_ROW = ("1,Ayesha Khan,ayesha@example.com,Northwind,Slots,"
               "2026-10-15,2026-10-24,open,")


def test_sender_defaults_to_original_name():
    draft = follow_up.draft_email(_row(), "overdue", date(2026, 10, 31))
    assert draft.endswith("Best regards,\nBassam Zafar")


def test_sender_flag_and_env_var(tmp_path, capsys, monkeypatch):
    path = _csv(tmp_path, OVERDUE_ROW)
    monkeypatch.setenv("FOLLOWUP_SENDER", "Env Person")
    assert follow_up.main(["--input", str(path), "--as-of", "2026-10-27"]) == 0
    assert "Best regards,\nEnv Person" in capsys.readouterr().out
    assert follow_up.main(["--input", str(path), "--as-of", "2026-10-27",
                           "--sender", "Flag Person"]) == 0
    out = capsys.readouterr().out
    assert "Best regards,\nFlag Person" in out
    assert "Env Person" not in out


# --- day counts --------------------------------------------------------------

def test_days_text():
    as_of = date(2026, 10, 27)
    assert follow_up.days_text(date(2026, 10, 24), as_of) == "overdue by 3 days"
    assert follow_up.days_text(date(2026, 10, 26), as_of) == "overdue by 1 day"
    assert follow_up.days_text(date(2026, 10, 27), as_of) == "due today"
    assert follow_up.days_text(date(2026, 10, 29), as_of) == "due in 2 days"


def test_day_count_shown_in_output_and_due_soon_body(tmp_path, capsys):
    path = _csv(tmp_path, OVERDUE_ROW,
                "2,Ben Lee,ben@example.com,Globex,Invoice,2026-10-15,2026-10-28,open,")
    assert follow_up.main(["--input", str(path), "--as-of", "2026-10-27"]) == 0
    out = capsys.readouterr().out
    assert "_Overdue by 3 days_" in out
    assert "_Due in 1 day_" in out
    assert "checking in ahead of 2026-10-28 (in 1 day)" in out


# --- escalation --------------------------------------------------------------

def test_escalation_off_by_default_and_on_with_flag(tmp_path, capsys):
    path = _csv(tmp_path, OVERDUE_ROW)  # 3 days overdue on 2026-10-27
    assert follow_up.main(["--input", str(path), "--as-of", "2026-10-27"]) == 0
    assert "Second follow-up" not in capsys.readouterr().out

    assert follow_up.main(["--input", str(path), "--as-of", "2026-10-27",
                           "--escalate-after", "3"]) == 0
    out = capsys.readouterr().out
    assert "## Draft 1 (overdue, escalated)" in out
    assert "Subject: Second follow-up: Slots — Northwind" in out
    assert "is now 3 days past that date" in out


def test_escalation_threshold_not_reached(tmp_path, capsys):
    path = _csv(tmp_path, OVERDUE_ROW)
    assert follow_up.main(["--input", str(path), "--as-of", "2026-10-27",
                           "--escalate-after", "4"]) == 0
    assert "escalated" not in capsys.readouterr().out


def test_escalate_after_must_be_positive():
    import pytest
    with pytest.raises(SystemExit):
        follow_up.main(["--escalate-after", "0"])


# --- custom templates -------------------------------------------------------

def test_custom_template(tmp_path, capsys):
    tpl = tmp_path / "t.txt"
    tpl.write_text("Subject: Hey $first_name re $topic\n\n"
                   "$topic is $days_text (due $due_date).\n-- $sender\n",
                   encoding="utf-8")
    path = _csv(tmp_path, OVERDUE_ROW)
    assert follow_up.main(["--input", str(path), "--as-of", "2026-10-27",
                           "--template", str(tpl), "--sender", "Sam"]) == 0
    out = capsys.readouterr().out
    assert "To: ayesha@example.com\nSubject: Hey Ayesha re Slots" in out
    assert "Slots is overdue by 3 days (due 2026-10-24)." in out
    assert "-- Sam" in out


def test_template_cannot_use_notes_or_unknown_fields(tmp_path, capsys):
    tpl = tmp_path / "t.txt"
    tpl.write_text("Subject: x\n\n$notes $bogus\n", encoding="utf-8")
    path = _csv(tmp_path, OVERDUE_ROW)
    assert follow_up.main(["--input", str(path), "--template", str(tpl)]) == 1
    err = capsys.readouterr().err
    assert "unknown placeholder(s) bogus, notes" in err


def test_template_needs_subject_line(tmp_path, capsys):
    tpl = tmp_path / "t.txt"
    tpl.write_text("Hello $first_name\n", encoding="utf-8")
    path = _csv(tmp_path, OVERDUE_ROW)
    assert follow_up.main(["--input", str(path), "--template", str(tpl)]) == 1
    assert "must start with 'Subject:'" in capsys.readouterr().err


def test_bundled_example_template_is_valid():
    from pathlib import Path
    tpl = Path(follow_up.__file__).parent / "templates" / "friendly.txt"
    follow_up.load_template(tpl)


# --- .eml export -------------------------------------------------------------

def test_eml_export(tmp_path, capsys):
    from email import policy
    from email.parser import BytesParser
    path = _csv(tmp_path, OVERDUE_ROW)
    eml_dir = tmp_path / "eml"
    assert follow_up.main(["--input", str(path), "--as-of", "2026-10-27",
                           "--eml-dir", str(eml_dir)]) == 0
    files = list(eml_dir.glob("*.eml"))
    assert [f.name for f in files] == ["draft-1.eml"]
    msg = BytesParser(policy=policy.default).parsebytes(files[0].read_bytes())
    assert msg["To"] == "ayesha@example.com"
    assert msg["Subject"] == "Follow-up: Slots — Northwind"
    assert msg["X-Unsent"] == "1"
    body = msg.get_content()
    assert body.startswith("Hi Ayesha,")
    assert "To:" not in body


def test_safe_filename():
    assert follow_up.safe_filename("../a b") == "a_b"
    assert follow_up.safe_filename("///") == "row"


# --- filters -----------------------------------------------------------------

def test_only_and_company_filters(tmp_path, capsys):
    path = _csv(tmp_path, OVERDUE_ROW,
                "2,Ben Lee,ben@example.com,Globex,Invoice,2026-10-15,2026-10-28,open,",
                "3,Cid Ray,cid@example.com,Globex,Plan,2026-10-15,2026-10-20,open,")
    assert follow_up.main(["--input", str(path), "--as-of", "2026-10-27",
                           "--only", "overdue"]) == 0
    out = capsys.readouterr().out
    assert "- Row 2: excluded by --only overdue" in out
    assert "Summary: 2 overdue, 0 due soon, 1 skipped." in out

    assert follow_up.main(["--input", str(path), "--as-of", "2026-10-27",
                           "--company", "globex"]) == 0
    out = capsys.readouterr().out
    assert "- Row 1: excluded by --company globex" in out
    assert "Summary: 1 overdue, 1 due soon, 1 skipped." in out


# --- sorting -----------------------------------------------------------------

def test_drafts_sorted_most_overdue_first(tmp_path, capsys):
    path = _csv(tmp_path,
                "1,Ann A,a@example.com,X,Later,2026-10-01,2026-10-28,open,",
                "2,Bob B,b@example.com,X,Oldest,2026-10-01,2026-10-10,open,",
                "3,Cat C,c@example.com,X,Middle,2026-10-01,2026-10-20,open,")
    assert follow_up.main(["--input", str(path), "--as-of", "2026-10-27"]) == 0
    out = capsys.readouterr().out
    assert (out.index("## Draft 2") < out.index("## Draft 3")
            < out.index("## Draft 1"))


# --- email validation ----------------------------------------------------------

def test_invalid_email_is_skipped_with_reason(tmp_path, capsys):
    assert follow_up.is_valid_email("a@example.com")
    for bad in ("ayesha@", "no-at-sign.com", "a b@example.com", "a@b"):
        assert not follow_up.is_valid_email(bad)
    path = _csv(tmp_path, "1,Ann A,ayesha@,X,Topic,2026-10-01,2026-10-20,open,")
    assert follow_up.main(["--input", str(path), "--as-of", "2026-10-27"]) == 0
    out = capsys.readouterr().out
    assert "- Row 1: invalid email address 'ayesha@' — draft not made" in out
    assert "Summary: 0 overdue, 0 due soon, 1 skipped." in out
