---
title: Recovering access after an MFA lockout
category: login_issue
tags: [mfa, lockout, authenticator, recovery codes, login]
summary: How to get back into an account after failed MFA attempts or a lost phone.
---

## Why accounts lock

An account locks for 30 minutes after five failed MFA codes. The lock ends by itself. More attempts while
it is locked do not extend it.

## If you have your recovery codes

1. Wait for the lock to end.
2. Choose **Use a recovery code** on the MFA screen. Each code works once.
3. Open **Profile > Security** and enrol your new phone.

## If you do not have your recovery codes

Ask a workspace admin to open **Admin > Members**, select your name and choose **Reset MFA**. You enrol a
new device the next time you sign in.

If you are the only admin, support must verify your identity before MFA can be reset. Support will never ask
for your password or an MFA code.

## After a phone change

Authenticator codes do not move to a new phone by themselves. Enrol the new phone before you erase the old
one, and save a new set of recovery codes.
