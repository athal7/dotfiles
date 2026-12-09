---
name: code-review
description: Load when reviewing code or a pull request, posting review findings, or deciding an APPROVE or REQUEST_CHANGES verdict
license: MIT
---

- Keep findings unlabeled; prefix only nits with `nit:`.
- Anchor each finding to a diff line when possible; use a top-level review comment only when it cannot be anchored.
- ALWAYS post the review as `APPROVE` or `REQUEST_CHANGES`; NEVER post `gh pr review --comment` when the review has findings, because a comment review leaves the pull request in `REVIEW_REQUIRED` and a human has to re-read it to know a maintainer looked and found something.
- ALWAYS use `REQUEST_CHANGES` when any finding meets the target repo's blocking threshold and otherwise use `APPROVE`; ALWAYS list each finding that does not block as non-blocking.
- ALWAYS name each unreviewed part of a large change in the review body and still give a verdict; partial coverage is a caveat in the body, never a reason to withhold the verdict.
- For a dependency-update bot's PR (`renovate[bot]`, `dependabot[bot]`, and their org's equivalents), ALWAYS merge it after `APPROVE` with `gh pr merge <PR> --repo <owner/repo>` plus the repository's permitted method; the bot never merges its own PR, so an approval alone leaves it open.
- When such a PR fails its checks, ALWAYS diagnose and fix the failure on the PR branch, then push and re-check, instead of only reporting it; merge once the checks pass at the new head.

## Implicit state machines

When the diff touches retries, timers, queues, caches, locks, connection pools, or startup/shutdown ordering:

- Enumerate the state machines the code relies on but never declares: writer vs reader order, retry/backoff transitions, slot leases, cache invalidation, teardown.
- Write each as a small TLA+ model outside the repo and run the pinned checker: `npx everystate@0.4.6`. Treat a version bump as a reviewable change.
- A counterexample is a hypothesis, not a finding: check it against the code first. A model can encode intended behavior; only a code-grounded counterexample is a bug.
- When a fix lands, replay the counterexample's event order in a test.
