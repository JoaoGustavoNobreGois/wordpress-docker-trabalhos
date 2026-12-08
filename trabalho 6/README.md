# Trabalho 6 — Invocação de serviços remotos

Computação Distribuída · Prof. Nabor C. Mendonça · João Gustavo Nobre Gois

O mesmo catálogo musical em **oito APIs independentes**. JavaScript e Python implementam REST, SOAP, GraphQL e gRPC. Cada API sobe em um processo próprio, em uma porta distinta, e começa com 100 usuários, 1.000 músicas e 100 playlists de 20 faixas. O catálogo fica em memória e volta ao estado inicial quando o processo reinicia.

| Protocolo | JavaScript (Node.js 22) | Python (3.12) | Contrato |
| --- | --- | --- | --- |
| REST | Express | FastAPI + Uvicorn | HTTP/1.1, JSON |
| SOAP 1.1 | node-soap | Spyne + Waitress | HTTP/1.1, XML · [WSDL](contracts/catalog.wsdl) |
| GraphQL | GraphQL Yoga | Ariadne + Uvicorn | HTTP/1.1, JSON · [esquema](contracts/catalog.graphql) |
| gRPC | grpc-js | grpcio | HTTP/2, Protobuf · [proto](contracts/catalog.proto) |

## Catálogo

- Usuários têm `id`, `name` e `age`. Músicas têm `id`, `name` e `artist`. Playlists têm `id`, `name`, `ownerId` e `songIds`.
- Cada recurso admite criação, consulta individual, listagem, alteração completa e remoção. O serviço atribui IDs inteiros positivos. Uma playlist tem um único dono e pelo menos uma música, com ordem preservada e sem duplicatas. Para excluir uma música ou um usuário referenciado, altere ou exclua antes as playlists correspondentes.
- As consultas do enunciado listam todos os usuários, todas as músicas, as playlists de um usuário, as músicas de uma playlist e as playlists que contêm uma música.

### Interface de cada versão

| Operação | REST | SOAP e gRPC | GraphQL |
| --- | --- | --- | --- |
| Listar usuários | `GET /users` | `ListUsers` | `users` |
| Listar músicas | `GET /songs` | `ListSongs` | `songs` |
| Listar playlists de um usuário | `GET /users/{id}/playlists` | `ListUserPlaylists` | `user(id: ...){ playlists {...} }` |
| Listar músicas de uma playlist | `GET /playlists/{id}/songs` | `ListPlaylistSongs` | `playlist(id: ...){ songs {...} }` |
| Listar playlists de uma música | `GET /songs/{id}/playlists` | `ListSongPlaylists` | `song(id: ...){ playlists {...} }` |

Em REST, use `POST` na coleção e `GET`, `PUT` ou `DELETE` em `/{coleção}/{id}`. Em SOAP e gRPC, use operações como `CreateSong`, `GetSong`, `UpdateSong` e `DeleteSong`. Em GraphQL, use consultas como `song(id: ...)` e mutações como `createSong(input: ...)`, `updateSong(id: ..., input: ...)` e `deleteSong(id: ...)`.

Dados inválidos, recursos inexistentes e conflitos de relacionamento retornam, respectivamente, HTTP 400, 404 e 409 em REST, códigos em `extensions.code` em GraphQL, *Fault* em SOAP e status correspondentes em gRPC.

## Executar

Os comandos abaixo partem da pasta `trabalho 6`.

### Com Docker Compose

```bash
docker compose up --build -d
docker compose ps
```

| Interface | JavaScript | Python |
| --- | --- | --- |
| REST | `localhost:8061` | `localhost:8071` |
| SOAP (`/soap?wsdl`) | `localhost:8062` | `localhost:8072` |
| GraphQL (`/graphql`) | `localhost:8063` | `localhost:8073` |
| gRPC (serviço `catalog.Catalog`) | `localhost:8064` | `localhost:8074` |

Consulte as músicas da playlist 1 em REST com o comando abaixo.

```bash
curl -f http://localhost:8061/playlists/1/songs
```

Use `grpcurl` para executar a mesma consulta no servidor gRPC em Python.

```bash
grpcurl -plaintext -import-path contracts -proto catalog.proto \
  -d '{"id":1}' localhost:8074 catalog.Catalog/ListPlaylistSongs
```

Para encerrar os serviços, execute `docker compose down`.

### Sem Docker

Requer Node.js 22 e [uv](https://docs.astral.sh/uv/). O uv instala Python 3.12 quando necessário e resolve as dependências a partir do lockfile. A versão do Spyne aponta para a [revisão oficial compatível com Python 3.12](https://github.com/arskom/spyne/pull/704).

```bash
npm ci --prefix javascript
uv sync --project python --locked

# Terminal A
node javascript/server.mjs rest 8061

# Terminal B
python/.venv/bin/python python/server.py rest 8071
```

Troque `rest` por `soap`, `graphql` ou `grpc` para iniciar outro serviço na porta informada. No Windows, o executável Python do ambiente virtual fica em `python\.venv\Scripts\python.exe`. Passe o caminho em `TRABALHO6_PYTHON` para a suíte e o teste de carga, se necessário.

## Testes e medições

```bash
node --test javascript/catalog.test.mjs
python/.venv/bin/python -m unittest discover -s python -p 'test_*.py'
node --test --test-concurrency=1 integration.test.mjs
node bench.mjs --smoke
node bench.mjs
```

A suíte de integração inicia cada uma das oito versões em uma porta temporária. A rodada curta exercita os dois cenários em todas as versões. Uma nova bateria completa leva cerca de 30 minutos e grava os arquivos em uma subpasta de `resultados/execucoes/`, com a data no nome. Assim, uma interrupção mantém disponíveis os dados das rodadas já concluídas. Os resultados publicados ficam diretamente em `resultados/`.

O teste usa um gerador comum em Node.js, no mesmo host que o servidor. Cada cliente mantém uma chamada pendente por vez e reutiliza conexões. Para cada rodada, o script inicia um processo com a mesma base inicial, verifica o retorno, aquece por 2 s e inicia chamadas durante 10 s. Uma falha na verificação ou no aquecimento interrompe a bateria. As chamadas em andamento terminam antes do cálculo da vazão. A ordem das 144 rodadas é embaralhada com uma semente fixa. [Base inicial](contracts/seed.json)

Os cenários consultam a música de ID 1 ou todas as 20 músicas da playlist de ID 1. A análise usa 1, 10 e 30 clientes simultâneos e três repetições por combinação. O tempo inclui a ida e volta pelo protocolo e a leitura da resposta no cliente. Os percentis por rodada usam as chamadas bem-sucedidas. O CSV reporta a mediana dos percentis e da vazão das três rodadas, com somas de chamadas e falhas.

### Comparação direta com 10 clientes simultâneos

Os valores abaixo mostram a latência p95 em milissegundos para cada API, usando a mediana das três rodadas. A bateria publicada foi medida na versão `d250d20`.

| API | Consultar 1 música | Listar 20 músicas |
| --- | ---: | ---: |
| JavaScript REST | 5,333 | 3,985 |
| JavaScript SOAP | 13,221 | 16,778 |
| JavaScript GraphQL | 4,683 | 12,135 |
| JavaScript gRPC | 5,730 | 6,102 |
| Python REST | 9,075 | 11,655 |
| Python SOAP | 48,445 | 64,374 |
| Python GraphQL | 39,046 | 45,600 |
| Python gRPC | 9,566 | 16,608 |

- [Apresentação editável](apresentacao.pptx)
- [Resumo das 48 combinações](resultados/resumo.csv)
- [Resultados por rodada](resultados/rodadas.jsonl)
- [Ambiente de execução](resultados/ambiente.json)

A bateria registrou 3.322.749 chamadas bem-sucedidas em 144 rodadas. Houve variação entre repetições. Na consulta de uma música por gRPC em Python, com um cliente, a vazão foi de 552 a 3.118 chamadas por segundo.

As medições descrevem as pilhas de software avaliadas em um host compartilhado, em loopback, com dados em memória e sem TLS. A rede, TLS, armazenamento persistente, bibliotecas e modelos de concorrência podem alterar a comparação em produção.

### Gráficos dos testes de carga

Os gráficos mostram a latência p95 e a vazão das oito APIs, para os dois tipos de consulta e as três cargas de concorrência. A latência usa escala logarítmica. Os valores são as medianas publicadas em `resultados/resumo.csv`.

![Latência p95 das oito APIs por quantidade de clientes simultâneos](resultados/graficos/latencia-p95.png)

![Vazão das oito APIs por quantidade de clientes simultâneos](resultados/graficos/vazao.png)

Para regerar os gráficos a partir da pasta `trabalho 6`, use o comando abaixo. Para usar outra bateria completa, informe a pasta dela no fim do comando.

```bash
uv run --no-project --with matplotlib python gerar_graficos.py
```
