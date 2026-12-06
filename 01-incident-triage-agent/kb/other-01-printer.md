---
id: KB-OTHER-01
category: other
title: Printer offline or queue stuck (CUPS)
source: https://openprinting.github.io/cups/doc/admin.html
keywords: [printer, queue, print, offline]
steps:
  - "Check the printer is powered and reachable on the network"
  - "Re-enable the printer and accept jobs: lpadmin -p <printer> -E"
  - "If local IT already owns it, link the ticket and close as a duplicate"
---
In CUPS, `lpadmin -p <printer> -E` enables a printer and makes it accept new jobs. Printer queues are usually handled
by local IT, so the helpdesk routes or links the ticket and takes no remote action.
