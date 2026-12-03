# Prompt engineering

## Corpus layout

```
prompts/
├── registry.yaml              metadata for every prompt (validated at startup)
├── core/                      immutable rules: global_constraints, evidence_rules, citation_rules
├── routing/                   classify_question, plan_research, route_followup
├── research/                  category modules with "## planning" and "## synthesis" sections
├── analysis/                  evidence_analysis
├── synthesis/                 conversational_answer, comparison_answer, insufficient_evidence
├── followups/                 followup_answer, challenge_answer
└── verification/              citation_correction
```

Ten task prompts and eleven category modules. Modules are never sent alone; the composer splices the relevant section into a task prompt.

## Registry validation

At startup the registry refuses to load if a prompt file is outside `prompts/`, an id is duplicated, a stage or next stage is unknown, the output schema does not exist, or a template uses a variable not declared in `inputs`. At render time it refuses unregistered ids, a prompt used in the wrong stage, missing inputs, and `experimental` prompts. Variable values are inserted once and never re-expanded, so text like `{{categories}}` inside a question stays literal.

## Routing

1. **Local rules** classify the question (12 categories, multi-label). Confident cases cost nothing.
2. Low-confidence or multi-intent questions go to `classify_question` on a Flash-Lite model (structured output).
3. **Follow-ups** in an existing conversation go to `route_followup`, which decides `reuse` (answer from collected evidence, no search), `expand` (new evidence, same topic) or `new`.
4. `plan_research` receives a compact catalogue (workflow ids + one-line descriptions, platform keys) and returns the workflow, platforms and queries. The backend validates every field; unknown workflows fall back deterministically, and a confident local classification is not overridden.
5. The synthesis prompt is chosen by the situation: too little evidence → `insufficient_evidence`; reuse → `followup_answer`; challenge → `challenge_answer`; comparison → `comparison_answer`; otherwise `conversational_answer`.

## Composition

A rendered request contains only what the task needs:

| Task | Core blocks | Other context |
|---|---|---|
| classify | global | question, ≤ 250 tokens of conversation |
| plan | global | question, ≤ 400 tokens of conversation, category planning guidance, catalogues, filters |
| analyse | global + evidence | evidence block |
| synthesise | global + evidence + citation | category synthesis guidance, analysis notes, evidence block, coverage note |
| correct | global + citation | only the flagged sentences and their cited evidence |

Template overhead (measured, before evidence) is 600–900 estimated tokens per task prompt; the whole corpus is about 3,700 tokens and is never sent at once.

## Token budgets

Each prompt has `max_input_tokens` / `max_output_tokens` in the registry; each depth sets a synthesis budget in `config/research_budgets.yaml`. The evidence block shrinks per-source passages first and drops the lowest-ranked sources last, recording which ids were left out. Nothing is silently truncated.

## Conditional chaining

- `evidence_analysis` runs only at Deep/Comprehensive depth with ≥ 4 usable sources and ≥ 2 requests left.
- A gap search runs only if analysis says evidence is insufficient, proposes queries, the workflow allows it, a round is left, and at least 50 s remain.
- `citation_correction` runs only at Deep+ depth when ≥ 2 cited sentences have weak lexical support.
- Hard ceilings: 16 stage executions, 2 gap rounds, 1 correction pass per run.

## Changing a prompt

1. Edit the `.md` file and bump `version` in `registry.yaml`.
2. `python -m pytest -q` (registry validation) and `python scripts/evaluate.py`.
3. With a key: `python scripts/evaluate.py --live` and compare against the previous results file.
4. Settings → Advanced → Prompt corpus shows calls, schema failures and average tokens per prompt version.

New experimental variants can be registered with `status: experimental`; they are never auto-selected.

## Evaluation

`scripts/evaluate.py` (offline) reports local classification accuracy on `evaluations/question_classification/dataset.yaml`, template sizes, and Gemini request counts per scenario versus a fixed 5-call chain. Offline (fixtures): quick answers and follow-ups use 2 requests (−60%), deep answers 4 (−20%). `--live` adds model classification accuracy and a routed-vs-generic comparison on the same evidence (citation validity, tokens, latency). Live results are pending your key.
