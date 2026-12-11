import os
import sys
import unittest
from types import SimpleNamespace
from typing import cast

from omero.clients import BaseClient

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from session_manager.time_helpers import minutes_to_millis, timeout_update_millis
from session_manager.session_helpers import Session, SessionManager, clean_description, sort_sessions


class RType:
    def __init__(self, val):
        self.val = val


# noinspection pep8-naming
class FakeService:
    def __init__(self, description=None, sessions=()):
        self._inputs = {Session.DESCRIPTION_KEY: RType(description)} if description else {}
        self._sessions = list(sessions)
        self.set_input_calls = []
        self.closed = []
        self.created = None

    def getInput(self, uuid, key):
        return self._inputs.get(key)

    def setInput(self, uuid, key, value):
        self.set_input_calls.append((uuid, key, value))

    def getMyOpenSessions(self):
        return self._sessions

    def createUserSession(self, time_to_live, time_to_idle, group):
        self.created = (time_to_live, time_to_idle, group)
        return FakeSession(99, "new-uuid")

    def closeSession(self, session):
        self.closed.append(session)


class FakeClient:
    def __init__(self, session_uuid="current", description=None, sessions=()):
        self._uuid = session_uuid
        self.service = FakeService(description, sessions)
        self.service.closed = []
        self.security_password = None
        self.submitted = []
        self.sf = SimpleNamespace(
            getSessionService=lambda: self.service,
            setSecurityPassword=lambda pw: setattr(self, "security_password", pw),
        )

    @property
    def spoof(self) -> BaseClient:
        return cast(BaseClient, self)  # type: ignore

    # noinspection pep8-naming
    def getSessionId(self):
        return self._uuid

    def submit(self, request):
        self.submitted.append(request)


class FakeSession:
    def __init__(self, sid, uuid, message=None, started=0, group="mygroup"):
        self.id = RType(sid)
        self.uuid = RType(uuid)
        self.message = RType(message) if message is not None else None
        self.started = RType(started)
        self.timeToLive = RType(0)
        self.timeToIdle = RType(600)
        self.userAgent = RType("OMERO.web")
        self.details = SimpleNamespace(group=SimpleNamespace(name=RType(group)))


class SessionHelpersTest(unittest.TestCase):
    def test_row_hides_uuid_and_shows_description(self):
        client = FakeClient(description="my description")
        row = Session(FakeSession(1, "secret-uuid")).to_row(client.spoof)
        self.assertNotIn("secret-uuid", repr(row))
        self.assertEqual(row["description"], "my description")
        self.assertEqual(row["group"], "mygroup")
        self.assertFalse(row["current"])

    def test_row_current_and_undescribed(self):
        row = Session(FakeSession(1, "abc")).to_row(FakeClient("abc").spoof)
        self.assertTrue(row["current"])
        self.assertEqual(row["description"], "")

    def test_sort(self):
        sessions = [Session(FakeSession(i, "x", started=s)) for i, s in [(1, 1000), (2, 2000), (3, 1500)]]
        self.assertEqual([s.id for s in sort_sessions(sessions)], [2, 3, 1])

    def test_find_session(self):
        client = FakeClient("b", sessions=[FakeSession(1, "a"), FakeSession(2, "b")])
        manager = SessionManager(client.spoof)
        self.assertEqual(manager.find_session(2).id, 2)
        self.assertIsNone(manager.find_session(3))
        self.assertEqual(manager.find_session().id, 2)  # no id means the current session

    def test_group_name_fallbacks(self):
        no_details = FakeSession(1, "a")
        no_details.details = None
        self.assertEqual(Session(no_details).group_name, "")
        no_group = FakeSession(1, "a")
        no_group.details = SimpleNamespace(group=None)
        self.assertEqual(Session(no_group).group_name, "")

    def test_get_description_error_propagates(self):
        client = FakeClient()

        def fail(uuid, key):
            raise RuntimeError("boom")

        client.service.getInput = fail
        with self.assertRaises(RuntimeError):
            Session(FakeSession(1, "a")).get_description(client.service)

    def test_set_description(self):
        client = FakeClient()
        session = Session(FakeSession(1, "abc"))
        session.set_description(client.service, "hello")
        session.set_description(client.service, "")
        (uuid, key, value), (_, _, removed) = client.service.set_input_calls
        self.assertEqual((uuid, key, value.val), ("abc", Session.DESCRIPTION_KEY, "hello"))
        self.assertEqual(removed.val, "")  # empty description clears the description

    def test_set_timeouts_only_sets_given_values(self):
        client = FakeClient()
        session = Session(FakeSession(1, "abc"))
        session.set_timeouts(client.spoof, 60000, None)
        request = client.submitted[0]
        self.assertEqual(request.session, "abc")
        self.assertEqual(request.timeToLive.val, 60000)
        self.assertIsNone(request.timeToIdle)

    def test_create_session(self):
        client = FakeClient("current")
        session = SessionManager(client.spoof).create_session(1000, 2000, "grp", "desc")
        self.assertEqual(session.id, 99)
        self.assertEqual(client.service.created, (1000, 2000, "grp"))
        self.assertEqual(client.security_password, "current")
        self.assertEqual(client.service.set_input_calls[0][2].val, "desc")

    def test_create_session_without_description(self):
        client = FakeClient()
        SessionManager(client.spoof).create_session()
        self.assertEqual(client.service.set_input_calls, [])

    def test_close_session(self):
        client = FakeClient()
        session = Session(FakeSession(1, "a"))
        SessionManager(client.spoof).close_session(session)
        self.assertEqual(client.service.closed, [session.raw])

    def test_find_sessions(self):
        client = FakeClient(sessions=[FakeSession(1, "a"), FakeSession(2, "b"), FakeSession(3, "c")])
        found = SessionManager(client.spoof).find_sessions([1, 3, 4])
        self.assertEqual(sorted(found), [1, 3])

    def test_is_current(self):
        session = Session(FakeSession(1, "abc"))
        self.assertTrue(session.is_current(FakeClient("abc").spoof))
        self.assertFalse(session.is_current(FakeClient("other").spoof))

    def test_set_timeouts_idle_only(self):
        client = FakeClient().spoof
        Session(FakeSession(1, "abc")).set_timeouts(client, None, 5000)
        request = client.submitted[0]
        self.assertIsNone(request.timeToLive)
        self.assertEqual(request.timeToIdle.val, 5000)

    def test_rows(self):
        client = FakeClient("b", sessions=[FakeSession(1, "a", started=1), FakeSession(2, "b", started=2)])
        rows = SessionManager(client.spoof).rows
        self.assertEqual([r["id"] for r in rows], [2, 1])  # most recent first
        self.assertEqual([r["current"] for r in rows], [True, False])
        self.assertNotIn("uuid", rows[0])

    def test_close_sessions_by_ids(self):
        sessions = [FakeSession(1, "a"), FakeSession(2, "current"), FakeSession(3, "c")]
        client = FakeClient("current", sessions=sessions)
        closed, errors = SessionManager(client.spoof).close_sessions_by_ids([1, 2, 4])
        self.assertEqual(closed, [1])
        self.assertEqual(client.service.closed, [sessions[0]])
        self.assertEqual(errors, [(2, "Cannot remove the current session"), (4, "Session not found")])

    def test_close_sessions_by_ids_reports_exceptions(self):
        client = FakeClient("current", sessions=[FakeSession(1, "a"), FakeSession(3, "c")])
        error = RuntimeError("boom")

        def close(session):
            if session.id.val == 1:
                raise error
            client.service.closed.append(session)

        client.service.closeSession = close
        closed, errors = SessionManager(client.spoof).close_sessions_by_ids([1, 3])
        self.assertEqual(closed, [3])
        self.assertEqual(errors, [(1, error)])

    def test_minutes_to_millis(self):
        self.assertEqual(minutes_to_millis(""), 0)
        self.assertEqual(minutes_to_millis(None), 0)
        self.assertEqual(minutes_to_millis("10"), 600000)
        self.assertEqual(minutes_to_millis(1.5), 90000)
        self.assertEqual(minutes_to_millis(-1.5), -90000)
        self.assertEqual(minutes_to_millis(0), 0)
        for bad in ("abc", "nan"):
            with self.assertRaises(ValueError):
                minutes_to_millis(bad)

    def test_timeout_update_millis(self):
        self.assertIsNone(timeout_update_millis(""))
        self.assertIsNone(timeout_update_millis(None))
        self.assertEqual(timeout_update_millis("5"), 300000)
        self.assertEqual(timeout_update_millis("0"), 0)
        for bad in ("abc", "nan"):
            with self.assertRaises(ValueError):
                timeout_update_millis(bad)

    def test_clean_description(self):
        self.assertEqual(clean_description("  hi "), "hi")
        self.assertEqual(clean_description(""), "")
        with self.assertRaises(ValueError):
            clean_description("x" * 101)
        with self.assertRaises(ValueError):
            clean_description(None)


if __name__ == "__main__":
    unittest.main()
