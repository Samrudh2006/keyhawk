# Changelog

## 1.0.0 - 2026-12-24

First release.

- 76 content rules and 10 file rules across cloud, source hosts, payments, messaging,
  AI providers, infrastructure and generic keyword-anchored detection.
- Confidence scoring that combines format specificity, entropy, placeholder detection,
  example wording, documentation paths and code-expression detection.
- Inputs: directory, single file, git history (`--git`), shallow clone of a remote URL,
  stdin.
- Outputs: table, JSON, SARIF 2.1.0, Markdown, CSV. Values redacted unless `--show-secrets`.
- Baseline suppression, glob excludes, confidence floor, severity filter, CI exit codes.
- Inline suppression markers shared with gitleaks, noseyparker and detect-secrets.
- Measured on 1,500 files from six real repositories: 8 findings, all real, against
  gitleaks 4 real of 11 and trufflehog 1 real of a 16-finding sample. Method in
  `bench/RESULTS.md`.
