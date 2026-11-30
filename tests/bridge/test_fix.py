"""Get this fixed (0.4.0, docs/BRIDGE.md §15): the failure record folded into the run endpoint, POST .../fix, the
ticket fields from a failed run, and the status fields the run page words come from."""

import json

from bridge.app import api
from bridge.app.db import DB, ticket_fix
from bridge.app.clock import Clock
from conftest import ADMIN, cid
from fake_n8n import FIX_ERROR, FIX_KEY, FIX_NODE, FIX_PING, FIX_SLUG, FIX_TICKET

AID = "n8n:wfExample0000009"
RUN = f"/api/agents/{AID}/runs"


async def setup(bridge, fake_n8n, scene="failed"):
    fake_n8n.fix_scene(scene)
    await bridge.jobs.pollers["status"].tick()
    await bridge.jobs.pollers["tickets"].tick()


async def audits(bridge, kind):
    return [a for a in await bridge.db.a("list_actions", 500) if a["kind"] == kind]


def body_title():
    return "Quiz Night: trivia fails: TypeError: Cannot read properties of undefined (reading 'title')"


def fix_posts(fake_n8n):
    return [p["body"] for p in fake_n8n.posts if p["path"] == "agent-hub/ticket"]


# ---- the failure record in the run endpoint ---------------------------------------------------------------------------
async def test_run_carries_the_failure_record(bridge, fake_n8n):
    await setup(bridge, fake_n8n, "repeat")
    r, d = await bridge.get(f"{RUN}/312")
    assert r.status == 200 and d["run"]["status"] == "error"
    f = d["failure"]
    assert f["dedupeKey"] == FIX_KEY and f["count"] == 3 and f["ticketId"] == FIX_TICKET and f["ticketStatus"] == "open"
    assert [x["id"] for x in f["runs"]] == ["312", "311", "305"] and f["runs"][0]["node"] == FIX_NODE
    assert f["firstSeen"] and f["lastSeen"] and f["resolvedAt"] is None
    assert f["agentId"] == AID and f["error"] == FIX_ERROR
    # cached 30 s, shared with the run's 60 s
    await bridge.get(f"{RUN}/312")
    assert fake_n8n.count("bridge/failure") == 1
    bridge.clock.advance(31)
    await bridge.get(f"{RUN}/312")
    assert fake_n8n.count("bridge/failure") == 2


async def test_no_failure_record_is_not_an_n8n_problem(bridge, fake_n8n):
    await setup(bridge, fake_n8n)
    fake_n8n.failures.clear()  # n8n: 400 {ok: false, error: "run 305 not found among recent failures"}
    r, d = await bridge.get(f"{RUN}/305")
    assert r.status == 200 and d["failure"] is None and "failureError" not in d
    r, s = await bridge.get("/api/state")
    assert s["health"]["n8n"]["ok"] is True  # health stays green
    # a successful run never asks
    n = fake_n8n.count("bridge/failure")
    r, d = await bridge.get(f"{RUN}/301")
    assert r.status == 200 and d["failure"] is None and fake_n8n.count("bridge/failure") == n
    # n8n down for the record only: the run still shows
    bridge.clock.advance(31)
    fake_n8n.fail["bridge/failure"] = 500
    r, d = await bridge.get(f"{RUN}/305")
    assert r.status == 200 and d["failure"] is None and d["failureError"]


def test_failure_view_clips_and_rejects():
    assert api.failure_view({"ok": False, "error": "not found"}) is None and api.failure_view([]) is None
    v = api.failure_view({"dedupe_key": "k" * 900, "count": "3", "runs": [{"id": "7", "at": "x"}, {"id": "1;x"}, "z"],
                          "ticketId": True, "agent_id": 5})
    assert len(v["dedupeKey"]) == 500 and v["count"] == 1 and [r["id"] for r in v["runs"]] == ["7"]
    assert v["agentId"] is None and v["error"] is None
    many = api.failure_view({"runs": [{"id": str(i)} for i in range(30, 0, -1)]})
    assert len(many["runs"]) == 20 and many["runs"][0]["id"] == "30"  # newest first, at most 20
    assert v["ticketId"] is None and v["ticketStatus"] is None


# ---- POST .../fix -------------------------------------------------------------------------------------------------------
async def test_fix_files_a_ticket(bridge, fake_n8n):
    await setup(bridge, fake_n8n)
    await bridge.get(f"{RUN}/305")
    r, d = await bridge.post(f"{RUN}/305/fix", {"note": "Started after the plugin update", "clientId": cid()})
    assert r.status == 200 and d["ok"] is True and d["alreadyFiled"] is False and d["pickupMin"] == 15
    tid = d["ticketId"]
    assert isinstance(tid, int) and d["result"]["id"] == tid and d["result"]["title"] == body_title()
    (body,) = fix_posts(fake_n8n)
    assert body["action"] == "create" and body["type"] == "bug" and body["agent_id"] == AID
    assert body["agent"] == "Quiz Night: trivia" and body["run_id"] == "305" and body["node"] == FIX_NODE
    assert body["dedupe_key"] == FIX_KEY and body["source"] == "The Bridge · Alex"
    assert body["title"] == "Quiz Night: trivia fails: TypeError: Cannot read properties of undefined (reading 'title')"
    for part in ("Run 305", FIX_NODE, FIX_ERROR, "Started: ", "Note from Alex: Started after the plugin update"):
        assert part in body["details"]
    assert "owner" not in body and "brief" not in body  # the Engineer sets those
    (a,) = await audits(bridge, "ticket.fix")
    assert a["outcome"] == "ok" and a["target"] == AID and a["summary"] == "run 305" and a["user_name"] == "Alex"
    assert "plugin update" not in json.dumps(a)  # the note is not in the audit
    # the run asks n8n again: the record now names the ticket
    r, d = await bridge.get(f"{RUN}/305")
    assert d["failure"]["ticketId"] == tid
    await bridge.jobs.pollers["tickets"].tick()
    r, d = await bridge.get("/api/tickets")
    t = next(x for x in d["tickets"] if x["id"] == tid)
    assert t["origin"] == "failed_run" and t["runId"] == "305" and t["dedupeKey"] == FIX_KEY and t["node"] == FIX_NODE


async def test_fix_duplicate_and_client_id_and_rate(bridge, fake_n8n):
    await setup(bridge, fake_n8n, "repeat")
    c = cid()
    r, d = await bridge.post(f"{RUN}/312/fix", {"clientId": c})
    assert r.status == 200 and d["alreadyFiled"] is True and d["ticketId"] == FIX_TICKET and d["result"]["duplicate"]
    r, d = await bridge.post(f"{RUN}/312/fix", {"clientId": c})  # the same click again: not sent twice
    assert d["duplicate"] is True and d["outcome"] == "ok" and len(fix_posts(fake_n8n)) == 1
    r, d = await bridge.post(f"{RUN}/311/fix", {"clientId": cid()})  # another filing within 10 s
    assert r.status == 429 and d["code"] == "rate_limited" and d["retryAfter"] >= 1 and len(fix_posts(fake_n8n)) == 1
    bridge.clock.advance(11)
    r, d = await bridge.post(f"{RUN}/311/fix", {"clientId": cid()})
    assert r.status == 200 and len(fix_posts(fake_n8n)) == 2
    outcomes = sorted(a["outcome"] for a in await audits(bridge, "ticket.fix"))
    assert outcomes == ["ok", "ok", "refused"]


async def test_fix_refusals_and_write_guard(bridge, fake_n8n):
    await setup(bridge, fake_n8n)
    body = {"clientId": cid()}
    r, d = await bridge.post(f"{RUN}/305/fix", body, headers=ADMIN)  # no X-Bridge
    assert r.status == 403 and d["code"] == "csrf"
    r, d = await bridge.post(f"{RUN}/305/fix", body, headers={**ADMIN, "X-Remote-User-Groups": "system-users",
                                                               "X-Bridge": "1"})
    assert r.status == 403 and d["code"] == "not_admin"
    r, d = await bridge.post(f"{RUN}/305/fix", {})
    assert r.status == 400 and d["code"] == "client_id"
    r, d = await bridge.post(f"{RUN}/305/fix", {"note": "x" * 4001, "clientId": cid()})
    assert r.status == 400 and d["code"] == "too_long"
    r, d = await bridge.post(f"{RUN}/301/fix", {"clientId": cid()})  # a run that worked
    assert r.status == 409 and d["code"] == "not_failed"
    bridge.clock.advance(11)
    r, d = await bridge.post(f"{RUN}/140/fix", {"clientId": cid()})  # another workflow's run
    assert r.status == 404 and d["code"] == "no_run"
    r, d = await bridge.post("/api/agents/n8n:wfExample0000001/runs/140/fix", {"clientId": cid()})  # system
    assert r.status == 404 and d["code"] == "no_runs"
    r, d = await bridge.post("/api/agents/n8n:wfNope/runs/305/fix", {"clientId": cid()})
    assert r.status == 404 and d["code"] == "not_found"
    assert fix_posts(fake_n8n) == []
    # n8n refuses: its words, health green, and the user may try again at once
    fake_n8n.fail["agent-hub/ticket"] = 400
    bridge.clock.advance(11)
    r, d = await bridge.post(f"{RUN}/305/fix", {"clientId": cid()})
    assert r.status == 409 and d["code"] == "refused"
    del fake_n8n.fail["agent-hub/ticket"]
    r, d = await bridge.post(f"{RUN}/305/fix", {"clientId": cid()})
    assert r.status == 200


async def test_fix_without_a_failure_record_still_files(bridge, fake_n8n):
    await setup(bridge, fake_n8n)
    fake_n8n.failures.clear()
    r, d = await bridge.post(f"{RUN}/305/fix", {"clientId": cid()})
    assert r.status == 200
    (body,) = fix_posts(fake_n8n)
    assert "dedupe_key" not in body and body["run_id"] == "305"


def test_fix_title_is_short():
    assert api.short_error("Bad job: Boom happened [line 3]\nstack…") == "Boom happened"
    assert api.short_error("") == "an error"
    t = api.fix_title("Agent", "x" * 300)
    assert len(t) == 120 and t.endswith("…")


# ---- ticket fields from a failed run -------------------------------------------------------------------------------
async def test_ticket_fields_from_a_failed_run(bridge, fake_n8n):
    await setup(bridge, fake_n8n, "needs")
    r, d = await bridge.get("/api/tickets")
    t = next(x for x in d["tickets"] if x["id"] == FIX_TICKET)
    assert t["origin"] == "failed_run" and t["status"] == "needs_isaac" and t["occurrences"] == 3
    assert [x["id"] for x in t["runs"]] == ["312", "311", "305"] and isinstance(t["runs"][0]["at"], int)
    assert t["owner"] == "Quiz Booth plugin · Quiz session" and t["brief"].startswith("Quiz Night's trivia job")
    assert isinstance(t["lastSeen"], int)
    plain = next(x for x in d["tickets"] if x["id"] != FIX_TICKET)
    assert plain["origin"] is None and plain["runs"] == [] and plain["owner"] is None


def test_ticket_fix_parsing(tmp_path):
    assert ticket_fix({"id": 1, "title": "x"}) is None
    f = ticket_fix({"runs": [{"id": 5, "at": "2026-11-30T07:00:00Z", "node": "N"}, "bad"], "occurrences": True})
    assert f["runs"] == [{"id": "5", "at": 1796022000000, "node": "N"}] and f["occurrences"] is None
    assert ticket_fix({"runs": "not json"}) is None
    db = DB(tmp_path / "b.db", Clock()).open()
    row = {"id": 9, "title": "t", "status": "open", "origin": "failed_run", "runs": json.dumps([{"id": "1"}]),
           "occurrences": 2}
    assert db.upsert_tickets([row]) == [9] and db.upsert_tickets([row]) == []
    assert db.upsert_tickets([{**row, "occurrences": 3}]) == [9]  # a repeat n8n attached is a change
    t = db.list_tickets()[0]
    assert t["occurrences"] == 3 and t["runs"][0]["id"] == "1"
    db.close()


# ---- status: how an agent starts -----------------------------------------------------------------------------------
async def test_status_trigger_and_started_by_reach_the_page(bridge, fake_n8n):
    await setup(bridge, fake_n8n)
    r, d = await bridge.get("/api/crew")
    a = next(x for g in d["agents"].values() for x in g if x["id"] == AID)
    assert a["trigger"] == "plugin" and a["startedBy"] == "Quiz Booth" and a["canRerun"] is False


# ---- inbox: the failure ping's link -------------------------------------------------------------------------------
async def test_inbox_rows_carry_the_link(bridge, fake_n8n):
    await setup(bridge, fake_n8n)
    await bridge.jobs.pollers["inbox"].tick()
    r, d = await bridge.get("/api/inbox")
    items = d["items"] if isinstance(d, dict) else d
    ping = next(i for i in items if i["id"] == FIX_PING)
    assert ping["link"] == f"/{FIX_SLUG}/agent/n8n:wfExample0000009/run/305"
    assert all(i["link"] is None for i in items if i["id"] != FIX_PING)  # older rows have none
