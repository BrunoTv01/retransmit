from django.contrib import admin

from . import models as m


@admin.register(m.Equipe)
class EquipeAdmin(admin.ModelAdmin):
    search_fields = ["nome"]


@admin.register(m.Cidade)
class CidadeAdmin(admin.ModelAdmin):
    list_display = ["nome", "uf", "codigo_ibge", "populacao", "cobertura"]
    list_filter = ["uf", "cobertura"]
    search_fields = ["nome", "codigo_ibge"]
    autocomplete_fields = ["atendida_por"]


@admin.register(m.Estacao)
class EstacaoAdmin(admin.ModelAdmin):
    list_display = ["nome", "uf", "servico", "canal_fisico", "status", "situacao", "equipe"]
    list_filter = ["status", "situacao", "servico", "uf", "equipe"]
    search_fields = ["nome", "endereco"]
    autocomplete_fields = ["municipio", "equipe"]


class FotoInline(admin.TabularInline):
    model = m.FotoManutencao
    extra = 0


@admin.register(m.Manutencao)
class ManutencaoAdmin(admin.ModelAdmin):
    list_display = ["id", "estacao", "data", "tipo", "equipe"]
    list_filter = ["tipo", "equipe"]
    search_fields = ["estacao__nome", "servico_realizado"]
    autocomplete_fields = ["estacao", "equipe"]
    inlines = [FotoInline]


@admin.register(m.Ativo)
class AtivoAdmin(admin.ModelAdmin):
    list_display = ["descricao", "estacao", "patrimonio", "serie", "equipe"]
    list_filter = ["equipe"]
    search_fields = ["descricao", "patrimonio", "serie", "estacao__nome"]
    autocomplete_fields = ["estacao", "equipe"]


@admin.register(m.DadoRegulatorio)
class DadoRegulatorioAdmin(admin.ModelAdmin):
    list_display = ["id", "estacao", "servico", "canal", "status_anatel", "validade"]
    list_filter = ["status_anatel", "servico"]
    search_fields = ["estacao__nome", "fistel", "numero_anatel"]
    autocomplete_fields = ["estacao"]


@admin.register(m.ProcessoSEI)
class ProcessoAdmin(admin.ModelAdmin):
    list_display = ["numero", "cidade", "orgao", "origem", "status", "vencimento"]
    list_filter = ["status", "orgao", "origem"]
    search_fields = ["numero", "assunto", "cidade__nome"]
    autocomplete_fields = ["cidade"]
