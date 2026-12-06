---
id: KB-NET-01
category: network
title: Packet loss, latency and VPN drops
source: https://man7.org/linux/man-pages/man8/ping.8.html
also: https://man7.org/linux/man-pages/man8/traceroute.8.html
keywords: [packet loss, latency, connectivity, vpn, traceroute, ping, firewall]
steps:
  - "Measure loss and round-trip time from the affected site: ping -c 100 <target>"
  - "Map the path and find the hop where latency jumps: traceroute <target>"
  - "Compare with an unaffected site to localise the fault"
  - "Escalate to the network team with the ping summary and traceroute attached"
---
`ping` ends with a summary of packets sent, received and lost, plus min/avg/max round-trip time. `traceroute` lists
each hop and its latency, which shows where along the path the delay or loss starts. The service desk collects this
evidence and escalates. It does not change routing or firewall rules itself.
