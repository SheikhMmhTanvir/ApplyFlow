"""Resume text extraction (PyMuPDF / python-docx) and heuristic section parsing.

Parsing is deterministic and extractive: every value returned is copied from the
resume text. Nothing is inferred or invented. Scanned (image-only) PDFs produce
no text; OCR is not implemented, so such files are reported as ``no_text``.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.services.skill_taxonomy import extract_skills

MIN_TEXT_CHARS = 40


class ResumeExtractionError(Exception):
    pass


@dataclass
class ExtractionResult:
    text: str
    page_count: int = 0
    warnings: list[str] = field(default_factory=list)


def extract_pdf_text(path: Path) -> ExtractionResult:
    import pymupdf

    try:
        doc = pymupdf.open(path)
    except Exception as exc:  # noqa: BLE001 - PyMuPDF raises several types
        raise ResumeExtractionError("The PDF could not be opened (corrupt or encrypted).") from exc
    try:
        if doc.needs_pass:
            raise ResumeExtractionError("The PDF is password protected.")
        pages = [page.get_text("text", sort=True) for page in doc]
        result = ExtractionResult(text="\n".join(pages).strip(), page_count=len(pages))
        if len(result.text) < MIN_TEXT_CHARS:
            image_pages = sum(1 for page in doc if page.get_images())
            if image_pages:
                result.warnings.append(
                    "This PDF appears to be scanned (image-only). OCR is not implemented, so no text could be "
                    "extracted. Upload a text-based PDF or DOCX, or enter your details manually."
                )
        return result
    finally:
        doc.close()


def extract_docx_text(path: Path) -> ExtractionResult:
    import docx

    try:
        document = docx.Document(str(path))
    except Exception as exc:  # noqa: BLE001
        raise ResumeExtractionError("The DOCX file could not be opened.") from exc
    lines: list[str] = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                lines.append(" | ".join(dict.fromkeys(cells)))
    return ExtractionResult(text="\n".join(lines).strip(), page_count=0)


def extract_text(path: Path, file_type: str) -> ExtractionResult:
    if file_type == "pdf":
        return extract_pdf_text(path)
    if file_type == "docx":
        return extract_docx_text(path)
    raise ResumeExtractionError(f"Unsupported file type: {file_type}")


def sniff_file_type(head: bytes, filename: str) -> str | None:
    """Validate by content (magic bytes), not only by extension."""
    ext = Path(filename).suffix.lower()
    if ext == ".pdf" and head.startswith(b"%PDF-"):
        return "pdf"
    if ext == ".docx" and head.startswith(b"PK\x03\x04"):
        return "docx"
    return None


def docx_is_valid(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            if "word/document.xml" not in names:
                return False
            total = sum(i.file_size for i in zf.infolist())
            return total < 200 * 1024 * 1024  # zip-bomb guard
    except zipfile.BadZipFile:
        return False


# ----------------------------------------------------------------------------- section parsing
SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "summary": ("summary", "profile", "objective", "career objective", "about me", "professional summary"),
    "education": ("education", "academic background", "academics", "educational qualification", "education and training"),
    "experience": (
        "experience",
        "work experience",
        "professional experience",
        "employment history",
        "work history",
        "internships",
        "internship experience",
    ),
    "projects": ("projects", "personal projects", "academic projects", "selected projects", "key projects"),
    "skills": ("skills", "technical skills", "core skills", "technologies", "tech stack", "skills and tools", "core competencies"),
    "certifications": ("certifications", "certificates", "licenses and certifications", "courses", "training"),
    "achievements": ("achievements", "awards", "honors", "accomplishments"),
}
_HEADING_LOOKUP = {alias: name for name, aliases in SECTION_ALIASES.items() for alias in aliases}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{2,4}\)?[\s-]?)?\d{3,4}[\s-]?\d{3,4}")
URL_RE = re.compile(r"(?:https?://)?(?:www\.)?(?:linkedin\.com|github\.com)/[^\s|,;)]+", re.I)
GENERIC_URL_RE = re.compile(r"https?://[^\s|,;)]+", re.I)
CGPA_RE = re.compile(r"\b(?:CGPA|GPA)\s*[:\-]?\s*(\d{1,2}\.\d{1,3})(?:\s*/\s*(\d{1,2}(?:\.\d{1,3})?))?", re.I)
YEAR_RANGE_RE = re.compile(
    r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{4}|\d{1,2}/\d{4}|\d{4})"
    r"\s*(?:-|–|—|to)\s*"
    r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{4}|\d{1,2}/\d{4}|\d{4}|present|current|now|ongoing)",
    re.I,
)
DEGREE_RE = re.compile(
    r"\b(b\.?\s?sc|bsc|m\.?\s?sc|msc|bachelor|master|b\.?\s?tech|m\.?\s?tech|b\.?\s?eng|beng|ph\.?d|hsc|ssc|"
    r"diploma|associate degree|b\.?\s?b\.?\s?a|mba|a[- ]level|o[- ]level)\b",
    re.I,
)
INSTITUTION_RE = re.compile(r"\b(university|institute|college|school|academy|polytechnic)\b", re.I)
_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
BULLET_RE = re.compile(r"^\s*(?:[-*•●▪◦‣]|\d+[.)])\s+")


def _heading_of(line: str) -> str | None:
    cleaned = re.sub(r"[^a-z &]", "", line.strip().lower()).strip()
    if not cleaned or len(line.strip()) > 45:
        return None
    return _HEADING_LOOKUP.get(cleaned)


def split_sections(text: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in text.splitlines():
        heading = _heading_of(line)
        if heading:
            current = heading
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items() if "\n".join(v).strip()}


def _to_ym(token: str) -> str:
    token = token.strip().lower().rstrip(".")
    if token in {"present", "current", "now", "ongoing"}:
        return ""
    m = re.match(r"([a-z]+)\.?\s+(\d{4})", token)
    if m and m.group(1)[:3] in _MONTHS:
        return f"{m.group(2)}-{_MONTHS[m.group(1)[:3]]:02d}"
    m = re.match(r"(\d{1,2})/(\d{4})", token)
    if m:
        return f"{m.group(2)}-{int(m.group(1)):02d}"
    m = re.match(r"(\d{4})", token)
    return m.group(1) if m else ""


def _blocks(section: str) -> list[list[str]]:
    """Split a section into entries: a new entry starts at a non-bullet line after bullets/blank lines."""
    blocks: list[list[str]] = []
    current: list[str] = []
    prev_bullet = False
    for raw in section.splitlines():
        line = raw.rstrip()
        if not line.strip():
            if current:
                blocks.append(current)
                current = []
            prev_bullet = False
            continue
        is_bullet = bool(BULLET_RE.match(line))
        if current and not is_bullet and prev_bullet:
            blocks.append(current)
            current = []
        current.append(line.strip())
        prev_bullet = is_bullet
    if current:
        blocks.append(current)
    return blocks


def parse_experience(section: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for block in _blocks(section):
        header = [line for line in block if not BULLET_RE.match(line)]
        bullets = [BULLET_RE.sub("", line) for line in block if BULLET_RE.match(line)]
        joined = " ".join(header)
        dates = YEAR_RANGE_RE.search(joined)
        header_clean = [YEAR_RANGE_RE.sub("", h).strip(" |,-–") for h in header]
        header_clean = [h for h in header_clean if h]
        title, company = "", ""
        if header_clean:
            first = header_clean[0]
            parts = re.split(r"\s+(?:at|@)\s+|\s*[|,–—]\s*|\s+-\s+", first, maxsplit=1)
            title = parts[0].strip()
            company = parts[1].strip() if len(parts) > 1 else (header_clean[1] if len(header_clean) > 1 else "")
        if not (title or bullets):
            continue
        end_token = dates.group(2) if dates else ""
        entries.append(
            {
                "title": title[:200],
                "company": company[:200],
                "location": "",
                "start_date": _to_ym(dates.group(1)) if dates else "",
                "end_date": _to_ym(end_token) if dates else "",
                "current": bool(dates and end_token.lower() in {"present", "current", "now", "ongoing"}),
                "description": " ".join(header_clean[2:])[:1000] if len(header_clean) > 2 else "",
                "highlights": bullets[:15],
            }
        )
    return entries


def parse_education(section: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for block in _blocks(section):
        text = " ".join(block)
        degree_line = next((line for line in block if DEGREE_RE.search(line)), "")
        inst_line = next((line for line in block if INSTITUTION_RE.search(line)), "")
        if not (degree_line or inst_line):
            continue
        years = re.findall(r"\b(19[5-9]\d|20\d{2})\b", text)
        cgpa = CGPA_RE.search(text)
        entries.append(
            {
                "institution": YEAR_RANGE_RE.sub("", inst_line).strip(" |,-–")[:300],
                "degree": YEAR_RANGE_RE.sub("", CGPA_RE.sub("", degree_line)).strip(" |,-–")[:300]
                if degree_line != inst_line or not inst_line
                else "",
                "field_of_study": "",
                "start_year": int(years[0]) if len(years) >= 2 else None,
                "end_year": int(years[-1]) if years else None,
                "grade": (cgpa.group(0).strip() if cgpa else "")[:50],
            }
        )
    return entries


def parse_projects(section: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for block in _blocks(section):
        header = [line for line in block if not BULLET_RE.match(line)]
        bullets = [BULLET_RE.sub("", line) for line in block if BULLET_RE.match(line)]
        if not header:
            continue
        name_line = header[0]
        name = re.split(r"\s*[|–—:]\s*|\s+-\s+", name_line, maxsplit=1)[0].strip()
        urls = GENERIC_URL_RE.findall(" ".join(block))
        entries.append(
            {
                "name": name[:200],
                "description": " ".join(header[1:])[:2000],
                "technologies": extract_skills(" ".join(block)),
                "url": urls[0] if urls else "",
                "highlights": bullets[:15],
            }
        )
    return entries


def parse_certifications(section: str) -> list[dict[str, Any]]:
    certs: list[dict[str, Any]] = []
    for line in section.splitlines():
        line = BULLET_RE.sub("", line).strip()
        if len(line) < 3:
            continue
        year = re.search(r"\b(20\d{2}|19\d{2})\b", line)
        urls = GENERIC_URL_RE.findall(line)
        certs.append({"name": line[:300], "issuer": "", "date": year.group(1) if year else "", "url": urls[0] if urls else ""})
    return certs[:30]


def parse_resume_text(text: str) -> dict[str, Any]:
    sections = split_sections(text)
    header = sections.get("header", "")
    first_lines = [line.strip() for line in header.splitlines() if line.strip()]
    links = URL_RE.findall(text)
    linkedin = next((u for u in links if "linkedin" in u.lower()), "")
    github = next((u for u in links if "github" in u.lower()), "")
    phones = [p.strip() for p in PHONE_RE.findall(header or text[:600]) if len(re.sub(r"\D", "", p)) >= 9]
    name = ""
    if first_lines and not EMAIL_RE.search(first_lines[0]) and len(first_lines[0]) <= 60:
        name = first_lines[0]
    skills_section = sections.get("skills", "")
    skills = extract_skills(text)
    listed: list[str] = []
    for line in skills_section.splitlines():
        line = re.sub(r"^[^:]{1,40}:\s*", "", BULLET_RE.sub("", line))
        listed += [s.strip() for s in re.split(r"[,;|•]", line) if 1 < len(s.strip()) <= 40]
    from app.services.skill_taxonomy import canonicalize

    for item in listed:
        skill_name = canonicalize(item)
        if skill_name.lower() not in {s.lower() for s in skills} and re.fullmatch(r"[\w.+#/ -]{2,40}", skill_name):
            skills.append(skill_name)
    cgpa = CGPA_RE.search(text)
    return {
        "contact": {
            "name": name,
            "email": (EMAIL_RE.search(text).group(0) if EMAIL_RE.search(text) else ""),
            "phone": phones[0] if phones else "",
            "linkedin_url": _with_scheme(linkedin),
            "github_url": _with_scheme(github),
        },
        "summary": sections.get("summary", "")[:2000],
        "skills": skills,
        "skills_listed": list(dict.fromkeys(listed))[:100],
        "education": parse_education(sections.get("education", "")),
        "cgpa": (f"{cgpa.group(1)}/{cgpa.group(2)}" if cgpa and cgpa.group(2) else (cgpa.group(1) if cgpa else "")),
        "experience": parse_experience(sections.get("experience", "")),
        "projects": parse_projects(sections.get("projects", "")),
        "certifications": parse_certifications(sections.get("certifications", "")),
        "sections_found": [s for s in sections if s != "header"],
    }


def _with_scheme(url: str) -> str:
    url = url.rstrip(".")
    if url and not url.lower().startswith("http"):
        return "https://" + url
    return url
