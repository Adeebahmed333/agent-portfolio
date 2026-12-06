---
id: KB-DB-03
category: database
title: MySQL InnoDB deadlocks and killing a connection
source: https://dev.mysql.com/doc/refman/8.0/en/innodb-deadlocks.html
also: https://dev.mysql.com/doc/refman/8.0/en/kill.html
requires_any: [mysql]
keywords: [mysql, deadlock, innodb, kill, lock wait timeout]
steps:
  - "SHOW ENGINE INNODB STATUS to read the latest detected deadlock"
  - "Retry the transaction that InnoDB rolled back"
  - "With approval: KILL QUERY <id> to stop a statement, or KILL CONNECTION <id> to end the session"
---
InnoDB detects deadlocks and rolls back one transaction, and applications should be ready to retry. `KILL QUERY`
stops the running statement but keeps the connection. `KILL CONNECTION` closes it. Both affect another user's work and need approval.
