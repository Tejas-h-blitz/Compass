import calendar
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from typing import Any, Dict, List, Optional, Tuple

from backend.agent.config import AgentConfig
from backend.router.markers import SEMANTIC_MARKERS

_MONTHS = {name.lower(): number for number, name in enumerate(calendar.month_name) if name}
_MONTH_PATTERN = "|".join(calendar.month_name[1:])
_DATE_PATTERN = re.compile(
    rf"""
    \b(
        today|yesterday|recently?|this\s+(?:week|month|year)|last\s+(?:week|month|year)|
        (?:last|past)\s+\d+\s+(?:days?|weeks?|months?)|
        in\s+(?:{_MONTH_PATTERN})(?:\s+\d{{4}})?|
        since\s+(?:{_MONTH_PATTERN}|\d{{4}})|
        (?:before|after)\s+(?:{_MONTH_PATTERN}|\d{{4}})
    )\b
    """,
    re.IGNORECASE | re.VERBOSE,
)
_TYPE_PATTERNS = (
    (re.compile(r"\bword\s+(?:doc|document)\b", re.IGNORECASE), ".docx"),
    (re.compile(r"(?<![\w])\.pdf\b|\bpdf\b", re.IGNORECASE), ".pdf"),
    (re.compile(r"(?<![\w])\.docx\b|\bdocx\b", re.IGNORECASE), ".docx"),
    (re.compile(r"(?<![\w])\.csv\b|\bcsv\b", re.IGNORECASE), ".csv"),
    (re.compile(r"(?<![\w])\.json\b|\bjson\b", re.IGNORECASE), ".json"),
    (re.compile(r"(?<![\w])\.markdown\b|\bmarkdown\b|\bmd\b", re.IGNORECASE), ".md"),
    (re.compile(r"(?<![\w])\.html?\b|\bhtml\b", re.IGNORECASE), ".html"),
    (re.compile(r"(?<![\w])\.ya?ml\b|\byaml\b|\byml\b", re.IGNORECASE), ".yaml"),
    (re.compile(r"(?<![\w])\.txt\b|\btext\s+file\b|\btxt\b", re.IGNORECASE), ".txt"),
)
_SOFT_HINTS = ("javascript", "python", "java", "code", "script", "notes")
_UNSUPPORTED_FORMAT_PATTERN = re.compile(
    r"\b(?:slides?|powerpoint|pptx?|excel|spreadsheets?|xlsx?)\b|(?<![\w])\.(?:pptx?|xlsx)\b",
    re.IGNORECASE,
)
_FILLER_PATTERN = re.compile(
    r"\b(?:my|the|a|an|files?|from|that|and|find|search|for|show|me|please|of|in|with|about|"
    r"document|documents|modified|created|updated|last|accessed|opened|viewed|used)\b",
    re.IGNORECASE,
)
_ACCESS_WORD_PATTERN = re.compile(r"\b(?:opened|accessed|viewed|used)\b", re.IGNORECASE)
_TOKEN_PATTERN = re.compile(r"\b[\w.-]+\b", re.UNICODE)


@dataclass(frozen=True)
class DateFilter:
    field: str
    start: Optional[date]
    end: Optional[date]


@dataclass(frozen=True)
class MatchedSpan:
    kind: str
    text: str
    start: int
    end: int


@dataclass(frozen=True)
class ParsedQuery:
    raw: str
    residual_text: str
    filters: Dict[str, Any]
    soft_hints: Tuple[str, ...]
    interpretations: Tuple[str, ...]
    warnings: Tuple[str, ...]
    matched_spans: Tuple[MatchedSpan, ...]


def _month_start(year: int, month: int) -> date:
    return date(year, month, 1)


def _shift_month(value: date, months: int) -> date:
    month_index = value.year * 12 + value.month - 1 + months
    year, zero_based_month = divmod(month_index, 12)
    month = zero_based_month + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _most_recent_month(month: int, today: date) -> Tuple[int, int]:
    year = today.year if month <= today.month else today.year - 1
    return year, month


def _month_year(value: str, today: date, use_recent_month: bool) -> Tuple[int, int]:
    parts = value.split()
    month = _MONTHS[parts[0].lower()] if parts[0].lower() in _MONTHS else None
    if month is None:
        return int(parts[0]), 1
    if len(parts) == 2:
        return int(parts[1]), month
    if use_recent_month:
        return _most_recent_month(month, today)
    return today.year, month


def _format_range(start: Optional[date], end: Optional[date]) -> str:
    if start is None:
        return f"through {end.day} {end.strftime('%b %Y')}" if end else "all dates"
    if end is None:
        return f"from {start.day} {start.strftime('%b %Y')}"
    if start.year == end.year:
        return f"{start.day} {start.strftime('%b')} to {end.day} {end.strftime('%b %Y')}"
    return f"{start.day} {start.strftime('%b %Y')} to {end.day} {end.strftime('%b %Y')}"


def _interpret_date(phrase: str, date_filter: DateFilter) -> str:
    field = "last-accessed date" if date_filter.field == "last_accessed" else "modified date"
    return f"{phrase} = {_format_range(date_filter.start, date_filter.end)} ({field})"


def _parse_date_phrase(
    phrase: str,
    today: date,
    recent_days: int,
    field: str,
) -> Tuple[Optional[DateFilter], Optional[str]]:
    normalized = " ".join(phrase.lower().split())
    if normalized == "today":
        return DateFilter(field, today, today), None
    if normalized == "yesterday":
        yesterday = today - timedelta(days=1)
        return DateFilter(field, yesterday, yesterday), None
    if normalized in ("recent", "recently"):
        start = today - timedelta(days=recent_days - 1)
        return DateFilter(field, start, today), None
    if normalized in ("this week", "last week"):
        monday = today - timedelta(days=today.weekday())
        start = monday if normalized == "this week" else monday - timedelta(days=7)
        return DateFilter(field, start, start + timedelta(days=6)), None
    if normalized in ("this month", "last month"):
        month_start = _month_start(today.year, today.month)
        start = month_start if normalized == "this month" else _shift_month(month_start, -1)
        end = date(today.year, today.month, calendar.monthrange(today.year, today.month)[1])
        if normalized == "last month":
            end = month_start - timedelta(days=1)
        return DateFilter(field, start, end), None
    if normalized in ("this year", "last year"):
        year = today.year if normalized == "this year" else today.year - 1
        return DateFilter(field, date(year, 1, 1), date(year, 12, 31)), None

    amount_match = re.fullmatch(r"(?:last|past)\s+(\d+)\s+(days?|weeks?|months?)", normalized)
    if amount_match:
        amount = int(amount_match.group(1))
        unit = amount_match.group(2).rstrip("s")
        if amount < 1:
            return None, f"Date phrase '{phrase}' must use a positive amount."
        if unit == "day":
            start = today - timedelta(days=amount - 1)
        elif unit == "week":
            start = today - timedelta(days=amount * 7 - 1)
        else:
            start = _shift_month(today, -amount)
        return DateFilter(field, start, today), None

    in_match = re.fullmatch(r"in\s+([a-z]+)(?:\s+(\d{4}))?", normalized)
    if in_match:
        month = _MONTHS[in_match.group(1)]
        year = int(in_match.group(2)) if in_match.group(2) else _most_recent_month(month, today)[0]
        if (year, month) > (today.year, today.month):
            return None, f"Date phrase '{phrase}' is in the future and was ignored."
        start = _month_start(year, month)
        end = date(year, month, calendar.monthrange(year, month)[1])
        return DateFilter(field, start, end), None

    since_match = re.fullmatch(r"since\s+([a-z]+|\d{4})", normalized)
    if since_match:
        year, month = _month_year(since_match.group(1), today, use_recent_month=True)
        return DateFilter(field, date(year, month, 1), today), None

    before_after_match = re.fullmatch(r"(before|after)\s+([a-z]+|\d{4})", normalized)
    if before_after_match:
        direction, value = before_after_match.groups()
        year, month = _month_year(value, today, use_recent_month=False)
        boundary = date(year, 1, 1) if month == 1 and value.isdigit() else _month_start(year, month)
        if direction == "before":
            return DateFilter(field, None, boundary - timedelta(days=1)), None
        next_boundary = _shift_month(boundary, 12) if value.isdigit() else _shift_month(boundary, 1)
        return DateFilter(field, next_boundary, None), None

    return None, f"Date phrase '{phrase}' could not be interpreted."


def _apply_matches(text: str, spans: List[MatchedSpan]) -> str:
    chars = list(text)
    for span in spans:
        chars[span.start:span.end] = " " * (span.end - span.start)
    residual = "".join(chars)
    residual = _FILLER_PATTERN.sub(" ", residual)
    residual = re.sub(r"[^\w.-]+", " ", residual, flags=re.UNICODE)
    return " ".join(residual.split()).strip(" .-_")


def parse_query(
    text: str,
    now: datetime,
    timezone: Optional[tzinfo] = None,
    config: Optional[AgentConfig] = None,
) -> ParsedQuery:
    if not isinstance(text, str):
        raise TypeError("Query text must be a string.")
    if not isinstance(now, datetime):
        raise TypeError("now must be a datetime.")
    if timezone is not None:
        now = now.replace(tzinfo=timezone) if now.tzinfo is None else now.astimezone(timezone)

    agent_config = config if config is not None else AgentConfig()
    agent_config.validate()
    today = now.date()
    field = "last_accessed" if _ACCESS_WORD_PATTERN.search(text) else "modified_at"
    spans: List[MatchedSpan] = []
    warnings: List[str] = []
    interpretations: List[str] = []
    filters: Dict[str, Any] = {}

    date_matches = list(_DATE_PATTERN.finditer(text))
    if date_matches and re.search(r"\b(?:not|no|without)\b", text, re.IGNORECASE):
        warnings.append("Negation is unsupported; date filters are interpreted positively.")
    date_values: List[Tuple[MatchedSpan, Optional[DateFilter], Optional[str]]] = []
    for match in date_matches:
        span = MatchedSpan("date", match.group(1), match.start(1), match.end(1))
        date_filter, warning = _parse_date_phrase(
            match.group(1), today, agent_config.recent_days, field
        )
        date_values.append((span, date_filter, warning))
    if date_values:
        date_values.sort(key=lambda value: value[0].start)
        spans.extend(value[0] for value in date_values)
        first_span, date_filter, warning = date_values[0]
        if date_filter is not None:
            filters["date"] = date_filter
            interpretations.append(_interpret_date(first_span.text, date_filter))
        if warning:
            warnings.append(warning)
        if len(date_values) > 1:
            warnings.append(
                f"Multiple date phrases found; using the first ('{first_span.text}')."
            )

    type_matches: List[MatchedSpan] = []
    for pattern, extension in _TYPE_PATTERNS:
        for match in pattern.finditer(text):
            if any(match.start() < existing.end and existing.start < match.end() for existing in type_matches):
                continue
            type_matches.append(
                MatchedSpan("type", match.group(0), match.start(), match.end())
            )
            filters.setdefault("type", [])
            if extension not in filters["type"]:
                filters["type"].append(extension)
    type_matches.sort(key=lambda span: span.start)
    spans.extend(type_matches)
    if filters.get("type"):
        interpretations.append("File type: " + ", ".join(filters["type"]))

    for match in _UNSUPPORTED_FORMAT_PATTERN.finditer(text):
        span = MatchedSpan("unsupported_format", match.group(0), match.start(), match.end())
        if any(span.start < existing.end and existing.start < span.end for existing in spans):
            continue
        spans.append(span)
        warnings.append(f"'{match.group(0)}' is not an indexed file format.")

    for match in _SOFT_HINTS:
        pattern = re.compile(rf"\b{re.escape(match)}\b", re.IGNORECASE)
        for found in pattern.finditer(text):
            span = MatchedSpan("soft_hint", found.group(0), found.start(), found.end())
            if any(span.start < existing.end and existing.start < span.end for existing in spans):
                continue
            spans.append(span)

    soft_hints = tuple(sorted({span.text.lower() for span in spans if span.kind == "soft_hint"}))
    spans.sort(key=lambda span: (span.start, span.end, span.kind))
    residual_text = _apply_matches(text, spans)
    return ParsedQuery(
        raw=text,
        residual_text=residual_text,
        filters=filters,
        soft_hints=soft_hints,
        interpretations=tuple(interpretations),
        warnings=tuple(warnings),
        matched_spans=tuple(spans),
    )


def estimate_complexity(parsed: ParsedQuery) -> Dict[str, Any]:
    tokens = _TOKEN_PATTERN.findall(parsed.raw)
    lower_query = parsed.raw.lower()
    has_extension = bool(re.search(r"(?<!\w)\.[a-z0-9]{1,8}\b", lower_query))
    filename_shape = bool(
        re.fullmatch(r"[\w -]+\.[a-z0-9]{1,8}", parsed.raw.strip(), re.IGNORECASE)
    )
    conceptual_marker = next(
        (marker for marker in SEMANTIC_MARKERS if marker in lower_query), None
    )
    features = {
        "token_count": len(tokens),
        "has_extension": has_extension,
        "exact_filename_shape": filename_shape,
        "has_filters": bool(parsed.filters),
        "conceptual_marker": conceptual_marker,
        "residual_length": len(parsed.residual_text),
    }
    if conceptual_marker or len(tokens) >= 8 or len(parsed.residual_text) >= 64:
        level = "complex"
    elif filename_shape or has_extension:
        level = "simple"
    elif parsed.filters or len(tokens) >= 3 or len(parsed.residual_text) > 24:
        level = "moderate"
    else:
        level = "simple"
    return {"level": level, "features": features}
