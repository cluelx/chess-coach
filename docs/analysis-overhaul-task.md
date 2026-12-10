> 执行过程草稿；当前实现、测试和验收结论以 [最终报告](analysis-overhaul-report.md) 为准。

# CodeBuddy implementation assignment

User explicitly authorizes delegating the whole implementation to deepseek-v4.1-flash. Read actual code first; implement, do not just propose. Work only in this repository. Never delete databases, reset existing work, push, or change authentication. Do not build phase 5 or alter video recognition algorithms or broadly rewrite concept library.

## Ordered plan and allowed files
All src/, web/, tests/, scripts/, requirements.txt and docs/ files needed for this assignment are allowed. Do not edit engine binaries, vendor concept library, data or backups. One worker owns the entire change, so no concurrent edits. First document concrete interfaces and progress here, then implement the following in order; preserve existing capabilities.

1. Unified engine service: initial review default depth20 adjustable, full both-colour position scores/best/PVs. Lichess-style win chance loss with versioned classification (best, good, normal, inaccuracy, mistake, blunder; missed opportunity as evidence-backed additional tag). Both-side important turning points. Exactly played and recommended best-response PVs, directly from single searches; reuse adjacent position results, root_moves when needed. No alternating per-ply search. Keep full score/mate, depth, engine/config metadata. Progressive realtime default target30, MultiPV1 always, start/stop/resume, stale request protection plus actual cancellation, priority over batch workers, globally bounded Threads/Hash/concurrency across subprocesses, persistent history-aware cache. Handle mate0, terminal, repetition and draw claims correctly; FEN alone is insufficient.
2. Shared Analysis Board route and source/session tree contract: FEN/PGN/full variation trees including comments/NAG, selected stable node, orientation, source/return context. Source immutable; user and engine branches marked separately. Legal free moves/promotion, forward/back/branches/flip/reset source, clickable PV navigation, realtime evaluation/bar/arrows. Reuse board.js and variation-tree. Add unified entry from review, puzzles, history/profile/errors/training, video/tutorial/material and agent results. Unsolved puzzles must not deliver hidden solution to frontend or Agent without explicit reveal.
3. Review UI uses common board and service. Positive and error tags; perspective-filtered turning points. Two precomputed PVs only, clearly separate actual moves from hypothetical continuation. Opponent view reuses searches and cannot overwrite actual user identity.
4. Decode consumes stored PVs only, replays each ply with existing concepts, stores full concepts/pieces/squares/deltas tied to stable nodes; auto-decode turning point pairs after review; manual user-branch Decode. Missing PV explicitly reported or fetched via engine service outside Decode. Remove Decode branch generation/extension/search, retain current filtering/lifecycle.
5. Settings for multiple platform usernames/aliases. White/Black matching case-insensitive with ambiguity/unmatched per-game manual resolution for batches; never guess identity using Elo. Distinguish actual user colour, analysis perspective and display orientation. Idempotent game/node evidence updates; no opponent contamination of profile/training, no historical bulk reanalysis. Version algorithms/results and legacy compatibility, explicit on-demand reanalysis.
6. Coach sidebar sanitized Markdown: headings/emphasis/lists/tables/quotes/code, streaming and restored history. Keep CodeBuddy DeepSeek Flash SDK architecture, controlled validated tool/UI protocol only, no arbitrary JS. Tools open full game/tree or FEN, locate node, read current engine results, Decode existing variation; validate every move and tree. Preserve video/history/puzzle tools.
7. Hide tutorial and coach-analysis navigation only, retain code/API/tools.
8. Add meaningful tests and regression coverage for all above. Produce docs/analysis-overhaul-report.md with completed/partial/missing checklist, exact tests and results, actual browser validation if available, performance measured at equal depth separately from new defaults (search counts, wall time, memory/CPU). Never claim unrun tests/measurements passed. Do not stop after first small subset: implement entire scope and document blockers truthfully.

## Concrete interfaces and progress

### Interfaces added

- `src/engine_service.py`
  - `analyse_position(fen=None, *, initial=None, history=None, depth=20, multipv=1, use_cache=True, priority="realtime", token=None, root_moves=None, progress=None)`
  - `analyse_game(initial, moves, *, depth=20, token=None, priority="batch", use_cache=True, progress=None)`
  - `classification(loss, best_played=False)`, `win_chance_white(cp, mate=None)`
  - `RealtimeManager.start/stop/resume/status`; `CancelToken`
  - `ANALYSIS_VERSION="engine-service-v2"`, `CLASSIFIER_VERSION="winchance-v1"`
- `src/identity.py`: `add_identity/list_identities/delete_identity`, `match_game`, `resolve_player`, `record_resolution`.
- `src/analysis_board.py` (`/api/analysis-board`): `POST /session`, `POST /move`, `POST /analyse`, `POST /realtime/start`, `POST /realtime/{id}/stop`, `POST /realtime/{id}/resume`, `GET /realtime/{id}`, `POST /reveal`.
- `src/decode_saved.py`: `decode_review(review_id, ply, learner_id=None)` — replay-only, no search.
- Settings API: `GET/POST /api/settings/identities`, `DELETE /api/settings/identities/{id}`, `POST /api/settings/identities/resolve`.
- Frontend: `web/js/analysis-board.js` (`#/analysis`), sanitized Markdown in `coach-sidebar.js`.

### Progress

- [x] Unified engine service with versioned win-chance classification, single search per position, adjacent reuse, both-side turning points, persistent SQLite cache, bounded slots, cancellation and progressive real-time sessions.
- [x] Review defaults to depth 20; no Elo-based auto colour; unresolved identity is explicit and does not write personal evidence.
- [x] Shared analysis board route, immutable source tree, user/engine origins, legal-move validation, PV navigation, eval bar/arrows, real-time start/stop/resume and stale-request rejection.
- [x] Puzzle sources hide the solution unless explicitly revealed with confirmation.
- [x] Review UI shows both perspectives, separate actual/hypothetical PVs and perspective filter.
- [x] Decode for saved reviews is replay-only and reports missing/truncated PVs.
- [x] Platform username aliases and case-insensitive matching; ambiguity/unmatched is preserved for manual resolution.
- [x] Sanitized Markdown in coach sidebar; tutorial and coach-analysis navigation hidden while routes/tools remain.
- [x] Added engine, identity, analysis-board and decode tests.
- [ ] Shell tests not run in this worker (only Read/Write/Edit tools available). Browser validation not performed here.
- [ ] Full visual polish of the shared board and equal-depth performance/memory measurements remain for the supervising agent.

## Existing landmarks

src/engine.py has blocking global engine and _review_continuation per-ply re-search. src/move_explanation.py invokes comparison_positions and extend_review_lines. src/review.py defaults16 and guesses auto colour by Elo. src/coach_compute.py spawns worker subprocesses: thread lock alone cannot enforce global budgets. src/analysis_contract.py already reads saved PVs. personal.py has fingerprint uniqueness and is_player filtering; protect them. web/js/app.js contains review and branch interaction; extract shared functionality rather than duplicating it. coach-sidebar.js currently renders textContent. coach_agent.py has revision-validated UI commands. Existing tests cover dedup and training; preserve them.

Return a concise report listing modified files, completed requirements, remaining gaps and needed test commands. Tools limited to Read/Write/Edit; shell tests will be run by supervising agent. Write changes directly; do not claim tests were executed if tools unavailable.
