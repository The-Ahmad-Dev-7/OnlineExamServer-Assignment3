# Resume checkpoint - Assignment 3 submission audit

**Workspace:** `D:\exam-server`  
**Date:** 14 December 2026 (Asia/Karachi)  
**Purpose:** record the completed local smoke top-ups and refreshed review package.

## Completed since the earlier checkpoint

- Completed seed-distinct local top-ups for E1, E2, E3, E4, E6, and E8. There are 83 passing new trials and one incomplete E8 attempt, preserved but excluded from aggregation. E1-E4/E6 meet five passing runs per configuration; E8 has n=6 for three configurations and n=5 for one. E5's five-run recovery evidence was left unchanged.
- Combined passing evidence is in `results/completion-20261214-155952/combined-final/`. The summary validates 128 trials across corrected E1, E2, E3, E4, E6, and E8 plus E5; seed uniqueness, post-correction manifests, and workload/database PASS reports are checked. E1 remains 30-120 students; E2-E8 smoke data use 120 students.
- Updated `docs/report.md`, `docs/experimental_evidence.md`, the exact-criteria audit, proposal, checklist, and results index. Regenerated local smoke figures from the combined summaries.
- Regenerated the proposal and report exports in `submission/final-assignment-audit-20261214/documents/`. The proposal is 3 pages and the report is 14 pages; both are within the handout ranges. The updated report pages and figures were visually reviewed.
- Synced source docs, analysis code, experiment evidence, and figures into `submission/final-assignment-audit-20261214/`. The final readiness audit passed; the refreshed ZIP has 3,026 members, is 71,899,405 bytes (68.57 MiB), and passed CRC and required-member checks.

## Remaining group and lab requirements

- The group must confirm that the recorded host profile applies to all archived runs and complete genuine names, roll numbers, work allocation, authorship records, contributions, ethics forms, signatures, and Git history if available.
- The handout's group-written core-logic requirement is not claimed met; prior AI-assisted maintenance changed server files, so the group must establish genuine authorship and resolve the requirement with the instructor.
- No E7 or attack-style run was performed. Instructor-supervised isolated lab work, Linux traffic shaping, run-scoped `ss`/`nstat`, packet captures, endpoint TIME_WAIT/SYN retry evidence, dead-peer timing, model-matched runs, and assignment-scale testing remain pending.
- The current results are smoke-scale and do not establish 2,000-client capacity or real-path behavior. The group must perform its live demo/viva and review the final DOCX in its word processor.

No tests were run during this continuation; the earlier checkpoint records the focused regression checks that passed before the smoke campaigns.
