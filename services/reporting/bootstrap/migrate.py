import sys
import psycopg
from libs.platform_common.consumer import provision
from ..adapters.projections import replay, schema

if __name__ == "__main__":
    with psycopg.connect() as db:
        provision(db)
        schema(db)
        if sys.argv[1:] == ["replay"]:
            replay(db)
