import argparse
import csv
import gzip
from io import TextIOWrapper
from itertools import product
from math import ceil
from pathlib import Path
from random import Random
from statistics import mean

from p2p import ALGORITHMS, Network, Simulator


DIRETORIO = Path(__file__).resolve().parent
TOPOLOGIAS = ('anel', 'grade', 'comunidades')
TTLS = (2, 5, 10)
CACHES = ('frio', 'repeticao')
TTLS_AMPLIADOS = (0, 2, 5, 10, 15)
CACHES_AMPLIADOS = ('frio', 'vizinho', 'repeticao')
RECURSO_AUSENTE = 'inexistente'


def consultas():
    rng = Random(7)
    indices = range(1, 13)
    pares_remotos = [(f'n{origem:02}', f'r{dono:02}')
                    for origem, dono in product(indices, repeat=2) if origem != dono]
    pares = rng.sample(pares_remotos, 16)
    pares.extend((f'n{origem:02}', RECURSO_AUSENTE) for origem in rng.sample(indices, 4))
    rng.shuffle(pares)
    return [(origem, recurso, rng.getrandbits(32)) for origem, recurso in pares]


def consultas_ampliadas(network):
    rng = Random(7)
    nos = sorted(network.resources)
    remotos = [(origem, recurso, dono) for origem, dono in product(nos, repeat=2)
               if origem != dono for recurso in sorted(network.resources[dono])]
    ausentes = [(origem, RECURSO_AUSENTE, None) for origem in nos]
    return [(origem, recurso, rng.getrandbits(32), dono) for origem, recurso, dono in remotos + ausentes]


def medir(network, ttl, cache, algoritmo, origem, recurso, semente, *, ampliado=False, dono_esperado=None):
    simulador = Simulator(network)
    mensagens_aquecimento = 0
    vizinho_cache = None
    if cache == 'repeticao' and recurso != RECURSO_AUSENTE:
        aquecimento = simulador.search(origem, recurso, len(network.neighbors) - 1, 'informed_flooding')
        if aquecimento.owner is None:
            raise RuntimeError(f'O aquecimento falhou para {origem} → {recurso}')
        mensagens_aquecimento = aquecimento.messages
    elif cache == 'vizinho' and dono_esperado is not None:
        candidatos = [vizinho for vizinho in network.neighbors[origem] if vizinho != dono_esperado]
        vizinho_cache = Random(f'vizinho:{semente}').choice(candidatos)
        simulador.cache[vizinho_cache][recurso] = dono_esperado

    busca = simulador.search(origem, recurso, ttl, algoritmo, seed=semente)
    medidas = dict(
        dono=busca.owner,
        mensagens=busca.messages,
        requisicoes=busca.request_messages,
        respostas=busca.reply_messages,
        nos_envolvidos=busca.nodes_involved,
        acerto_cache=int(busca.cache_hit),
        mensagens_aquecimento=mensagens_aquecimento,
    )
    if ampliado:
        if busca.owner is not None and busca.owner != dono_esperado:
            raise RuntimeError(f'Dono inesperado para {recurso}: {busca.owner}, esperado {dono_esperado}')
        medidas.update(dono_esperado=dono_esperado, vizinho_cache=vizinho_cache,
                       saltos_resposta=len(busca.route) - 1 if busca.owner is not None else None)
    return medidas


def media(registros, campo):
    return round(mean(registro[campo] for registro in registros), 4) if registros else ''


def resumir(grupo):
    sucessos = [busca for busca in grupo if busca['dono'] is not None]
    falhas = [busca for busca in grupo if busca['dono'] is None]
    return dict(
        buscas=len(grupo),
        sucessos=len(sucessos),
        taxa_sucesso=len(sucessos) / len(grupo),
        mensagens_media=media(grupo, 'mensagens'),
        mensagens_sucesso_media=media(sucessos, 'mensagens'),
        mensagens_falha_media=media(falhas, 'mensagens'),
        nos_media=media(grupo, 'nos_envolvidos'),
        acertos_cache=sum(busca['acerto_cache'] for busca in grupo),
        mensagens_aquecimento_media=media(grupo, 'mensagens_aquecimento'),
    )


def resumir_ampliado(grupo):
    existentes = [busca for busca in grupo if busca['dono_esperado'] is not None]
    ausentes = [busca for busca in grupo if busca['dono_esperado'] is None]
    sucessos = [busca for busca in existentes if busca['dono'] is not None]
    trafego = sorted(busca['mensagens'] for busca in grupo)
    return dict(
        **resumir(grupo),
        recursos_existentes=len(existentes),
        recursos_ausentes=len(ausentes),
        taxa_sucesso_existentes=len(sucessos) / len(existentes),
        mensagens_existentes_media=media(existentes, 'mensagens'),
        mensagens_ausentes_media=media(ausentes, 'mensagens'),
        mensagens_p95=trafego[ceil(0.95 * len(trafego)) - 1],
        saltos_resposta_media=media(sucessos, 'saltos_resposta'),
        mensagens_aquecimento_existentes_media=media(existentes, 'mensagens_aquecimento'),
    )


def escrever_csv(arquivo, registros):
    escritor = csv.DictWriter(arquivo, fieldnames=registros[0].keys(), lineterminator='\n')
    escritor.writeheader()
    escritor.writerows(registros)


def gravar(caminho, registros):
    if caminho.suffix == '.gz':
        with caminho.open('wb') as binario, gzip.GzipFile(filename='', mode='wb', fileobj=binario, mtime=0) as comprimido:
            with TextIOWrapper(comprimido, encoding='utf-8', newline='') as arquivo:
                escrever_csv(arquivo, registros)
    else:
        with caminho.open('w', encoding='utf-8', newline='') as arquivo:
            escrever_csv(arquivo, registros)


def main(ampliado=False):
    ttls, caches = (TTLS_AMPLIADOS, CACHES_AMPLIADOS) if ampliado else (TTLS, CACHES)
    resumir_cenario = resumir_ampliado if ampliado else resumir
    carga_original = [(*consulta, None) for consulta in consultas()]
    buscas = []
    resumo = []
    for topologia in TOPOLOGIAS:
        network = Network.from_file(DIRETORIO / 'configuracoes' / f'{topologia}.json')
        carga = consultas_ampliadas(network) if ampliado else carga_original
        for ttl, cache, algoritmo in product(ttls, caches, ALGORITHMS):
            cenario = dict(topologia=topologia, ttl=ttl, cache=cache, algoritmo=algoritmo)
            grupo = []
            for ensaio, (origem, recurso, semente, dono) in enumerate(carga, start=1):
                medidas = medir(network, ttl, cache, algoritmo, origem, recurso, semente,
                                ampliado=ampliado, dono_esperado=dono)
                grupo.append(dict(**cenario, ensaio=ensaio, origem=origem,
                                  recurso=recurso, semente=semente, **medidas))
            buscas.extend(grupo)
            resumo.append(dict(**cenario, **resumir_cenario(grupo)))

    resultados = DIRETORIO / 'resultados'
    if ampliado:
        resultados /= 'ampliado'
    resultados.mkdir(parents=True, exist_ok=True)
    gravar(resultados / ('buscas.csv.gz' if ampliado else 'buscas.csv'), buscas)
    gravar(resultados / 'resumo.csv', resumo)
    print(f'{len(buscas)} buscas e {len(resumo)} cenários gravados em {resultados}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Executa a comparação dos algoritmos de busca P2P.')
    parser.add_argument('--ampliado', action='store_true', help='executa a bateria ampliada')
    main(ampliado=parser.parse_args().ampliado)
