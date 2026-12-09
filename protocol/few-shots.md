# Format examples

These are independent demonstration domains. Use the actual ticket's
namespace, paths and behavioral requirements in your response.

**Implementation input** — Create `demo.tiles` with a value object `Side(int cm)`.
Reject zero and negative lengths with `NonPositiveSide`.

**Implementation output**

```json
{"files":{"src/main/vernac/demo/tiles/model.vernac":"namespace demo.tiles;\nvalue Side(int cm) validates {\n    require (self cm > 0) else NonPositiveSide.\n};\n"}}
```

**Repair input** — The supplied declaration is
`value ShelfDepth(int cm) validates { require (self cm > 0) else NonPositiveDepth; };`
in `demo.shelves`. Repair the terminator in the guard.

**Repair output**

```json
{"files":{"src/main/vernac/demo/shelves/model.vernac":"namespace demo.shelves;\nvalue ShelfDepth(int cm) validates {\n    require (self cm > 0) else NonPositiveDepth.\n};\n"}}
```

**Verification input** — A workspace contains
`namespace demo.tags; value Tag(String text);` and no other declarations.
Assess whether the supplied Vernac model checks.

**Verification output**

```json
{"verdict":"valid"}
```

In a worker session, send the same file mapping inside
`{"action":"write","files":{...}}`, request `{"action":"check"}` if useful,
then `{"action":"submit"}` once the workspace is ready. Verification workers
submit `{"action":"submit","verdict":"valid"}` or the corresponding invalid
verdict. The harness returns observations between actions.
