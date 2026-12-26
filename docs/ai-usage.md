# AI assistance disclosure and usage log

The solo developer used Codex to help implement and review this project. The developer remains responsible for the code and submission.

| Area | AI assistance | Verification |
| --- | --- | --- |
| Data and commerce | Schema, migration, ingestion and guardrail implementation | PostgreSQL migration and repeated-ingestion checks; isolated integration tests |
| MCP | Tool adapter and authentication review | Real authenticated MCP SDK discovery and order journey |
| Web application | Genie loop, React interface and error handling | Mocked provider tests, browser workflows and production build |
| Evaluation | Reproducible scripts and failure analysis | 40 genuine live intents, saved original 31/40 result, separate rerun evidence |
| Documentation | Architecture and setup drafts | Reviewed against implemented routes and test results |

The provider supplies food suggestions; backend services enforce diet, allergens, budget, availability, ownership and confirmation. See the [evaluation report](../reports/evaluation-t006a.md) and [failure review](../reports/evaluation-t006b.md) for measured limits and defects.
