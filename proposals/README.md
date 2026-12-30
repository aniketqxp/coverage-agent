# JSON case proposals

`py -3.13 main.py --cases <file>` renders the cases into one pytest file and
runs it through the verifier on the toy module. No model or network call is made.

## Format

```json
{"schema_version": 1, "source": "agent-authored",
 "cases": [{"name": "a", "function": "shipping_cost", "args": [2], "expect": {"returns": 9}}]}
```

- `source`: `agent-authored` or `human-authored`. Self-declared, not verified.
- `function`: `shipping_cost(number, bool?)` or `discount_percent(number, bool)`.
- `expect`: `{"returns": number}` or `{"raises": "ValueError"}`.
- Limits: 4096 bytes, 1-10 cases, numbers within +/-1000000, no extra keys.

## Recorded runs (2026-12-29, Python 3.13)

Baseline: lines 7/17, branches 3/12.

| File | Result | Lines after | Branches after |
|---|---|---|---|
| `agent_cases.json` | accepted, exit 0 | 17/17 | 12/12 |
| `negative_wrong_expectation.json` | discarded (`assert 5 == 9`), exit 1 | 7/17 | 3/12 |
| `negative_extra_field.json` | rejected before execution, exit 2 | not run | not run |

`agent_cases.json` was written by a coding agent (Claude) and passed on its
first run. The same agent wrote the toy module and had its source, and the two
`negative_*` files are wrong on purpose. One 17-statement module says nothing
about generation accuracy in general. This is not a sandbox, and it cannot run
against a real repository.
