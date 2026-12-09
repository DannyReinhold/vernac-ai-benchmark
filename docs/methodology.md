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

## Public version 1

All v1 prompts, starting files, protected grading scenarios, reference
answers and rubric anchors are published together. “Protected” means that
candidate edits cannot replace the grader's copy. In a normal run the
harness still withholds grading files from request payloads. Treat this
version as a reproducible public baseline. A public score does not
establish generalization to unseen tickets.

| Section | Current v1 scope | Extension areas |
|---|---|---|
| Vernac Technology | Syntax, diagnosis and repair. Controlled worker actions exercise writing and compiler feedback on the same fixtures. | Dedicated tool workflow tasks and deeper recovery cases. |
| DDD Modeling | Multi-file implementations with prescribed boundaries and cross-namespace imports | Explicit module descriptors, existing-project extensions and broader domain models. |
| DDD Architecture | A greenfield pilot and a brownfield compatibility pilot | Larger boundary decisions, integration contracts and independent reviewer calibration. |

Each architecture pilot includes two distinct executable reference
layouts and explicit 0–2 anchors for ubiquitous language, boundaries and
trade-offs. The evaluator checks the functional contract and captures the
decision note. Human reviewers record qualitative ratings separately.
The preview has no combined architecture grade and does not rank one
valid layout as canonical. Compare reviewers' independent assessments
before drawing conclusions from the rubric. A failure of required
behavior remains visible regardless of qualitative ratings.

Future versions can hold the scored tasks back during a measurement
window. Implementation of that policy is deferred until the public
protocol has been exercised and calibrated.
