from spyne import Application, Boolean, ComplexModel, Integer32, ServiceBase, Unicode, rpc
from spyne.model.fault import Fault
from spyne.protocol.soap import Soap11
from spyne.protocol.xml import SchemaValidationError
from spyne.server.wsgi import WsgiApplication

from catalog import CatalogError, OPERATIONS


NAMESPACE = "urn:trabalho6:catalog"
UNBOUNDED = float("inf")
SONG_IDS = Integer32.customize(max_occurs=UNBOUNDED, nillable=False)


class User(ComplexModel):
    __namespace__ = NAMESPACE
    id = Integer32
    name = Unicode
    age = Integer32


class Song(ComplexModel):
    __namespace__ = NAMESPACE
    id = Integer32
    name = Unicode
    artist = Unicode


class Playlist(ComplexModel):
    __namespace__ = NAMESPACE
    id = Integer32
    name = Unicode
    ownerId = Integer32
    songIds = SONG_IDS


class CatalogSoap11(Soap11):
    def decompose_incoming_envelope(self, ctx, message=Soap11.REQUEST):
        envelope = ctx.in_document[0]
        if envelope.getroottree().docinfo.doctype:
            raise Fault(faultcode="Client", faultstring="INVALID_ARGUMENT: Document types are not supported")
        try:
            return super().decompose_incoming_envelope(ctx, message)
        except SchemaValidationError:
            raise Fault(faultcode="Client", faultstring="INVALID_ARGUMENT: The request does not match the WSDL") from None


def soap_app(catalog):
    types = {"User": User, "Song": Song, "Playlist": Playlist}
    inputs = {
        "id": Integer32,
        "name": Unicode,
        "age": Integer32,
        "artist": Unicode,
        "ownerId": Integer32,
        "songIds": SONG_IDS,
    }

    def method(name, op):
        target = types[op.resource]
        if op.action == "related":
            target = Song if op.resource == "Playlist" else Playlist
        output = target
        if op.result == "item":
            output = target.customize(max_occurs=UNBOUNDED)
        elif op.result == "deleted":
            output = Boolean

        def invoke(*args):
            try:
                result = catalog.call(name, dict(zip(op.fields, args)))
            except CatalogError as error:
                raise Fault(faultcode="Client", faultstring=f"{error.code}: {error}") from None
            if op.result == "item":
                return [target(**item) for item in result]
            if op.result == "deleted":
                return result
            return target(**result)

        invoke.__name__ = name
        return rpc(*(inputs[field] for field in op.fields), _args=op.fields, _no_ctx=True,
                   _operation_name=name, _out_variable_name=op.result, _returns=output)(invoke)

    operations = {name: method(name, op) for name, op in OPERATIONS.items()}
    service = type("CatalogService", (ServiceBase,), operations)
    application = Application([service], NAMESPACE, name="Catalog", in_protocol=CatalogSoap11(validator="lxml"),
                              out_protocol=Soap11())
    wsgi = WsgiApplication(application, max_content_length=100 * 1024)

    def route(environ, start_response):
        if environ.get("PATH_INFO") == "/soap":
            return wsgi(environ, start_response)
        start_response("404 Not Found", [("Content-Type", "text/plain"), ("Content-Length", "9")])
        return [b"Not Found"]

    return route
