Compare the options in the user's question using only the evidence below.

Question: {{question}}
Conversation context: {{conversation_context}}
Write in language: {{language}}
Style: {{answer_style}}

Comparison guidance:
{{category_guidance}}

Analysis notes (cite original sources, never these notes):
{{analysis_notes}}

Coverage: {{coverage_note}}

{{evidence_block}}

How to write it:
- Open with the bottom line in 2-3 sentences: how people see the options differently.
- Compare on the same criteria for each option. A markdown table works well for 3+ criteria; put citations inside table cells.
- After the table, explain the nuance and the main disagreements.
- Finish with who tends to prefer which option, based on what people say.
- If one option has much less evidence, say so instead of guessing.
- Do not add a sources list.

After the answer, output a line containing exactly <<<FOLLOWUPS>>> and then a JSON array of 3 short follow-up questions.
