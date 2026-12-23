from django.urls import path, re_path

from . import views as v

M = r"(?P<modulo>estacoes|manutencoes|inventario|regulatorios|controles-sei)"

urlpatterns = [
    path("", v.estacoes, name="estacoes"),
    path("mapa/", v.mapa, name="mapa"),
    path("cobertura/", v.cobertura, name="cobertura"),
    path("cobertura/<int:pk>/", v.cobertura_editar, name="cobertura_editar"),
    path("manutencoes/dashboard/", v.painel_manutencoes, name="painel_manutencoes"),
    path("regulatorios/dashboard/", v.painel_regulatorio, name="painel_regulatorio"),
    path("controles-sei/dashboard/", v.painel_sei, name="painel_sei"),
    path("administracao/", v.administracao, name="administracao"),
    path("arquivo/<str:modelo>/<int:pk>/<str:campo>/", v.arquivo, name="arquivo"),
    path("manutencoes/<int:pk>/fotos/", v.foto_nova, name="foto_nova"),
    re_path(rf"^{M}/$", v.lista, name="lista"),
    re_path(rf"^{M}/novo/$", v.editar, name="novo"),
    re_path(rf"^{M}/exportar/$", v.exportar, name="exportar"),
    re_path(rf"^{M}/(?P<pk>\d+)/$", v.detalhe, name="detalhe"),
    re_path(rf"^{M}/(?P<pk>\d+)/editar/$", v.editar, name="editar"),
]
