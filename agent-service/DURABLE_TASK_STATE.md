# Durable Agent task state

The Agent Service can optionally persist per-user task events, conversation history, and browser preferences in the existing Redis service.

## Privacy and opt-in

- Persistence is **disabled by default** with `AGENT_PERSIST_TASK_DATA=false`.
- Enable it only after the account owner has approved storage of task text, tool results, conversation history, and browser preferences.
- When enabled, Redis keys are scoped by a SHA-256 digest of the Keycloak subject; raw subject identifiers are not used in key names.
- Stored records expire after seven days.
- Screenshot image bytes are never written to Redis. Screenshots remain available only in the live Agent process/session.
- Do not store passwords, one-time codes, payment card data, or other secrets in task prompts or web pages. Browser typing protections remain in force.

## Reconnect and restart behavior

- A reconnect in the same process replays the in-memory event stream.
- With persistence enabled, a reconnect after a process restart can restore the bounded event history, recent conversation, and browser preferences.
- If a task was marked running when the process stopped, the restored task is marked **interrupted** and the UI receives an explanation. The Agent does not automatically repeat browser clicks, form submissions, or other side effects.
- This is event/history recovery, not durable execution resumption. A user must review the saved progress and explicitly start a new task if needed.

## Storage and reliability

- The deployment points to the existing Redis service at `redis.shopno-data.svc.cluster.local:6379/5`.
- The Agent NetworkPolicy grants egress only to the Redis service pod on TCP 6379.
- Redis uses the existing persistent-volume deployment. Redis snapshot and recovery settings govern the final crash-durability window; this implementation does not claim zero-loss durability.
- If Redis is unavailable, the live task continues in memory and the UI reports that durable persistence is unavailable. It does not silently claim the task is durably saved.

## Enabling after approval

Set `AGENT_PERSIST_TASK_DATA=true` in the Agent Service deployment and apply the reviewed GitOps change. Do not enable it merely by merging this code: the checked-in deployment intentionally leaves it off.
