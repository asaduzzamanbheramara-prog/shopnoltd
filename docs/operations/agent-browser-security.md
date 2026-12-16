# Shopno Agent browser egress policy

The Agent browser uses a separate Playwright browser context for each authenticated user task. Browser navigation is approval-gated for open, click and type actions. The browser worker must also enforce network destination policy independently of the model and the initial URL.

## Public destination enforcement

- Only HTTP and HTTPS destinations are eligible for network navigation.
- URLs containing embedded usernames or passwords are rejected.
- Localhost, private/local hostnames and non-global IP addresses are rejected.
- Hostnames are resolved before navigation; if any returned address is non-global, the destination is rejected (fail closed on DNS errors).
- The same policy is applied to every browser request, including redirects, frames and subresources, not only the first URL supplied by the model.
- Non-HTTP browser-internal schemes such as `data:` and `blob:` are left to Chromium; they do not create a network destination.

This is defense in depth against browser-based access to private services and cloud metadata endpoints, but DNS validation and Chromium's subsequent connection are not atomically pinned; a DNS-rebinding time-of-check/time-of-use race is still possible. It is not a substitute for an infrastructure egress firewall: production deployments should deny RFC1918, loopback, link-local, IPv6 unique-local and cloud metadata ranges (including cloud metadata endpoints) at the pod/network layer.

## Execution boundary

`ENABLE_SHELL` remains false by default. Do not enable it in the shared Agent Service deployment. A production OS shell requires a separate per-user sandbox with resource limits, filesystem isolation, network policy, secret-free process environment, cancellation and audit logging. The browser worker and the outbound-only Shopnoltd Device Executor are separate capabilities.

## Verification

```sh
python -m pip install -r agent-service/requirements.txt
PYTHONPATH=agent-service LITELLM_MASTER_KEY=ci-only-not-a-real-key python -m unittest agent-service.tests.test_browser_network_policy -v
```
