---
id: KB-DISK-03
category: disk
title: Extend a logical volume and its filesystem
source: https://man7.org/linux/man-pages/man8/lvextend.8.html
keywords: [extend, volume, critical, "97%", out of space]
steps:
  - "Check free extents in the volume group (vgs)"
  - "Extend the volume and grow the filesystem in one step: lvextend -r -L +<size> <vg>/<lv>"
  - "Confirm with df -h"
---
`lvextend` adds space to an LVM logical volume, and `-r/--resizefs` grows the filesystem on it in the same command.
This changes storage on a running host and usually cannot be undone without downtime, so it is high risk and needs approval.
