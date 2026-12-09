# Native agent adapters

The controlled tracks drive an OpenAI-compatible endpoint. The native
track instead lets an agent operate through its own client. Use a small
operator-owned adapter around an installed OpenCode, Pi, Axiomant,
Codex, or another runner. Each client's unattended command line and
approval policy are deployment choices. This repository defines and
tests the adapter contract.

Copy an existing model entry in `benchmark.local.json`. Remove
`endpoint_env` and `key_env`. Add an `agent_argv` array with the absolute
path to your adapter and a nonempty `agent_revision` identifying the client
and adapter versions. Keep the model, variant, lineage and serving fields.
The harness supplies one extra argument, the path to `request.json`.
The process starts inside a fresh ticket workspace. The request contains:

- `messages` with the selected prompt profile.
- `workspace` and the exact `editable` paths.
- `ticket`, `kind`, `timeout_seconds` and the absolute `response` path.

The adapter should pass the messages to its agent, wait for the agent to
finish, and write its response at the declared path. The agent edits its
workspace normally. Use `{}` as the response for an ordinary code task,
`{"decision":"..."}` for architecture, or
`{"verdict":"valid"}` / `{"verdict":"invalid"}` for verification.
The evaluator extracts only changed editable Vernac files, builds a clean
grading workspace and applies the same checks as the controlled tracks.
Processes that exit nonzero are recorded as infrastructure failures.
A timed-out agent counts as a model failure under this protocol.

Run native agents on an isolated evaluation host with dedicated test
credentials and limits on tools, networking, billing and child processes.
The Docker grader isolates generated-code execution. The native adapter
itself is an operator-configured process with the host permissions granted
to it. Keep the public benchmark checkout and grading fixtures outside its
visible environment for the duration of a run. Under bare, disable
external documentation retrieval or explicitly report the departure
as a separate protocol configuration.

Record the agent revision, tool policy, prompts, model, approval mode and
budget. Native and controlled tracks are reported separately. An agent's
own tool actions are its deployment's responsibility to log. The harness
captures its submitted files, decision or verdict, and wall time.
