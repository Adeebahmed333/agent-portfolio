---
id: KB-JOB-01
category: job_failure
title: Failed cron job
source: https://man7.org/linux/man-pages/man5/crontab.5.html
keywords: [cron, job, exited with code, nightly, did not complete, input file]
steps:
  - "Find the job's crontab entry and the command it runs"
  - "Read the job's output (cron mails it to MAILTO) or its log file"
  - "Confirm the inputs it needs are present"
  - "Rerun the command once by hand, as the same user, and check the exit code"
---
Each crontab line gives a schedule and a command. cron mails any output from the command to the address in
`MAILTO`, so that mail (or the job's own log) usually holds the failure. If the cause was transient, such as a
missing input file that has since arrived, rerunning the job is low risk.
