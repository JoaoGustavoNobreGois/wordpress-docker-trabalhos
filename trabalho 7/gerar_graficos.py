"""Gera os gráficos da comparação dos algoritmos de busca P2P."""

import csv
from itertools import product
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import PercentFormatter


TOPOLOGIAS = {"anel": "Anel", "grade": "Grade", "comunidades": "Comunidades"}
CACHE = {"frio": "Cache frio", "repeticao": "Busca repetida"}
TTLS = (2, 5, 10)
ALGORITMOS = {
    "flooding": ("Inundação", "#23599D", ""),
    "informed_flooding": ("Inundação informada", "#90B9DA", "///"),
    "random_walk": ("Passeio aleatório", "#AA4422", ""),
    "informed_random_walk": ("Passeio informado", "#E4AE80", "///"),
}


def gerar():
    resultados = Path(__file__).resolve().parent / "resultados"
    with (resultados / "resumo.csv").open(encoding="utf-8", newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo))
    dados = {
        (linha["cache"], linha["topologia"], linha["algoritmo"], int(linha["ttl"])): linha
        for linha in linhas
    }
    esperado = set(product(CACHE, TOPOLOGIAS, ALGORITMOS, TTLS))
    if dados.keys() != esperado or len(dados) != len(linhas):
        raise ValueError("resumo.csv deve conter os 72 cenários do experimento, sem duplicatas")

    destino = resultados / "graficos"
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


if __name__ == "__main__":
    gerar()
