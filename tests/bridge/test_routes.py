"""Deep links from Home Assistant (0.4.0, docs/BRIDGE.md §15): bridge/app/static/route.js maps HA's panel route to the
page's hash routes and back. Run with node (skipped when node isn't installed)."""

import json
import shutil
import subprocess

import pytest

from conftest import ROOT

ROUTE_JS = ROOT / "bridge" / "app" / "static" / "route.js"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")


def js(expr):
    """Evaluate `expr` with R = route.js's exports; returns the JSON result."""
    code = f"const R=require({json.dumps(str(ROUTE_JS))});process.stdout.write(JSON.stringify({expr}));"
    out = subprocess.run([NODE, "-e", code], capture_output=True, text=True, check=True, timeout=30).stdout
    return json.loads(out)


def canon(paths):
    return js("[" + ",".join(f"R.canon({json.dumps(p)})" for p in paths) + "]")


def test_valid_routes_map_to_the_page_grammar():
    cases = {
        "/ticket/7": "ticket/7",
        "ticket/007": "ticket/7",
        "/agent/n8n:wfExample0000009/run/305": "agent/n8n%3AwfExample0000009/run/305",
        "/agent/n8n%3AwfExample0000009/run/305": "agent/n8n%3AwfExample0000009/run/305",
        "#/agent/svc:media-agent": "agent/svc%3Amedia-agent",
        "/oc/oc:engineer/ses_b1": "oc/oc%3Aengineer/ses_b1",
        "/oc/oc:engineer/new": "oc/oc%3Aengineer/new",
        "/session/nas/8c1f2a4e-3b7d-4e19-9a61-0f2d5c7b9e10": "session/nas/8c1f2a4e-3b7d-4e19-9a61-0f2d5c7b9e10",
        "/chat/th_" + "a" * 32: "chat/th_" + "a" * 32,
        "/chat/list": "chat/list",
        "/chat": "chat",
        "/crew": "crew",
        "/crew/agents": "crew/agents",
        "/tickets": "tickets",
        "/tickets/new": "tickets/new",
        "/tickets/needs": "tickets/needs",
        "/library": "library",
        "/now": "",
        "": "",
        "/": "",
        "#now": "",
        "/ticket/7/": "ticket/7",
    }
    assert dict(zip(cases, canon(list(cases)))) == cases


def test_garbage_is_ignored():
    bad = ["/ticket/abc", "/ticket/7/x", "/ticket/1234567890", "/agent/rm -rf", "/agent/n8n:wf/run/abc",
           "/agent/n8n:wf/run", "/agent/evil:x", "/oc/n8n:wf/ses", "/session/a b/c", "/chat/th_nothex",
           "/crew/claude/x", "/tickets/everything", "/settings/x", "/nope", "/a//b", "/%E0%A4%A", "/ticket/%2e%2e",
           "/javascript:alert(1)", "/ticket/7?x=1", "/" + "a/" * 300]
    assert canon(bad) == [None] * len(bad)
    assert js("[R.canon(null),R.canon(7),R.canon({})]") == [None, None, None]


def test_properties_message():
    msg = {"type": "home-assistant/properties", "narrow": True,
           "route": {"prefix": "/0a1b2c3d_example", "path": "/agent/n8n:wfExample0000009/run/305"}}
    assert js(f"R.fromProps({json.dumps(msg)})") == {"prefix": "/0a1b2c3d_example",
                                                     "route": "agent/n8n%3AwfExample0000009/run/305"}
    generic = {**msg, "route": {"prefix": "/app/0a1b2c3d_example", "path": "/ticket/7"}}
    assert js(f"R.fromProps({json.dumps(generic)})") == {"prefix": "/app/0a1b2c3d_example", "route": "ticket/7"}
    garbage = {**msg, "route": {"prefix": "/0a1b2c3d_example", "path": "/nope/1"}}
    assert js(f"R.fromProps({json.dumps(garbage)})") == {"prefix": "/0a1b2c3d_example", "route": None}
    for m in ({**msg, "type": "home-assistant/navigate"}, {**msg, "route": {"prefix": "https://evil.example",
                                                                            "path": "/ticket/7"}},
              {**msg, "route": {"prefix": "/a/b/c", "path": "/ticket/7"}}, {"type": "home-assistant/properties"},
              {**msg, "route": {"prefix": "/x", "path": 7}}, None, "home-assistant/properties"):
        assert js(f"R.fromProps({json.dumps(m)})") is None, m


def test_ha_path_mirrors_the_page():
    got = js('[R.haPath("/0a1b2c3d_example","#ticket/7"),R.haPath("/0a1b2c3d_example","#now"),'
             'R.haPath("/app/0a1b2c3d_example","agent/n8n%3AwfX/run/305"),R.haPath("/0a1b2c3d_example","nope"),'
             'R.haPath("//evil.example","ticket/7"),R.haPath(null,"ticket/7")]')
    assert got == ["/0a1b2c3d_example/ticket/7", "/0a1b2c3d_example", "/app/0a1b2c3d_example/agent/n8n%3AwfX/run/305",
                   None, None, None]
    # a round trip through HA lands on the same route (no navigate loop)
    rt = js('R.fromProps({type:"home-assistant/properties",route:{prefix:"/p",'
            'path:R.haPath("/p","agent/n8n%3AwfX/run/305").slice(2)}}).route')
    assert rt == "agent/n8n%3AwfX/run/305"


def test_links_from_n8n_open_in_the_app():
    links = {
        "/0a1b2c3d_bridge/agent/n8n:wfExample0000009/run/305": "agent/n8n%3AwfExample0000009/run/305",
        "/app/0a1b2c3d_bridge/ticket/7": "ticket/7",
        "/0a1b2c3d_bridge": "",
        "/0a1b2c3d_bridge/": "",
        "/0a1b2c3d_bridge/tickets/needs": "tickets/needs",
        "/0a1b2c3d_bridge/nope/1": None,
        "/0a1b2c3d_bridge/ticket/x": None,
        "agent/n8n:wf/run/1": None,  # not "/<slug>/<route>"
        "//evil.example/ticket/7": None,
        "https://evil.example/x/ticket/7": None,
        "/bad slug/ticket/7": None,
        "": None,
    }
    got = js("[" + ",".join(f"R.fromLink({json.dumps(k)})" for k in links) + ",R.fromLink(null),R.fromLink(5)]")
    assert dict(zip(links, got)) == links and got[-2:] == [None, None]
