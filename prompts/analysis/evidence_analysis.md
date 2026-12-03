Analyse the evidence below for this research question. Return JSON only.

Question: {{question}}
Category guidance:
{{category_guidance}}

{{evidence_block}}

Produce:
- themes: 3-7 recurring themes. For each: label, one-sentence summary, stance (positive/negative/mixed/neutral), supporting source ids.
- consensus: points most sources agree on, with ids.
- disagreements: points where sources conflict, with ids on each side.
- firsthand_ids: ids whose author describes their own direct experience.
- promotional_ids: ids that read like marketing, affiliate or self-promotion.
- off_topic_ids: ids that do not address the question.
- gaps: what the evidence cannot establish.
- sufficient: true if the evidence can support a useful answer to every sub-part of the question.
- gap_queries: if not sufficient and gap_round_allowed is {{gap_round_allowed}}, up to 3 search queries that would fill the most important gap; otherwise [].
Use only ids that appear in the evidence.
