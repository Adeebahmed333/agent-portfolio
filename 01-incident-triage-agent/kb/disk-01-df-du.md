---
id: KB-DISK-01
category: disk
title: Filesystem nearly full - find what is using it
source: https://man7.org/linux/man-pages/man1/df.1.html
also: https://man7.org/linux/man-pages/man1/du.1.html
keywords: [filesystem, disk, almost full, "% used", out of space, low disk]
steps:
  - "Confirm usage per filesystem: df -h"
  - "Find the largest directories on the full mount: du -xh --max-depth=2 /<mount> | sort -h | tail"
  - "Purge or compress rotated logs first (see KB-DISK-02)"
  - "If usage stays above 90%, extend the volume (see KB-DISK-03) - needs approval"
---
`df` reports used and available space per mounted filesystem. `du` totals space per directory, and `-x` keeps it on
one filesystem, which shows what is filling the mount. Freeing space is cheaper and safer than extending storage.
