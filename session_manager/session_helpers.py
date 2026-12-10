from omero.api import ISessionPrx
from omero.clients import BaseClient
from omero.cmd import UpdateSessionTimeoutRequest
from omero.api import ISessionPrx
from omero.model import SessionI
from omero.rtypes import rlong, rstring

from typing import Any

MAX_DESCRIPTION_LENGTH = 100


class Session:
    """A simple wrapper around omero.model.SessionI to make it easier to work with."""

    # ISession has no way to update Session.message, so the description is kept in the
    # session input environment under this key.
    DESCRIPTION_KEY = "session_manager.description"

    def __init__(self, session: SessionI):
        """Wrap an omero.model.SessionI object."""
        self._session = session

    @staticmethod
    def _unwrap(value: Any) -> Any:
        """Return the raw value of an OMERO rtype, or the value itself."""
        return getattr(value, "val", value)

    @property
    def raw(self) -> SessionI:
        """Return the underlying omero.model.SessionI object."""
        return self._session

    @property
    def id(self) -> int:
        """Return the numeric id of this session."""
        return self._unwrap(self._session.id)

    @property
    def uuid(self) -> str:
        """Return the UUID of this session."""
        return self._unwrap(self._session.uuid)

    @property
    def time_to_live(self) -> int:
        """Return the timeToLive of this session in milliseconds."""
        return self._unwrap(self._session.timeToLive)

    @property
    def time_to_idle(self) -> int:
        """Return the timeToIdle of this session in milliseconds."""
        return self._unwrap(self._session.timeToIdle)

    @property
    def started(self) -> int:
        """Return the epoch milliseconds when this session was started."""
        return self._unwrap(self._session.started)

    @property
    def user_agent(self) -> str:
        """Return the user agent string of this session."""
        return self._unwrap(self._session.userAgent)

    @property
    def group_name(self) -> str:
        """Return the name of the group this session belongs to."""
        details = self._unwrap(self._session.details)
        if details is None:
            return ""
        group = self._unwrap(details.group)
        if group is None:
            return ""
        return self._unwrap(group.name)

    def is_current(self, client: BaseClient) -> bool:
        """Return True if this session is the one currently used by the given client."""
        return client.getSessionId() == self.uuid

    def get_description(self, service: ISessionPrx) -> str:
        """Return the description of this session, or an empty string."""
        try:
            value = self._unwrap(service.getInput(self.uuid, Session.DESCRIPTION_KEY))
        except Exception:
            return ""
        return str(value) if value is not None else ""

    def set_description(self, service: ISessionPrx, description: str) -> None:
        """Set the description of this session, or remove it if empty."""
        # A null value removes the key.
        service.setInput(self.uuid, Session.DESCRIPTION_KEY, rstring(description) if description else None)

    def set_timeouts(self, client: BaseClient, time_to_live: int | None, time_to_idle: int | None) -> None:
        """Update the timeToLive and/or timeToIdle of this session."""

        request = UpdateSessionTimeoutRequest()
        if time_to_live is not None:
            request.timeToLive = rlong(time_to_live)
        if time_to_idle is not None:
            request.timeToIdle = rlong(time_to_idle)
        request.session = self.uuid
        # Raises omero.CmdError if the server answers with an error.
        client.submit(request)

    def to_row(self, client: BaseClient) -> dict[str, Any]:
        """Describe this session for the client. The UUID is deliberately omitted."""
        started = self.started
        return {
            "id": self.id,
            "group": self.group_name,
            "timeToLive": self.time_to_live,
            "timeToIdle": self.time_to_idle,
            "description": self.get_description(get_session_service(client)),
            "userAgent": self.user_agent,
            "started": started,
            "current": self.is_current(client),
        }


def get_session_service(client: BaseClient) -> ISessionPrx:
    """Return the session service for the given client."""
    return client.sf.getSessionService()


def sort_sessions(sessions: list[Session], key: str = "started", descending: bool = True) -> list[Session]:
    """Sort a list of Session objects by the given attribute."""
    return sorted(sessions, key=lambda s: getattr(s, key), reverse=descending)


def clean_description(description: Any) -> str:
    """Validate and normalise a session description. Raises ValueError if invalid."""
    if not isinstance(description, str):
        raise ValueError("Description must be a string")
    description = description.strip()
    if len(description) > MAX_DESCRIPTION_LENGTH:
        raise ValueError(
            "Description is too long (max %d characters)" % MAX_DESCRIPTION_LENGTH
        )
    return description


class SessionManager:
    """A simple wrapper around the session service to make it easier to work with."""

    def __init__(self, client: BaseClient):
        self.client: BaseClient = client
        self.session_service: ISessionPrx = get_session_service(client)

    @property
    def sessions(self) -> list[Session]:
        """Return a list of Session objects for the current client, sorted by start time."""
        return sort_sessions([Session(s) for s in self.session_service.getMyOpenSessions()])

    @property
    def rows(self) -> list[dict[str, Any]]:
        """Return a list of session rows for the current client."""
        return [s.to_row(self.client) for s in self.sessions]

    def create_session(self, time_to_live: int = 0, time_to_idle: int = 0, group: str | None = None, description: str | None = None) -> Session:
        """Create a new session for the current client, optionally with timeouts, group, and description.
        If time_to_live or time_to_idle is 0, the server will apply its default timeouts.
        If group is None, the current group will be used.
        If description is None or empty, no description will be set."""
        # createUserSession needs the "has password" flag. setSecurityPassword
        # The server accepts the UUID of a live session as credentials, so no password is needed.
        self.client.sf.setSecurityPassword(self.client.getSessionId())
        session = Session(self.session_service.createUserSession(time_to_live, time_to_idle, group))
        if description:
            session.set_description(self.session_service, description)
        return session

    def close_session(self, session: Session) -> None:
        """Close the given session."""
        self.session_service.closeSession(session.raw)

    def close_sessions_by_ids(self, session_ids: list[int]) -> tuple[list[int], list[tuple[int, str | Exception]]]:
        """Close sessions matching the given IDs. Return (closed_ids, errors)."""
        found_sessions = self.find_sessions(session_ids)
        closed: list[int] = []
        errors: list[tuple[int, str | Exception]] = []

        for session_id in session_ids:
            session = found_sessions.get(session_id)
            if session is None:
                errors.append((session_id, "Session not found"))
            elif session.is_current(self.client):
                errors.append((session.id, "Cannot remove the current session"))
            else:
                try:
                    self.close_session(session)
                    closed.append(session.id)
                except Exception as exc:
                    errors.append((session_id, exc))
        return closed, errors

    def find_session(self, session_id: int | None = None) -> Session | None:
        """Return the Session object with the given numeric id, or None. If session_id is None, return the current session."""
        sessions = self.sessions
        if session_id is not None:
            for session in sessions:
                if session.id == session_id:
                    return session
        else:
            for session in sessions:
                if session.is_current(self.client):
                    return session
        return None

    def find_sessions(self, session_ids: list[int]) -> dict[int, Session]:
        """Return a dictionary mapping session IDs to Session objects with the given numeric ids."""
        return {s.id: s for s in self.sessions if s.id in session_ids}
