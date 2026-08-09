import unittest
from unittest.mock import Mock

from src.session.model import Session
from src.session.refresh import refresh_session


class RefreshSessionTest(unittest.TestCase):
    def test_refresh_saves_the_session(self):
        session = Session(expires_at=0)
        store = Mock()

        refresh_session(session, now_ms=1_800_000_000_000, store=store)

        store.save.assert_called_once_with(session)


if __name__ == "__main__":
    unittest.main()
