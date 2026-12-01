from json import JSONDecodeError, loads

from ariadne import ObjectType, make_executable_schema
from ariadne.asgi import GraphQL
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from graphql import GraphQLError
from starlette.applications import Starlette
from starlette.routing import Route

from catalog import CatalogError, FIELDS, OPERATIONS


def path_id(value):
    digits = value.lstrip("0")
    if value.isascii() and value.isdecimal() and 0 < len(digits) <= 10:
        return int(digits)
    raise CatalogError("INVALID_ARGUMENT", "id must be a positive integer")


def json_number(value):
    number = float(value)
    return int(number) if number.is_integer() else number


def rest_app(catalog):
    app = FastAPI()

    @app.exception_handler(CatalogError)
    async def catalog_error(request, error):
        status = {"INVALID_ARGUMENT": 400, "NOT_FOUND": 404, "CONFLICT": 409}[error.code]
        return JSONResponse({"code": error.code, "message": str(error)}, status_code=status)

    def endpoint(name, verb):
        async def handle(request: Request):
            data = {}
            if verb in ("POST", "PUT"):
                try:
                    data = loads(await request.body(), parse_float=json_number)
                except (JSONDecodeError, UnicodeDecodeError):
                    raise CatalogError("INVALID_ARGUMENT", "A JSON object is required") from None
                if not isinstance(data, dict):
                    raise CatalogError("INVALID_ARGUMENT", "A JSON object is required")
            if "id" in request.path_params:
                data["id"] = path_id(request.path_params["id"])
            result = catalog.call(name, data)
            if verb == "DELETE":
                return Response(status_code=204)
            return result

        return handle

    for name, op in OPERATIONS.items():
        status = {"POST": 201, "DELETE": 204}.get(op.verb, 200)
        app.add_api_route(op.path, endpoint(name, op.verb), name=name, methods=[op.verb], status_code=status)

    return app


def graphql_app(catalog, schema):
    query = ObjectType("Query")
    mutation = ObjectType("Mutation")
    types = {name: ObjectType(name) for name in FIELDS}

    def resolve(name, relation=False):
        def resolver(parent, info, **args):
            data = {**args.pop("input", {}), **args}
            if relation:
                data["id"] = parent["id"]
            try:
                return catalog.call(name, data)
            except CatalogError as error:
                raise GraphQLError(str(error), extensions={"code": error.code}) from None

        return resolver

    for name in types:
        field = name.lower()
        query.set_field(field, resolve(f"Get{name}"))
        query.set_field(f"{field}s", resolve(f"List{name}s"))
        for action in ("create", "update", "delete"):
            mutation.set_field(f"{action}{name}", resolve(f"{action.title()}{name}"))

    types["User"].set_field("playlists", resolve("ListUserPlaylists", relation=True))
    types["Playlist"].set_field("songs", resolve("ListPlaylistSongs", relation=True))
    types["Song"].set_field("playlists", resolve("ListSongPlaylists", relation=True))
    graphql = GraphQL(make_executable_schema(schema, [query, mutation, *types.values()]))
    return Starlette(routes=[Route("/graphql", graphql.handle_request, methods=["GET", "POST"])])
