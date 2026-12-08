from django.urls import path

from hub.console import views

app_name = "console"

urlpatterns = [
    path("", views.dashboard, name="home"),
    path("recherche/", views.search, name="search"),
    path("applications/", views.applications, name="applications"),
    path("applications/nouvelle/", views.application_create, name="application_add"),
    path("applications/<int:pk>/", views.application_detail, name="application"),
    path("comptes/", views.users, name="users"),
    path("comptes/<int:pk>/", views.user_action, name="user_action"),
    path("connexions/", views.logins, name="logins"),
    path("paiements/", views.payments, name="payments"),
    path("journal/", views.journal, name="journal"),
    path("parametres/", views.settings_view, name="settings"),
    path("categories/", views.categories, name="categories"),
    path("filtres/", views.filters_view, name="filters"),
    path("tris/", views.sorts_view, name="sorts"),
    path("publicites/", views.ads, name="ads"),
    path("sections/", views.home_sections, name="sections"),
    path("notifications/", views.notices, name="notices"),
]
