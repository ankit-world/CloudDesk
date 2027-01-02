---
title: API rate limits and 429 errors
category: api_failure
tags: [api, rate limit, 429, retry, sync]
summary: Request limits for each plan and how to handle 429 Too Many Requests.
---

## Limits by plan

| Plan | Requests per minute |
|---|---|
| Free | 60 |
| Pro | 300 |
| Business | 1,000 |
| Enterprise | 5,000 |

The limit is shared by all API keys in a workspace.

## What a 429 response means

`429 Too Many Requests` means the workspace passed its limit for the current minute. The `Retry-After`
header gives the number of seconds to wait.

## Fixing a sync job that hits the limit

1. Wait for the time in `Retry-After` before sending the request again.
2. Increase the wait after each repeated failure and add a small random delay.
3. Spread the work out so that it stays below the limit for your plan.
4. Use the list endpoints with `limit=200` instead of requesting records one at a time.
5. Request only records changed since the last sync with `updated_since`.

## Raising the limit

A higher limit comes with a higher plan. Limits cannot be raised for a single job.
