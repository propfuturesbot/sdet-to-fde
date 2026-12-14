# Security questionnaire: Helios knowledge assistant

*Lessons 8.29 and 8.31. The questions a customer's security team asks first, each answered with evidence: a
file, a test or a command anyone can re-run. "Evidence" means it is checked, not that we say so. Paths are
relative to the repository root; tests are in `projects/p08-deploy/tests/` unless noted.*

## Identity and access

**1. What permissions does the service need in our AWS account?**
Read the document bucket and write its own log streams; nothing else. Policy:
`projects/p08-deploy/deploy/iam-policy.json` (`s3:ListBucket`, `s3:GetObject` on three prefixes,
`logs:CreateLogStream`, `logs:PutLogEvents`). Evidence: `test_p08_deployed.py::the_service_makes_exactly_the_aws_calls_its_policy_allows`
records every AWS call the running service makes and checks the policy grants all of them and nothing more.
Re-run by hand: `uv run python -m deploy_check permissions <rendered policy> projects/p08-deploy/deploy/app-actions.json`.

**2. Any wildcard actions or resources?**
None. `deploy_check permissions` fails on any `*` action or `*` resource;
`test_p08_aws.py::the_rendered_policy_names_no_wildcard_resource`.

**3. Can the service write to or delete documents?**
No. Publishing is a separate deployer step with the deployer's own credentials (`helios_deploy publish`);
`s3:PutObject` is not in the service's policy, and the analysis would flag it as extra.

**4. Does the container run as root?**
No: uid 10001, no shell, no home (`solution/Dockerfile`, `USER 10001`); read-only root filesystem, all
capabilities dropped, `no-new-privileges` (`deploy/compose.yaml`). Evidence:
`test_p08_image.py::the_image_runs_as_a_fixed_non_root_user`, `test_p08_compose.py::every_container_is_hardened`,
`deploy_check dockerfile` (flags `runs as root`).

## Secrets

**5. Are any secrets in the image?**
No. Evidence: `deploy_check dockerfile` (no secret-named `ARG`/`ENV`, no secret file copied) in
`test_p08_image.py::the_dockerfile_puts_no_secret_in_any_layer`; `deploy_check image` on the `docker save`
tarball scans the config, the build history and every layer, deleted files included
(`test_p08_image.py::the_built_image_holds_no_secret`, and the pipeline's "Scan" step).

**6. How do secrets reach the service?**
One secret, the model API key, mounted at run time as a file (`/run/secrets/llm_api_key`, Compose `secrets:`
or your orchestrator's equivalent). It is never an image layer, never a build argument, and not shown by
`docker inspect`. It is never logged: `test_p08_config.py::the_key_never_appears_in_a_repr`.

**7. How do you stop secrets being committed?**
gitleaks (MIT) scans the full git history on every push and fails the build (`.github/workflows/ci.yml`, job
`secrets`; narrow, documented allow-list in `.gitleaks.toml`). Our own scanner runs too
(`deploy_check secrets`), and `testkit/deploy_check/tests/test_deploy_check_secrets.py::this_repository_has_no_secrets`
fails the test suite on a leak.

## Network

**8. What can reach the service?**
Only your load balancer, on port 8080. In the reference environment the service sits on an `internal: true`
network with no published port; the only way in is the `ingress` relay, bound to 127.0.0.1.
Evidence: `test_p08_compose.py::only_the_proxy_has_a_way_out_and_only_the_load_balancer_a_way_in`.

**9. What can the service reach?**
Your private AWS endpoints, and through your egress proxy only the approved model endpoint
(`deploy/egress-allow.txt`). Full list with evidence: `course/p08/reach-list.md`.

**10. Does it call any public API, telemetry or analytics?**
No. Evidence at three levels: the socket guard in tests refuses and records any connection to a host off
the allow-list (`test_p08_service.py::answering_makes_no_outbound_call`,
`test_p08_deployed.py::start_up_and_answering_reach_no_host_outside_the_allow_list`); after every deploy
the harness fails on any `deny` in the proxy log; all tests run in CI with outbound network blocked
(pytest-socket, `.github/workflows/ci.yml`). This was a real finding: a "usage analytics" call was caught by
these checks and removed before release (see `course/p08/instructor-notes.md`).

**11. What if your proxy is bypassed?**
It cannot be from the reference network: `internal: true` has no route out. Probed from inside the
container: a direct connection to a public IP fails with *Network is unreachable*.

## Data

**12. What data leaves our network?**
The question and the retrieved document excerpts, to the model endpoint you approve. With a model in your
account (Bedrock, a self-hosted endpoint) or a private endpoint, nothing leaves. Lessons 8.16-8.19.

**13. What do you log, and where?**
In your CloudWatch Logs group: role, question length, refused or not, cited document slugs, latency. Never
the question or answer text. Evidence: `test_p08_service.py::an_answer_has_citations_and_the_log_event_has_no_question_text`,
`test_p08_deployed.py::the_answer_is_logged_to_cloudwatch_without_the_question`.

**14. Data residency?**
Documents and logs stay in the bucket and log group you choose, in your region (`AWS_REGION`). The service
keeps nothing else, and its in-memory index is rebuilt from your bucket at each start.

**15. Is personal data in the documents?**
The help centre is public product documentation plus two internal articles for agents. Internal articles
are never retrieved for the `customer` role (project 6, permission filtering before retrieval).

## Supply chain and change

**16. How are dependencies controlled?**
Pinned with SHA-256 hashes (`projects/p08-deploy/requirements.txt`) and installed with `--require-hashes`:
a changed package on the index fails the build. Only permissively licensed dependencies
(`docs/REUSE.md`). Vulnerability scan: Trivy on every pipeline build (advisory).

**17. How is a change deployed, and who can do it?**
`.github/workflows/p08-deploy.yml` runs only when started by a person (`workflow_dispatch`), with
`contents: read` and, for the push job, `packages: write`; no other secret. Evidence: `test_p08_workflow.py`.

**18. How fast can you roll back?**
One command, seconds: `python -m helios_deploy release rollback`. A deploy that fails verification rolls
back by itself. Evidence: `test_p08_release.py` (logic), and the run recorded in the deployment note.

**19. How do you know a deploy worked?**
Three smoke checks (alive with the right version, ready, a real cited answer) and the egress check, after
every deploy (`deploy_check smoke`, `harness_verifier` in `release.py`).

## Questions we answer "not yet"

- **Penetration test:** none performed. The proxy, the relay and the service are small enough to review by
  hand (about 300 lines).
- **TLS inside the network:** the reference relay forwards plain TCP; TLS terminates at your load balancer.
- **SBOM:** not published yet; `requirements.txt` is the full pinned list of Python dependencies.
