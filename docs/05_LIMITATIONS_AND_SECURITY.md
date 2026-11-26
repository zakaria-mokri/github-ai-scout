# Known Limitations, Risk Register and Security Boundary

## Known engineering limitations

| Risk / constraint | Impact | Proposed owner/mitigation |
|---|---|---|
| No login/authentication | Anyone with network access could call APIs | Deployment team: restrict to localhost until auth, TLS and authorization added |
| In-process single-worker scheduler | Replicas may duplicate scans, process downtime stops work | Deployment team: one worker initially, or replace with distributed job scheduler |
| GitHub search coverage and rate limits | Matches can be missing even after 200 OK | Engineering: inspect partial flag, paging/caps; operator: monitor quotas |
| Max 30-day lookback | Long outages leave historical gaps | Operations: keep service running; engineer: plan backfill if required |
| AI-generated purpose score | Subjective model estimate; may hallucinate | Product/QA: treat as assistive advice, verify actual features |
| Metadata-only repo quality score | Score cannot establish security or code correctness | Product: label heuristic clearly; no security-audit claims |
| Telegram outbox at-least-once semantics | Duplicates possible around crashes | Operations: dedupe downstream if needed |
| Local SQLite | Limited concurrency and backup coordination | Operations: maintain consistent backups and recovery plan |
| No real-world prolonged failure test | Recovery is simulated/mocked rather than demonstrated | QA/operations: run fault-injection and soak tests |
| Docker Ollama differs from macOS Ollama | Separate model download/environment | Deployment team: size hardware and install model in target runtime |

## Security controls already present

- Repository URL parser accepts only `https://github.com/owner/repo` style values and client fetches fixed `api.github.com` endpoints.
- UI escapes dynamic content and restricts external repository links to GitHub patterns.
- LLM instructions treat README/description/paths as untrusted text and ask the model not to follow embedded instructions.
- Optional credentials are read from the environment, not embedded into the supplied code.
- Docker Compose binds the web service to `127.0.0.1:8000` in its host mapping.

## Security still required before any public deployment

- HTTPS/TLS, identity/authentication, authorization, CSRF/origin policy where relevant, request rate controls and input audits.
- Secret manager or environment-injection controls; avoid committing `.env`, database records, private tokens or model artifacts.
- Dependency/version scanning and operational observability.
- Resource limits for untrusted repository text and LLM costs/latency.
- Disclosure that AI assessments are not security audits.

## Licensing clarification

The uploaded source archive contains **no `LICENSE` file**. It is therefore not appropriate to assert that this ZIP itself grants MIT or other open-source redistribution permissions. The owner/legal team should decide the source license and confirm third-party dependency obligations **before public distribution**. The word 'license' in the repository-quality score refers to license metadata of repos being evaluated, not to the Scout app's own license.

## Scope boundary

The submitting engineer has completed implementation and development-stage checks. Cloud infrastructure, uptime guarantees, secure internet exposure, access control and production acceptance belong to the receiving deployment/operations team.
