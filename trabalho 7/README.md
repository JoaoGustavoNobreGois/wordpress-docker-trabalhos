# Trabalho 7 — Busca em redes P2P

Computação Distribuída · Prof. Nabor C. Mendonça · João Gustavo Nobre Gois

O programa lê uma configuração JSON e simula buscas por recursos em uma rede P2P não estruturada. O arquivo define os nós, os recursos locais e os enlaces bidirecionais. O nó de origem procura o recurso usando as informações disponíveis em cada vizinho visitado.

## Visualização no navegador

Na pasta `trabalho 7`, execute `python3 web.py` e abra [http://127.0.0.1:8000](http://127.0.0.1:8000). A interface usa o mesmo simulador Python dos comandos de terminal e requer apenas a biblioteca padrão.

Escolha a topologia, a origem, o recurso, o algoritmo e o TTL. **Simular busca** exibe as consultas e respostas na ordem dos envios, com controles de pausa, velocidade e navegação por mensagem. Na configuração inicial, a busca de `n01` por `r12` no anel envia três consultas e recebe uma resposta. Troque o anel pela grade para observar o mesmo pedido parar após seis consultas, sem localizar o recurso.

**Repetir** reproduz a animação atual. Para testar o cache, execute uma nova busca com um algoritmo informado na mesma aba. **Limpar cache da rede** inicia a próxima busca com cache vazio. Nos passeios aleatórios, informe uma semente para reproduzir o trajeto.

## Configuração e execução

Execute os comandos a partir de `trabalho 7`. O simulador usa Python 3.10 ou superior e a biblioteca padrão.

| Topologia | Nós | Arestas | Vizinhos por nó |
| --- | ---: | ---: | ---: |
| [Anel](configuracoes/anel.json) | 12 | 12 | 2 |
| [Grade 3 × 4](configuracoes/grade.json) | 12 | 17 | 2 a 4 |
| [Três comunidades ligadas por pontes](configuracoes/comunidades.json) | 12 | 20 | 3 a 4 |

O formato JSON usa os campos do enunciado. As chaves em `resources` identificam os nós e cada par em `edges` representa um enlace bidirecional.

```json
{
  "num_nodes": 2,
  "min_neighbors": 1,
  "max_neighbors": 1,
  "resources": {"n01": ["r01"], "n02": ["r02"]},
  "edges": [["n01", "n02"]]
}
```

O programa verifica se a rede é conexa, os graus estão dentro dos limites, todos os nós possuem recursos e cada enlace conecta dois nós diferentes. Também rejeita referências a nós desconhecidos e arestas duplicadas.

```bash
python3 p2p.py configuracoes/grade.json validate
python3 p2p.py configuracoes/grade.json search n01 r12 5 flooding --trace
```

A busca recebe a origem, o recurso, o TTL e o algoritmo, nessa ordem. Use `--seed` para reproduzir um passeio aleatório e `--trace` para listar os envios.

| Algoritmo | Estratégia |
| --- | --- |
| `flooding` | Difunde aos vizinhos, exceto ao remetente imediato. Cada nó processa a consulta uma vez. |
| `informed_flooding` | Usa a inundação e consulta o cache local antes de retransmitir. |
| `random_walk` | Sorteia uniformemente um vizinho por salto. O passeio pode voltar a um nó já visitado. |
| `informed_random_walk` | Usa o passeio aleatório e consulta o cache local antes de avançar. |

## O que é contado

- O TTL limita os saltos do pedido. Um nó visitado com TTL zero ainda pode responder a partir dos seus recursos ou do cache, quando o algoritmo é informado.
- Cada envio por uma aresta conta como uma mensagem. A resposta volta pelo caminho inverso, com uma mensagem por salto. A simulação para quando a primeira resposta chega à origem ou quando se esgotam os eventos.
- A contagem inclui todos os envios já feitos até esse momento, inclusive duplicatas da inundação e mensagens enviadas para outros ramos enquanto a resposta retorna. Os nós envolvidos são os remetentes e destinatários distintos dessas mensagens, incluindo a origem.
- Nas variantes informadas, cada nó que recebe uma resposta guarda a localização. A próxima busca pode receber a localização de um nó intermediário ou do cache da própria origem. A rota mostrada termina no nó que respondeu e o campo **Encontrado em** identifica o dono do recurso.

## Roteiro para a demonstração ao vivo

1. Valide o anel e a grade com o comando `validate`. Em seguida, execute o mesmo pedido nas duas topologias com TTL 2. No anel a busca encontra `r12` com **4 mensagens**. Na grade, o limite de saltos encerra a busca com **6 mensagens** sem localizar o recurso.

   ```bash
   python3 p2p.py configuracoes/anel.json search n01 r12 2 flooding --trace
   python3 p2p.py configuracoes/grade.json search n01 r12 2 flooding --trace
   ```

2. Abra `python3 p2p.py configuracoes/grade.json shell` e digite os comandos abaixo. A primeira busca alcança o dono com **27 mensagens**. A segunda recupera a localização no cache da origem com **0 mensagens**. O passeio pelo recurso ausente encerra com **5 mensagens** e mostra revisitas no rastreamento.

   ```text
   search n01 r12 5 informed_flooding
   search n01 r12 0 informed_random_walk
   search n01 inexistente 5 random_walk --seed 7 --trace
   sair
   ```

## Comparação experimental

A apresentação usa a bateria original descrita abaixo. A [bateria ampliada](#bateria-ampliada) tem resultados próprios em `resultados/ampliado/`.

```bash
python3 -m unittest -v
python3 experimentos.py
```

O experimento executa **1.440 buscas** em 72 combinações. Ele varia a topologia, o TTL (2, 5 ou 10), a condição do cache e o algoritmo. Cada combinação usa as mesmas 20 consultas, sendo 16 a recursos existentes em outros nós e 4 a recursos ausentes. As sementes do sorteio e dos passeios são reproduzíveis.

No cenário frio, o cache começa vazio. Na repetição, uma inundação informada prévia prepara o cache para cada consulta existente. A medição guarda o custo dessa preparação separadamente. Todos os algoritmos recebem a mesma preparação e os dois algoritmos sem cache servem de controle. Cada ensaio usa uma instância independente.

Com **TTL 5 e cache frio**, a inundação encontrou mais recursos nas três topologias. O passeio aleatório enviou menos mensagens, com menor taxa de sucesso.

| Topologia | Inundação, mensagens por busca | Sucesso | Passeio, mensagens por busca | Sucesso |
| --- | ---: | ---: | ---: | ---: |
| Anel | 9,90 | 75% | 5,30 | 30% |
| Grade | 21,35 | 80% | 5,10 | 20% |
| Comunidades | 19,80 | 80% | 5,55 | 45% |

Na grade com TTL 5, o passeio informado passou de **5,10 para 1,00 mensagem por busca** na repetição. A taxa de sucesso passou de **20% para 80%**. A preparação custou em média **16,95 mensagens por ensaio**, incluindo os quatro pedidos ausentes que ficam sem aquecimento. As taxas usam as 20 consultas, portanto 80% representa encontrar todos os 16 recursos existentes da amostra.

- [Apresentação com os gráficos](apresentacao.pptx)
- [Resumo dos 72 cenários](resultados/resumo.csv)
- [Medições das 1.440 buscas](resultados/buscas.csv)

### Gráficos dos testes de busca

Os gráficos comparam os quatro algoritmos por topologia, TTL e condição do cache. A contagem de mensagens corresponde à busca medida. O custo do aquecimento está em uma coluna própria no CSV.

![Média de mensagens por busca, comparando algoritmos, topologias, TTLs e condições de cache](resultados/graficos/mensagens.png)

- [Taxa de sucesso](resultados/graficos/taxa-sucesso.png)
- [Média de nós envolvidos](resultados/graficos/nos-envolvidos.png)

Para regerar os três gráficos a partir de `resultados/resumo.csv`, execute o comando na pasta `trabalho 7`.

```bash
uv run --no-project --with matplotlib python gerar_graficos.py
```

### Bateria ampliada

A bateria ampliada executa **25.920 buscas em 180 cenários**. Combina as três topologias, os quatro algoritmos, os TTLs **0, 2, 5, 10 e 15** e três condições de cache. Em cada cenário, são **132 pedidos por recursos de outros nós**, um para cada par ordenado de origem e dono, mais **12 pedidos por um recurso ausente**, um por origem. Cada pedido recebe uma semente reproduzível, compartilhada entre os cenários.

| Condição | Como o simulador começa a busca |
| --- | --- |
| Vazio | Todos os nós começam com cache vazio. |
| Em um vizinho | Um vizinho elegível da origem recebe a localização válida do recurso. O vizinho é sorteado de forma reproduzível entre os que não possuem o recurso. O custo dessa preparação sintética fica fora da medição. |
| Na origem | Uma inundação informada com TTL 11 resolve o pedido antes da medição e preenche o cache da origem. O custo da primeira busca é registrado separadamente. |

O resumo separa a **taxa de sucesso entre recursos existentes** da taxa geral, que também inclui os recursos ausentes. Registra o custo médio de procurar um recurso ausente, o **p95 das mensagens por busca** e os saltos até o nó que respondeu. O p95 é o menor número de mensagens que cobre pelo menos 95% das buscas do cenário.

Na grade com TTL 5, o passeio informado encontrou **35,6%** dos recursos existentes com cache vazio, **79,5%** com a informação em um vizinho e **100%** quando a origem já conhecia a localização. Nessas mesmas condições, o custo médio dos pedidos por recursos existentes foi de **5,40**, **4,10** e **0** mensagens. Preparar o cache na origem custou em média **20,40 mensagens por pedido existente**.

![Taxa de sucesso para recursos existentes por TTL, topologia e estratégia](resultados/ampliado/graficos/alcance-por-ttl.png)

- [Alcance por condição de cache](resultados/ampliado/graficos/alcance-por-cache.png)
- [Percentil 95 de mensagens por busca](resultados/ampliado/graficos/p95-mensagens.png)
- [Custo de procurar recursos ausentes](resultados/ampliado/graficos/custo-recursos-ausentes.png)
- [Custo acumulado em até seis consultas ao mesmo recurso](resultados/ampliado/graficos/custo-acumulado.png)
- [Resumo dos 180 cenários](resultados/ampliado/resumo.csv) e [medição por busca em CSV compactado](resultados/ampliado/buscas.csv.gz)

O custo acumulado é calculado com as médias observadas. Ele soma o custo da primeira busca e o das repetições, comparando estratégias que encontraram todos os recursos existentes. A suíte de **24 testes** cobre o simulador, a metodologia das buscas e a API usada pela interface visual.

Na pasta `trabalho 7`, execute os comandos abaixo para reproduzir a bateria ampliada.

```bash
python3 -m unittest -v
python3 experimentos.py --ampliado
uv run --no-project --with matplotlib python gerar_graficos.py --ampliado
```

## Onde encontrar as partes principais

Em [p2p.py](p2p.py), `Network.from_dict` valida a configuração, `Simulator.search` executa os quatro algoritmos e `main` disponibiliza a interface de linha de comando. [experimentos.py](experimentos.py) monta as consultas, executa os cenários e escreve os CSVs. [test_p2p.py](test_p2p.py) testa a validação, os saltos, a contagem, as revisitas e o cache.
