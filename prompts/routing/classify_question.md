Classify this research question for a social-discussion research engine. Return JSON only.

Question: {{question}}
Conversation context (may be empty): {{conversation_context}}

Valid categories: {{categories}}
- primary_category: the single best category.
- secondary_categories: other categories that also apply (0-2).
- entities: named products, companies, technologies, places in the question.
- geography: country/region if stated or clearly implied, else "".
- time_sensitive: true if recency matters (launches, news, prices, "now", "2026").
- needs_clarification: true only if the question cannot be researched at all without more detail. If true, put one short question in clarification_question.
- confidence: 0-1.
