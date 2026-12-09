# Running and publishing evaluations

1. **Freeze the cohort.** Select an immutable suite manifest and the exact
   benchmark commit. Use the same config wherever serving permits.
   The two arms of a fine-tuning comparison must have the same base
   revision and declared serving options, with the adapter as the planned
   difference. Record server flags and the exact deployment separately.
2. **Prepare the grader.** Build from vetted Vernac 1.0.0 JARs and a
   pinned JDK 25 image digest with `--build-arg JDK_IMAGE=...`. Archive the
   resolved grader image so runners can use the same image ID. Run the
   reference self-test before spending on GPU inference. Grade live output
   on a disposable Linux Docker host with the benchmark's read-only,
   network-disabled container. Do not mount credentials into the grader.
3. **Run.** Let each model endpoint settle before the run. Use `./run` and
   keep the resulting directory. For an explicit config or output location,
   use `./run --config path/to/config.json --out runs/experiment`.
4. **Review.** Compare complete cohorts only. `run.json` records the
   protocol and suite hashes, prompt context, harness, image, model
   revisions and serving provenance. `results.jsonl` contains an entry
   per ticket/profile/track/model with prompts, raw model calls, feedback,
   verdict or execution evidence and timing. `summary.json` breaks counts
   down by task type and skill. A nonzero exit indicates setup or
   infrastructure failure. Model failures are valid benchmark results.
5. **Publish.** Keep paid run artifacts and exact serving launch commands
   with the experiment. Record model cost and actual GPU billing
   separately where available. Review public material for secrets and
   held-back task content. Compare compatible artifacts with
   `python3 -m benchmark.compare runs/older runs/newer`. List
   leaderboard summaries in `site/results.json` after review, using the
   documented schema in [the website](../site/results.schema.json).
   Raw private runs must stay outside the deployed `site/` directory.

When Azure-style or other provider-specific routes cannot accept the
frozen request fields, use a conforming endpoint or document that run
under a different protocol. Do not change defaults mid-cohort. Serving
metadata is operator-attested and the runner records the model field and
fingerprint emitted by the endpoint when available.

## Task files

The manifest lists ordered `{file, sha256}` entries inside one suite
directory. Each JSON ticket has `id`, `kind`, `skill`, `prompt`,
`start` (path-to-source mapping), `editable` (exact permitted paths),
`checks` (protected scenario sources), `scenarios` (fully qualified IDs)
and `reference` (a file patch or valid/invalid label for the smoke test).
Use a unique namespace per case. Author working, failing and repaired
variants independently and capture the actual compiler or test outcomes.

## Pages

Publish the `site/` directory using the included Actions workflow. On
GitHub select **Settings → Pages → Build and deployment → GitHub Actions**.
The repository owner can configure the custom domain and DNS when ready.

## Reviewing architecture

Each submitted architecture design records the functional outcome, source
files, decision note, rubric, candidate hash, and decision hash. Have two
reviewers assess it independently against the ticket anchors. In a JSON
array, each review identifies `model`, `track`, `profile`, `ticket`,
`reviewer`, `candidate_sha256`, and `decision_sha256`. The `ratings`
object contains `language`, `boundaries`, and `tradeoffs`. Each has an
integer `score` from 0 to 2 and a concrete `evidence` note identifying
the relevant source location or decision claim. Cite missing evidence
explicitly when applicable.

```sh
python3 -m benchmark.review runs/experiment/results.jsonl reviews.json
```

This checks the attachment to the exact candidate and preserves each
individual rating and selected anchor alongside the functional status.
Report reviewer disagreement and discuss it before aggregation. Public
v1 results must state that task sources and accepted examples are already
available.
