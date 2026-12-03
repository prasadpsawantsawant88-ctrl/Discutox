Plan research into public online discussions. Return JSON only.

Question: {{question}}
Conversation context: {{conversation_context}}
Detected category: {{category}}
Today: {{today}}
User filters: {{filters}}

Category guidance:
{{category_guidance}}

Workflows you may choose (use the id exactly):
{{workflow_catalogue}}

Platforms you may choose (use the key exactly; "forums" and "blogs" mean open-web discovery of niche communities):
{{platform_catalogue}}

Instructions:
- workflow_id: pick from the list.
- objective: one sentence describing what the answer must establish.
- sub_questions: 2-4 specific things the evidence should cover.
- platforms: 3-6 keys most likely to hold genuine discussion of THIS topic. Respect user filters.
- queries: at most {{query_budget}} search queries. Write them like a person searching for discussions, not keywords soup. Cover: the main question, firsthand experiences, criticism/complaints, and (if relevant) recent developments. Each query may name ONE platform key it is meant for, or "web".
- For comparisons, list the entities in compare_entities and include queries for each entity and for direct comparisons.
- language: ISO code of the question's language.
- time_sensitive: true if recent discussion matters most.
