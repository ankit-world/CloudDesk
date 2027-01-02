---
title: Fixing SSO login problems
category: login_issue
tags: [sso, saml, login, identity provider]
summary: What to check when single sign-on fails for one person or a whole team.
---

## When the whole team cannot sign in

Check the CloudDesk status page first. If there is an active authentication incident, wait for the fix;
changing your SSO settings during an incident can make recovery slower.

If there is no incident, the usual cause is an expired or rotated certificate at your identity provider.

1. Open **Admin > Security > SSO** and compare the certificate expiry date with your identity provider.
2. Upload the new certificate if it has changed.
3. Use **Test connection** before asking the team to sign in again.

## Error SSO-502

SSO-502 means CloudDesk could not validate the response from the identity provider. The cause is a
certificate mismatch or an authentication incident.

## When one person cannot sign in

Confirm that the person is assigned to the CloudDesk app in your identity provider and that their email
address there matches their CloudDesk email exactly.

## Signing in without SSO

Workspace admins can always sign in with email, password and MFA. Use this to reach the SSO settings when
SSO is unavailable.
