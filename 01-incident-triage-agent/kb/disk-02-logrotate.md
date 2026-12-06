---
id: KB-DISK-02
category: disk
title: Logs filling a disk - rotate and compress
source: https://man7.org/linux/man-pages/man8/logrotate.8.html
keywords: [logs, log archives, purged, application logs, growing]
steps:
  - "Check the logrotate rule for the application's logs"
  - "Run a rotation once: logrotate -f /etc/logrotate.d/<app>"
  - "Add or tighten rotate/compress/maxsize so the growth does not recur"
---
logrotate rotates, compresses and removes old log files according to per-application rules (for example `rotate`,
`compress`, `maxsize`). Logs that grow without a working rule are a common cause of full filesystems.
