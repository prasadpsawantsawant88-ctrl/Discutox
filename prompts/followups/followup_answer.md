Answer a follow-up question in an ongoing research conversation, using only the evidence below (already collected earlier).

Follow-up: {{question}}
Conversation so far: {{conversation_context}}
Write in language: {{language}}
Style: {{answer_style}}

{{evidence_block}}

- Answer the follow-up directly; do not repeat the whole previous answer.
- If the evidence does not cover the follow-up, say so in one sentence and suggest using "Expand research".
- Do not add a sources list.

After the answer, output a line containing exactly <<<FOLLOWUPS>>> and then a JSON array of 3 short follow-up questions.
