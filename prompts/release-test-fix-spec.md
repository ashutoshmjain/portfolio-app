# Release test fix: no silent skips, here-string assertion

## Standing instructions
1. Save this spec into the repo at `prompts/release-test-fix-spec.md`
   at the start of the job (it is already there if you pulled it).
2. Append the build summary to this spec BEFORE any commit or push, so
   the summary travels in the same commit as the code.

## Evidence (probe, 2026-12-26)
Builder reported 71/71 OK at 81889c7; independent re-run failed
`test_workflow_yaml_valid_and_complete`. Probe established:
- PyYAML missing in builder VM; `except ImportError: parsed = None`
  silently skipped the block containing the `"@` assertion.
- `"@ | Set-Content ...` is valid PowerShell (closing mark must
  start at column 0; tokens after it resume the pipeline —
  PowerShell spec §2.3.5.2). Workflow is not defective.
- Test assertion `assertIn('"@', lines)` exact-line match is wrong.

## Fix requirements
1. Here-string assertion: `any(line.startswith('"@') for line in
   lines)` (column-0 closing), placed OUTSIDE any optional-import
   block so it runs in every environment.
2. No silent skips: missing PyYAML → explicit `skipTest` with
   reason for the YAML-parse portion only, or vendor a minimal
   check; a skipped assertion must never report as a pass.
   Audit sibling tests for the same ImportError-swallow pattern.
3. Optional readability: `$notes = @" ... "@` bare closing then
   `$notes | Set-Content` in release-windows.yml — only if it does
   not change generated notes content.
4. Full suite green in an environment WITH PyYAML and reported
   honestly where a portion skips without it. Build summary
   appended before push. Owner tags v1.0.0 after this lands.

## Out of scope
- Workflow behavior, README content, version bump.
