---
id: KB-JOB-02
category: job_failure
title: Failed scheduled job (systemd timer)
source: https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html
keywords: [scheduled, job, runtime limit, killed, failed, timer]
steps:
  - "List timers and their last run: systemctl list-timers"
  - "Read the logs of the service the timer activates: journalctl -u <job>.service"
  - "If the job was killed for exceeding its runtime, check whether the input volume grew"
  - "Rerun once: systemctl start <job>.service"
---
A `.timer` unit activates a matching `.service` unit on a schedule (`OnCalendar=`, `OnBootSec=` and others).
The service holds the job, so its logs and exit status explain the failure, and starting the service by hand
reruns the job once.
