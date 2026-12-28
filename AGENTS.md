# Moskito project instructions

## Commits

- Use the project owner's Git identity as the sole author and committer. Verify the identity before committing. Never add AI attribution or co-author trailers.
- Follow [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/).
- Describe the change itself. Omit all milestone names and identifiers (including M0, M1 and similar labels) from the entire commit message, including scope, subject, body and footers.

## Engineering priorities

- Minimize lines of code and compiled binary size while preserving correctness, readability and practical utility. Reuse suitable Blood primitives, avoid unnecessary dependencies and keep optional features out of binaries that do not use them. Measure release binary size when evaluating significant changes.
- Build a complete, useful backend framework that stays valuable as Blood evolves. Reassess overlap with Blood's native capabilities as they mature. Prioritize coherent end-to-end workflows, stable application contracts and agent-friendly tooling over duplicating functionality.
