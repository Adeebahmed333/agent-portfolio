---
id: KB-DB-02
category: database
title: PostgreSQL deadlocks
source: https://www.postgresql.org/docs/current/explicit-locking.html
excludes: [mysql]
keywords: [deadlock, deadlocks, opposite order, same rows]
steps:
  - "Read the deadlock detail in the server log (both statements are logged)"
  - "Identify the two code paths that lock the same rows in different orders"
  - "Ask the owning team to acquire locks in a consistent order; retry the failed transaction"
---
PostgreSQL detects deadlocks and aborts one of the transactions involved, so a deadlock does not hang for ever. The
lasting fix is in the application: take locks in a consistent order. Killing sessions does not prevent recurrence.
