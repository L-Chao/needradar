# Changelog

## 0.3.0 · Unreleased

- Suggest similar opportunities across reports using local, explainable field matching.
- Add user-confirmed tracks, reversible membership, pair rejection, archive and restore.
- Migration 004 keeps existing cards and feedback intact. New reports freeze a digest of newly included posts, version updates and pending suggestions.
- Sort JSON keys consistently on export. Rebuilt older JSON files may differ in key order.

### Included 0.2.1 changes

- Inspect selection decisions and compare a frozen run against the 0.2.0 rules. Export a private review form covering selected and unselected candidates.
- Refine bilingual screening and expand the offline regression set to 90 cases.
- Replace the Claude Code symlink with a synchronized regular file, handle UTF-8 on Windows pipes and add Windows CI.

## 0.2.0 · Local trial

- Rank bilingual behavior signals, balance sources and extract bounded evidence spans.
- Add solo developer fit grades, three recommendations per Markdown report and full JSON archives.
- Add optional V2EX discovery with anonymous confirmation of public content.
- Add six topic templates, diagnostics, history, search, batch replay, feedback and evaluation.
- Keep host-v1 batches and revisions readable. Opening the database runs migration 003 for local feedback.

## 0.1.0 · Local MVP

- Collect GitHub Issues and Ask HN, freeze batches, import host analysis, validate and score evidence, and write revisioned Markdown and JSON reports.
