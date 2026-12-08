import unittest
from collections import Counter

from experimentos import DIRETORIO, RECURSO_AUSENTE, TOPOLOGIAS, consultas_ampliadas, medir, resumir_ampliado
from p2p import Network


class ExperimentosAmpliadosTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.redes = {
            nome: Network.from_file(DIRETORIO / 'configuracoes' / f'{nome}.json')
            for nome in TOPOLOGIAS
        }
        cls.anel = cls.redes['anel']

    def test_carga_pareada_e_um_pedido_ausente_por_origem(self):
        carga = consultas_ampliadas(self.anel)
        for nome, rede in self.redes.items():
            with self.subTest(topologia=nome):
                self.assertEqual(consultas_ampliadas(rede), carga)
        existentes = {(origem, dono) for origem, _, _, dono in carga if dono is not None}
        ausentes = Counter(origem for origem, _, _, dono in carga if dono is None)
        self.assertEqual(len(carga), 144)
        self.assertEqual(len(existentes), 132)
        self.assertTrue(all(origem != dono for origem, dono in existentes))
        self.assertEqual(ausentes, dict.fromkeys(self.anel.neighbors, 1))

    def test_cache_em_vizinho_exige_encaminhar_a_consulta(self):
        args = (self.anel, 1, 'vizinho', 'informed_flooding', 'n01', 'r05', 7)
        resultado = medir(*args, ampliado=True, dono_esperado='n05')
        self.assertIn(resultado['vizinho_cache'], self.anel.neighbors['n01'])
        self.assertEqual((resultado['dono'], resultado['saltos_resposta'], resultado['acerto_cache']),
                         ('n05', 1, 1))
        self.assertGreater(resultado['mensagens'], 0)

    def test_algoritmo_basico_ignora_cache_no_vizinho(self):
        args = (self.anel, 2, 'vizinho', 'random_walk', 'n01', 'r05', 7)
        vizinho = medir(*args, ampliado=True, dono_esperado='n05')
        frio = medir(self.anel, 2, 'frio', 'random_walk', 'n01', 'r05', 7,
                     ampliado=True, dono_esperado='n05')
        self.assertEqual({**vizinho, 'vizinho_cache': None}, frio)

    def test_cache_na_origem_separa_preparo_da_repeticao(self):
        resultado = medir(self.anel, 0, 'repeticao', 'informed_random_walk', 'n01', 'r05', 7,
                          ampliado=True, dono_esperado='n05')
        self.assertEqual((resultado['dono'], resultado['mensagens'], resultado['saltos_resposta']),
                         ('n05', 0, 0))
        self.assertGreater(resultado['mensagens_aquecimento'], 0)

    def test_resumo_separa_recursos_ausentes_da_cobertura(self):
        pedidos = [('r12', 'n12'), ('r05', 'n05'), (RECURSO_AUSENTE, None)]
        grupo = [medir(self.anel, 2, 'frio', 'flooding', 'n01', recurso, 7,
                       ampliado=True, dono_esperado=dono) for recurso, dono in pedidos]
        resumo = resumir_ampliado(grupo)
        self.assertEqual(resumo['taxa_sucesso'], 1 / 3)
        self.assertEqual(resumo['taxa_sucesso_existentes'], 1 / 2)
        self.assertEqual(resumo['mensagens_ausentes_media'], grupo[2]['mensagens'])
        self.assertEqual(resumo['mensagens_p95'], max(busca['mensagens'] for busca in grupo))
        self.assertEqual(resumo['saltos_resposta_media'], 1)


if __name__ == '__main__':
    unittest.main()
