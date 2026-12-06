---
id: KB-AUTH-02
category: auth
title: "Password reset and MFA loops: verify identity first"
source: https://pages.nist.gov/800-63-3/sp800-63b.html
keywords: [password, pasword, expired, mfa, reset, sign-in loop]
steps:
  - "Verify the user's identity before changing any credential"
  - "For an MFA loop, check the enrolled authenticators; re-enrol only after verification"
  - "Reset the password and tell the user through a known channel that it changed"
---
NIST SP 800-63B covers authenticator lifecycle events: loss, theft, expiry and replacement. Its premise is that
replacing a credential needs the same identity assurance as issuing one, and that the account holder is told
about the change. (This revision is marked superseded by SP 800-63-4; the principle carries over.)
