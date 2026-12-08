"""Simulador de busca de recursos em uma rede P2P não estruturada."""

import argparse
import json
import random
import shlex
import sys
from collections import deque
from dataclasses import dataclass
from pathlib import Path


ALGORITHMS = ("flooding", "informed_flooding", "random_walk", "informed_random_walk")


def integer(value, field, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{field} deve ser um inteiro maior ou igual a {minimum}")
    return value


def identifier(value):
    return isinstance(value, str) and bool(value.strip())


@dataclass(frozen=True)
class Network:
    neighbors: dict[str, tuple[str, ...]]
    resources: dict[str, frozenset[str]]

    @classmethod
    def from_file(cls, path):
        with Path(path).open(encoding="utf-8") as source:
            return cls.from_dict(json.load(source))

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise ValueError("A configuração deve ser um objeto JSON")
        size = integer(data.get("num_nodes"), "num_nodes", 1)
        lower = integer(data.get("min_neighbors"), "min_neighbors")
        upper = integer(data.get("max_neighbors"), "max_neighbors", lower)
        resources = data.get("resources")
        if not isinstance(resources, dict) or len(resources) != size:
            raise ValueError("resources deve definir exatamente num_nodes nós")
        for node, items in resources.items():
            if not identifier(node):
                raise ValueError("Identificador de nó inválido")
            if not isinstance(items, list) or not items or not all(map(identifier, items)):
                raise ValueError(f"{node} deve ter pelo menos um recurso e todos os recursos devem ter IDs válidos")

        adjacent = {node: set() for node in resources}
        edges = data.get("edges")
        if not isinstance(edges, list):
            raise ValueError("edges deve ser uma lista de pares de nós")
        for edge in edges:
            if not isinstance(edge, list) or len(edge) != 2 or not all(map(identifier, edge)):
                raise ValueError(f"Aresta inválida: {edge!r}")
            left, right = edge
            if left not in adjacent or right not in adjacent:
                raise ValueError(f"Aresta aponta para um nó desconhecido: {left}, {right}")
            if left == right:
                raise ValueError(f"Aresta liga o nó {left} ao mesmo nó")
            if right in adjacent[left]:
                raise ValueError(f"Aresta duplicada: {left}, {right}")
            adjacent[left].add(right)
            adjacent[right].add(left)

        for node, peers in adjacent.items():
            if not lower <= len(peers) <= upper:
                raise ValueError(f"{node} tem {len(peers)} vizinhos. Intervalo permitido: {lower} a {upper}")

        origin = next(iter(adjacent))
        reached = {origin}
        pending = [origin]
        while pending:
            unseen = adjacent[pending.pop()] - reached
            reached.update(unseen)
            pending.extend(unseen)
        if len(reached) != size:
            raise ValueError("A rede está particionada. Há nós sem caminho entre si")

        return cls(
            {node: tuple(sorted(peers)) for node, peers in adjacent.items()},
            {node: frozenset(items) for node, items in resources.items()},
        )


@dataclass(frozen=True)
class SearchEvent:
    kind: str
    sender: str
    recipient: str
    ttl: int | None = None
    owner: str | None = None

    @property
    def label(self):
        if self.kind == "request":
            return f"consulta {self.sender} -> {self.recipient} (TTL {self.ttl})"
        return f"resposta {self.sender} -> {self.recipient} (dono {self.owner})"


@dataclass(frozen=True)
class SearchResult:
    owner: str | None
    request_messages: int
    reply_messages: int
    nodes_involved: int
    cache_hit: bool
    route: tuple[str, ...]
    events: tuple[str, ...]
    steps: tuple[SearchEvent, ...] = ()

    @property
    def messages(self):
        return self.request_messages + self.reply_messages


@dataclass(frozen=True)
class _Request:
    path: tuple[str, ...]
    ttl: int


@dataclass(frozen=True)
class _Reply:
    path: tuple[str, ...]
    recipient_index: int
    owner: str
    cache_hit: bool


class Simulator:
    def __init__(self, network):
        self.network = network
        self.cache = {node: {} for node in network.neighbors}

    def search(self, node_id, resource_id, ttl, algo, seed=None, trace=False):
        if not identifier(node_id) or node_id not in self.network.neighbors:
            raise ValueError(f"Nó de origem desconhecido: {node_id}")
        if not identifier(resource_id):
            raise ValueError("resource_id deve ser um identificador não vazio")
        integer(ttl, "ttl")
        if algo not in ALGORITHMS:
            raise ValueError(f"Algoritmo inválido: {algo}")

        informed = algo.startswith("informed_")
        flooding = algo.endswith("flooding")
        rng = random.Random(seed) if not flooding else None
        pending = deque([_Request((node_id,), ttl)])
        involved = {node_id}
        seen = set()
        request_count = reply_count = 0
        steps = []

        def send(message, sender, recipient):
            nonlocal request_count, reply_count
            involved.update((sender, recipient))
            if isinstance(message, _Request):
                request_count += 1
                if trace:
                    steps.append(SearchEvent("request", sender, recipient, ttl=message.ttl))
            else:
                reply_count += 1
                if trace:
                    steps.append(SearchEvent("reply", sender, recipient, owner=message.owner))
            pending.append(message)

        def finish(owner=None, cache_hit=False, route=()):
            return SearchResult(
                owner, request_count, reply_count, len(involved), cache_hit, route,
                tuple(step.label for step in steps), tuple(steps),
            )

        while pending:
            message = pending.popleft()
            path = message.path

            if isinstance(message, _Reply):
                index = message.recipient_index
                node = path[index]
                if informed:
                    self.cache[node][resource_id] = message.owner
                if index == 0:
                    return finish(message.owner, message.cache_hit, path)
                send(_Reply(path, index - 1, message.owner, message.cache_hit), node, path[index - 1])
                continue

            node = path[-1]
            if flooding:
                if node in seen:
                    continue
                seen.add(node)
            owner = None
            cache_hit = False
            if resource_id in self.network.resources[node]:
                owner = node
            elif informed:
                owner = self.cache[node].get(resource_id)
                cache_hit = owner is not None

            if owner is not None:
                if len(path) == 1:
                    return finish(owner, cache_hit, path)
                send(_Reply(path, len(path) - 2, owner, cache_hit), node, path[-2])
                continue

            neighbors = self.network.neighbors[node]
            if message.ttl == 0 or not neighbors:
                continue
            if flooding:
                previous = path[-2] if len(path) > 1 else None
                for peer in neighbors:
                    if peer != previous:
                        send(_Request((*path, peer), message.ttl - 1), node, peer)
            else:
                peer = rng.choice(neighbors)
                send(_Request((*path, peer), message.ttl - 1), node, peer)

        return finish()


def search_arguments(parser):
    parser.add_argument("node_id", help="nó que inicia a busca")
    parser.add_argument("resource_id", help="recurso procurado")
    parser.add_argument("ttl", type=int, help="máximo de saltos da consulta")
    parser.add_argument("algo", choices=ALGORITHMS)
    parser.add_argument("--seed", type=int, help="semente para reproduzir o passeio aleatório")
    parser.add_argument("--trace", action="store_true", help="mostrar os envios entre vizinhos")


def run_search(simulator, args):
    result = simulator.search(args.node_id, args.resource_id, args.ttl, args.algo, args.seed, args.trace)
    if args.trace:
        for index, event in enumerate(result.events, start=1):
            print(f"{index:>3}. {event}")
    print(f"Busca: {args.node_id} por {args.resource_id} | {args.algo} | TTL {args.ttl}")
    if result.owner is not None:
        print(f"Encontrado em: {result.owner}")
        print(f"Caminho até quem respondeu: {' -> '.join(result.route)}")
        print(f"Acerto no cache: {'sim' if result.cache_hit else 'não'}")
    else:
        print("Recurso não encontrado.")
    print(f"Mensagens totais: {result.messages} (consultas: {result.request_messages}, respostas: {result.reply_messages})")
    print(f"Nós envolvidos: {result.nodes_involved}")


def shell(simulator):
    parser = argparse.ArgumentParser(prog="search", description="Execute várias buscas na mesma rede.")
    search_arguments(parser)
    if sys.stdin.isatty():
        print("Digite search seguido dos parâmetros. Use help para ajuda e sair para encerrar.")
    while True:
        try:
            line = input("p2p> " if sys.stdin.isatty() else "")
        except EOFError:
            return
        try:
            parts = shlex.split(line)
            if not parts:
                continue
            if parts == ["sair"]:
                return
            if parts == ["help"]:
                parser.print_help()
            elif parts[0] == "search":
                run_search(simulator, parser.parse_args(parts[1:]))
            else:
                print("Comando desconhecido. Use search, help ou sair.", file=sys.stderr)
        except SystemExit:
            continue
        except ValueError as error:
            print(f"Erro: {error}", file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", help="configuração JSON da rede")
    commands = parser.add_subparsers(dest="command", required=True)
    search_arguments(commands.add_parser("search", help="realizar uma busca"))
    commands.add_parser("shell", help="realizar várias buscas preservando o cache")
    commands.add_parser("validate", help="conferir e resumir a topologia")
    args = parser.parse_args(argv)
    try:
        network = Network.from_file(args.config)
        if args.command == "validate":
            degrees = [len(peers) for peers in network.neighbors.values()]
            print(f"Rede válida: {len(degrees)} nós, {sum(degrees) // 2} arestas, "
                  f"de {min(degrees)} a {max(degrees)} vizinhos por nó.")
        elif args.command == "shell":
            shell(Simulator(network))
        else:
            run_search(Simulator(network), args)
    except (OSError, ValueError) as error:
        parser.exit(2, f"Erro: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
