A user asked a follow-up in an ongoing research conversation. Decide how to handle it. Return JSON only.

Follow-up: {{question}}
Conversation so far: {{conversation_context}}
Evidence already collected (id, platform, title):
{{evidence_index}}

- mode "reuse": the collected evidence probably answers it (rephrasing, summarising, narrowing, asking "why", asking about something already covered).
- mode "expand": it stays on the same topic but needs new evidence (new aspect, new platform, more examples, more recent posts).
- mode "new": it is a different topic.
- relevant_ids: up to 12 evidence ids that matter for this follow-up (reuse/expand only).
- standalone_question: rewrite the follow-up so it makes sense without the conversation.
