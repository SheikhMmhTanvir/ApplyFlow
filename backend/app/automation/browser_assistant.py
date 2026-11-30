"""Playwright form autofill with strict safety rules.

Rules enforced here (in addition to the service-level consent checks):
* only http(s) URLs on an explicit domain allowlist (AUTOMATION_ALLOWED_DOMAINS);
* robots.txt is honoured for the application URL;
* a fresh, isolated browser context per run (no shared cookies, no stored credentials);
* if a CAPTCHA, login form or anti-bot challenge is detected, the run stops and the user
  is told to continue manually. Nothing is bypassed;
* only fields that map to verified profile data are filled; unknown questions are listed
  for the user and left empty;
* the form is submitted only when ``submit=True`` (which the service allows only after
  explicit user approval and when ENABLE_AUTO_SUBMISSION is on), and a submission is
  reported as confirmed only if a confirmation message is detected on the resulting page.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

CAPTCHA_SELECTORS = (
    "iframe[src*='recaptcha']",
    "iframe[src*='hcaptcha']",
    "iframe[src*='challenges.cloudflare.com']",
    ".g-recaptcha",
    ".h-captcha",
    ".cf-turnstile",
    "[data-sitekey]",
    "#challenge-form",
)
CONFIRMATION_RE = re.compile(
    r"(thank(s| you) for (applying|your application)|application (has been |was )?(received|submitted)|"
    r"we('ve| have) received your application|successfully submitted)",
    re.I,
)

# (field key, label/name/id regex)
FIELD_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("first_name", re.compile(r"first[\s_-]?name|given[\s_-]?name|fname", re.I)),
    ("last_name", re.compile(r"last[\s_-]?name|family[\s_-]?name|surname|lname", re.I)),
    ("full_name", re.compile(r"full[\s_-]?name|your name|\bname\b", re.I)),
    ("email", re.compile(r"e-?mail", re.I)),
    ("phone", re.compile(r"phone|mobile|\btel\b", re.I)),
    ("linkedin_url", re.compile(r"linkedin", re.I)),
    ("github_url", re.compile(r"github", re.I)),
    ("portfolio_url", re.compile(r"portfolio|website|personal (site|url)", re.I)),
    ("location", re.compile(r"\blocation\b|\bcity\b", re.I)),
    ("cover_letter", re.compile(r"cover[\s_-]?letter|additional information|message to", re.I)),
]
FILE_RESUME_RE = re.compile(r"resume|\bcv\b|curriculum", re.I)
NOT_PERSON_NAME_RE = re.compile(r"company|organi[sz]ation|school|university|employer|reference", re.I)


class AutomationBlocked(Exception):
    """The page cannot be automated safely; the user must continue manually."""


@dataclass
class AutofillResult:
    status: str  # filled | blocked | failed | submitted_confirmed | submitted_unverified
    filled: list[dict[str, str]] = field(default_factory=list)
    needs_manual: list[str] = field(default_factory=list)
    skipped_optional: list[str] = field(default_factory=list)
    log: list[dict[str, Any]] = field(default_factory=list)
    screenshot: str = ""
    confirmation_text: str = ""
    reason: str = ""

    def add(self, msg: str, **data: Any) -> None:
        self.log.append({"msg": msg, **data})


def domain_allowed(url: str, allowed: list[str]) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    return any(host == d or host.endswith("." + d) for d in allowed)


async def robots_allows(url: str, user_agent: str, transport: httpx.AsyncBaseTransport | None = None) -> bool:
    parsed = urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    rp = RobotFileParser()
    try:
        async with httpx.AsyncClient(timeout=10, transport=transport, headers={"User-Agent": user_agent}) as client:
            resp = await client.get(f"{origin}/robots.txt")
    except httpx.HTTPError:
        return False
    if resp.status_code in (401, 403):
        return False
    if resp.status_code >= 400:
        return True
    rp.parse(resp.text.splitlines())
    return rp.can_fetch(user_agent, url)


def field_values(facts: dict[str, Any], cover_letter: str) -> dict[str, str]:
    name = (facts.get("full_name") or "").strip()
    first, _, last = name.partition(" ")
    return {
        "first_name": first,
        "last_name": last,
        "full_name": name,
        "email": facts.get("email") or "",
        "phone": facts.get("phone") or "",
        "linkedin_url": facts.get("linkedin_url") or "",
        "github_url": facts.get("github_url") or "",
        "portfolio_url": facts.get("portfolio_url") or "",
        "location": facts.get("location") or "",
        "cover_letter": cover_letter,
    }


async def _describe(el: Any) -> str:
    return await el.evaluate(
        """(e) => {
            const parts = [e.name || '', e.id || '', e.getAttribute('aria-label') || '', e.placeholder || ''];
            if (e.id) { const l = document.querySelector(`label[for="${CSS.escape(e.id)}"]`); if (l) parts.unshift(l.innerText); }
            const wrap = e.closest('label'); if (wrap) parts.unshift(wrap.innerText);
            return parts.join(' | ');
        }"""
    )


async def _detect_blockers(page: Any) -> str | None:
    for sel in CAPTCHA_SELECTORS:
        if await page.locator(sel).count():
            return "A CAPTCHA / anti-bot challenge is present"
    if await page.locator("input[type=password]").count():
        return "The page requires signing in"
    return None


async def run_autofill(
    *,
    url: str,
    facts: dict[str, Any],
    resume_path: Path | None,
    cover_letter: str = "",
    submit: bool = False,
    robots_transport: httpx.AsyncBaseTransport | None = None,
) -> AutofillResult:
    settings = get_settings()
    result = AutofillResult(status="failed")
    if not domain_allowed(url, settings.allowed_automation_domains):
        result.status, result.reason = "blocked", "The application site is not on the automation allowlist"
        result.add(result.reason, url=url)
        return result
    if not await robots_allows(url, settings.HTTP_USER_AGENT, robots_transport):
        result.status, result.reason = "blocked", "robots.txt does not permit automated access to this page"
        result.add(result.reason, url=url)
        return result

    from playwright.async_api import Error as PlaywrightError
    from playwright.async_api import async_playwright

    settings.ensure_storage()
    shot = settings.evidence_dir / f"{uuid.uuid4().hex}.png"
    values = field_values(facts, cover_letter)
    launch: dict[str, Any] = {"headless": settings.BROWSER_HEADLESS}
    if settings.BROWSER_EXECUTABLE_PATH:
        launch["executable_path"] = settings.BROWSER_EXECUTABLE_PATH
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(**launch)
            context = await browser.new_context(user_agent=settings.HTTP_USER_AGENT, accept_downloads=False)
            page = await context.new_page()
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                result.add("Opened application page", url=url)
                blocker = await _detect_blockers(page)
                if blocker:
                    result.status, result.reason = "blocked", blocker + "; continue manually in your browser."
                    result.add(result.reason)
                    await page.screenshot(path=str(shot), full_page=True)
                    result.screenshot = shot.name
                    return result
                used: set[str] = set()
                inputs = page.locator("input:not([type=hidden]):not([type=submit]):not([type=button]), textarea, select")
                for i in range(await inputs.count()):
                    el = inputs.nth(i)
                    if not await el.is_visible() and await el.get_attribute("type") != "file":
                        continue
                    desc = await _describe(el)
                    etype = (await el.get_attribute("type") or "").lower()
                    if etype == "file":
                        if FILE_RESUME_RE.search(desc) and resume_path and resume_path.exists() and "resume" not in used:
                            await el.set_input_files(str(resume_path))
                            used.add("resume")
                            result.filled.append({"field": "resume", "label": desc[:80], "value": resume_path.name})
                        continue
                    if etype in ("checkbox", "radio"):
                        if await el.evaluate("e => e.required"):
                            result.needs_manual.append(desc[:120])
                        continue
                    key = next((k for k, pat in FIELD_PATTERNS if pat.search(desc)), None)
                    if key == "full_name" and NOT_PERSON_NAME_RE.search(desc):
                        key = None
                    value = values.get(key or "", "")
                    if key and value and key not in used:
                        tag = await el.evaluate("e => e.tagName.toLowerCase()")
                        if tag == "select":
                            if await el.evaluate("e => e.required"):
                                result.needs_manual.append(desc[:120])
                            continue
                        await el.fill(value)
                        used.add(key)
                        preview = value if key != "cover_letter" else value[:40] + "..."
                        result.filled.append({"field": key, "label": desc[:80], "value": preview})
                    else:
                        required = await el.evaluate("e => e.required || e.getAttribute('aria-required') === 'true'")
                        if required:
                            result.needs_manual.append(desc[:120])
                        elif key:
                            result.skipped_optional.append(desc[:120])
                result.add("Filled fields", count=len(result.filled), manual=len(result.needs_manual))
                result.status = "filled"
                if submit:
                    try:
                        await _submit(page, result)
                    except AutomationBlocked as exc:
                        result.status, result.reason = "blocked", str(exc)
                        result.add(result.reason)
                await page.screenshot(path=str(shot), full_page=True)
                result.screenshot = shot.name
                if not submit and not settings.BROWSER_HEADLESS:
                    result.add("Waiting for you to review and submit in the open browser window")
                    await page.wait_for_event("close", timeout=settings.BROWSER_REVIEW_TIMEOUT_SECONDS * 1000)
            finally:
                await context.close()
                await browser.close()
    except AutomationBlocked as exc:
        result.status, result.reason = "blocked", str(exc)
        result.add(result.reason)
    except PlaywrightError as exc:
        msg = str(exc).splitlines()[0][:300]
        if "Timeout" in msg and result.status == "filled":
            result.add("Review window closed or timed out")
        else:
            result.status, result.reason = "failed", f"Browser automation error: {msg}"
            result.add(result.reason)
    return result


async def _submit(page: Any, result: AutofillResult) -> None:
    if result.needs_manual:
        raise AutomationBlocked("Some required questions need your own answers; submission was not attempted. Complete the form manually.")
    button = page.locator("button[type=submit], input[type=submit]").first
    if not await button.count():
        button = page.get_by_role("button", name=re.compile(r"submit|apply", re.I)).first
    if not await button.count():
        raise AutomationBlocked("No submit button found; submit manually.")
    await button.click()
    result.add("Clicked submit")
    try:
        await page.wait_for_load_state("networkidle", timeout=20000)
    except Exception:  # noqa: BLE001 - the confirmation check below decides the outcome
        result.add("Page did not reach network idle within 20s")
    blocker = await _detect_blockers(page)
    if blocker:
        result.status, result.reason = "blocked", blocker + " after submitting; finish manually."
        return
    body = await page.inner_text("body")
    match = CONFIRMATION_RE.search(body)
    if match:
        result.status = "submitted_confirmed"
        result.confirmation_text = match.group(0)
        result.add("Confirmation detected", text=match.group(0))
    else:
        result.status = "submitted_unverified"
        result.reason = "No confirmation message was detected. Check your email or the employer site before marking as applied."
        result.add(result.reason)
