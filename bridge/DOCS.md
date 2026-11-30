# The Bridge

Your Claude Code sessions (the `crew_hub` integration) and the n8n agent crew in one Home Assistant page: Overview, Crew, Chat, Tickets,
Tasks, Library and Inbox. Chats are kept on the Bridge, so a reply that arrives while the page is closed is waiting
when you come back.

## Before you start

- The `crew_hub` integration (shown as **The Bridge** in Home Assistant, from this same repository via HACS) must be installed: The Bridge reads
  your Claude sessions through it.
- Home Assistant Supervisor 2026.11.0 or newer (admin-only panel enforced by the Supervisor, user groups header).
- Your n8n instance must accept calls from the Home Assistant host (the add-on's traffic leaves with the host's
  LAN address).

## Options

| Option | Required | What it is |
|---|---|---|
| `n8n_url` | yes | Base URL of n8n, e.g. `http://<nas-ip>:<n8n-port>`. The Bridge only calls its fixed list of `/webhook/agent-hub/*` and `/webhook/bridge/*` endpoints under it. |
| `n8n_key` | no (until n8n asks for it) | Shared secret sent as the `X-Bridge-Key` header on every n8n call. It stays in the app options: never shown in the page, never logged, never stored in the Bridge's database. If n8n answers 401/403, the page shows "n8n key missing or wrong". |
| `opencode_url` | no | Where **Open OpenCode ↗** goes (a new tab) when an OpenCode agent waits for your approval, e.g. the OpenCode web page on your server. The Bridge never answers approvals itself. Without it, the page says "Answer it in OpenCode" and shows no link. |
| `log_level` | no | `debug`, `info` (default), `warning` or `error`. |

## Who can use it

- The panel is admin-only (`panel_admin`): Home Assistant refuses non-admin users before a request reaches the app.
- The app listens only for Home Assistant's ingress proxy. Every change (a chat message, a ticket, a library apply,
  a Claude command) is made in the name of the Home Assistant user who made it and written to an audit log.
- Destructive steps need a confirm: library Apply (a second confirm to apply during the 17:00-01:00 quiet hours),
  Claude Stop and Interrupt.

## Data

- Everything lives in the app's private `/data` folder (`bridge.db`, SQLite).
- Chat messages are kept for **90 days** (pruned nightly); the inbox history is kept.
- The app is included in Home Assistant backups (a consistent snapshot of the database is taken just before each
  backup). Backups contain your chat text, so use HA's backup encryption.
- Agent output, tickets and inbox items are shown as plain text; the Bridge never acts on what an agent writes.
- OpenCode chats (the Engineer, the HA builder) come from n8n when you open them and stay in the app's memory for
  15-30 s only; they are never written to the database. What you send is in the audit log as "sent a message", without
  the text.

## Links from notifications

A notification (or any Home Assistant link) can open The Bridge on a given page: use `/<add-on slug>/<route>`, where
`<add-on slug>` is the part of the address after your Home Assistant host when The Bridge is open. For example
`/<add-on slug>/ticket/7` opens ticket 7. While you move around The Bridge, the address in Home Assistant follows, so a
copied address opens the same page. Routes:

| Route | Opens |
|---|---|
| (none) or `now` | Now |
| `ticket/<number>` | A ticket |
| `tickets`, `tickets/new`, `tickets/open\|needs\|progress\|done` | Tickets, a new ticket, a filter |
| `agent/<agent id>` | An agent (ids as n8n lists them, e.g. `n8n:<workflowId>`, `svc:<name>`) |
| `agent/<agent id>/run/<run number>` | One run of an agent (a failed run offers Get this fixed) |
| `oc/<OpenCode agent id>/<session id>` or `oc/<OpenCode agent id>/new` | An OpenCode chat |
| `session/<machine>/<session id>` | A Claude session |
| `chat`, `chat/list`, `chat/<thread id>` | Chat |
| `crew`, `crew/agents` | Crew |
| `tasks`, `library`, `inbox`, `more`, `settings` | Those pages |

Anything else is ignored and The Bridge opens where it was. In the Inbox, a message n8n sent with a link (a failed
run's ping, for example) opens that page when you tap it. Example notification action (`notify.mobile_app_<phone>`):
`data: {url: "/<add-on slug>/agent/n8n:<workflowId>/run/<run number>"}`.

## Troubleshooting

- **"n8n unreachable since …"**: the last good data stays on screen; check `n8n_url` and that n8n accepts the HA
  host. The log shows `n8n.firstContact HTTP <status>` once after each start.
- **"n8n key missing or wrong"**: paste the key n8n expects into `n8n_key` and restart the app. n8n answers 403 the same way when the Bridge's address is not on its allow-list, so if the key is right, check that next.
- **Claude sessions missing**: check that the `crew_hub` integration is set up; the Bridge reconnects to Home
  Assistant on its own after a restart.
