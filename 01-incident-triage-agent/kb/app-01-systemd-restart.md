---
id: KB-APP-01
category: application
title: Service erroring or unresponsive (systemd)
source: https://www.freedesktop.org/software/systemd/man/latest/systemctl.html
also: https://www.freedesktop.org/software/systemd/man/latest/journalctl.html
keywords: [500, crash, crashes, unresponsive, health check, error page, restarts in a loop, deploy, not answering]
steps:
  - "Check the unit state: systemctl status <service>"
  - "Read recent logs for the unit: journalctl -u <service> --since '1 hour ago'"
  - "If the logs point to a bad deploy, roll back before restarting"
  - "Restart the unit: systemctl restart <service>, then confirm the health check passes"
---
`systemctl status` shows whether a unit is active, failed or restarting, with its most recent log lines.
`journalctl -u` filters the journal to one unit, so the error that preceded a crash can be read in context.
`systemctl restart` stops and starts the unit. A restart changes a running production service, so it needs approval.
