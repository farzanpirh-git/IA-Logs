# Specification changes

Keep product behavior and end-to-end acceptance in Spec.md, process topology in the C4 diagrams, persisted records in schema.sql, and boundary ownership in layers.md. Front-Mock.html is the interaction reference. When changing a contract, follow its producer and consumers and update their cases before implementation.

For a schema change, identify affected keys, nulls, foreign keys, existing rows and version transitions. Once a migration has shipped, preserve its history and specify the forward migration. Keep references working when a document moves.
