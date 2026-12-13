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
