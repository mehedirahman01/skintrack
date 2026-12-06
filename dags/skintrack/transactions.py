"""Use the same transaction scope with psycopg 2 and 3 hooks."""

from contextlib import contextmanager


@contextmanager
def transaction(connection):
    try:
        with connection.cursor() as cursor:
            yield cursor
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
