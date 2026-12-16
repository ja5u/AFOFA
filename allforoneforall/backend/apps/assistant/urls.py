from django.urls import path

from apps.assistant import views

urlpatterns = [
    path("interpret/", views.interpret_query, name="assistant-interpret"),
    path("sessions/", views.list_sessions, name="assistant-sessions"),
    path("sessions/create/", views.create_search_session, name="assistant-session-create"),
    path("sessions/<uuid:session_id>/", views.get_session, name="assistant-session"),
    path("sessions/<uuid:session_id>/graphs/", views.get_session_graph, name="assistant-session-graph"),
    path("sessions/<uuid:session_id>/ask/", views.ask_about_products, name="assistant-session-ask"),
    path("categories/", views.categories, name="catalog-categories"),
]
