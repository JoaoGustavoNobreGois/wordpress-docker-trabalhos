import argparse
import json
import os
from pathlib import Path

from catalog import Catalog


CONTRACTS = Path(__file__).resolve().parent.parent / "contracts"


def run_http(app, host, port):
    import uvicorn

    class Server(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets)
            print("READY", flush=True)

    Server(uvicorn.Config(app, host=host, port=port, access_log=False, log_level="warning")).run()


def main():
    parser = argparse.ArgumentParser(description="Run one Python catalog server")
    parser.add_argument("protocol", choices=("rest", "soap", "graphql", "grpc"))
    parser.add_argument("port", type=int)
    args = parser.parse_args()
    host = os.environ.get("HOST", "127.0.0.1")
    catalog = Catalog(json.loads((CONTRACTS / "seed.json").read_text(encoding="utf-8")))

    if args.protocol == "grpc":
        import asyncio

        from grpc_adapter import grpc_server

        asyncio.run(grpc_server(catalog, CONTRACTS, host, args.port))
    elif args.protocol == "soap":
        from waitress import create_server

        from soap_adapter import soap_app

        server = create_server(soap_app(catalog), host=host, port=args.port, threads=32,
                               max_request_body_size=100 * 1024)
        print("READY", flush=True)
        server.run()
    else:
        from http_adapters import graphql_app, rest_app

        app = (rest_app(catalog) if args.protocol == "rest" else
               graphql_app(catalog, (CONTRACTS / "catalog.graphql").read_text(encoding="utf-8")))
        run_http(app, host, args.port)


if __name__ == "__main__":
    main()
