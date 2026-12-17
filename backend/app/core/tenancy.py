"""Per-user data isolation ("tenant scoping") enforced at the ORM layer.

Every query on a user-owned table is automatically restricted to the current user's
profile, so a route or service that forgets a ``WHERE profile_id = ...`` still cannot
read or change another user's rows.

How the current tenant is chosen, for each ORM statement:

1. ``session.info["tenant"]`` if set. Request sessions start as :data:`NOBODY` (sees no
   user data) and the auth dependency switches them to the signed-in user's profile id.
2. otherwise the :data:`_current` context variable. The auth dependency sets it too, so
   sessions opened inside a request (e.g. by the automation pipeline) inherit the user.
3. the context variable defaults to :data:`SYSTEM` (no filter), used by background jobs,
   CLI tools and tests, which must pass profile ids explicitly when creating rows.

New rows of owned tables get ``profile_id`` filled from the tenant (or their parent
application) on flush; writing a row for a different profile raises an error.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

SYSTEM = "system"
NOBODY = uuid.UUID(int=0)

Tenant = uuid.UUID | str
_current: ContextVar[Tenant] = ContextVar("applyflow_tenant", default=SYSTEM)


class TenantViolationError(RuntimeError):
    pass


def set_context_tenant(tenant: Tenant) -> None:
    _current.set(tenant)


def get_context_tenant() -> Tenant:
    return _current.get()


def tenant_of(session: Session) -> Tenant:
    return session.info.get("tenant", _current.get())


def set_session_tenant(session: Session, tenant: Tenant) -> None:
    session.info["tenant"] = tenant


@contextmanager
def tenant_scope(profile_id: uuid.UUID) -> Iterator[None]:
    """Run a block (e.g. a scheduled per-user task) as one user."""
    token = _current.set(profile_id)
    try:
        yield
    finally:
        _current.reset(token)


@contextmanager
def system_scope(session: Session) -> Iterator[Session]:
    """Temporarily lift scoping on *session* (admin statistics, account deletion)."""
    missing = object()
    previous = session.info.get("tenant", missing)
    session.info["tenant"] = SYSTEM
    try:
        yield session
    finally:
        if previous is missing:
            session.info.pop("tenant", None)
        else:
            session.info["tenant"] = previous


def _owned_models() -> tuple[list[type[Any]], type[Any]]:
    from app.models import (
        Application,
        ApplicationDocument,
        ApplicationEvent,
        AutomationRun,
        CandidateProfile,
        CandidateSkill,
        JobMatch,
        Notification,
        Reminder,
        Resume,
        SavedSearch,
        UserSetting,
    )

    owned = [
        Application,
        ApplicationDocument,
        ApplicationEvent,
        AutomationRun,
        CandidateSkill,
        JobMatch,
        Notification,
        Reminder,
        Resume,
        SavedSearch,
        UserSetting,
    ]
    return owned, CandidateProfile


_installed = False


def install() -> None:
    """Register the global session hooks (idempotent)."""
    global _installed
    if _installed:
        return
    _installed = True
    owned, profile_model = _owned_models()
    owned_set = tuple(owned)

    @event.listens_for(Session, "do_orm_execute")
    def _scope_statements(state: ORMExecuteState) -> None:
        if not (state.is_select or state.is_update or state.is_delete):
            return
        if state.is_column_load or state.is_relationship_load:
            return  # criteria already propagate from the parent statement
        tenant = tenant_of(state.session)
        if tenant == SYSTEM:
            return
        pid = tenant
        options = [with_loader_criteria(m, lambda cls: cls.profile_id == pid, include_aliases=True) for m in owned]
        options.append(with_loader_criteria(profile_model, lambda cls: cls.id == pid, include_aliases=True))
        state.statement = state.statement.options(*options)

    @event.listens_for(Session, "before_flush")
    def _stamp_owner(session: Session, _ctx: Any, _instances: Any) -> None:
        tenant = tenant_of(session)
        for obj in session.new:
            if not isinstance(obj, owned_set):
                continue
            if getattr(obj, "profile_id", None) is None:
                parent = getattr(obj, "application", None) or getattr(obj, "profile", None)
                parent_pid = getattr(parent, "profile_id", None) if parent is not None and not isinstance(parent, profile_model) else None
                if parent is not None and isinstance(parent, profile_model):
                    parent_pid = parent.id
                if parent_pid is not None:
                    obj.profile_id = parent_pid
                elif isinstance(tenant, uuid.UUID) and tenant != NOBODY:
                    obj.profile_id = tenant
            if isinstance(tenant, uuid.UUID) and obj.profile_id is not None and obj.profile_id != tenant:
                raise TenantViolationError(f"Refusing to write a {type(obj).__name__} owned by another user")
            if tenant == NOBODY:
                raise TenantViolationError("Not signed in")
