from django.urls import re_path

from . import views

urlpatterns = [
    re_path(r"^$", views.index, name="session_manager_index"),
    re_path(
        r"^api/groups/$",
        views.api_groups_list,
        name="session_manager_groups"
    ),
    re_path(
        r"^api/sessions/$",
        views.api_sessions_list,
        name="session_manager_sessions"
    ),
    re_path(
        r"^api/sessions/create/$",
        views.api_session_create,
        name="session_manager_session_create",
    ),
    re_path(
        r"^api/sessions/delete/$",
        views.api_sessions_delete,
        name="session_manager_sessions_delete",
    ),
    re_path(
        r"^api/sessions/(?P<session_id>\d+)/uuid/$",
        views.api_session_uuid,
        name="session_manager_session_uuid",
    ),
    re_path(
        r"^api/sessions/(?P<session_id>\d+)/timeouts/$",
        views.api_session_timeouts,
        name="session_manager_session_timeouts",
    ),
    re_path(
        r"^api/sessions/(?P<session_id>\d+)/description/$",
        views.api_session_description,
        name="session_manager_session_description",
    ),
]
