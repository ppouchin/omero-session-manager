Session Manager Web App
=======================

OMERO.web app to manage your open sessions:

- list open sessions
- create a new session (``createUserSession``, optionally described, in a group, with optional timeouts)
- show and edit each session's time to live and idle timeout (``UpdateSessionTimeoutRequest``;
  the server caps values at its `configured maximum
  <https://omero.readthedocs.io/en/stable/sysadmins/config.html#omero-sessions-max-user-time-to-idle>`_
  and non-admins cannot disable a timeout)
- describe a session (``ISession`` cannot update ``Session.message``, so the description is stored
  in the session input environment under ``session_manager.description`` via ``setInput``)
- remove selected sessions (the current one is protected)
- UUIDs are masked like in a password manager: use **Show** (auto-hides after 10 s) or **Copy**

UUIDs are never part of the list response or the page. Sessions are addressed by
numeric id, and a UUID is only returned by ``POST api/sessions/<id>/uuid/`` on demand.

Install
-------

.. code-block:: bash

    pip install -e .
    omero config append omero.web.apps '"session_manager"'

Restart ``omero-web`` and open ``http://localhost:4080/session_manager/``.

API
---

.. list-table::
   :header-rows: 1
   :widths: 10 30 60

   * - Method
     - Path
     - Purpose
   * - GET
     - ``api/groups/``
     - list the user's groups
   * - GET
     - ``api/sessions/``
     - list sessions (no UUID)
   * - POST
     - ``api/sessions/create/``
     - body ``{"description": "...", "timeToLiveMinutes": 60, "timeToIdleMinutes": 10, "group": "..."}``
       (all optional; 0/empty = server default). No password needed:
       ``setSecurityPassword`` accepts the current session UUID
   * - POST
     - ``api/sessions/<id>/uuid/``
     - reveal one UUID
   * - POST
     - ``api/sessions/<id>/timeouts/``
     - body ``{"timeToLiveMinutes": 60, "timeToIdleMinutes": 10}`` (at least one, > 0)
   * - POST
     - ``api/sessions/<id>/description/``
     - body ``{"description": "..."}``
   * - POST
     - ``api/sessions/delete/``
     - body ``{"ids": [1, 2]}``

Tests
-----

.. code-block:: bash

    python -m unittest discover -s tests -p "test_*.py"
