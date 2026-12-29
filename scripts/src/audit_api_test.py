import pytest

import audit_api as api

BASE = "http://127.0.0.1:8620"


# ##################################################################
# live pagination
# Small pages exercise actual offset and event cursor contracts against the daemon.
def test_live_pagination():
    # The oldest created_at pages do not reorder when active conversations update.
    path = "/v1/conversations?sort=created_at&order=asc"
    first = api.get(BASE, f"{path}&limit=4&offset=0")["conversations"]
    second = api.get(BASE, f"{path}&limit=2&offset=2")["conversations"]
    assert len(first) == 4 and [row["id"] for row in second] == [row["id"] for row in first[2:]]
    recent = api.conversations(BASE, 2, "")
    assert len(recent) == 2
    assert recent[0]["updated_at"] >= recent[1]["updated_at"]
    skipped = api.conversations(BASE, 1, recent[0]["id"])
    assert len(skipped) == 1 and skipped[0]["id"] != recent[0]["id"]
    # A stable completed snapshot of moderate size keeps two full drains inside the per-test timeout;
    # the newest conversation may be running and hold hundreds of thousands of events.
    candidates = api.conversations(BASE, 100, "", page_size=100)
    stable = [row for row in candidates if row.get("completed") is True and 50 <= row.get("last_seq", 0) <= 1500]
    assert stable, "no completed conversation with 50..1500 events among the 100 most recent"
    detail = api.detail(BASE, min(stable, key=lambda row: row["last_seq"])["id"])
    small = api.events(BASE, detail["id"], detail["last_seq"], page_size=max(17, detail["last_seq"] // 25))
    large = api.events(BASE, detail["id"], detail["last_seq"])
    assert small == large
    assert [event["seq"] for event in small] == list(range(1, detail["last_seq"] + 1))
    with pytest.raises(ValueError, match="Incomplete events"):
        api.events(BASE, detail["id"], detail["last_seq"] + 1)


# ##################################################################
# snapshot bound
# The largest recent history is read only up to the requested snapshot, never to a fixed global cap.
def test_live_snapshot_bound():
    largest = max(api.conversations(BASE, 100, "", page_size=100), key=lambda row: row.get("last_seq", 0))
    bound = min(largest["last_seq"], 2500)
    rows = api.events(BASE, largest["id"], bound, page_size=1000)
    assert [event["seq"] for event in rows] == list(range(1, bound + 1))
    assert api.events(BASE, largest["id"], 0) == []
    for invalid in (-1, True, "10"):
        with pytest.raises(ValueError, match="Invalid last_seq"):
            api.events(BASE, largest["id"], invalid)
    with pytest.raises(ValueError, match="Invalid page_size"):
        api.events(BASE, largest["id"], 1, page_size=0)


# ##################################################################
# actual unavailable API
# A refused loopback endpoint and missing live identity must not return empty success.
def test_live_api_failures():
    with pytest.raises(ValueError, match="API request failed"):
        api.get("http://127.0.0.1:1", "/v1/conversations")
    with pytest.raises(ValueError, match="API request failed"):
        api.detail(BASE, "token-audit-nonexistent-conversation")


# ##################################################################
# reordered walk
# A walk spoiled by a moving conversation runs again; one that never settles is refused after five tries.
def test_stable_repeats_a_spoiled_walk_and_still_fails_closed():
    tries = []

    def settles_second_time():
        tries.append(1)
        if len(tries) == 1:
            raise api.UnstablePagination("moved")
        return tries

    assert len(api.stable(settles_second_time)) == 2
    spoiled = []

    def never_settles():
        spoiled.append(1)
        raise api.UnstablePagination("moved")

    with pytest.raises(api.UnstablePagination):
        api.stable(never_settles)
    assert len(spoiled) == 5
