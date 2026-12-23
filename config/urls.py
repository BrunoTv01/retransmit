from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import include, path
from django.views.generic import RedirectView

admin.site.site_header = admin.site.site_title = "Administração da Rede RF"

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="estacoes")),
    path("entrar/", auth.LoginView.as_view(redirect_authenticated_user=True), name="login"),
    path("sair/", auth.LogoutView.as_view(), name="logout"),
    path("admin/", admin.site.urls),
    path("portal/", include("rede.urls")),
]
