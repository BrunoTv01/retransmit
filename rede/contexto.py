from django.conf import settings


def sistema(request):
    return {"SISTEMA_NOME": settings.SISTEMA_NOME, "DEMONSTRACAO": settings.DEMONSTRACAO}
