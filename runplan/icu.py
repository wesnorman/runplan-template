"""Minimal intervals.icu API client (API-key auth).

Get your key + athlete id at https://intervals.icu/settings (Developer Settings).
Auth is HTTP basic with username "API_KEY" and the key as password.
"""
from __future__ import annotations

import datetime as dt
import os

import requests

BASE = "https://intervals.icu/api/v1"


class ICU:
    def __init__(self, api_key: str | None = None, athlete_id: str | None = None):
        self.key = api_key or os.environ.get("ICU_API_KEY")
        self.aid = athlete_id or os.environ.get("ICU_ATHLETE_ID", "0")
        if not self.key:
            raise SystemExit("ICU_API_KEY not set (intervals.icu > Settings > Developer Settings)")
        self.s = requests.Session()
        self.s.auth = ("API_KEY", self.key)

    def _url(self, path: str) -> str:
        return f"{BASE}/athlete/{self.aid}{path}"

    def _ok(self, r):
        if r.status_code >= 400:
            raise RuntimeError(f"intervals.icu {r.request.method} {r.url} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.text else None

    def activities(self, oldest: dt.date, newest: dt.date) -> list[dict]:
        return self._ok(self.s.get(self._url("/activities"),
                                   params={"oldest": oldest.isoformat(), "newest": newest.isoformat()}))

    def run_history(self, oldest: dt.date, newest: dt.date) -> list[tuple[dt.date, float]]:
        out = []
        for a in self.activities(oldest, newest):
            if "Run" in (a.get("type") or "") and a.get("distance"):
                out.append((dt.date.fromisoformat(a["start_date_local"][:10]), round(a["distance"] / 1000, 2)))
        return out

    def activities_full(self, oldest: dt.date, newest: dt.date) -> list[dict]:
        return self.activities(oldest, newest)

    def activity_intervals(self, activity_id) -> list[dict]:
        """Laps/intervals of one activity (type WORK/RECOVERY, distance m, average_speed m/s)."""
        a = self._ok(self.s.get(f"{BASE}/activity/{activity_id}", params={"intervals": "true"}))
        return a.get("icu_intervals") or []

    def events(self, oldest: dt.date, newest: dt.date) -> list[dict]:
        return self._ok(self.s.get(self._url("/events"),
                                   params={"oldest": oldest.isoformat(), "newest": newest.isoformat()}))

    def create_events(self, events: list[dict]) -> list[dict]:
        return self._ok(self.s.post(self._url("/events/bulk"), json=events))

    def update_event(self, event_id: int, event: dict) -> dict:
        return self._ok(self.s.put(self._url(f"/events/{event_id}"), json=event))

    def delete_events(self, external_ids: list[str]) -> int:
        return self._ok(self.s.put(self._url("/events/bulk-delete"), json=[{"external_id": e} for e in external_ids]))
