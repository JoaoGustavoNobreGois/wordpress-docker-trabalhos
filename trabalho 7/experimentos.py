import csv
from itertools import product
from pathlib import Path
from random import Random
from statistics import mean

from p2p import ALGORITHMS, Network, Simulator


DIRETORIO = Path(__file__).resolve().parent
TOPOLOGIAS = ('anel', 'grade', 'comunidades')
TTLS = (2, 5, 10)
CACHES = ('frio', 'repeticao')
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


def medir(network, ttl, cache, algoritmo, origem, recurso, semente):
    simulador = Simulator(network)
    mensagens_aquecimento = 0
    if cache == 'repeticao' and recurso != RECURSO_AUSENTE:
        aquecimento = simulador.search(origem, recurso, 11, 'informed_flooding', seed=semente)
        if aquecimento.owner is None:
            raise RuntimeError(f'O aquecimento falhou para {origem} → {recurso}')
        mensagens_aquecimento = aquecimento.messages

    busca = simulador.search(origem, recurso, ttl, algoritmo, seed=semente)
    return dict(
        dono=busca.owner,
        mensagens=busca.messages,
        requisicoes=busca.request_messages,
        respostas=busca.reply_messages,
        nos_envolvidos=busca.nodes_involved,
        acerto_cache=int(busca.cache_hit),
        mensagens_aquecimento=mensagens_aquecimento,
    )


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


def gravar(caminho, registros):
    with caminho.open('w', encoding='utf-8', newline='') as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=registros[0].keys(), lineterminator='\n')
        escritor.writeheader()
        escritor.writerows(registros)


def main():
    carga = consultas()
    buscas = []
    resumo = []
    for topologia in TOPOLOGIAS:
        network = Network.from_file(DIRETORIO / 'configuracoes' / f'{topologia}.json')
        for ttl, cache, algoritmo in product(TTLS, CACHES, ALGORITHMS):
            cenario = dict(topologia=topologia, ttl=ttl, cache=cache, algoritmo=algoritmo)
            grupo = []
            for ensaio, (origem, recurso, semente) in enumerate(carga, start=1):
                medidas = medir(network, ttl, cache, algoritmo, origem, recurso, semente)
                grupo.append(dict(**cenario, ensaio=ensaio, origem=origem,
                                  recurso=recurso, semente=semente, **medidas))
            buscas.extend(grupo)
            resumo.append(dict(**cenario, **resumir(grupo)))

    resultados = DIRETORIO / 'resultados'
    resultados.mkdir(exist_ok=True)
    gravar(resultados / 'buscas.csv', buscas)
    gravar(resultados / 'resumo.csv', resumo)
    print(f'{len(buscas)} buscas e {len(resumo)} cenários gravados em {resultados}')


if __name__ == '__main__':
    main()
