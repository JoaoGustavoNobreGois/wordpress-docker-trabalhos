import json
import unittest
from collections import OrderedDict
from functools import partial
from http.server import ThreadingHTTPServer
from threading import Lock, Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from p2p import Network
from web import ROOT, TOPOLOGIES, WebHandler


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        networks = {
            name: Network.from_file(ROOT / "configuracoes" / f"{name}.json")
            for name in TOPOLOGIES
        }
        handler = partial(WebHandler, networks=networks, sessions=OrderedDict(), session_lock=Lock())
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.addClassCleanup(cls.server.server_close)
        logs = patch.object(WebHandler, "log_message")
        logs.start()
        cls.addClassCleanup(logs.stop)
        cls.worker = Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        cls.worker.start()
        cls.addClassCleanup(cls.worker.join, timeout=5)
        cls.addClassCleanup(cls.server.shutdown)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    def setUp(self):
        self.session = str(uuid4())

    def search(self, **changes):
        params = {
            "topology": "anel", "session": self.session, "origin": "n01",
            "resource": "r12", "algorithm": "flooding", "ttl": 2,
        }
        request = Request(self.url + "/api/search", data=json.dumps(params | changes).encode(),
                          headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=5) as response:
            return json.load(response)

    def test_pagina_e_arquivos_estaticos_sao_servidos(self):
        for caminho, tipo in {"/": "text/html", "/styles.css": "text/css", "/app.js": "text/javascript"}.items():
            with self.subTest(caminho=caminho), urlopen(self.url + caminho, timeout=5) as resposta:
                self.assertEqual(resposta.headers.get_content_type(), tipo)
                self.assertTrue(resposta.read())

    def test_topologias_expoem_nos_recursos_e_arestas(self):
        with urlopen(self.url + "/api/networks", timeout=5) as response:
            redes = json.load(response)
        self.assertEqual({nome: len(rede["edges"]) for nome, rede in redes.items()},
                         {"anel": 12, "grade": 17, "comunidades": 20})
        self.assertIn(["n01", "n12"], redes["anel"]["edges"])
        self.assertEqual(redes["anel"]["resources"]["n12"], ["r12"])

    def test_busca_no_anel_devolve_eventos_na_ordem_de_envio(self):
        resultado = self.search()
        self.assertEqual(resultado["route"], ["n01", "n12"])
        self.assertEqual(
            [(evento["kind"], evento["sender"], evento["recipient"]) for evento in resultado["steps"]],
            [("request", "n01", "n02"), ("request", "n01", "n12"),
             ("request", "n02", "n03"), ("reply", "n12", "n01")],
        )

    def test_cache_persiste_na_sessao_e_fica_isolado_por_rede(self):
        self.assertEqual(self.search(algorithm="informed_flooding")["owner"], "n12")
        repeticao = self.search(algorithm="informed_random_walk", ttl=0)
        self.assertTrue(repeticao["cache_hit"])
        self.assertEqual(repeticao["steps"], [])
        self.assertIsNone(self.search(algorithm="informed_flooding", ttl=0, topology="grade")["owner"])
        self.assertIsNone(self.search(algorithm="informed_flooding", ttl=0, session=str(uuid4()))["owner"])

    def test_parametros_invalidos_retornam_erro_400(self):
        for changes, texto in (({"ttl": 101}, "TTL"), ({"seed": "abc"}, "semente"),
                               ({"topology": "outra"}, "Parâmetros")):
            with self.subTest(changes=changes):
                with self.assertRaises(HTTPError) as erro:
                    self.search(**changes)
                with erro.exception as response:
                    self.assertEqual(response.code, 400)
                    self.assertIn(texto, json.load(response)["error"])


if __name__ == "__main__":
    unittest.main()
