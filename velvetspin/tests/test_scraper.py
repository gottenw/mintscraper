from __future__ import annotations

import unittest

from velvetspin_scraper.client import ApiError
from velvetspin_scraper.config import Settings
from velvetspin_scraper.scraper import Play99Scraper


class _FakeClient:
    def __init__(self, behaviours: dict[int, object]) -> None:
        self.behaviours = behaviours
        self.calls: list[int] = []

    async def get_event_detail(self, event_id):
        self.calls.append(event_id)
        behaviour = self.behaviours[event_id]
        if isinstance(behaviour, BaseException):
            raise behaviour
        return behaviour


class FetchDetailsTests(unittest.IsolatedAsyncioTestCase):
    async def test_round_classifies_success_retryable_and_permanent(self) -> None:
        settings = Settings(max_rounds=1, concurrency=2)
        scraper = Play99Scraper(settings)
        ok_payload = {"data": {"event": {"id": 1}, "groups": []}}
        client = _FakeClient(
            {
                1: ok_payload,
                2: ApiError(503, "Dados temporariamente indisponíveis", "/events/2", retry_after=10, code="FEED_UNAVAILABLE", retryable=True),
                3: ApiError(404, "Evento não encontrado", "/events/3", retryable=False),
            }
        )
        games = [{"id": 1}, {"id": 2}, {"id": 3}]
        results, failures = await scraper._fetch_details(client, games)
        self.assertEqual(set(results), {1})
        self.assertEqual(set(failures), {2, 3})
        self.assertTrue(failures[2]["fallback"])
        self.assertEqual(failures[2]["status"], 503)
        self.assertEqual(failures[2]["retry_after"], 10.0)
        self.assertEqual(failures[2]["code"], "FEED_UNAVAILABLE")
        self.assertFalse(failures[3]["fallback"])
        self.assertEqual(failures[3]["status"], 404)
        self.assertEqual(sorted(client.calls), [1, 2, 3])


if __name__ == "__main__":
    unittest.main()
