# Your Evaluator Loop Returned a Draft It Never Approved

Offline proof of failure modes in mcp-agent's `EvaluatorOptimizerLLM`
(mcp-agent 0.2.6), driven by deterministic fake LLMs at the LLM boundary
only. No API key, no network, no live model calls.

## Run

```bash
pip install -r requirements.txt
python proof.py
```

Expected output: see `expected-output.txt` (6/6 PASS, ends with `ALL PASS`).

Install note (reproduced 28 Dec 2026): a fresh `pip install mcp-agent`
pulled mcp 2.x and import failed (`mcp.server.fastmcp` renamed).
`requirements.txt` pins `mcp-agent==0.2.6` and `mcp<2`, which fixes it.

## What the cases show

1. **Happy path** — an EXCELLENT rating approves on the first attempt.
2. **Silent exhaustion** — with `min_rating=GOOD`, `max_refinements=3`, and
   an evaluator that always rates FAIR, the loop still returns `['d1']`
   (history 3, FAIR/FAIR/FAIR). Nothing in the return value says
   "unapproved" — only `refinement_history` does.
3. **POOR early-exit** — a POOR draft exits on attempt 1 if the evaluator
   sets `needs_improvement=False`, because acceptance is
   rating >= min_rating OR not needs_improvement.
4. **Best-response tracking** — FAIR then POOR returns the FAIR draft, not
   the last one. Good, but readers must know which draft they shipped.
5. **Replay determinism** — the same scripted ratings produce the same
   refinement history twice.
6. **Acceptance truth table** — every rating (POOR/FAIR/GOOD/EXCELLENT)
   × `needs_improvement` (true/false) asserted: the loop exits early in
   6 of 8 combinations, but the hard gate approves only the 4 where
   rating >= GOOD. The other two early exits are the silent-ship trap.

## The hard gate

Ship only if the last `refinement_history` rating meets `min_rating`;
otherwise block and surface the history. `proof.py` implements this as
`approved(loop)` and asserts it in every case.

## Limits

- Version 0.2.6 only; no claim about other versions.
- Fake LLMs only: this proves control flow, not model quality.
- No live LLM run, no production example. Self-initiated sample.
