# Security policy

## Scope and known limits

This is a research / teaching project (trace-driven emulation of an IoT air-quality network), not a
production service. In particular:

- The **command channel** (`airq/cmd/*`, `/control/*` API endpoints) has **no authentication** and is
  meant for `localhost` only. A real deployment needs MQTT ACLs and TLS; the broker and the API must
  not be exposed to an untrusted network.
- The MQTT broker is configured anonymously and without TLS (`configs/mosquitto.conf`).
- The project needs **no API key, token or `.env` file** at all. Its only outbound traffic is the
  dataset download and the checksum-verified release download. Secret files (`.env*`, `*.pem`,
  `*.key`, `credentials*`) are git-ignored, and a scan of the full history found none.

## Protections that are in place (and tested in `tests/unit/test_security.py`)

- **Loopback only:** the broker, the API and the Streamlit dashboard listen on `127.0.0.1`; the
  demo starts them that way.
- **DNS rebinding / CSRF:** the API accepts only loopback `Host` headers (HTTP 400 otherwise) and
  refuses state-changing requests that carry a non-loopback `Origin` (HTTP 403), so a web page open
  in the same browser cannot drive the control endpoints. Streamlit runs with XSRF protection on.
- **HTML injection:** station names, quality flags and labels arrive through MQTT, so the dashboard
  HTML-escapes them before rendering.
- **Path traversal:** `/tables/*` and `/figures/*` serve plain names from fixed folders only.
- **Downloads:** release assets are verified against pinned SHA-256 sums; zip extraction rejects
  paths that leave the target folder.
- **Static checks in CI:** `bandit` (medium severity and up), `pip-audit`, `detect-secrets`
  (pre-commit), a repository scan for secret patterns, personal paths and unsafe constructs
  (`shell=True`, `eval`, `pickle`, `verify=False`), and Dependabot.

## Security audit 2026-12-06 (and what was fixed)

An independent black-box and code review of the running demo (isolated copy, own ports) found
problems that a local process or a web page open in the same browser could use. All are fixed and
kept fixed by `tests/unit/test_security_hardening.py`:

- **One message stopped the data ingestion.** The ingest writer thread died silently on a duration
  of 1e12 hours, a `seq` above 2**63, a year-9999 ack, or a 100 KB nested JSON command. Now: every
  message is processed under its own try/except, fields have ranges and sizes, nested JSON is a
  normal parse error, and MQTT callbacks are wrapped so an exception cannot end a client thread.
- **Another web site could drive the dashboard.** `.streamlit/config.toml` had `enableCORS = false`,
  which switches off Streamlit's Origin check for WebSockets. It is on now (a foreign Origin gets 403).
- **A hostile station name blanked the dashboard** and its text was rendered as Markdown (links,
  images). Station names, device ids and command ids now follow a strict alphabet at the schema
  level (`[A-Za-z0-9_-]{1,40}`), the dashboard quotes path segments and shows network text literally.
- **Resource limits:** API request bodies over 64 KB get 413, at most 8 control calls wait for acks
  at once (429 beyond that), a broker started by the demo refuses messages over 256 KB, the edge
  keeps state for at most 200 stations, the ingest queue is bounded, and the control client
  re-subscribes after a dropped broker connection.
- **Smaller things:** `/docs` and `/openapi.json` are off (`AIRQ_API_DOCS=1` turns them on),
  security headers on every API answer, archive extraction checks paths with `is_relative_to` and
  limits entries and size, CI actions are pinned to commit SHAs with read-only token permissions,
  tool versions in CI are pinned, CodeQL runs weekly.

Still true after the audit: the MQTT broker is anonymous and unencrypted (loopback only), and the
control channel has no login. If the demo finds a broker already running on the port it uses that
one with its own settings (the demo says so). Never expose the broker, the API or the dashboard to
a network.

## Reporting a vulnerability

Please use GitHub's **private vulnerability reporting** (the *Security* tab of the repository ->
*Report a vulnerability*) instead of a public issue. You will get a first answer within a few days.

## Supported versions

Only the latest release receives fixes.
