"""Interface local para acompanhar as buscas do simulador pelo navegador."""

import argparse
import json
from collections import OrderedDict
from dataclasses import asdict
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from uuid import UUID

from p2p import Network, Simulator

ROOT = Path(__file__).resolve().parent
TOPOLOGIES = {
    "anel": "Anel",
    "grade": "Grade",
    "comunidades": "Comunidades",
}
ASSETS = {
    "/": ("index.html", "text/html"),
    "/styles.css": ("styles.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}
MAX_BODY = 4096
MAX_SESSIONS = 64
MAX_TTL = 100


class WebHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, networks, sessions, session_lock, **kwargs):
        self.networks = networks
        self.sessions = sessions
        self.session_lock = session_lock
        super().__init__(*args, **kwargs)

    def respond(self, body, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def json_response(self, data, status=200):
        self.respond(json.dumps(data, ensure_ascii=False).encode(), "application/json", status)

    def do_GET(self):
        if self.path == "/api/networks":
            self.json_response({
                name: {
                    "name": TOPOLOGIES[name],
                    "resources": {node: sorted(items) for node, items in network.resources.items()},
                    "edges": [(source, target) for source, peers in network.neighbors.items()
                              for target in peers if source < target],
                }
                for name, network in self.networks.items()
            })
        elif self.path in ASSETS:
            filename, content_type = ASSETS[self.path]
            self.respond((ROOT / "web" / filename).read_bytes(), content_type)
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/api/search":
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY:
                raise ValueError("Tamanho de requisição inválido.")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Os parâmetros da busca devem estar em um objeto JSON.")
            result = self.search(data)
        except (KeyError, TypeError, AttributeError):
            self.json_response({"error": "Parâmetros de busca inválidos."}, 400)
            return
        except ValueError as error:
            self.json_response({"error": str(error)}, 400)
            return
        self.json_response(asdict(result))

    def search(self, data):
        topology = data["topology"]
        network = self.networks[topology]
        session = UUID(data["session"])
        ttl = data["ttl"]
        seed = data.get("seed")
        if type(ttl) is not int or not 0 <= ttl <= MAX_TTL:
            raise ValueError(f"O TTL deve ser um inteiro de 0 a {MAX_TTL}.")
        if seed is not None and type(seed) is not int:
            raise ValueError("A semente deve ser um inteiro.")

        key = (session, topology)
        with self.session_lock:
            simulator = self.sessions.get(key)
            if simulator is None:
                simulator = Simulator(network)
            result = simulator.search(data["origin"], data["resource"], ttl,
                                      data["algorithm"], seed=seed, trace=True)
            self.sessions[key] = simulator
            self.sessions.move_to_end(key)
            if len(self.sessions) > MAX_SESSIONS:
                self.sessions.popitem(last=False)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000, help="porta local (padrão 8000)")
    args = parser.parse_args()
    networks = {
        name: Network.from_file(ROOT / "configuracoes" / f"{name}.json")
        for name in TOPOLOGIES
    }
    handler = partial(WebHandler, networks=networks, sessions=OrderedDict(), session_lock=Lock())
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"Abra http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
