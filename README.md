<div align="center">

<img src="student-shortlisting/assets/meritlens-hero.png" alt="Original illustration of applications being reviewed through a transparent scoring lens" width="100%">

# MeritLens

### A clearer, more consistent way to build a student shortlist.

**One rubric. Explainable scores. Human decisions.**

![Prototype](https://img.shields.io/badge/status-hackathon%20prototype-52e2c0?style=flat-square&labelColor=111827)
![Runs locally](https://img.shields.io/badge/processing-browser%20local-60a5fa?style=flat-square&labelColor=111827)
![Human review](https://img.shields.io/badge/final%20decision-human%20review-b39aff?style=flat-square&labelColor=111827)

</div>

MeritLens helps a review team turn a pool of applications into a **ranked, explainable shortlist**. Reviewers choose the criteria and weights. A transparent scoring baseline applies the same rubric to each record; an optional AI pass identifies cohort patterns and ranks eligible candidates with evidence-based explanations.

> **This is a decision-support prototype, not an admission system.** Scores prioritize records for review; people make the final decisions. No scoring method can guarantee a fair outcome or a hackathon result.

## Preview

The interface is built for a live demo: import a CSV, tune the rubric, choose a shortlist size, inspect a candidate’s score breakdown, and export the current shortlist.

```mermaid
flowchart LR
    A[Application CSV] --> B[Local field screening]
    B --> C[Reviewer sets rubric]
    C --> D[Consistent weighted scoring]
    D --> E[Ranked shortlist]
    E --> F[Explain each score]
    F --> G[Human review]
```

The hero illustration is original concept artwork created for this project. It is not a real student record, school logo, or third-party screenshot.

## What the demo does

- Imports CSV records directly in the browser; local scoring does not upload student data.
- Detects numeric rubric columns scored from 0 to 100.
- Lets reviewers adjust criteria weights, minimum score, and shortlist size.
- Ranks complete records with a visible weighted-average formula.
- Flags missing evidence for review instead of silently treating it as zero.
- Opens a per-student score breakdown and exports the shortlist as CSV.
- Offers an opt-in OpenRouter AI ranking and cohort summary. Before transmission, the local server replaces student identifiers with temporary aliases and sends only numeric scores plus the rubric.
- Ignores sensitive or demographic columns, including names, age, gender, religion, caste, disability, nationality, and ethnicity.

## Shortlist method

For each complete student record, the app calculates:

\[
\text{weighted score} = \sum_i \left(\text{criterion score}_i \times \frac{\text{weight}_i}{100}\right)
\]

The configured weights total 100%. MeritLens filters by the selected score threshold and calculates a baseline ranking. When AI ranking is explicitly requested, the model may order eligible candidates and explain its reasoning; the app checks every returned candidate against the eligible pool. Every displayed score can be traced to its criterion scores and weights.

The baseline engine is deterministic and rules-based. The optional AI ranking uses the configured OpenRouter model, but does not assign or change scores. It receives temporary candidate aliases, rubric weights, and numeric evidence only. It does not receive names or demographic fields. AI output is a prioritization aid; it can still be wrong or biased, so reviewers inspect the score breakdown and make every final decision.

## Run the hackathon demo

From the repository root, start the local app and API server:

```powershell
py -3 student-shortlisting\server.py
```

Open <http://localhost:8000> in a browser. The weighted-score shortlist works without an API key. To enable AI ranking, add these entries to the repository `.env` file:

```dotenv
OPENROUTER_API_KEY=your_openrouter_key
OPENROUTER_MODEL=nvidia/nemotron-3.5-super-vl:free
```

In the app, check the approval box and select **AI shortlist**. Each request includes only numeric scores, rubric weights, and temporary aliases. The free endpoint may log requests; use synthetic records for demos and do not send real student data without institutional approval. See the [model's data-use notice](https://openrouter.ai/nvidia/nemotron-3.5-super-vl:free).

Choose **Get sample CSV** to download the synthetic example, or import [`student-shortlisting/sample.csv`](student-shortlisting/sample.csv) from the workspace. Adjust the weights and shortlist controls to show how the result changes.

### CSV format

Use one row per student, a student identifier column (`student_id` or `id`), and one or more numerical criteria from 0 to 100:

```csv
student_id,academics,aptitude,portfolio,interview
STU-1042,91,88,94,86
STU-1078,84,96,81,90
```

All included rubric fields must use a 0–100 scale. Missing values remain incomplete and are held out of ranking until a reviewer resolves them. The included dataset uses synthetic IDs and scores.

## Trust, privacy, and review

- **Local processing:** CSV parsing, baseline scoring, and export happen in the browser. The local Python server only serves the app and relays an explicitly requested AI call.
- **Data minimization:** the server replaces record identifiers with temporary aliases before calling OpenRouter. Sensitive fields are ignored; use synthetic records for demos.
- **Consistent rubric:** weights and thresholds are visible and shared across the pool.
- **Human oversight:** shortlist status is labeled “Review”; the app does not reject, admit, or notify a student.
- **Limits:** a consistent formula can still encode a poor rubric or biased source scores. Reviewers must validate the criteria, data quality, and outcomes before using a shortlist.

## Repository layout

```text
student-shortlisting/  Active MeritLens demo (HTML, CSS, JavaScript, local API, sample CSV)
docs/                  Earlier ClanPly planning and verification notes
agent/, core/, vision/  Earlier ClanPly prototype source, retained for reference
ui/, config/, tests/    Earlier ClanPly prototype files
```

The repository began as a ClanPly game-assistant prototype. MeritLens is the active hackathon direction; the earlier implementation is retained while the project is being repurposed. The MeritLens demo is self-contained and does not import or run the old game-assistant code.

## Next steps for the hackathon build

1. Replace the demonstration rubric with the organizers’ exact, published selection criteria.
2. Validate score ranges and missing-data rules with the review team.
3. Test the shortlist against synthetic edge cases and inspect who is surfaced and why.
4. Add authenticated roles and secure storage only if the prototype needs a backend; do not send identifiable records to a hosted model without explicit institutional approval.
5. Keep a reviewer override and an audit trail for any future deployment.

See the [MeritLens app guide](student-shortlisting/README.md) for implementation details.
