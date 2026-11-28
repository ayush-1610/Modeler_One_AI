# Runs of the validation projects

One row per run. Keep the checker's and the scorer's output with the run (`--json` for the checker).

| Date | Project | Version | Models | Reached | Checker PASS / DIFF / MISSING | Scorer found / wrong value / wrong unit / missing (of key rows) | Notes |
|---|---|---|---|---|---|---|---|
| 2026-11-28 | 01-metformin-vbe | 3b3e9ae (A6 before the regulator fix) | free: NVIDIA Nemotron Ultra (A6, A7, A8, A10), GroqCloud gpt-oss-120b (A9) | Data room read and checked; card confirmed; no decision taken | 23 / 6 / 8 (5 NOT REACHED) | 1029 / 0 / 3 / 0 (of 1032) | Run in the cloud session, not on the server; 37 min. Every concentration, PK value and dissolution mean found. Findings R1, R2 and R3 in [FINDINGS.md](FINDINGS.md). The regulator is MISSING because this run used A6 before 25ba3b4. Not a PBPK result: no engine ran. |
