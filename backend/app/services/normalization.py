"""Deterministic job normalization helpers (HTML cleanup, classification, salary, skills, hashing)."""

from __future__ import annotations

import hashlib
import html
import re
from datetime import UTC, datetime
from html.parser import HTMLParser

from app.models.enums import EmploymentType, ExperienceLevel, RemoteType
from app.services.skill_taxonomy import extract_skills


class _TextExtractor(HTMLParser):
    _BLOCK = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article"}
    _SKIP = {"script", "style", "noscript", "template"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._SKIP:
            self._skip_depth += 1
        elif tag == "li":
            self.parts.append("\n- ")
        elif tag in self._BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP and self._skip_depth:
            self._skip_depth -= 1
        elif tag in self._BLOCK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(data)


def html_to_text(raw: str | None) -> str:
    """Convert (possibly entity-escaped) HTML to readable plain text."""
    if not raw:
        return ""
    value = raw
    if "&lt;" in value and "<" not in value:  # Greenhouse returns escaped HTML
        value = html.unescape(value)
    parser = _TextExtractor()
    parser.feed(value)
    parser.close()
    text = "".join(parser.parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def clean_whitespace(value: str | None) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


_REMOTE_RE = re.compile(r"\b(remote|work from home|wfh|anywhere|distributed team|fully distributed)\b", re.I)
_HYBRID_RE = re.compile(r"\bhybrid\b", re.I)
_ONSITE_RE = re.compile(r"\b(on-?site|in-?office|in office)\b", re.I)


def detect_remote_type(location: str, title: str = "", description: str = "", hint: str | None = None) -> RemoteType:
    if hint:
        h = hint.lower().replace("-", "").replace("_", "")
        if h in {"remote", "fullyremote"}:
            return RemoteType.REMOTE
        if h == "hybrid":
            return RemoteType.HYBRID
        if h in {"onsite", "inperson", "office"}:
            return RemoteType.ONSITE
    head = f"{location} {title}"
    if _HYBRID_RE.search(head):
        return RemoteType.HYBRID
    if _REMOTE_RE.search(head):
        return RemoteType.REMOTE
    if _ONSITE_RE.search(head):
        return RemoteType.ONSITE
    snippet = description[:3000]
    if _HYBRID_RE.search(snippet):
        return RemoteType.HYBRID
    if re.search(r"\b(fully remote|100% remote|remote[- ]first|this (role|position) is remote)\b", snippet, re.I):
        return RemoteType.REMOTE
    if _ONSITE_RE.search(snippet):
        return RemoteType.ONSITE
    return RemoteType.UNKNOWN


def detect_employment_type(title: str, text: str = "", hint: str | None = None) -> EmploymentType:
    combined = f"{hint or ''} {title}".lower()
    if re.search(r"\bintern(ship)?\b|\bco-?op\b|\btrainee\b", combined):
        return EmploymentType.INTERNSHIP
    if re.search(r"\bpart[- ]?time\b", combined):
        return EmploymentType.PART_TIME
    if re.search(r"\b(contract|contractor|freelance)\b", combined):
        return EmploymentType.CONTRACT
    if re.search(r"\b(temporary|temp)\b", combined):
        return EmploymentType.TEMPORARY
    if re.search(r"\bfull[- ]?time\b|\bpermanent\b", combined):
        return EmploymentType.FULL_TIME
    snippet = text[:2000].lower()
    if re.search(r"\binternship\b", snippet):
        return EmploymentType.INTERNSHIP
    if re.search(r"\bfull[- ]?time\b", snippet):
        return EmploymentType.FULL_TIME
    if re.search(r"\bpart[- ]?time\b", snippet):
        return EmploymentType.PART_TIME
    return EmploymentType.UNKNOWN


_YEARS_RE = re.compile(
    r"(\d{1,2})(?:\.\d)?\s*(?:\+|plus)?\s*(?:-\s*\d{1,2}\s*)?(?:\+\s*)?years?(?:'|’)?\s*(?:of\s+)?"
    r"(?:professional\s+|relevant\s+|industry\s+|hands-on\s+|commercial\s+|work\s+)?(?:experience|exp\b)",
    re.I,
)


def parse_required_years(text: str) -> float | None:
    """Smallest 'N years of experience' requirement mentioned, if any."""
    values = [float(m.group(1)) for m in _YEARS_RE.finditer(text or "")]
    values = [v for v in values if v <= 20]
    return min(values) if values else None


def detect_experience_level(title: str, text: str = "", required_years: float | None = None) -> ExperienceLevel:
    t = title.lower()
    if re.search(r"\bintern(ship)?\b|\btrainee\b|\bco-?op\b", t):
        return ExperienceLevel.INTERNSHIP
    if re.search(r"\b(principal|staff|head of|director|architect|vp)\b", t):
        return ExperienceLevel.LEAD
    if re.search(r"\b(lead|manager)\b", t):
        return ExperienceLevel.LEAD
    if re.search(r"\b(senior|sr\.?|iii|iv)\b", t):
        return ExperienceLevel.SENIOR
    if re.search(r"\b(junior|jr\.?|associate)\b", t):
        return ExperienceLevel.JUNIOR
    if re.search(r"\b(entry[- ]level|graduate|new grad|fresher)\b", t):
        return ExperienceLevel.ENTRY
    if re.search(r"\b(mid[- ]level|intermediate|ii)\b", t):
        return ExperienceLevel.MID
    if required_years is not None:
        if required_years <= 1:
            return ExperienceLevel.ENTRY
        if required_years <= 2:
            return ExperienceLevel.JUNIOR
        if required_years <= 4:
            return ExperienceLevel.MID
        return ExperienceLevel.SENIOR
    if re.search(r"\b(entry[- ]level|fresh graduates?|new grads?|freshers?)\b", text[:3000], re.I):
        return ExperienceLevel.ENTRY
    return ExperienceLevel.UNKNOWN


_CURRENCY = {"$": "USD", "€": "EUR", "£": "GBP", "৳": "BDT", "₹": "INR"}
_SALARY_RE = re.compile(
    r"(?P<cur>[$€£৳₹]|USD|EUR|GBP|BDT|INR|Tk\.?|TK)\s?(?P<a>\d[\d,]*(?:\.\d+)?)\s*(?P<ak>[kK])?"
    r"(?:\s*(?:-|–|to)\s*(?:[$€£৳₹]|USD|EUR|GBP|BDT|INR|Tk\.?|TK)?\s?(?P<b>\d[\d,]*(?:\.\d+)?)\s*(?P<bk>[kK])?)?"
    r"(?:\s*(?:/|per)\s*(?P<per>year|yr|annum|month|mo|hour|hr))?",
)


def parse_salary(text: str) -> tuple[int | None, int | None, str, str]:
    """Extract the first explicit salary range. Returns (min, max, currency, period)."""
    if not text:
        return None, None, "", ""
    for m in _SALARY_RE.finditer(text):
        cur_raw = m.group("cur")
        cur = _CURRENCY.get(cur_raw, cur_raw.upper().rstrip(".").replace("TK", "BDT"))

        def _num(raw: str | None, k: str | None) -> int | None:
            if raw is None:
                return None
            value = float(raw.replace(",", ""))
            return int(value * 1000) if k else int(value)

        low = _num(m.group("a"), m.group("ak"))
        high = _num(m.group("b"), m.group("bk") or (m.group("ak") if m.group("b") else None))
        if low is None or low < 10:
            continue
        per = (m.group("per") or "").lower()
        period = {"yr": "year", "annum": "year", "mo": "month", "hr": "hour"}.get(per, per)
        if high is not None and high < low:
            low, high = high, low
        return low, high, cur, period
    return None, None, "", ""


_PREFERRED_HEADING = re.compile(
    r"^\s*[-*•]?\s*(preferred|nice[- ]to[- ]have|bonus|pluses|good to have|desirable|"
    r"preferred qualifications|it'?s a plus|extra credit)\b",
    re.I,
)
_REQUIRED_HEADING = re.compile(
    r"^\s*[-*•]?\s*(requirements|required|qualifications|must[- ]have|what you('ll)? (need|bring)|"
    r"minimum qualifications|basic qualifications|who you are|skills)\b",
    re.I,
)


def split_required_preferred(text: str) -> tuple[list[str], list[str]]:
    """Classify extracted skills into required vs preferred using section headings.

    Skills found only within "preferred / nice to have" sections are preferred; everything
    else is treated as required (the conservative default for match scoring).
    """
    required_text: list[str] = []
    preferred_text: list[str] = []
    mode = "required"
    for line in (text or "").splitlines():
        if _PREFERRED_HEADING.search(line):
            mode = "preferred"
        elif _REQUIRED_HEADING.search(line):
            mode = "required"
        elif re.search(r"\b(bonus|nice to have|a plus|is a plus|preferred)\b", line, re.I) and len(line) < 300:
            preferred_text.append(line)
            continue
        (preferred_text if mode == "preferred" else required_text).append(line)
    required = extract_skills("\n".join(required_text))
    preferred = [s for s in extract_skills("\n".join(preferred_text)) if s not in required]
    return required, preferred


_QUAL_RE = re.compile(r"(bachelor|master|degree|b\.?sc|m\.?sc|computer science|\d+\+?\s*years?|graduate|cgpa|gpa|certif)", re.I)


def extract_qualifications(text: str, limit: int = 8) -> list[str]:
    quals: list[str] = []
    for line in (text or "").splitlines():
        line = line.strip(" -*•\t")
        if 8 <= len(line) <= 250 and _QUAL_RE.search(line) and line not in quals:
            quals.append(line)
        if len(quals) >= limit:
            break
    return quals


def _norm_token(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def job_fingerprint(company: str, title: str, location: str) -> str:
    """Cross-source identity of a posting (same company + title + location => same job)."""
    key = f"{_norm_token(company)}|{_norm_token(title)}|{_norm_token(location)}"
    return hashlib.sha256(key.encode()).hexdigest()


def content_hash(*parts: object) -> str:
    return hashlib.sha256("\x1f".join("" if p is None else str(p) for p in parts).encode()).hexdigest()


def parse_datetime(value: object) -> datetime | None:
    """Parse ISO strings, epoch seconds/milliseconds or RFC-822 tuples into aware UTC datetimes."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, (int, float)):
        ts = float(value)
        if ts > 1e12:
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, UTC)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        s = value.strip()
        if s.isdigit():
            return parse_datetime(int(s))
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
        except ValueError:
            pass
        from email.utils import parsedate_to_datetime

        try:
            dt = parsedate_to_datetime(s)
            return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
        except (TypeError, ValueError):
            return None
    return None
