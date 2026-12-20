## Summary

<!-- What does this change do, and why? -->

## Type of change

- [ ] Bug fix
- [ ] New feature
- [ ] Packaging / build / CI
- [ ] Documentation
- [ ] Refactor (no behavior change)

## Verification

- [ ] `QT_QPA_PLATFORM=offscreen python3 -m pytest tests/ -q` passes
      (all tests; report the count)
- [ ] `python main.py --smoke-test` and `--self-check` exit 0 (if app
      behavior changed)
- [ ] Golden fixtures / baseline manifests NOT regenerated (or: this is an
      intentional, explained recalibration via
      `tools/update_baseline_manifest.py`)
- [ ] AGENTS.md "Recent changes" updated (required when behavior,
      architecture or conventions change)

## Scope hygiene

- [ ] No user data (`results/`), research artifacts (`experiments/`),
      build outputs (`build/`, `dist/`, `releases/`) or secrets included
- [ ] No calibration mathematics changed without explicit discussion
      (see AGENTS.md protection rules)
- [ ] No new hardware/CI/accuracy claims beyond recorded evidence

## Notes for reviewers

<!-- Anything unusual: platform specifics, test environment, follow-ups -->