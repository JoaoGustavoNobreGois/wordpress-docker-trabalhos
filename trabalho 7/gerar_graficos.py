"""Gera os gráficos da comparação dos algoritmos de busca P2P."""

import argparse
import csv
from itertools import product
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import PercentFormatter

from experimentos import CACHES_AMPLIADOS, TTLS_AMPLIADOS


TOPOLOGIAS = {"anel": "Anel", "grade": "Grade", "comunidades": "Comunidades"}
CACHE = {"frio": "Cache frio", "repeticao": "Busca repetida"}
TTLS = (2, 5, 10)
ALGORITMOS = {
    "flooding": ("Inundação", "#23599D", ""),
    "informed_flooding": ("Inundação informada", "#90B9DA", "///"),
    "random_walk": ("Passeio aleatório", "#AA4422", ""),
    "informed_random_walk": ("Passeio informado", "#E4AE80", "///"),
}
RESULTADOS = Path(__file__).resolve().parent / "resultados"
CACHE_AMPLIADO = {"frio": "Vazio", "vizinho": "Em um vizinho", "repeticao": "Na origem"}


def carregar(resultados, caches, ttls):
    with (resultados / "resumo.csv").open(encoding="utf-8", newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo))
    dados = {
        (linha["cache"], linha["topologia"], linha["algoritmo"], int(linha["ttl"])): linha
        for linha in linhas
    }
    esperado = set(product(caches, TOPOLOGIAS, ALGORITMOS, ttls))
    if dados.keys() != esperado or len(dados) != len(linhas):
        raise ValueError(f"resumo.csv deve conter os {len(esperado)} cenários do experimento, sem duplicatas")
    return dados


def gerar():
    dados = carregar(RESULTADOS, CACHE, TTLS)
    destino = RESULTADOS / "graficos"
    destino.mkdir(exist_ok=True)
    for campo, titulo, unidade, imagem in (
        ("mensagens_media", "Mensagens trocadas por busca", "Média de mensagens", "mensagens.png"),
        ("taxa_sucesso", "Taxa de sucesso das buscas", "Buscas bem-sucedidas", "taxa-sucesso.png"),
        ("nos_media", "Nós envolvidos por busca", "Média de nós", "nos-envolvidos.png"),
    ):
        fig, paines = plt.subplots(2, 3, figsize=(11.9, 7.1), sharex=True, sharey=True)
        fig.subplots_adjust(left=0.10, right=0.98, top=0.82, bottom=0.19, wspace=0.15, hspace=0.34)
        fig.suptitle(titulo, y=0.965, fontsize=20, fontweight="bold")
        fig.text(0.5, 0.898, "20 buscas por cenário, incluindo 4 recursos ausentes",
                 ha="center", color="#444444")

        posicoes = range(len(TTLS))
        largura = 0.19
        for eixo, (cache, topologia) in zip(paines.flat, product(CACHE, TOPOLOGIAS)):
            for indice, (algoritmo, (rotulo, cor, hachura)) in enumerate(ALGORITMOS.items()):
                valores = [float(dados[cache, topologia, algoritmo, ttl][campo]) for ttl in TTLS]
                eixo.bar([p + (indice - 1.5) * largura for p in posicoes], valores, largura,
                         color=cor, edgecolor="#263446", linewidth=0.45, hatch=hachura, label=rotulo)
            eixo.set_title(f"{TOPOLOGIAS[topologia]} · {CACHE[cache]}", fontsize=11, pad=8)
            eixo.set_xticks(posicoes, TTLS)
            eixo.grid(axis="y", color="#DDE3EA")
            eixo.set_axisbelow(True)
            eixo.spines[["top", "right"]].set_visible(False)

        if campo == "taxa_sucesso":
            paines[0, 0].set_ylim(0, 1)
            paines[0, 0].yaxis.set_major_formatter(PercentFormatter(xmax=1))
        else:
            paines[0, 0].set_ylim(bottom=0)

        fig.supylabel(unidade, x=0.025, fontsize=10)
        fig.supxlabel("TTL (saltos disponíveis)", y=0.10, fontsize=10)
        fig.legend(*paines[0, 0].get_legend_handles_labels(),
                   loc="lower center", bbox_to_anchor=(0.5, 0.019), ncol=4, frameon=False)
        fig.savefig(destino / imagem, dpi=160, facecolor="white")
        plt.close(fig)


def painel(titulo, subtitulo, unidade, eixo_x):
    fig, eixos = plt.subplots(1, 3, figsize=(11.5, 4.1), sharey=True)
    fig.subplots_adjust(left=0.10, right=0.985, top=0.75, bottom=0.27, wspace=0.18)
    fig.suptitle(titulo, y=0.97, fontsize=18, fontweight="bold")
    fig.text(0.5, 0.87, subtitulo, ha="center", fontsize=10, color="#444444")
    fig.supylabel(unidade, x=0.027, fontsize=10)
    fig.supxlabel(eixo_x, y=0.13, fontsize=10)
    for eixo, nome in zip(eixos, TOPOLOGIAS.values()):
        eixo.set_title(nome, fontsize=11, pad=8)
        eixo.grid(axis="y", color="#DDE3EA")
        eixo.set_axisbelow(True)
        eixo.spines[["top", "right"]].set_visible(False)
    return fig, dict(zip(TOPOLOGIAS, eixos))


def salvar_painel(fig, eixo, destino):
    itens, rotulos = eixo.get_legend_handles_labels()
    fig.legend(itens, rotulos, loc="lower center", bbox_to_anchor=(0.5, 0.024),
               ncol=len(rotulos), frameon=False, fontsize=9)
    fig.savefig(destino, dpi=145, facecolor="white")
    plt.close(fig)


def curvas_ttl(dados, destino, campo, titulo, subtitulo, unidade, percentual=False):
    fig, eixos = painel(titulo, subtitulo, unidade, "TTL (saltos disponíveis)")
    for topologia, eixo in eixos.items():
        for algoritmo, marcador in (("flooding", "o"), ("random_walk", "s")):
            rotulo, cor, _ = ALGORITMOS[algoritmo]
            valores = [float(dados["frio", topologia, algoritmo, ttl][campo]) for ttl in TTLS_AMPLIADOS]
            eixo.plot(TTLS_AMPLIADOS, valores, marker=marcador, color=cor, linewidth=2, label=rotulo)
        eixo.set_xticks(TTLS_AMPLIADOS)
    eixo = eixos["anel"]
    eixo.set_ylim(bottom=0, top=1.05 if percentual else None)
    if percentual:
        eixo.yaxis.set_major_formatter(PercentFormatter(xmax=1, decimals=0))
    salvar_painel(fig, eixo, destino)


def comparar_cache(dados, destino):
    fig, eixos = painel("Onde o cache ajuda a encontrar o recurso?",
                        "TTL 5 · 132 pedidos por recursos existentes em cada cenário",
                        "Recursos existentes encontrados", "Onde a localização foi preparada")
    posicoes = list(range(len(CACHES_AMPLIADOS)))
    largura = 0.19
    for topologia, eixo in eixos.items():
        for indice, (algoritmo, (rotulo, cor, hachura)) in enumerate(ALGORITMOS.items()):
            valores = [float(dados[cache, topologia, algoritmo, 5]["taxa_sucesso_existentes"])
                       for cache in CACHES_AMPLIADOS]
            eixo.bar([p + (indice - 1.5) * largura for p in posicoes], valores, largura,
                     label=rotulo, color=cor, hatch=hachura, edgecolor="#263446", linewidth=0.5)
        eixo.set_xticks(posicoes, [CACHE_AMPLIADO[cache] for cache in CACHES_AMPLIADOS], fontsize=9)
    eixo = eixos["anel"]
    eixo.set_ylim(0, 1.05)
    eixo.yaxis.set_major_formatter(PercentFormatter(xmax=1, decimals=0))
    salvar_painel(fig, eixo, destino)


def comparar_repeticoes(dados, destino):
    fig, eixos = painel("Custo acumulado de repetir a mesma consulta",
                        "Recursos existentes · inclui a primeira busca · ambas as estratégias encontram todos os recursos",
                        "Média de mensagens acumuladas", "Número de consultas pelo mesmo recurso")
    consultas = range(1, 7)
    for topologia, eixo in eixos.items():
        frio = dados["frio", topologia, "flooding", 15]
        quente = dados["repeticao", topologia, "informed_flooding", 5]
        if any(float(cenario["taxa_sucesso_existentes"]) != 1 for cenario in (frio, quente)):
            raise ValueError("A comparação de repetições exige sucesso em todas as consultas existentes")
        custo_frio = float(frio["mensagens_existentes_media"])
        preparo = float(quente["mensagens_aquecimento_existentes_media"])
        repeticao = float(quente["mensagens_existentes_media"])
        eixo.plot(consultas, [n * custo_frio for n in consultas], "o-", color="#23599D",
                  label="Inundação com cache vazio (TTL 15)")
        eixo.plot(consultas, [preparo + (n - 1) * repeticao for n in consultas], "s--", color="#AA4422",
                  label="Inundação informada (preparo + repetições)")
        eixo.set_xticks(consultas)
    eixos["anel"].set_ylim(bottom=0)
    salvar_painel(fig, eixos["anel"], destino)


def gerar_ampliado():
    resultados = RESULTADOS / "ampliado"
    dados = carregar(resultados, CACHES_AMPLIADOS, TTLS_AMPLIADOS)
    destino = resultados / "graficos"
    destino.mkdir(exist_ok=True)
    curvas_ttl(dados, destino / "alcance-por-ttl.png", "taxa_sucesso_existentes",
               "Alcance da busca por TTL", "Cache vazio · 132 pedidos por recursos existentes em cada cenário",
               "Recursos existentes encontrados", percentual=True)
    curvas_ttl(dados, destino / "p95-mensagens.png", "mensagens_p95",
               "Percentil 95 do custo de uma busca", "Cache vazio · inclui consultas a recursos existentes e ausentes",
               "Mensagens (p95)")
    curvas_ttl(dados, destino / "custo-recursos-ausentes.png", "mensagens_ausentes_media",
               "Quanto custa buscar um recurso ausente?", "Cache vazio · 12 pedidos por cenário, um de cada nó",
               "Média de mensagens")
    comparar_cache(dados, destino / "alcance-por-cache.png")
    comparar_repeticoes(dados, destino / "custo-acumulado.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ampliado", action="store_true", help="gera os gráficos da bateria ampliada")
    if parser.parse_args().ampliado:
        gerar_ampliado()
    else:
        gerar()
