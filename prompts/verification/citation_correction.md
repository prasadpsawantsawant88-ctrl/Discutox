An automatic check found sentences whose cited sources may not support them. For each flagged sentence, decide using ONLY the cited evidence shown. Return JSON only.

{{flagged_claims}}

For each item return:
- index: the item index.
- action: "keep" if the evidence does support it, "revise" if a corrected sentence can be written from the evidence, or "remove" if it cannot be supported.
- revised: the corrected sentence when action is "revise" (keep the same citation ids, use only those ids), else "".
