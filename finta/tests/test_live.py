from __future__ import annotations

import asyncio
import json
import unittest

from finta_scraper.live import LiveBook, collect_live_snapshot


def _sse(event: str, payload) -> list[str]:
    return [f"event: {event}", "data: " + json.dumps(payload, separators=(",", ":")), ""]


class LiveBookTests(unittest.TestCase):
    def test_snap_ev_rm(self) -> None:
        book = LiveBook("7")
        book.apply(
            "snap",
            [
                {"id": "a", "sp": "7", "h": "A", "a": "B", "mk": []},
                {"id": "b", "sp": "7", "h": "C", "a": "D", "mk": []},
                {"id": "x", "sp": "2", "h": "E", "a": "F", "mk": []},
            ],
        )
        self.assertEqual(sorted(book.events), ["a", "b"])
        self.assertTrue(book.snapshot_seen)

        book.apply("ev", {"id": "c", "sp": "7", "h": "G", "a": "H", "mk": [{"n": "1X2"}]})
        self.assertEqual(sorted(book.events), ["a", "b", "c"])
        self.assertEqual(book.updates, 1)

        book.apply("ev", {"id": "z", "sp": "2", "h": "I", "a": "J", "mk": []})
        self.assertNotIn("z", book.events)

        book.apply("hb", {"t": 123})
        self.assertEqual(sorted(book.events), ["a", "b", "c"])

        book.apply("rm", "a")
        self.assertEqual(sorted(book.events), ["b", "c"])
        book.apply("rm", ["c"])
        self.assertEqual(sorted(book.events), ["b"])
        self.assertEqual(book.removals, 2)

    def test_new_snapshot_replaces_state(self) -> None:
        book = LiveBook("7")
        book.apply("snap", [{"id": "a", "sp": "7", "mk": []}])
        book.apply("snap", [{"id": "b", "sp": "7", "mk": []}])
        self.assertEqual(list(book.events), ["b"])


class _FakeClient:
    def __init__(self, lines: list[str]) -> None:
        self._lines = lines

    async def iter_live_lines(self):
        for line in self._lines:
            yield line
            if line == "":
                await asyncio.sleep(0.03)


class CollectLiveTests(unittest.IsolatedAsyncioTestCase):
    async def test_collect_applies_events_and_filters_sport(self) -> None:
        lines: list[str] = []
        lines += _sse("snap", [{"id": "a", "sp": "7", "mk": []}, {"id": "x", "sp": "2", "mk": []}])
        lines += _sse("ev", {"id": "b", "sp": "7", "mk": [{"n": "1X2"}]})
        lines += _sse("ev", {"id": "c", "sp": "2", "mk": []})
        lines += _sse("rm", "a")
        lines += ["event: hb", "data: {\"t\": 1}", ""]
        events = await collect_live_snapshot(_FakeClient(lines), window_s=5.0, sport_id="7")
        self.assertEqual([e["id"] for e in events], ["b"])


if __name__ == "__main__":
    unittest.main()
