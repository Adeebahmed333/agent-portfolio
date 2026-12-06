---
id: KB-APP-02
category: application
title: "Process limits: too many open files"
source: https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html
keywords: [too many open files, worker, exiting, outofmemoryerror, segmentation fault, limit]
steps:
  - "Confirm the error in the unit's logs (journalctl -u <service>)"
  - "Check the unit's resource limits (LimitNOFILE= and related settings)"
  - "Raise the limit in a drop-in override if it is too low, then restart the service"
---
systemd sets per-service resource limits with directives such as `LimitNOFILE=` (open file descriptors).
A service that hits its limit fails with "too many open files". The fix is to raise the limit in a drop-in
override and restart the unit, or to find the descriptor leak. The restart needs approval.
