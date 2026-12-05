# Render API behind the existing Cloudflare Tunnel

## Intended request path

The public browser/API origin remains `https://api.shopnoltd.dpdns.org`.
The Cloudflare Tunnel ingress rule forwards only that hostname to the existing Render API service:

`api.shopnoltd.dpdns.org` → Cloudflare Tunnel → `https://shopnoltd.onrender.com`

The rule sets both the upstream HTTP Host header and TLS SNI to `shopnoltd.onrender.com`. This is required because the public hostname is not the Render service hostname. Other Shopnoltd hostnames continue to use the existing in-cluster ingress-nginx origin.

## Preconditions and limitations

- The existing tunnel connector and its credential Secret must be healthy. A Cloudflare 1033 response means the tunnel has no healthy connector; changing this ingress rule alone cannot repair a stopped connector.
- Keep the existing DNS record for `api.shopnoltd.dpdns.org` pointed at the existing tunnel. Do not create a second conflicting DNS record.
- The Render origin must continue to pass `GET https://shopnoltd.onrender.com/health` with HTTP 200.
- The API application must allow the existing website origin in its CORS policy.
- Do not put Render API keys, Cloudflare tokens, tunnel credentials, Kubernetes Secrets, or database credentials in Git.
- This change does not move databases, queues, identity, device control, or other stateful workloads to Render.

## Verification after the GitOps change is applied

Run from an authorized operator machine:

```bash
set -eu
curl --fail --silent --show-error https://shopnoltd.onrender.com/health
curl --fail --silent --show-error https://api.shopnoltd.dpdns.org/health
```

The first request validates the Render origin. The second validates DNS, a healthy tunnel connector, the matching hostname rule, TLS SNI/Host forwarding, and the Render API response end-to-end.

If the Render origin passes but the public hostname returns Cloudflare 1033, inspect the existing tunnel connector Deployment/pod, credential Secret reference (never print its value), and recent connector logs. Do not delete/recreate the tunnel or rotate its credentials as a first response.

If the public hostname reaches Render but returns an HTTP application error, inspect Render application logs and CORS/application configuration; do not change DNS to mask an application failure.

## Rollback

Revert the API hostname rule in `k8s/ingress/cloudflared/configmap.yaml` to the prior in-cluster ingress-nginx service:

```yaml
      - hostname: api.shopnoltd.dpdns.org
        service: https://ingress-nginx-controller.ingress-nginx.svc.cluster.local:443
```

Then use the normal reviewed GitOps deployment process and verify the previous origin. Do not apply manifests manually during an active Argo CD operation.

## Scope

This is an API-origin routing change only. It does not claim that the production cluster has been migrated or that Cloudflare Tunnel is currently healthy. Preserve all existing PVCs, database contents, Secrets, and production service records.
