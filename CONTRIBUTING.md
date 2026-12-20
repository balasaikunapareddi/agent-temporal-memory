# Contributing

Run the tests before and after your change:

```bash
python3 -m unittest discover -s tests -v
python3 examples/demo.py
```

Keep the deciding core deterministic: resolution rules live in
`store.py`, the system prompt in `prompts.py`, guardrails in
`guardrails.py`. New resolution behaviour needs a test and, where it
changes benchmark numbers, updated numbers in the README from a real
benchmark run.
