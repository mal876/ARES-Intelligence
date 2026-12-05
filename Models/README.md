# Models

This folder is intentionally empty. ARES does not train or save any model.

* Exposure and alerts use fixed screening rules (see `Docs/data_notes.md`).
* Assessments use the Gemini API (set `GEMINI_API_KEY`) with a deterministic rule-based fallback in `Modules/ares_fallback_engine.py`.
