import json

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST

from omeroweb.decorators import login_required

from omero.gateway import BlitzGateway, ExperimenterWrapper

from typing import Any, Callable

from .time_helpers import minutes_to_millis, timeout_update_millis
from .session_helpers import SessionManager, sort_sessions, clean_description


class BadRequest(Exception):
    pass


def _json(payload: dict[str, Any], status: int = 200) -> JsonResponse:
    response = JsonResponse(payload, status=status)
    response["Cache-Control"] = "no-store"
    return response


def _body(request: HttpRequest) -> dict[str, Any]:
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        raise BadRequest("Invalid JSON body")
    if not isinstance(data, dict):
        raise BadRequest("Invalid JSON body")
    return data


CMD_ERRORS = {
    "no-update-performed": "No change: the values are already set (or capped by the server maximum)",
    "no-session": "Session not found",
}


def _error_text(exc: BaseException) -> str:
    """Ice exceptions stringify to a full server stack trace; keep the message."""
    err = getattr(exc, "err", None)  # omero.CmdError
    if err is not None and getattr(err, "name", None):
        return CMD_ERRORS.get(err.name, err.name)
    return getattr(exc, "message", None) or str(exc).split("\n")[0]


def _guard(func: Callable):
    """Turn exceptions into JSON error responses."""

    def wrapper(request, *args, **kwargs):
        try:
            return func(request, *args, **kwargs)
        except BadRequest as exc:
            return _json({"ok": False, "error": str(exc)}, 400)
        except Exception as exc:
            return _json({"ok": False, "error": _error_text(exc)}, 500)

    wrapper.__name__ = func.__name__
    return wrapper


@login_required()
def index(request: HttpRequest, conn: BlitzGateway, **kwargs) -> HttpResponse:
    user: ExperimenterWrapper = conn.getUser()
    context = {
        "firstName": user.firstName,
        "lastName": user.lastName,
    }
    return render(request, "session_manager/index.html", context)


@login_required()
@require_GET
@_guard
def api_sessions_list(request: HttpRequest, conn: BlitzGateway, **kwargs) -> JsonResponse:
    """Return a list of open sessions for the current user."""
    session_manager = SessionManager(conn.c)
    sessions = session_manager.sessions
    sessions = sort_sessions(sessions, key="started", descending=True)
    rows = [s.to_row(conn.c) for s in sessions]
    return _json({"ok": True, "sessions": rows})


@login_required()
@require_POST
@_guard
def api_session_uuid(request: HttpRequest, session_id: str | int, conn: BlitzGateway, **kwargs) -> JsonResponse:
    """Return one session UUID, only when explicitly requested."""
    session_manager = SessionManager(conn.c)
    session = session_manager.find_session(int(session_id))
    if session is None:
        return _json({"ok": False, "error": "Session not found"}, 404)
    return _json({"ok": True, "uuid": session.uuid})


@login_required()
@require_POST
@_guard
def api_session_description(request: HttpRequest, session_id: str | int, conn: BlitzGateway, **kwargs) -> JsonResponse:
    """Change the description of an open session."""
    try:
        description = clean_description(_body(request).get("description", ""))
    except ValueError as exc:
        raise BadRequest(str(exc))

    session_manager = SessionManager(conn.c)
    session = session_manager.find_session(int(session_id))
    if session is None:
        return _json({"ok": False, "error": "Session not found"}, 404)
    session.set_description(session_manager.session_service, description)
    return _json({"ok": True, "id": int(session_id), "description": description})


@login_required()
@require_POST
@_guard
def api_session_timeouts(request: HttpRequest, session_id: str | int, conn: BlitzGateway, **kwargs) -> JsonResponse:
    """Change timeToLive and/or timeToIdle of an open session."""
    data = _body(request)
    try:
        time_to_live = timeout_update_millis(data.get("timeToLiveMinutes"))
        time_to_idle = timeout_update_millis(data.get("timeToIdleMinutes"))
    except ValueError as exc:
        raise BadRequest(str(exc))
    if time_to_live is None and time_to_idle is None:
        raise BadRequest("Provide timeToLiveMinutes and/or timeToIdleMinutes")

    session_manager = SessionManager(conn.c)
    session = session_manager.find_session(int(session_id))
    if session is None:
        return _json({"ok": False, "error": "Session not found"}, 404)

    session.set_timeouts(session_manager.client, time_to_live, time_to_idle)
    return _json({"ok": True, "id": int(session_id)})


@login_required()
@require_POST
@_guard
def api_session_create(request: HttpRequest, conn: BlitzGateway, **kwargs) -> JsonResponse:
    """Open a new session for the current user, optionally described."""
    data = _body(request)
    try:
        description = clean_description(data.get("description", ""))
        time_to_live = minutes_to_millis(data.get("timeToLiveMinutes"))
        time_to_idle = minutes_to_millis(data.get("timeToIdleMinutes"))
    except ValueError as exc:
        raise BadRequest(str(exc))

    session_manager = SessionManager(conn.c)
    group = conn.getEventContext().groupName
    # createUserSession needs the "has password" flag. setSecurityPassword
    # accepts the UUID of a live session as credentials, so no password is needed.
    conn.c.sf.setSecurityPassword(conn.c.getSessionId())
    # 0 lets the server apply its default timeouts.
    session = session_manager.create_session(time_to_live, time_to_idle, group, description)
    return _json({"ok": True, "id": session.id, "description": description})


@login_required()
@require_POST
@_guard
def api_sessions_delete(request: HttpRequest, conn: BlitzGateway, **kwargs) -> JsonResponse:
    """Close one or more sessions, except the current one."""
    session_ids = _body(request).get("ids")
    if not isinstance(session_ids, list) \
            or not session_ids \
            or not all(isinstance(i, int) and not isinstance(i, bool) for i in session_ids):
        raise BadRequest("'ids' must be a non-empty list of session ids")

    session_manager = SessionManager(conn.c)
    found_sessions = session_manager.find_sessions(session_ids)

    closed, errors = [], []
    for session_id in session_ids:
        session = found_sessions.get(session_id)
        if session is None:
            errors.append({"id": session_id, "error": "Session not found"})
        elif session.is_current(conn.c):
            errors.append({"id": session.id, "error": "Cannot remove the current session"})
        else:
            try:
                session_manager.close_session(session)
                closed.append(session.id)
            except Exception as exc:
                errors.append({"id": session_id, "error": _error_text(exc)})
    return _json({"ok": not errors, "closed": closed, "errors": errors})
