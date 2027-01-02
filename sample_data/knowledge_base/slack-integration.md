---
title: Slack integration not posting
category: integration
tags: [slack, integration, notifications, webhook]
summary: How to fix Slack notifications that stopped arriving.
---

## Common causes

- A Slack admin changed the app approval settings and the CloudDesk app lost its permission.
- The channel was renamed, archived or made private.
- The person who connected Slack left the company.

The integration page can show **Connected** in all of these cases, because it only checks that a connection
exists.

## Fixing it

1. In Slack, confirm that the CloudDesk app is approved and is a member of the channel.
2. In CloudDesk, open **Admin > Integrations > Slack** and choose **Send test message**.
3. If the test fails, choose **Disconnect**, then **Connect**, and approve the requested permissions.
4. Select the channel again and save.

Notifications missed while Slack was disconnected are not sent later.
