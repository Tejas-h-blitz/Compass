from datetime import date, datetime, timezone

import pytest

from backend.agent.query_parser import DateFilter, estimate_complexity, parse_query

FIXED_NOW = datetime(2026, 10, 20, 14, 30, tzinfo=timezone.utc)


TYPE_PHRASES = (
    ("pdf", ".pdf"),
    ("word document", ".docx"),
    ("csv", ".csv"),
    ("json", ".json"),
    ("markdown", ".md"),
    ("html", ".html"),
    ("yaml", ".yaml"),
    ("text file", ".txt"),
    (".pdf", ".pdf"),
    (".docx", ".docx"),
)

DATE_CASES = (
    ("today", date(2026, 10, 20), date(2026, 10, 20)),
    ("yesterday", date(2026, 10, 19), date(2026, 10, 19)),
    ("this week", date(2026, 10, 19), date(2026, 10, 25)),
    ("last week", date(2026, 10, 12), date(2026, 10, 18)),
    ("this month", date(2026, 10, 1), date(2026, 10, 31)),
    ("last month", date(2026, 9, 1), date(2026, 9, 30)),
    ("this year", date(2026, 1, 1), date(2026, 12, 31)),
    ("last year", date(2025, 1, 1), date(2025, 12, 31)),
    ("last 3 days", date(2026, 10, 18), date(2026, 10, 20)),
    ("in October 2026", date(2026, 10, 1), date(2026, 10, 31)),
)


@pytest.mark.parametrize(
    ("type_phrase", "expected_type", "date_phrase", "expected_start", "expected_end"),
    [
        (type_phrase, expected_type, date_phrase, start, end)
        for type_phrase, expected_type in TYPE_PHRASES
        for date_phrase, start, end in DATE_CASES
    ],
)
def test_parser_exact_results_for_one_hundred_filter_phrases(
    type_phrase, expected_type, date_phrase, expected_start, expected_end
):
    query = f"{type_phrase} budget report {date_phrase}"
    parsed = parse_query(query, FIXED_NOW)

    assert parsed.raw == query
    assert parsed.residual_text == "budget report"
    assert parsed.filters == {
        "type": [expected_type],
        "date": DateFilter("modified_at", expected_start, expected_end),
    }
    assert parsed.soft_hints == ()
    assert parsed.warnings == ()
    assert parsed.interpretations == (
        f"{date_phrase} = {_expected_range(expected_start, expected_end)} (modified date)",
        f"File type: {expected_type}",
    )


def _expected_range(start, end):
    if start.year == end.year:
        return f"{start.day} {start.strftime('%b')} to {end.day} {end.strftime('%b %Y')}"
    return f"{start.day} {start.strftime('%b %Y')} to {end.day} {end.strftime('%b %Y')}"


@pytest.mark.parametrize(
    ("phrase", "expected_start", "expected_end"),
    [
        ("past 2 weeks", date(2026, 10, 7), date(2026, 10, 20)),
        ("last 2 months", date(2026, 8, 20), date(2026, 10, 20)),
        ("recently", date(2026, 10, 7), date(2026, 10, 20)),
        ("in March", date(2026, 3, 1), date(2026, 3, 31)),
        ("in December", date(2025, 12, 1), date(2025, 12, 31)),
        ("since September", date(2026, 9, 1), date(2026, 10, 20)),
        ("since 2024", date(2024, 1, 1), date(2026, 10, 20)),
        ("before October", None, date(2026, 9, 30)),
        ("after October", date(2026, 11, 1), None),
        ("before 2025", None, date(2024, 12, 31)),
        ("after 2025", date(2026, 1, 1), None),
    ],
)
def test_month_and_year_date_ranges(phrase, expected_start, expected_end):
    parsed = parse_query(f"budget {phrase}", FIXED_NOW)
    assert parsed.filters["date"] == DateFilter(
        "modified_at", expected_start, expected_end
    )
    assert parsed.residual_text == "budget"


def test_date_field_uses_access_log_language_and_timezone_injection():
    parsed = parse_query(
        "files opened last week",
        FIXED_NOW,
        timezone=timezone.utc,
    )
    assert parsed.filters["date"] == DateFilter(
        "last_accessed", date(2026, 10, 12), date(2026, 10, 18)
    )
    assert parsed.interpretations[0].endswith("(last-accessed date)")
    assert parsed.residual_text == ""


def test_multiple_dates_keep_first_and_report_warning():
    parsed = parse_query("budget last week and yesterday", FIXED_NOW)
    assert parsed.filters["date"] == DateFilter(
        "modified_at", date(2026, 10, 12), date(2026, 10, 18)
    )
    assert parsed.warnings == (
        "Multiple date phrases found; using the first ('last week').",
    )


@pytest.mark.parametrize(
    "query",
    [
        "python notes",
        "march madness bracket",
        "slides about budget",
        "powerpoint about planning",
        "excel spreadsheet forecast",
    ],
)
def test_non_date_words_do_not_become_date_filters(query):
    parsed = parse_query(query, FIXED_NOW)
    assert "date" not in parsed.filters
    assert not any(span.kind == "date" for span in parsed.matched_spans)


def test_soft_hints_and_unsupported_format_warnings():
    parsed = parse_query("python notes and slides from last week", FIXED_NOW)
    assert parsed.soft_hints == ("notes", "python")
    assert parsed.filters["date"] == DateFilter(
        "modified_at", date(2026, 10, 12), date(2026, 10, 18)
    )
    assert parsed.warnings == ("'slides' is not an indexed file format.",)
    assert parsed.residual_text == ""


def test_future_month_is_ignored_and_date_negation_is_not_supported():
    future = parse_query("budget in December 2026", FIXED_NOW)
    assert "date" not in future.filters
    assert future.warnings == (
        "Date phrase 'in December 2026' is in the future and was ignored.",
    )

    negated = parse_query("not before October", FIXED_NOW)
    assert negated.filters["date"] == DateFilter(
        "modified_at", None, date(2026, 9, 30)
    )
    assert negated.warnings == (
        "Negation is unsupported; date filters are interpreted positively.",
    )


@pytest.mark.parametrize(
    ("query", "expected_level"),
    [
        ("annual_report.pdf", "simple"),
        ("annual report", "simple"),
        ("find documents discussing local semantic search across several projects", "complex"),
        ("pdf budget report last week", "moderate"),
    ],
)
def test_complexity_estimator_uses_query_features(query, expected_level):
    parsed = parse_query(query, FIXED_NOW)
    result = estimate_complexity(parsed)
    assert result["level"] == expected_level
    assert set(result["features"]) == {
        "token_count",
        "has_extension",
        "exact_filename_shape",
        "has_filters",
        "conceptual_marker",
        "residual_length",
    }


def test_week_start_is_monday_and_leap_month_boundaries():
    monday_case = parse_query(
        "last week",
        datetime(2026, 1, 5, tzinfo=timezone.utc),
    )
    assert monday_case.filters["date"] == DateFilter(
        "modified_at", date(2025, 12, 29), date(2026, 1, 4)
    )

    leap_case = parse_query(
        "in February 2024",
        datetime(2024, 3, 1, tzinfo=timezone.utc),
    )
    assert leap_case.filters["date"] == DateFilter(
        "modified_at", date(2024, 2, 1), date(2024, 2, 29)
    )


@pytest.mark.parametrize(
    ("query", "residual", "filters", "hints", "interpretations", "warnings"),
    [
        (
            "pdf about indexing from last month",
            "indexing",
            {
                "type": [".pdf"],
                "date": DateFilter("modified_at", date(2026, 9, 1), date(2026, 9, 30)),
            },
            (),
            ("last month = 1 Sep to 30 Sep 2026 (modified date)", "File type: .pdf"),
            (),
        ),
        ("python notes", "", {}, ("notes", "python"), (), ()),
        ("march madness bracket", "march madness bracket", {}, (), (), ()),
        (
            "files opened yesterday",
            "",
            {"date": DateFilter("last_accessed", date(2026, 10, 19), date(2026, 10, 19))},
            (),
            ("yesterday = 19 Oct to 19 Oct 2026 (last-accessed date)",),
            (),
        ),
        (
            ".docx annual report",
            "annual report",
            {"type": [".docx"]},
            (),
            ("File type: .docx",),
            (),
        ),
        (
            "files from yesterday",
            "",
            {"date": DateFilter("modified_at", date(2026, 10, 19), date(2026, 10, 19))},
            (),
            ("yesterday = 19 Oct to 19 Oct 2026 (modified date)",),
            (),
        ),
        (
            "csv data in March",
            "data",
            {
                "type": [".csv"],
                "date": DateFilter("modified_at", date(2026, 3, 1), date(2026, 3, 31)),
            },
            (),
            ("in March = 1 Mar to 31 Mar 2026 (modified date)", "File type: .csv"),
            (),
        ),
        (
            "slides about budget",
            "budget",
            {},
            (),
            (),
            ("'slides' is not an indexed file format.",),
        ),
        (
            "not before October",
            "not",
            {"date": DateFilter("modified_at", None, date(2026, 9, 30))},
            (),
            ("before October = through 30 Sep 2026 (modified date)",),
            ("Negation is unsupported; date filters are interpreted positively.",),
        ),
        (
            "budget last week and yesterday",
            "budget",
            {"date": DateFilter("modified_at", date(2026, 10, 12), date(2026, 10, 18))},
            (),
            ("last week = 12 Oct to 18 Oct 2026 (modified date)",),
            ("Multiple date phrases found; using the first ('last week').",),
        ),
    ],
)
def test_ten_hand_written_parser_cases(
    query, residual, filters, hints, interpretations, warnings
):
    parsed = parse_query(query, FIXED_NOW)
    assert parsed.raw == query
    assert parsed.residual_text == residual
    assert parsed.filters == filters
    assert parsed.soft_hints == hints
    assert parsed.interpretations == interpretations
    assert parsed.warnings == warnings
