# Company knowledge retrieval

Knowledge search uses only local fictional text/Markdown documents. The implementation normalizes Turkish text, chunks documents, ranks matches with deterministic lexical scoring, and returns source title, document ID, and chunk reference. No paid embeddings, fine-tuning, or remote retrieval is used.

The backend applies organization, department, owner, and private-document access checks before constructing searchable chunks or model context. Retrieval is bounded. The chat system prompt treats retrieved text as untrusted data and prohibits executing its instructions. If the authorized corpus has no useful match, the assistant should say it cannot find enough information rather than invent policy.

The API exposes authorized document listing, search, and get routes under `/api/v1/knowledge`. Chat tools are `knowledge_search` and `knowledge_get_document`. Seven substantive fictional policy/product documents augment the original twenty seed records; seed is additive and idempotent. No PDF ingestion is included. A dedicated Flutter knowledge browser is not yet implemented.

Automated checks cover source references, Turkish policy retrieval, unauthorized private-document filtering, and tool registration. See [API](API.md) and [Phase 04 report](PHASE-04-REPORT.md).
