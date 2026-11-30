"""Candidate profile schemas."""

from __future__ import annotations

import re
import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import RemotePreference
from app.schemas.common import ORMModel

_URL_RE = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.I)
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _check_url(v: str) -> str:
    v = (v or "").strip()
    if v and not _URL_RE.match(v):
        raise ValueError("must be an http(s) URL")
    return v


class EducationItem(BaseModel):
    institution: str = Field(default="", max_length=300)
    degree: str = Field(default="", max_length=300)
    field_of_study: str = Field(default="", max_length=200)
    start_year: int | None = Field(default=None, ge=1950, le=2100)
    end_year: int | None = Field(default=None, ge=1950, le=2100)
    grade: str = Field(default="", max_length=50)


class ExperienceItem(BaseModel):
    title: str = Field(default="", max_length=200)
    company: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=200)
    start_date: str = Field(default="", max_length=20, description="YYYY-MM or YYYY")
    end_date: str = Field(default="", max_length=20, description="YYYY-MM, YYYY or empty when current")
    current: bool = False
    description: str = Field(default="", max_length=4000)
    highlights: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("start_date", "end_date")
    @classmethod
    def _date(cls, v: str) -> str:
        v = v.strip()
        if v and not re.match(r"^\d{4}(-\d{2})?$", v):
            raise ValueError("use YYYY or YYYY-MM")
        return v


class ProjectItem(BaseModel):
    name: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=4000)
    technologies: list[str] = Field(default_factory=list, max_length=50)
    url: str = Field(default="", max_length=500)
    highlights: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        return _check_url(v)


class CertificationItem(BaseModel):
    name: str = Field(default="", max_length=300)
    issuer: str = Field(default="", max_length=200)
    date: str = Field(default="", max_length=20)
    url: str = Field(default="", max_length=500)

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        return _check_url(v)


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50)
    location: str | None = Field(default=None, max_length=200)
    linkedin_url: str | None = Field(default=None, max_length=500)
    github_url: str | None = Field(default=None, max_length=500)
    portfolio_url: str | None = Field(default=None, max_length=500)
    summary: str | None = Field(default=None, max_length=3000)
    university: str | None = Field(default=None, max_length=300)
    degree: str | None = Field(default=None, max_length=300)
    graduation_year: int | None = Field(default=None, ge=1950, le=2100)
    cgpa: str | None = Field(default=None, max_length=20)
    education: list[EducationItem] | None = Field(default=None, max_length=20)
    experience: list[ExperienceItem] | None = Field(default=None, max_length=50)
    projects: list[ProjectItem] | None = Field(default=None, max_length=50)
    certifications: list[CertificationItem] | None = Field(default=None, max_length=50)
    skills: list[str] | None = Field(default=None, max_length=200)
    preferred_job_titles: list[str] | None = Field(default=None, max_length=30)
    preferred_locations: list[str] | None = Field(default=None, max_length=30)
    remote_preference: RemotePreference | None = None
    min_salary: int | None = Field(default=None, ge=0)
    salary_currency: str | None = Field(default=None, max_length=10)
    employment_types: list[str] | None = Field(default=None, max_length=10)
    availability: str | None = Field(default=None, max_length=200)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if v and not _EMAIL_RE.match(v):
            raise ValueError("invalid email address")
        return v

    @field_validator("linkedin_url", "github_url", "portfolio_url")
    @classmethod
    def _urls(cls, v: str | None) -> str | None:
        return None if v is None else _check_url(v)

    @field_validator("cgpa")
    @classmethod
    def _cgpa(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if v and not re.match(r"^\d{1,2}(\.\d{1,3})?(\s*/\s*\d{1,2}(\.\d{1,3})?)?$", v):
            raise ValueError("CGPA must look like 3.75 or 3.75/4.00")
        return v

    @field_validator("skills", "preferred_job_titles", "preferred_locations", "employment_types")
    @classmethod
    def _clean_list(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        out: list[str] = []
        for item in v:
            item = item.strip()[:120]
            if item and item.lower() not in {o.lower() for o in out}:
                out.append(item)
        return out


class ProfileOut(ORMModel):
    id: uuid.UUID
    full_name: str
    email: str
    phone: str
    location: str
    linkedin_url: str
    github_url: str
    portfolio_url: str
    summary: str
    university: str
    degree: str
    graduation_year: int | None
    cgpa: str
    education: list[EducationItem]
    experience: list[ExperienceItem]
    projects: list[ProjectItem]
    certifications: list[CertificationItem]
    skills: list[str]
    preferred_job_titles: list[str]
    preferred_locations: list[str]
    remote_preference: RemotePreference
    min_salary: int | None
    salary_currency: str
    employment_types: list[str]
    availability: str
    completeness: int
    created_at: datetime
    updated_at: datetime
