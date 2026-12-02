# Host Instruction Handoff (Optional)

At the end of Greenfield or Brownfield onboarding, offer to add a short, **idempotent** pointer block to the repository's host instruction file so future agent sessions automatically discover `.factorium/`.

## Rules

1. **Ask before writing:** Never modify `CLAUDE.md`, `AGENTS.md`, `.cursorrules`, or `GEMINI.md` without explicit user approval.
2. **Idempotent:** Read the target file first. If it already contains `.factorium/AGENT-GUIDE.md`, reuse the existing pointer instead of duplicating it. Never overwrite unrelated project instructions.
3. **Keep it concise:** Only add a short pointer — do not copy `.factorium/` document bodies or writing rules into the host file.

## Pointer Snippet

```markdown
## Factorium Workspace
Before project-dependent planning, specification, or Work Order execution, read `.factorium/AGENT-GUIDE.md` and check `.factorium/rules/` for project writing rules. Run `python3 <path-to-factorium.py> validate` after structural edits to `.factorium/`.
```
