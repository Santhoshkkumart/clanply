# MeritLens

MeritLens is an explainable student shortlisting prototype. Reviewers can set a shared scoring rubric, import a CSV of 0–100 evidence scores, inspect the transparent baseline, and optionally request an AI ranked shortlist with explanations.

## Run locally

Run from the repository root:

```powershell
py -3 student-shortlisting\server.py
```

Then visit `http://localhost:8000`. The baseline rubric works without a key. The AI shortlist requires `OPENROUTER_API_KEY` in the repository-root `.env`; `OPENROUTER_MODEL` defaults to `nvidia/nemotron-3.5-super-vl:free`.

## CSV format

The first row contains column names. Include a student identifier column (`student_id` or `id`) and one or more numeric criteria with values from 0 to 100. Example: `sample.csv`.

The app ignores demographic and sensitive fields such as age, gender, religion, caste, disability, nationality, and names. Missing criterion values are flagged for review and are never silently scored as zero. The current prototype accepts numeric evidence only.

## Shortlist logic

For each complete record, MeritLens computes a weighted average using the reviewer-configured rubric. It applies a minimum score threshold and returns the highest-ranked candidates up to the requested shortlist size. Selecting a candidate shows each criterion's weighted contribution. The optional AI pass receives only temporary candidate aliases, numeric scores, and the rubric; it can reorder eligible candidates and add concise evidence-based explanations. The local server validates returned aliases and maps them back to the browser's IDs.

## Privacy and appropriate use

CSV parsing, baseline scoring, and export happen in the browser. AI ranking sends anonymized numeric scores to OpenRouter only after the reviewer checks the opt-in box. The free endpoint may log requests, so use synthetic records for demos and do not send real student data without institutional approval. A score is a review aid—not an admission decision—and every candidate needs human review. The prototype does not validate criteria for legal or institutional compliance.
