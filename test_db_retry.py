"""Nov 29: overnight jobs try once more when the database connection drops."""
import pytest

import db_retry as DR


class OperationalError(Exception):
    pass


def test_a_dropped_connection_gets_one_more_try():
    calls = []

    def main():
        calls.append(1)
        if len(calls) == 1:
            raise OperationalError("SSL connection has been closed unexpectedly")
        return 0
    assert DR.run(main, sleep=lambda s: None) == 0 and len(calls) == 2


def test_other_errors_and_a_second_drop_still_fail():
    with pytest.raises(ValueError):
        DR.run(lambda: (_ for _ in ()).throw(ValueError("bad")), sleep=lambda s: None)

    def always():
        raise OperationalError("server closed the connection unexpectedly")
    with pytest.raises(OperationalError):
        DR.run(always, sleep=lambda s: None)
