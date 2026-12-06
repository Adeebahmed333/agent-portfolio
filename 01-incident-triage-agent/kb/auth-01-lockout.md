---
id: KB-AUTH-01
category: auth
title: Account locked after failed sign-ins
source: https://learn.microsoft.com/en-us/windows/security/threat-protection/security-policy-settings/account-lockout-threshold
keywords: [locked out, account locked, wrong password, sign in, access denied, lockout]
steps:
  - "Verify the user's identity through a second channel (e.g. their manager)"
  - "Check for signs of an attack (many failed attempts from unknown sources) before unlocking"
  - "Unlock the account or reset the password; require a change at next sign-in"
---
An account lockout threshold policy locks an account after a set number of failed sign-in attempts. It stays locked
until an administrator resets it or the lockout duration expires. Lockouts can also come from an attack, so check
the source of the failures before unlocking. A reset changes credentials, so it needs approval.
