# Running ARES alerts without the dashboard

The dashboard only checks for new alerts while it is open. `ares_monitor.py` does the same checks on its own, so Warning and
Critical alerts can reach you even when nobody is looking at ARES.

Each run: refreshes the live forecast and the Jamaica Met Service feed, updates the alert register, closes untouched alerts whose
condition has cleared, and sends one digest per channel for new Warning and Critical alerts. An alert is never sent twice on the
same channel, and a failed send is retried on the next run. If a feed cannot be read, its alerts are left alone (never treated as
an all-clear).

## 1. Choose a channel

Set these in the environment where ARES runs. Nothing secret is stored in the code or the database.

**Email**

| Variable | Meaning |
|---|---|
| `ARES_SMTP_HOST` | e.g. `smtp.gmail.com` |
| `ARES_SMTP_PORT` | default `587` |
| `ARES_SMTP_SECURITY` | `starttls` (default), `ssl` or `none` |
| `ARES_SMTP_USER` / `ARES_SMTP_PASSWORD` | login. Gmail needs an app password, not your normal one |
| `ARES_EMAIL_FROM` | sender address |
| `ARES_EMAIL_TO` | one or more recipients, comma separated |

**Webhook (Slack, Teams, Discord)**: set `ARES_WEBHOOK_URL` to the incoming-webhook URL.

On Windows, `setx ARES_SMTP_HOST "smtp.gmail.com"` saves a variable for new terminals (repeat for each one). Restart the terminal
and the dashboard afterwards.

## 2. Check it works

Open the Alerts page, then Notifications, then "Send test message". The log under it shows what was sent or why it failed.

## 3. Run the monitor

From the project folder:

    python ares_monitor.py                one check
    python ares_monitor.py --loop 30      check every 30 minutes until you stop it
    python ares_monitor.py --update-nasa  refresh the NASA POWER archive first (slower)
    python ares_monitor.py --no-notify    update alerts but send nothing

To run every 30 minutes on Windows without keeping a terminal open (adjust the path):

    schtasks /Create /SC MINUTE /MO 30 /TN "ARES Monitor" /TR "cmd /c cd /d \"C:\path\to\EOY Copy\" && python ares_monitor.py >> Data\processed\monitor.log 2>&1"

The monitor and the dashboard share the same database, so alerts it raises appear in the dashboard straight away.

## Limits

Forecast alerts are screening advisories from a model forecast, not official warnings, and every message says so. Email and webhook
delivery depend on your provider; ARES reports a failure but cannot guarantee delivery.

## Backups and health

* ARES copies the database once a day, the first time it (or the monitor) runs that day, into `Data/processed/backups/`. The newest 10
  are kept. It also takes one before every NASA POWER update. To restore, close ARES and copy a backup over
  `Data/processed/ares_environmental.db`.
* The System Health page lists every check in one place, including when the monitor last ran.

## Tests

From the project folder: `python -m unittest discover -s Tests -t .` (82 tests, a few seconds). Run it after changing alert rules,
thresholds or the data modules.

## Connection problems

If the Weather page or a banner says the live forecast or official alert feed could not be read, run:

    python check_connection.py

It tests each service the way ARES does, then again ignoring proxy settings, and explains the result. The usual causes:

* **`WinError 10061` / "actively refused"** on every service, with the internet otherwise fine: a Windows proxy setting points at a proxy
  that is no longer running (a stopped VPN or debugging tool often leaves one behind). Turn the proxy off in Windows Settings > Network &
  internet > Proxy, or tell ARES to ignore it: `setx ARES_NO_PROXY 1`, then open a new terminal and restart ARES.
* **Only the Met Service alert feed fails:** that site is down or blocking your network. ARES keeps working and never treats a failed alert
  feed as "no alerts". Compare by opening https://alert.metservice.gov.jm in a browser.
* **Certificate errors:** antivirus "HTTPS scanning" or a school or work network inspecting traffic. Try another network.

A failed fetch is retried after a minute (a good result is kept for 15 minutes), so ARES recovers by itself once the connection is fixed.
