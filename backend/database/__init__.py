"""Database access point (PostgreSQL over a unix socket). The rest of the backend imports only tx / init / IntegrityError / DatabaseError
from here and never the driver."""
from .BAPostgresUnixDriver import BAPostgresUnixDriver

database = BAPostgresUnixDriver()
tx = database.tx
init = database.init
vacuum = database.vacuum
size = database.size
engine = database.name
applied = database.applied
IntegrityError = database.integrity_error
DatabaseError = database.database_error
set_max_connections = database.gate.set_limit
connections = database.gate.status
