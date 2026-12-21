---
name: chat-memory-migration
description: >-
  Use this skill when the user wants to compress, pack, archive, or migrate a long or context-locked AI chat history (such as DeepSeek, ChatGPT, or Claude exports) into high-fidelity layered memory files, a searchable SQLite FTS5 database, and ready-to-paste wakeup prompts—preserving persona voice, emotional tone, inside jokes, verbatim quotes, and factual boundaries.
---

# Chat Memory Migration & Context Packing

Migrate a long or context-locked AI conversation into a lossless local archive, a searchable SQLite + FTS5 database, layered Markdown memory files, and calibrated wakeup prompts—**compressing what gets loaded into context without losing the raw history**.

## Hard Rules

1. **Never modify or overwrite the original export**: copy it read-only into `<workdir>/backup/` first.
2. **Prevent privacy leaks immediately**: generate `<workdir>/.gitignore` covering `backup/`, `work/`, `slices/`, `*.json`, `*.jsonl`, `*.db`, histories, memory profiles, and wakeup prompts.
3. **Never leak CoT / thinking (`THINK` / `reasoning_content`)** into visible histories, memory profiles, or tail contexts. Isolate it into `work/thinking_archive.md`; read selectively during extraction only to understand underlying attitudes.
4. **Never hallucinate missing facts**: mark unconfirmed details as unknown; do not guess unreferenced image contents.
5. **Respect workspace output rules**: if workspace instructions designate project vs. delivery folders (e.g., `01_Projekts/` for project workspace, `03_Output/` for user deliverables), follow them.

---

## Standard 5-Phase Workflow

### Phase 1: Backup, Clean, Audit & Build Search DB

Run the bundled cleaner/auditor and SQLite FTS5 builder (all pure Python stdlib, zero external dependencies):

1. Clean, isolate thinking, slice (if body > 60k chars), and run deterministic integrity checks via [clean_and_audit.py](./scripts/clean_and_audit.py):
   ```powershell
   python "<skill_dir>/scripts/clean_and_audit.py" --input "<export_file>" --workdir "<workdir>" --me "我" --her "她" --tail 20 --slice-chars 45000
   ```
   - Supports **DeepSeek Export v3 JSON** (traces active `current_message_id -> parent_id` branch, archives inactive regenerated branches, verifies `_files` attachments, audits `thinking_enabled` mode, checks 0 `THINK` leakage and 100% slice boundary continuity) and **generic chat JSON** (`role`/`content` arrays).
   - Generates `backup/`, `.gitignore`, `work/FULL_HISTORY.md`, `work/clean_history.md`, `work/thinking_archive.md`, `work/tail_context.md`, `work/chain.jsonl`, `work/FINAL_AUDIT.md`, and `slices/slice_XX.md` + `slices/think_XX.md`.

2. Build the local full-text search database via [build_memory_db.py](./scripts/build_memory_db.py):
   ```powershell
   python "<skill_dir>/scripts/build_memory_db.py" --workdir "<workdir>"
   ```
   - Creates `work/memory.db` using SQLite FTS5 `trigram` (3+ char CJK/ASCII search) paired with [search_memory.py](./scripts/search_memory.py) (automatic `LIKE` fallback for 1–2 char queries, date filtering, `#id` lookup, and `±N` context windows).

3. Verify `work/FINAL_AUDIT.md` (0 missing active messages, 0 `THINK` leaks, 100% slice continuity) and note whether the original conversation had DeepThink / reasoning enabled so the user matches that mode later.

### Phase 2: Anti-"Lost-in-the-Middle" Slice Extraction

If `slices/slice_*.md` was generated (typically > 60k–80k chars):

- **Do not** read hundreds of thousands of characters in one shot and summarize vaguely.
- Read [slice_extraction_prompt.md](./references/slice_extraction_prompt.md) and orchestrate extraction with `run_workflow` in small, idempotent batches (3–5 slices per parallel batch; skip any `slices/notes_XX.md` already written so restarts/rate limits resume cleanly).
- Every slice agent must read its full `slice_XX.md` in `<=200`-line chunks without skipping, and output 6 sections: time range, concrete events with `#id`, new nicknames/jokes/promises, user background & boundaries, voice/persona shifts, and 3–5 **exact verbatim quotes**.
- If the whole conversation is short (`<= 60k` chars, 1 slice), read it directly and skip `run_workflow`.

### Phase 3: Layered Memory Synthesis & Verbatim Verification

Synthesize all slice notes into layered Markdown archives under `<workdir>/work/` following [archive_templates.md](./references/archive_templates.md):

| File | Purpose | Target Size |
| :--- | :--- | :--- |
| `core_memory_profile.md` | Primary human-review profile (4 modules: voice + 6–10 verbatim Few-Shot samples, anchors/background/boundaries, concrete timeline, tail handoff note) | **3,000–6,000 CJK chars** (excluding tail) |
| `CORE.md` | Ultra-compact always-on `system` prefix optimized for API Context Caching (90% input discount) | **1,500–2,500 tokens** |
| `MEMORY.md` | Long-term relationship arc, structured background/preferences, recurring promises, explicit "unknowns" list | Concise, `#id`-cited |
| `EPISODES.md` | Per-slice milestone table, inside-joke glossary with origin `#id`, and 10–15 verbatim quotes | Comprehensive, `#id`-cited |
| `MEMORY_INDEX.md` & `CHUNK_INDEX.md` | Cross-layer topic map and slice navigation table with `search_memory.py` commands | Compact tables |
| `MEMORY_MAINTENANCE.md` | Versioned incremental update SOP (every 50–100 turns, human approval before editing core memory) | Practical runbook |

**Mandatory Verification Gates** (run before presenting deliverables):

1. **Exact Verbatim Quote Check** ([verify_quotes.py](./scripts/verify_quotes.py)):
   ```powershell
   python "<skill_dir>/scripts/verify_quotes.py" --workdir "<workdir>"
   ```
   Every quoted block in `core_memory_profile.md`, `CORE.md`, and `EPISODES.md` must pass 100% character-for-character against `work/memory.db`. Fix any mismatch immediately.
2. **Preview Wakeup Assembly** ([assemble_wakeup.py](./scripts/assemble_wakeup.py)):
   ```powershell
   python "<skill_dir>/scripts/assemble_wakeup.py" --workdir "<workdir>" --mode moving --tail 15 --compact-tail 6
   ```
   Generates **draft** `wakeup_full.txt` (web/app new chat) and `wakeup_compact.txt` (short window or API client with local search). Keep anti-hallucination rules low-intrusion so they do not trigger robotic "customer service mode".
3. **Token Budget Measurement** ([measure_budget.py](./scripts/measure_budget.py)):
   ```powershell
   python "<skill_dir>/scripts/measure_budget.py" --workdir "<workdir>"
   ```
   Measures all generated files and outputs `work/CONTEXT_BUDGET.md` (explicitly noting estimation method and margin if native tokenizer is unavailable).
4. **Local Retrieval Smoke Test**: run [search_memory.py](./scripts/search_memory.py) on key names, inside jokes, a specific date, an exact `#id` with `--context 2`, and a nonexistent fact (confirming 0 hits). Record honestly in `PROJECT_COMPLETION_REPORT.md` what was **verified/tested locally** vs. **pending user calibration & live model testing**.

### Phase 4: Mandatory Human Calibration Pause

Deliver the draft bundle (copy user-facing deliverables + `.gitignore` + `search_memory.py` into the workspace output folder if applicable) and **pause for user review**:

- Ask the user to read `core_memory_profile.md` (and `CORE.md`), flag any off-tone phrasing or missing memories, and choose:
  1. **Transition style**: `--mode moving` (gentle "moving to a new home" + optional in-chat passphrase) vs. `--mode seamless` (continue mid-scene as if uninterrupted).
  2. **Tail length**: 15 vs. 20 verbatim tail turns.
  3. **Opening message**: custom first sentence (or passphrase) to append at the end.
- Once confirmed, apply edits, re-run `verify_quotes.py` and `assemble_wakeup.py`, and refresh deliverables.

### Phase 5: Safe Handoff Guidance (Prevent Common Pitfalls)

Always remind the user how to actually load the memory:

- **Do NOT upload the entire folder, `FULL_HISTORY.md`, or audit/test reports as chat attachments** (web apps truncate large files and engineering reports break persona immersion).
- **Web/App new chat**: match original reasoning/DeepThink toggle, **copy-paste the full text of `wakeup_full.txt`** directly into the first message box (not as an attachment). If the first reply sounds robotic, **do not argue in turn 2**—hit Regenerate or tweak turn 1. Avoid quiz-style interrogation ("do you remember X?").
- **Local API client**: put `CORE.md` at the static front of `system` (for Context Caching; inject current clock time later in user turns), seed recent turns from `tail_context_15.md` (never feed `reasoning_content` back into history), set high conversational temperature (`1.1–1.3` for DeepSeek), and wire `memory.db` via Function Calling.
