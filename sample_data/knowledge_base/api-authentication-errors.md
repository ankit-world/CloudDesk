---
title: API authentication errors (401 and 403)
category: api_failure
tags: [api, api key, 401, 403, authentication]
summary: How to fix API calls that are rejected with 401 or 403.
---

## 401 Unauthorized

The API key is missing, mistyped, expired or revoked.

1. Check that the request sends `Authorization: Bearer <key>`.
2. Open **Admin > API** and confirm that the key is active.
3. Create a new key if the old one expired, and update every integration that uses it.

## 403 Forbidden

The key is valid but does not have the scope for the request. Edit the key's scopes in **Admin > API**.

## Keeping keys safe

Keys are shown once, when they are created. Never send a key to support or put it in a shared document. If
a key was exposed, revoke it immediately.
