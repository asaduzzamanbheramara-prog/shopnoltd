# Durable Agent task state

The Agent Service persists bounded per-user task events, recent conversation history, and browser preferences in the existing Redis service when its deployment opt-in is enabled.

## Privacy and account-owner approval

- The application code defaults to **disabled** when `AGENT_PERSIST_TASK_DATA` is unset or false.
- The checked-in Agent Service deployment explicitly sets `AGENT_PERSIST_TASK_DATA=true`. This is an intentional deployment opt-in, approved by the account owner for task text, tool results, conversation history, and browser preferences to be stored in the existing Redis database for up to seven days.
- Redis keys are scoped by a SHA-256 digest of the Keycloak subject; raw subject identifiers are not used in key names.
- Task event lists, task metadata, conversation history, and browser preferences use a seven-day expiration. Event history is bounded to 2,000 events and conversation history to the most recent 40 entries.
- Screenshot image bytes are never written to Redis. Screenshots remain available only in the live Agent process/session.
- Do not store passwords, one-time codes, payment card data, or other secrets in task prompts or web pages. Browser typing protections remain in force.

## Reconnect and restart behavior

- A reconnect in the same process replays the in-memory event stream.
- With persistence enabled, a reconnect after a process restart can restore the bounded event history, recent conversation, and browser preferences.
- Conversation history is checkpointed to Redis after each user message, assistant response, and tool result (not only when a task finishes). This preserves the latest completed interaction steps if the Agent process stops mid-task; the existing 40-message bound and seven-day TTL still apply.
- If a task was marked running when the process stopped, the restored task is marked **interrupted** and the UI receives an explanation. The Agent does not automatically repeat browser clicks, form submissions, or other side effects.
- This is event/history recovery, not durable execution resumption. A user must review the saved progress and explicitly start a new task if needed.

## Storage and reliability

- The deployment points to the existing Redis service at `redis.shopno-data.svc.cluster.local:6379/5`.
- The Agent NetworkPolicy grants egress only to the Redis service pod on TCP 6379.
- Redis uses the existing persistent-volume deployment. Redis snapshot and recovery settings govern the final crash-durability window; this implementation does not claim zero-loss durability.
- If Redis is unavailable, the live task continues in memory and the UI reports that durable persistence is unavailable. It does not silently claim the task is durably saved.

## Changing the opt-in

Changing `AGENT_PERSIST_TASK_DATA` requires an explicit account-owner decision and a reviewed GitOps change. Setting it to false stops new durable writes but does not itself delete records already in Redis; those records expire under their existing seven-day TTL. Do not manually delete Redis data as part of a routine configuration change.
