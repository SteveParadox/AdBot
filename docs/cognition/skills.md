# Declarative capture skills

The first runtime skill groups verified capture rows by their exact observed field values. Each group retains the source row indices and supporting evidence identifiers. The original task output remains available.

A successful eligible task may suggest a site-specific version. The workspace owner must explicitly approve it before any subsequent task may reuse it. The worker rechecks the source, current task, schema and fixed fixtures. The skill has no network, model, browser or write capability. It cannot mark a task complete.

See [memory and reviewed skills](../intelligence/memory-skills.md) for storage, API contracts, limits, recovery and verification. The original `SkillCandidate`, `SkillValidation` and `OutputFixture` contracts now support this workflow. The runtime uses the native SQLAlchemy transaction and authenticated API.
