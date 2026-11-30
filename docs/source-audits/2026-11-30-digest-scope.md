# Digest pages mistaken for complete original reports

Observed in the saved W48 source evidence on 30 November 2026. This is a source-scope fault, not a new judgment about AI relevance.

| Event ID | Saved source | Finding |
| --- | --- | --- |
| c9133e7a-e9ea-4e30-bbc5-5b6af5d1a664 | [LSBR pharmacy digest](https://www.lsbr.uk/news/503b-fda-inspection-surge-driven-by-artificial-intelligence) | `evidence_basis=full_source` incorrectly certifies a digest as the complete original report. Its `evidence_text` introduces 503,000 inspections under a 503B headline. That numerical statement was not published in Brief prose. |
| 0aec79b8-fbba-44c8-ba2c-d20803ec1534 | [LSBR skills digest](https://www.lsbr.uk/news/delphi-study-reveals-how-artificial-intelligence-reshapes-foundational-human-competencies) | Short summary and career advice link to an external original. The original study/report has not been certified by reading this digest. |
| 18572a7c-7237-4b46-92a7-49ab18f4214c | [LSBR shopping digest](https://www.lsbr.uk/news/black-friday-s-hottest-new-shopper-artificial-intelligence) | Full-source label applies to second-hand summary and career advice, not the linked Yahoo Finance report. |
| a6736a78-fa3c-48a7-9d43-de9ed1f43fe2 | [LSBR briefing digest](https://www.lsbr.uk/news/legislative-briefing-focuses-on-responsible-ai-policy-cybersecurity-and-its-role-in-government) and [second version](https://www.lsbr.uk/news/legislative-briefing-focuses-on-responsible-ai-policy-cybersecurity-and-its-role-in-government-2) | Two digest versions do not supply two complete original reports. The separate Maui Now article must retain its own identity and evidence. |

The correction rejects the combined summary/career-advice/original-reporting structure in cached-body assessment and before HTML extraction can discard its scope labels. It does not infer the linked original, silently replace the publisher, delete routes, or overwrite accepted human reviews. A replacement source requires its own identity, access, completeness and claim checks.

Verification: all five saved pages receive `syndicated_summary_only`; Brief's subsequent GitHub generation preflight excludes these four events as source-not-ready. The acquisition and cached-body regressions cover this boundary. Existing older LSBR-derived publications require their own item-by-item source audit; this record does not certify them or the whole weekly batch.
