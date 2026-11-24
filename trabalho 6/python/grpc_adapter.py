import sys

import grpc

from catalog import CatalogError, OPERATIONS


async def grpc_server(catalog, contracts, host, port):
    sys.path.insert(0, str(contracts))
    messages, services = grpc.protos_and_services("catalog.proto")
    status = {
        "INVALID_ARGUMENT": grpc.StatusCode.INVALID_ARGUMENT,
        "NOT_FOUND": grpc.StatusCode.NOT_FOUND,
        "CONFLICT": grpc.StatusCode.FAILED_PRECONDITION,
    }

    def method(name, reply, result_field):
        async def invoke(request, context):
            data = {field.name: value for field, value in request.ListFields()}
            if "songIds" in data:
                data["songIds"] = list(data["songIds"])
            try:
                result = catalog.call(name, data)
            except CatalogError as error:
                await context.abort(status[error.code], str(error))
            return reply(**{result_field: result})

        return invoke

    servicer = services.CatalogServicer()
    for name, op in OPERATIONS.items():
        setattr(servicer, name, method(name, getattr(messages, f"{name}Response"), op.result))
    server = grpc.aio.server()
    services.add_CatalogServicer_to_server(servicer, server)
    server.add_insecure_port(f"{host}:{port}")
    await server.start()
    print("READY", flush=True)
    try:
        await server.wait_for_termination()
    finally:
        await server.stop(0)
