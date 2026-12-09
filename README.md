# Vernac AI Benchmark

An execution-backed benchmark for Vernac implementation, repair, and
verification. The training corpus is maintained separately in
[vernac-corpus](https://github.com/DannyReinhold/vernac-corpus).

## Run the benchmark

Prerequisites are Python 3.11+, Docker, and the Vernac 1.0.0 ScenarioCli JARs
with their runtime dependencies. The endpoint can run on a different host
or GPU. No Python packages are needed.

1. Copy the vetted ScenarioCli runtime JARs into the ignored `grader-lib/`
   directory. Use the same JAR set and Linux JDK image on all grading hosts.
2. Build the grader and replay its reference answers.

   ```sh
   docker build -f Dockerfile.grader -t vernac-benchmark-grader:1.0.0 .
   ./run --self-test
   ```

3. Copy `benchmark.example.json` to `benchmark.local.json`. Set the served
   model IDs and immutable revision identifiers, record the serving stack,
   and export the endpoint URLs and any required API keys. Endpoint URLs
   are base URLs, normally ending in `/v1`.

   ```sh
   cp benchmark.example.json benchmark.local.json
   export BASE_ENDPOINT=http://localhost:8000/v1
   export FT_ENDPOINT=http://localhost:8001/v1
   ./run
   ```

Once configured, `./run` executes every case in the suite for each model,
prompt profile, and track. With no model config it runs the public v1 smoke
suite. Results go to a fresh directory under `runs/`. The schema is described
in [the runbook](docs/runbook.md). For trusted local fixture replay,
`VERNAC_TEST_CLASSPATH` and optional `VERNAC_JAVA` are available in smoke
mode. Live model output is always graded in Docker.

## Benchmark dimensions

- **Model arm** — original or fine-tuned, with exact base and adapter
  provenance.
- **Prompt profile** — bare or the frozen Vernac reference plus few-shots.
- **Track** — one-shot answer, a workspace worker with a fixed action
  budget, or a separately reported [native agent](docs/native-agents.md).
- **Section** — Vernac Technology, DDD Modeling, or DDD Architecture.
- **Task type** — implementation, repair, or verification. Architecture tasks also carry a qualitative rubric.

The [methodology](docs/methodology.md) defines comparisons and architecture
review. Version 1 is [entirely public](tasks/v1/), including the exact
scoring fixtures and reference answers. Its results describe performance
on this public version. Held-back versions may follow once the protocol
has been exercised.

## Website

The static site is under `site/` and can be previewed with
`python3 -m http.server --directory site 8080`. Set the repository's Pages
source to GitHub Actions to deploy the checked-in workflow. The site starts
with an empty results index. Model measurements can be published after review.
