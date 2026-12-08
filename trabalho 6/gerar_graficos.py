"""Gera os gráficos da bateria completa de invocação remota."""

import argparse
import csv
from itertools import product
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import FuncFormatter


LINGUAGENS = {"javascript": "JavaScript", "python": "Python"}
CENARIOS = {"song": "Consulta de 1 música", "playlist": "Consulta de 20 músicas"}
CLIENTES = (1, 10, 30)
PROTOCOLOS = {
    "rest": ("REST", "#23599D", "o"),
    "soap": ("SOAP", "#AA4422", "s"),
    "graphql": ("GraphQL", "#147254", "^"),
    "grpc": ("gRPC", "#73528E", "D"),
}


def gerar(resultados):
    with (resultados / "resumo.csv").open(encoding="utf-8", newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo))
    dados = {
        (linha["language"], linha["scenario"], linha["protocol"], int(linha["clients"])): linha
        for linha in linhas
    }
    esperado = set(product(LINGUAGENS, CENARIOS, PROTOCOLOS, CLIENTES))
    if dados.keys() != esperado or len(dados) != len(linhas):
        raise ValueError("resumo.csv deve conter as 48 combinações da bateria completa, sem duplicatas")

    destino = resultados / "graficos"
    destino.mkdir(exist_ok=True)
    for campo, titulo, unidade, imagem in (
        ("p95_ms", "Latência p95 por API", "Latência p95 (ms, escala logarítmica)", "latencia-p95.png"),
        ("success_rps", "Vazão por API", "Chamadas bem-sucedidas por segundo", "vazao.png"),
    ):
        fig, paines = plt.subplots(2, 2, figsize=(10.8, 7.1), sharex=True, sharey=True)
        fig.subplots_adjust(left=0.12, right=0.97, top=0.82, bottom=0.20, wspace=0.13, hspace=0.35)
        fig.suptitle(titulo, y=0.965, fontsize=20, fontweight="bold")
        fig.text(0.5, 0.898, "Medianas de três rodadas por combinação", ha="center", color="#444444")
        for eixo, (linguagem, cenario) in zip(paines.flat, product(LINGUAGENS, CENARIOS)):
            for protocolo, (rotulo, cor, marcador) in PROTOCOLOS.items():
                valores = [
                    float(dados[linguagem, cenario, protocolo, clientes][campo] or "nan")
                    for clientes in CLIENTES
                ]
                eixo.plot(CLIENTES, valores, label=rotulo, color=cor, marker=marcador, linewidth=2.1)
            eixo.set_title(f"{LINGUAGENS[linguagem]} · {CENARIOS[cenario]}", fontsize=11, pad=8)
            eixo.set_xticks(CLIENTES)
            eixo.grid(axis="y", color="#DDE3EA")
            eixo.set_axisbelow(True)
            eixo.spines[["top", "right"]].set_visible(False)

        if campo == "p95_ms":
            paines[0, 0].set_yscale("log")
            paines[0, 0].yaxis.set_major_formatter(
                FuncFormatter(lambda valor, _: f"{valor:g}".replace(".", ","))
            )
        else:
            paines[0, 0].set_ylim(bottom=0)

        fig.supylabel(unidade, x=0.023, fontsize=10)
        fig.supxlabel("Clientes simultâneos", y=0.104, fontsize=10)
        fig.legend(*paines[0, 0].get_legend_handles_labels(),
                   loc="lower center", bbox_to_anchor=(0.5, 0.02), ncol=4, frameon=False)
        fig.savefig(destino / imagem, dpi=160, facecolor="white")
        plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resultados", nargs="?", type=Path,
                        default=Path(__file__).resolve().parent / "resultados",
                        help="pasta contendo o resumo.csv da bateria completa")
    gerar(parser.parse_args().resultados)
