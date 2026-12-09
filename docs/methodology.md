# Methodology

## Model and prompt matrix

Run each base and fine-tuned arm on the same ordered ticket set under both
prompt profiles. Bare includes the task, workspace and output/interaction
contract. Reference adds a fixed language reference and few-shots from
independent domains. Keep tool visibility, completion cap and task inputs
constant across the two profiles. The reference profile measures the
combined effect of reference and examples.

Each track starts fresh. One-shot gives the model one request. Worker gives
it five model requests and an isolated logical workspace. It can write
permitted files, check, run workspace scenarios, and submit. The grader
starts an isolated ScenarioCli process for each check; this preview does
not measure persistent daemon performance. Verification workers may inspect
and request checks, then submit a verdict. One-shot verification is blind.
Worker and one-shot results are separate measurements.

## Executable scoring

Implementation and repair pass when Vernac checks the final model and
every required acceptance scenario passes. Protected scenarios are added
only during grading; the candidate cannot replace them through the write
protocol. Verification passes when the binary verdict matches the
validated fixture. Report scores by track, profile, task type and skill.
Inspect verification by true class as well, particularly on small sets.

Host errors, endpoint failures and grader failures are distinct from
model failures. Missing work, forbidden paths, invalid response JSON and
exhausted worker budgets are model failures. A cohort with missing or
infrastructure-error tickets cannot be ranked. Inspect raw traces before
interpreting deltas.

## Reproducibility

Use the same protocol version and hash, reference and few-shot content,
ordered suite and manifest hash, harness source, grader image ID and
recorded runtime settings. Comparisons across GPU hardware can use the
same behavioral protocol. A change in model precision, quantization,
serving implementation or chat template can affect output and belongs
in the result metadata. Report time separately with the GPU, backend,
concurrency and host context. The preview runs serially with one
repetition, temperature zero and a submitted seed. Endpoints may vary
even with these settings. Replicate small deltas, and use matched
comparisons when attributing a change to fine-tuning.

A strong bare result on held-back tasks demonstrates less dependence on
prompt guidance. It cannot establish the contents of a model's training
data. Keep open-book gain and fine-tuning gain separate.

## Suite lifecycle

The public preview is frozen practice material. Private evaluation
versions live outside this repository during their active lifetime.
Publish the protocol, suite digest, category counts and aggregate
results. Keep ticket prompts, candidate transcripts and private scoring
fixtures restricted until retirement. The endpoint necessarily sees the
task input, so document and control its retention policy before using
private sets.

Before freezing a version, validate its implementations, reproduce each
repair failure, balance verification labels by skill where possible, and
test that protected scenarios reject relevant faulty solutions. Use
domains and solution shapes independent of the training corpus and public
few-shots. Assign an immutable version and store its ordered file hashes.
After the scoring window closes, release the version for reproducibility
and use a fresh held-back version for future headline scores.
