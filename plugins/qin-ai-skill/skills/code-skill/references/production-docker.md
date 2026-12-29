# Production Docker with maximum optimization

Use this profile when both production use and maximum optimization are requested, including equivalent wording in the user's language. A production deployment alone, a prototype or a routine Docker fix follows the project's normal stack. An explicit language, compatibility constraint or deployment boundary takes precedence.

## One service at a time

1. Order services by migration risk, starting with the simplest. Locate the maintained source, deployed image digest, launcher and recovery configuration. Identify third-party engines, clients, sidecars, certificates, writable paths and persistent state. Capture the current behavior and measure the original before replacing it.
2. Implement owned business logic in release-mode C++. Python may drive tests, fixtures and measurements. Prefer supported native library APIs. Retain specialized engines with their existing security and protocol checks. Use a bounded subprocess or local API when a native binding would break compatibility. Include all required runtimes and child processes in measurements. Describe any retained production Python explicitly.
3. Preserve inputs, outputs, exit codes, signals, scheduled work, health checks, timeouts, identity, permissions, TLS, data formats, retries and recovery. Test normal and invalid inputs, restart, cancellation and the service's meaningful failure paths. Use isolated fixtures for writes and external calls. Keep the original image and launch settings available for rollback.
4. Build only the required runtime. Use [the multi-stage Dockerfile](../assets/docker/Dockerfile) for a self-contained static program with a single main.cpp. Supply a pinned builder reference through BUILD_IMAGE. For dynamic dependencies use the smallest compatible runtime stage, retaining its loader, libraries, CA trust, time zone data and any required tools. Keep compilers, test dependencies, secrets, caches and build context debris out of the final layer. Use an exec entry point and preserve the service UID, capabilities, mounts and resource limits. Check native target architecture and run the final image.
5. Compare both versions on the same host with equivalent limits, input, concurrency, warm-up and sample counts. Verify output equivalence first. Record image bytes, idle working set, loaded peak, and task duration or latency and throughput. Distinguish cold start from steady state. Use the same cgroup metric and sampling interval, including child processes. Explain noise, cache effects, regressions and unavailable measurements. Never claim a speedup from image size.
6. Report each comparison before moving on. Switch only within the authorized destination after parity and performance review. Verify the live digest, health, client behavior and next-start configuration. Roll back on failure. Keep the original active if evidence is incomplete. Remove test containers and temporary material without touching active or shared resources.

## Example build and comparison

Use a minimal context containing the Dockerfile and main.cpp. Set BUILDER to a reviewed Alpine image pinned by digest with access to its matching package repository. Set CANDIDATE to a unique local tag.

```sh
docker build --build-arg BUILD_IMAGE="$BUILDER" --tag "$CANDIDATE" .
docker image inspect --format '{{.Id}} {{.Size}}' "$CANDIDATE"
```

| Service and workload | Original | C++ | Change |
| --- | ---: | ---: | ---: |
| Image bytes | | | |
| Idle / peak MiB | | | |
| Median / p95 ms or jobs/s | | | |
| Equivalent results and recovery | | | |

Include the measured operation, sample count, limits, retained dependencies and deployment or rollback state alongside each table.
