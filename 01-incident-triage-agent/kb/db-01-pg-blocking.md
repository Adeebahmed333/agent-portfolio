---
id: KB-DB-01
category: database
title: PostgreSQL blocking session or long lock wait
source: https://www.postgresql.org/docs/current/functions-admin.html
also: https://www.postgresql.org/docs/current/monitoring-stats.html, https://www.postgresql.org/docs/current/functions-info.html
excludes: [mysql]
keywords: [blocking, lock wait, locks, idle-in-transaction, session, waiting, pg-]
steps:
  - "List sessions and their state from pg_stat_activity (look for 'idle in transaction')"
  - "Find who blocks whom: SELECT pid, pg_blocking_pids(pid) FROM pg_stat_activity WHERE wait_event_type = 'Lock'"
  - "Contact the blocking session's owner if known"
  - "With approval: pg_cancel_backend(pid) to cancel its query, or pg_terminate_backend(pid) to end the session"
---
`pg_stat_activity` shows one row per backend with its state and current query. `pg_blocking_pids(pid)` returns the
backends blocking a given one. `pg_cancel_backend` cancels the current query, and `pg_terminate_backend` ends the
whole session and rolls back its open transaction. Terminating someone else's session is high risk and needs approval.
