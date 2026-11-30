"""Grounded document building (tailored resume, cover letter, application answers) and DOCX/PDF rendering.

Every sentence produced here is assembled from the candidate's verified facts. Tailoring
only *selects, reorders and emphasises* existing information; it never adds experience,
projects, certifications, skills or numbers.
"""

from __future__ import annotations

import io
import re
from typing import Any

from app.services.skill_taxonomy import extract_skills

TONES = ("professional", "concise", "technical", "internship")

DEFAULT_QUESTIONS = (
    "Why do you want to work here?",
    "Why should we hire you?",
    "Tell us about yourself.",
    "What are your strengths?",
    "Describe your relevant project.",
    "What is your expected salary?",
    "When can you join?",
)


# ----------------------------------------------------------------------------------- helpers
def _relevance(text: str, job_skills: set[str]) -> int:
    return sum(1 for s in extract_skills(text) if s.lower() in job_skills)


def _join(items: list[str]) -> str:
    items = [i for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _first_name(facts: dict[str, Any]) -> str:
    return (facts.get("full_name") or "").split(" ")[0]


def _education_phrase(facts: dict[str, Any]) -> str:
    degree, uni = facts.get("degree") or "", facts.get("university") or ""
    if degree and uni:
        return f"{degree} from {uni}"
    return degree or uni


def relevant_skills(facts: dict[str, Any], job_required: list[str], job_preferred: list[str]) -> tuple[list[str], list[str]]:
    have = {s.lower(): s for s in facts.get("skills", [])}
    matched = [have[s.lower()] for s in job_required + job_preferred if s.lower() in have]
    matched = list(dict.fromkeys(matched))
    others = [s for s in facts.get("skills", []) if s not in matched]
    return matched, others


def best_project(facts: dict[str, Any], job_skills: set[str]) -> dict[str, Any] | None:
    projects = facts.get("projects") or []
    if not projects:
        return None
    return max(
        projects,
        key=lambda p: _relevance(
            " ".join([p.get("name", ""), p.get("description", ""), " ".join(p.get("technologies", [])), " ".join(p.get("highlights", []))]),
            job_skills,
        ),
    )


# ------------------------------------------------------------------------------ tailored resume
def build_tailored_resume(facts: dict[str, Any], job: dict[str, Any]) -> dict[str, Any]:
    job_skills = {s.lower() for s in job["required_skills"] + job["preferred_skills"]}
    matched, others = relevant_skills(facts, job["required_skills"], job["preferred_skills"])
    notes: list[str] = []

    experience = []
    for item in facts.get("experience") or []:
        highlights = sorted(item.get("highlights") or [], key=lambda h: -_relevance(h, job_skills))
        experience.append({**item, "highlights": highlights})
    if any(e["highlights"] != (o.get("highlights") or []) for e, o in zip(experience, facts.get("experience") or [], strict=False)):
        notes.append("Reordered experience bullet points so the most job-relevant ones come first.")

    def proj_score(p: dict[str, Any]) -> int:
        return _relevance(
            " ".join([p.get("name", ""), p.get("description", ""), " ".join(p.get("technologies", [])), " ".join(p.get("highlights", []))]),
            job_skills,
        )

    projects = sorted(facts.get("projects") or [], key=lambda p: -proj_score(p))
    if [p.get("name") for p in projects] != [p.get("name") for p in facts.get("projects") or []]:
        notes.append("Moved the projects that use the job's technologies to the top.")
    if matched:
        notes.append(f"Listed the skills this job asks for first: {', '.join(matched[:10])}.")
    missing = [s for s in job["required_skills"] if s.lower() not in {m.lower() for m in matched}]
    if missing:
        notes.append(
            f"Not added (not in your profile): {', '.join(missing[:10])}. Add them to your profile only if you genuinely have them."
        )

    summary = facts.get("summary") or ""
    if not summary:
        edu = _education_phrase(facts)
        bits = []
        if edu:
            bits.append(f"{edu}")
        if matched:
            bits.append(f"with skills in {_join(matched[:5])}")
        if bits:
            summary = " ".join(bits) + f", seeking a {job['title']} role."
            summary = summary[0].upper() + summary[1:]
    return {
        "header": {
            "name": facts.get("full_name", ""),
            "email": facts.get("email", ""),
            "phone": facts.get("phone", ""),
            "location": facts.get("location", ""),
            "links": [u for u in (facts.get("linkedin_url"), facts.get("github_url"), facts.get("portfolio_url")) if u],
        },
        "target": {"title": job["title"], "company": job["company"]},
        "summary": summary,
        "skills": matched + others,
        "highlighted_skills": matched,
        "experience": experience,
        "projects": projects,
        "education": facts.get("education")
        or (
            [
                {
                    "institution": facts.get("university", ""),
                    "degree": facts.get("degree", ""),
                    "end_year": facts.get("graduation_year"),
                    "grade": f"CGPA: {facts['cgpa']}" if facts.get("cgpa") else "",
                }
            ]
            if facts.get("university") or facts.get("degree")
            else []
        ),
        "certifications": facts.get("certifications") or [],
        "tailoring_notes": notes,
    }


# ------------------------------------------------------------------------------- cover letter
def build_cover_letter(facts: dict[str, Any], job: dict[str, Any], tone: str) -> str:
    tone = tone if tone in TONES else "professional"
    matched, _ = relevant_skills(facts, job["required_skills"], job["preferred_skills"])
    job_skills = {s.lower() for s in job["required_skills"] + job["preferred_skills"]}
    proj = best_project(facts, job_skills)
    exp = (facts.get("experience") or [None])[0]
    edu = _education_phrase(facts)
    name = facts.get("full_name") or ""
    title, company = job["title"], job["company"] or "your company"

    opening = {
        "professional": f"I am writing to apply for the {title} position at {company}.",
        "concise": f"I'd like to apply for the {title} role at {company}.",
        "technical": f"I am applying for the {title} role at {company}, where I can contribute to backend and engineering work.",
        "internship": f"I am excited to apply for the {title} opportunity at {company} and to learn from your team.",
    }[tone]
    paras = [opening]
    background = []
    if edu:
        background.append(f"I hold a {edu}" if facts.get("degree") else f"I studied at {edu}")
    if matched:
        background.append(f"my skills include {_join(matched[:6])}, which match what this role asks for")
    if background:
        paras.append((" and ".join(background) + ".")[0].upper() + (" and ".join(background) + ".")[1:])
    if exp and (exp.get("title") or exp.get("company")):
        line = f"As {exp.get('title') or 'a team member'}{' at ' + exp['company'] if exp.get('company') else ''}"
        hl = exp.get("highlights") or []
        hl = sorted(hl, key=lambda h: -_relevance(h, job_skills))
        paras.append(
            line + (f", I {hl[0][0].lower() + hl[0][1:].rstrip('.')}." if hl else ", I gained practical experience relevant to this role.")
        )
    if proj and tone != "concise":
        tech = _join((proj.get("technologies") or [])[:4])
        desc = proj.get("description") or (proj.get("highlights") or [""])[0]
        sentence = f"One relevant project is {proj.get('name')}" + (f", built with {tech}" if tech else "") + "."
        if desc:
            sentence += f" {desc.rstrip('.')}."
        paras.append(sentence)
    closing = {
        "professional": f"I would welcome the opportunity to discuss how I can contribute to {company}. Thank you for your consideration.",
        "concise": "Thank you for your time. I look forward to hearing from you.",
        "technical": "I would be glad to walk through my code and design decisions in a technical conversation. Thank you for your time.",
        "internship": "I am eager to learn, contribute and grow with your team. Thank you for considering my application.",
    }[tone]
    paras.append(closing)
    greeting = "Dear Hiring Team,"
    signoff = f"Sincerely,\n{name}" if name else "Sincerely,"
    return "\n\n".join([greeting, *paras, signoff])


# ---------------------------------------------------------------------------------- answers
def build_answers(facts: dict[str, Any], job: dict[str, Any], questions: list[str]) -> list[dict[str, Any]]:
    matched, _ = relevant_skills(facts, job["required_skills"], job["preferred_skills"])
    job_skills = {s.lower() for s in job["required_skills"] + job["preferred_skills"]}
    proj = best_project(facts, job_skills)
    edu = _education_phrase(facts)
    company = job["company"] or "your company"
    items: list[dict[str, Any]] = []
    for q in questions:
        ql = q.lower()
        needs: list[str] = []
        if "why do you want" in ql or "work here" in ql:
            ans = f"The {job['title']} role at {company} fits the work I want to do"
            ans += f": it uses {_join(matched[:4])}, which I have worked with." if matched else "."
            ans += f" I would like to learn more about {company}'s products and team."
            needs.append("Add one specific, true reason about the company (product, mission, team).")
        elif "why should we hire" in ql:
            parts = []
            if matched:
                parts.append(f"I already work with {_join(matched[:5])}")
            if proj:
                parts.append(
                    f"I built {proj.get('name')}"
                    + (f" using {_join(proj.get('technologies', [])[:3])}" if proj.get("technologies") else "")
                )
            if edu:
                parts.append(f"I have a {edu}")
            ans = (". ".join(parts) + ".") if parts else ""
            if not parts:
                needs.append("Add skills, projects or education to your profile to generate this answer.")
        elif "tell us about yourself" in ql or "about yourself" in ql:
            ans = facts.get("summary") or ""
            if not ans:
                bits = [f"I am {facts['full_name']}" if facts.get("full_name") else "", f"a {edu}" if edu else ""]
                ans = ", ".join(b for b in bits if b)
                if matched:
                    ans += f". I work with {_join(matched[:5])}"
                ans = (ans + ".") if ans else ""
            if not ans:
                needs.append("Add a summary to your profile.")
        elif "strength" in ql:
            top = matched[:3] or facts.get("skills", [])[:3]
            ans = f"My technical strengths are {_join(top)}." if top else ""
            if not ans:
                needs.append("Add skills to your profile.")
            else:
                needs.append("Optionally add a personal strength with a real example.")
        elif "project" in ql:
            if proj:
                ans = f"{proj.get('name')}: {proj.get('description') or ''}".strip().rstrip(":")
                if proj.get("technologies"):
                    ans += f" Technologies: {', '.join(proj['technologies'])}."
                if proj.get("highlights"):
                    ans += " " + " ".join(h.rstrip(".") + "." for h in proj["highlights"][:3])
            else:
                ans = ""
                needs.append("Add a project to your profile.")
        elif "salary" in ql:
            if facts.get("min_salary"):
                ans = (
                    f"My expected salary is from {facts['min_salary']:,} {facts.get('salary_currency') or ''}".strip()
                    + ", and I am open to discussing it based on the full role and benefits."
                )
            else:
                ans = "I am open to discussing salary based on the role's responsibilities and the company's salary range."
                needs.append("Set a minimum salary in your profile if you want a specific figure.")
        elif "join" in ql or "start" in ql or "notice" in ql:
            ans = f"I can join {facts['availability']}." if facts.get("availability") else ""
            if not ans:
                needs.append("Set your availability (e.g. 'immediately' or 'after 2 weeks') in your profile.")
        else:
            ans = ""
            needs.append("Custom question: write this answer yourself.")
        items.append(
            {"question": q, "answer": ans.strip(), "needs_input": bool(needs) and not ans.strip(), "notes": needs, "approved": False}
        )
    return items


# --------------------------------------------------------------------------------- rendering
def resume_to_text(c: dict[str, Any]) -> str:
    h = c.get("header", {})
    lines = [h.get("name", ""), " | ".join(x for x in [h.get("email"), h.get("phone"), h.get("location"), *h.get("links", [])] if x), ""]
    if c.get("summary"):
        lines += ["SUMMARY", c["summary"], ""]
    if c.get("skills"):
        lines += ["SKILLS", ", ".join(c["skills"]), ""]
    if c.get("experience"):
        lines.append("EXPERIENCE")
        for e in c["experience"]:
            dates = f"{e.get('start_date', '')} - {'Present' if e.get('current') else e.get('end_date', '')}".strip(" -")
            lines.append(" | ".join(x for x in [e.get("title"), e.get("company"), dates] if x))
            if e.get("description"):
                lines.append(e["description"])
            lines += [f"- {b}" for b in e.get("highlights", [])]
        lines.append("")
    if c.get("projects"):
        lines.append("PROJECTS")
        for p in c["projects"]:
            lines.append(" | ".join(x for x in [p.get("name"), ", ".join(p.get("technologies", [])), p.get("url")] if x))
            if p.get("description"):
                lines.append(p["description"])
            lines += [f"- {b}" for b in p.get("highlights", [])]
        lines.append("")
    if c.get("education"):
        lines.append("EDUCATION")
        for ed in c["education"]:
            years = " - ".join(str(y) for y in [ed.get("start_year"), ed.get("end_year")] if y)
            lines.append(" | ".join(str(x) for x in [ed.get("degree"), ed.get("institution"), years, ed.get("grade")] if x))
        lines.append("")
    if c.get("certifications"):
        lines.append("CERTIFICATIONS")
        lines += [f"- {' | '.join(x for x in [ct.get('name'), ct.get('issuer'), ct.get('date')] if x)}" for ct in c["certifications"]]
    return "\n".join(lines).strip() + "\n"


def answers_to_text(items: list[dict[str, Any]]) -> str:
    return "\n\n".join(f"Q: {i['question']}\nA: {i.get('answer') or '(not answered yet)'}" for i in items) + "\n"


def document_text(doc_type: str, content: dict[str, Any]) -> str:
    if doc_type == "tailored_resume":
        return resume_to_text(content)
    if doc_type == "cover_letter":
        return content.get("text", "")
    return answers_to_text(content.get("items", []))


_SECTION_RE = re.compile(r"^[A-Z][A-Z &]{2,}$")


def render_docx(text: str, title: str = "") -> bytes:
    import docx
    from docx.shared import Pt

    document = docx.Document()
    style = document.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if i == 0 and title == "resume" and line.strip():
            document.add_heading(line.strip(), level=1)
        elif _SECTION_RE.match(line.strip()):
            document.add_heading(line.strip().title(), level=2)
        elif line.startswith("- "):
            document.add_paragraph(line[2:], style="List Bullet")
        else:
            document.add_paragraph(line)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def render_pdf(text: str, title: str = "") -> bytes:
    from xml.sax.saxutils import escape

    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=title or "ApplyFlow document",
        author="ApplyFlow",
    )
    styles = getSampleStyleSheet()
    flow: list[Any] = []
    bullets: list[Any] = []

    def flush() -> None:
        nonlocal bullets
        if bullets:
            flow.append(ListFlowable(bullets, bulletType="bullet", leftIndent=12))
            bullets = []

    for i, line in enumerate(text.splitlines()):
        stripped = line.strip()
        if line.startswith("- "):
            bullets.append(ListItem(Paragraph(escape(line[2:]), styles["BodyText"])))
            continue
        flush()
        if not stripped:
            flow.append(Spacer(1, 4))
        elif i == 0 and title == "resume":
            flow.append(Paragraph(escape(stripped), styles["Title"]))
        elif _SECTION_RE.match(stripped):
            flow.append(Paragraph(escape(stripped.title()), styles["Heading3"]))
        else:
            flow.append(Paragraph(escape(stripped), styles["BodyText"]))
    flush()
    doc.build(flow)
    return buf.getvalue()
