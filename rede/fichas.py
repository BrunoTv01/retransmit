"""Define o que cada módulo mostra: abas da ficha/formulário, colunas e filtros da lista."""
from .models import Ativo, DadoRegulatorio, Estacao, Manutencao, ProcessoSEI


def par(titulo, campos):
    return titulo, campos.split()


MODULOS = {
    "estacoes": {
        "modelo": Estacao, "titulo": "Estações", "sobre": "Rede de transmissão", "artigo": "Ficha da estação",
        "intro": "Acompanhe a rede e mantenha cada estação atualizada.", "novo": "Nova estação",
        "abas": [
            par("Identificação e localização", "nome uf municipio servico status endereco cep latitude longitude "
                "raio_km mancha mancha_norte mancha_sul mancha_leste mancha_oeste"),
            par("Operação e responsáveis", "situacao outorga equipe responsavel canal_fisico canal_virtual "
                "potencia_projeto potencia_operacao sfn id_sfn sfn_com"),
            par("Transmissão e recepção", "tx_fabricante tx_modelo tx_homologacao antena_tx_fabricante "
                "antena_tx_modelo azimute linha_fabricante linha_comprimento rx_fabricante rx_modelo "
                "antena_rx_fabricante antena_rx_diametro"),
            par("Infraestrutura", "torre_tipo torre_altura torre_proprietario terreno_proprietario abrigo_tipo "
                "abrigo_proprietario ar_condicionado ar_fabricante ar_modelo telemetria segurada"),
            par("Contratos e despesas", "contrato_entidade contrato_processo contrato_validade resp_energia "
                "resp_agua resp_aluguel resp_iptu"),
            par("Documentos", "anexo_contrato anexo_autorizacao"),
            par("Observações", "comentarios"),
        ],
        "colunas": [("Estação / localização", "nome", "endereco"), ("UF", "uf"), ("Serviço", "servico"),
                    ("Canal físico", "canal_fisico"), ("Canal virtual", "canal_virtual"),
                    ("Situação", "situacao"), ("Equipe", "equipe")],
        "filtros": ["uf", "servico", "status", "equipe"], "relacoes": ["equipe"],
    },
    "manutencoes": {
        "modelo": Manutencao, "titulo": "Manutenções", "sobre": "Atendimentos da rede", "artigo": "Relatório",
        "intro": "Pesquise os atendimentos e consulte os relatórios da rede.", "novo": "Novo relatório",
        "abas": [
            par("Atendimento", "estacao data tipo equipe criado_por criado_em reclamacao servico_realizado"),
            par("Medições técnicas", "potencia_direta potencia_refletida excitacao cn recepcao id_sfn"),
        ],
        "colunas": [("Cidade / UF", "estacao", "pk"), ("Data da manutenção", "data"), ("Tipo", "tipo"),
                    ("Equipe técnica", "equipe")],
        "filtros": ["tipo", "equipe"], "relacoes": ["estacao", "equipe"], "painel": "painel_manutencoes",
    },
    "inventario": {
        "modelo": Ativo, "titulo": "Inventário", "sobre": "Cadastros da rede", "artigo": "Ativo do inventário",
        "intro": "Equipamentos de cada estação, com patrimônio e número de série.", "novo": "Novo ativo",
        "abas": [par("Dados", "estacao equipe descricao patrimonio serie foto comentarios")],
        "colunas": [("Ativo", "descricao"), ("Estação", "estacao"), ("Patrimônio", "patrimonio"),
                    ("Série", "serie"), ("Equipe", "equipe")],
        "filtros": ["equipe"], "relacoes": ["estacao", "equipe"],
    },
    "regulatorios": {
        "modelo": DadoRegulatorio, "titulo": "Dados regulatórios", "sobre": "Cadastros da rede",
        "artigo": "Dados regulatórios", "intro": "Licenças, prazos e documentação de cada estação.",
        "novo": "Novo registro",
        "abas": [
            par("Identificação e localização", "estacao numero_anatel nome_fantasia local_especifico endereco "
                "bairro latitude longitude"),
            par("Titular e programação", "titular cnpj geradora geradora_cidade geradora_uf"),
            par("Licenciamento e serviço", "status_anatel prazo validade emissao fistel cidade_outorga carater "
                "finalidade servico canal frequencia classe categoria irradiacao fase"),
            par("Plano Básico", "pb_municipio pb_uf"),
            par("Transmissores", "tx_fabricante tx_modelo tx_homologacao tx_potencia_kw aux_fabricante aux_modelo "
                "aux_homologacao aux_potencia_kw"),
            par("Antenas e sistema irradiante", "antena_fabricante antena_modelo antena_tipo polarizacao ganho_dbd "
                "azimute tilt hci altitude erp_kw"),
            par("Linhas de transmissão", "linha_fabricante linha_modelo linha_comprimento"),
            par("Documentos", "licenca_url conformidade_emissao conformidade_vencimento anexo_licenca "
                "anexo_conformidade"),
            par("Observações", "observacao comentarios"),
        ],
        "colunas": [("Cidade", "estacao"), ("Serviço", "servico"), ("Canal", "canal"),
                    ("Situação Anatel", "status_anatel"), ("Validade", "validade"), ("Prazo", "prazo")],
        "filtros": ["servico", "status_anatel"], "relacoes": ["estacao"], "painel": "painel_regulatorio",
        "atencao": {
            "licenciados": "Canal licenciado", "vencidas": "Licenças vencidas", "a_vencer": "Vencem em até 90 dias",
            "sem_validade": "Sem validade informada", "prazos": "Prazos vencidos ou em até 30 dias",
            "rni_a_vencer": "RNI a vencer em 90 dias", "rni_vencidos": "RNI vencido",
            "rni_sem_data": "RNI anexado sem data",
        },
    },
    "controles-sei": {
        "modelo": ProcessoSEI, "titulo": "Processos SEI", "sobre": "Controle de processos", "artigo": "Processo SEI",
        "intro": "Acompanhe os processos, os prazos e as respostas da rede.", "novo": "Novo processo",
        "abas": [par("Identificação e controle", "cidade orgao origem status numero assunto prazo_dias "
                     "data_referencia vencimento anexo observacoes")],
        "colunas": [("Processo", "numero", "cidade"), ("Órgão", "orgao"), ("Origem", "origem"),
                    ("Status", "status"), ("Data de referência", "data_referencia"), ("Vencimento", "vencimento"),
                    ("Prazo", "situacao_prazo")],
        "filtros": ["status", "orgao", "origem"], "relacoes": ["cidade"], "painel": "painel_sei",
        "atencao": {"sem_data": "Em andamento sem data"},
    },
}
