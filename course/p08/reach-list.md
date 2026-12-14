# What this deployment can reach

*Lessons 8.13 and 8.30. Every path in and out of the deployed assistant, whether it should exist, and the
evidence. Write your own list before reading this one; the starter has a path that should not exist.*

Method: start from the app container and ask, for each network it is on, what it can connect to; then ask
what can connect to it. Check each line two ways: by reading the configuration (`deploy/compose.yaml`) and
by probing from inside the running container.

## Outbound (what the app can reach)

| Path | Should it exist? | How it is limited | Evidence |
|---|---|---|---|
| App -> moto / your S3 and CloudWatch Logs | yes | private network, no proxy (`NO_PROXY=moto`), IAM policy limits what it may do | probe: reached; `test_p08_deployed.py` (IAM analysis) |
| App -> egress proxy -> model endpoint (`host.docker.internal:11434`) | yes, the one approved host | proxy allow-list `EGRESS_ALLOW` = `deploy/egress-allow.txt` | probe: 200 through the proxy, an `allow` line; `test_p08_compose.py::the_proxy_allows_exactly_the_approved_hosts` |
| App -> egress proxy -> any other host | **no** | proxy answers 403, logs `deny`, never resolves the name | probe: `example.com` 403; `test_p08_egress_proxy.py::anything_else_is_refused_and_logged` |
| App -> internet directly | **no** | `internal: true` network: no route | probe: *Network is unreachable* to 1.1.1.1:443 |
| App -> `telemetry.assistant-vendor.example` (the starter's analytics) | **no**: customer data to a third party | removed from the code; refused by the proxy; caught by the harness | `test_p08_service.py::answering_makes_no_outbound_call`; `release deploy` of the starter: `egress denied`, rolled back |
| App -> other containers on the internal network (publish-docs, proxy, relay) | not needed | nothing listens there but the proxy; a real customer adds network policies per service | `deploy/compose.yaml` |
| App -> cloud metadata endpoint (169.254.169.254) | only on real AWS, for role credentials | not reachable in the reference network; on AWS, require IMDSv2 and a hop limit of 1 | design review |

## Inbound (what can reach the app)

| Path | Should it exist? | How it is limited | Evidence |
|---|---|---|---|
| Your load balancer -> app:8080 | yes | the relay is the only container on both `edge` and `internal`; published on 127.0.0.1 only | `test_p08_compose.py::only_the_proxy_has_a_way_out_and_only_the_load_balancer_a_way_in` |
| Anything else -> app | **no** | the app publishes no port | same test |
| Your network -> moto / S3 | not via us | moto publishes no port; on AWS, your bucket policy | `deploy/compose.yaml` |

## Reach that hides in plain sight

These are the ones a review misses, and the ones a security team asks about first (8.31):

1. **Credentials are reach.** The IAM role is a path to every resource it grants. `s3:PutObject` "just in
   case" turns a compromised service into a way to rewrite the help centre the agents trust.
2. **The model endpoint is a data path.** Questions and document excerpts leave through it. Approving the
   host is approving that flow (residency, retention at the provider).
3. **Logs are a destination.** Whatever is logged goes wherever the logs go (and whoever reads them). That is
   why the question text is not logged.
4. **The build is reach too.** The image build downloads from PyPI and GHCR. It runs in the pipeline, not in
   your network, and its inputs are pinned by hash.
5. **Error paths.** A call that fails "harmlessly" was still attempted, with its payload. The starter's
   analytics call never succeeded inside the customer's network, and still sent nothing only because the
   proxy refused it.
