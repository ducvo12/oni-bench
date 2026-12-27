# ONI Bench

## Commit messages

Use Conventional Commits for all new commits in this repository. Write the subject as `type(scope): short imperative description`. The scope is optional.

- Use `feat` for new features and `fix` for bug fixes. Other common types include `docs`, `test`, `refactor`, `perf`, `build`, `ci` and `chore`.
- When helpful, name the affected component in the scope, as in `fix(mcp): hide unrevealed cells from map legends`.
- Mark breaking changes with `!` before the colon or a `BREAKING CHANGE:` footer.

Leave existing commit messages intact.

## Work across machines

- Mac owns research and MCP design. Edit the canonical specification in `research/mcp-design.md` and its dictionary in `research/materials.csv`. Commit and push reviewed changes, then hand off the commit SHA and tool scope. Label proposed behavior separately from approved work.
- Windows owns all implementation, builds, tests and runtime integration. Work from the full Git checkout on Windows. Treat the original ONI-Bench-Pilot folder as a recovery source. Keep saves, credentials, binaries, logs and captures local.
- Fetch the agreed revision before starting. Integrate on a clean working tree without discarding local edits. Preserve the default baseline and verify the affected profiles offline. Record the tested revision, test results and any unverified live behavior. A live game or model run requires separate approval.
- Keep existing conversations in place. Use short, self-contained handoffs with file paths and commit IDs.
