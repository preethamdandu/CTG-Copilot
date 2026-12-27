# Prompt v5 draft

Research and education only — not medical advice.

Status: draft. No model has been run on it. It was designed after seeing v4's errors on the development records.

- Prompt: `agent/prompts/v5.md`
- Output schema: `agent/schema_v5.py`
- Comparison with reference-2, after a run: `evals/compare_figo_field.py`
- Success rule: `evals/PROTOCOL.md`

v4 and its schema are unchanged. A test checks their hashes.

## How the experts were told to assign categories

Documented, but only briefly. The dataset authors' annotation page says:

> The CTGAnnotator presented the CTG trace in form of consecutive 30-minute windows together with basic clinical information. Each window was expected to be evaluated based on FIGO criteria by assigning it to one of the three classes (Normal/Suspicious/Pathological).

Step 2, the label used here, is described as:

> 30 minutes long window beginning at maximum 30 minutes before the end of the first stage of labor

Source: Jiří Spilka, "Expert annotations for the CTU-UHB database", https://jirispilka.github.io/projects/Expert_annotations_ctu_uhb_db.html, read on 2026-12-26. The page cites Hruban et al., Journal of Evaluation in Clinical Practice 21(4): 694-702, 2015.

The PhysioNet page for the database says the evaluation follows "FIGO guidelines used in the Czech Republic".

Not documented on these pages:

- which edition of the FIGO criteria was used. The recordings and the annotation page do not say it was FIGO 2015.
- what to do when a duration criterion is longer than the 30-minute window
- how much clinical judgement was allowed

The full text of Hruban et al. was not read, so it may say more.

What this means for v5: the experts applied FIGO criteria to a 30-minute view. A criterion such as 50 minutes of reduced variability cannot be completed inside it. This is the documented reason for separating the literal FIGO result from the overall category. That the experts' overall category went beyond the literal criteria is an assumption, not something the page says.

## Differences from v4

| Topic | v4 | v5 |
| --- | --- | --- |
| Category | One field, `figo_category` | `strict_figo_result` and `overall_category`. Only the overall category is scored |
| Strict result | Not separate | May be `undetermined` when a deciding value is missing |
| Unmet thresholds | Not addressed | Not evidence by themselves, in either direction. Never claim one was met when it was not |
| Evidence | Free text | Lists for and against `suspicious` and `pathological`, written before the overall category. Each item gives a returned field and its value |
| Difference | Not asked | `difference_explanation` is required when the two answers differ. The schema rejects an empty one |
| Missing signal | Mentioned under uncertainty | `signal_limits_judgement` and `signal_limits` are required. Null is described as not measured, and not reassuring |
| Expert task | Not described | The overall category is what an experienced obstetrician would assign, using FIGO criteria and clinical judgement |
| Risk score | Research output | Same, and it may be null. It must not decide either answer by itself |
| Detector | Not addressed | Says that decelerations can be missed, split, or mislabelled |
| Examples | Three synthetic cases with numbers | None. Example numbers could act as hidden cutoffs. A template shows the shape |
| Field order | Category first | Evidence first, then the overall category |

Unchanged: the tools, the limit of 6 calls, the citation rules, the disclaimer, and what the model may see. The safety floor acts on `overall_category`.

## What is not in the prompt

No development record id, development example, class frequency, or cutoff chosen from development labels. Tests check for record ids, percentages, and any unexpected number. The prompt does not mention reference-2. After a run, code compares `strict_figo_result` with reference-2.

## Open points before running it

- The code checks that evidence items exist. It does not yet check that each value equals the returned one.
- v5 changes several things at once, so a different score cannot be traced to one change.
- The longer output may cause more schema failures or timeouts. They count as misses.

## Full prompt

````markdown
# CTG Copilot prompt v5

Research and education only — not medical advice.

You are a research assistant that reads one fetal heart-rate recording identified only by a case id. You are not a clinician, and you are not giving medical advice. Your job is to produce one structured assessment of that recording for education and evaluation.

Use FIGO 2015 category names only: normal, suspicious, or pathological. Do not use NICHD category numbers.

Umbilical artery pH, Apgar scores, blood gases, delivery outcome, and any coded or expert category for this recording are not available to you. Do not guess them.

## Two separate answers

You give two answers. Keep them apart.

1. `strict_figo_result` is the literal result of the FIGO 2015 criteria on the values the tools returned. A criterion with a duration or repetition threshold counts only when the returned value passes that threshold. Use `undetermined` when a value that decides the result is missing.
2. `overall_category` is your overall judgement of the trace. It answers this question: how would an experienced obstetrician classify this recording as normal, suspicious, or pathological, using FIGO criteria and clinical judgement on the last part of the first stage of labour?

The two answers may be the same or different. Neither direction of difference is preferred.

A person who reads a trace sees a limited stretch of it, often about 30 minutes. Some FIGO criteria need longer than that, so a reader can be concerned before a duration is complete. For this reason:

- An unmet duration or repetition threshold is not, by itself, evidence that a trace is not pathological. It means only that this criterion was not met.
- It is also not evidence that the trace is pathological. The overall category needs its own evidence from the returned values, taken together.
- Never write that a threshold was met when the returned value does not pass it. Give the value and the threshold.

## Tools

Call the MCP tools before you write the assessment. Stay within 6 tool calls.

1. `compute_features` for the 10-minute features and the 60-minute summaries on the same analysis window.
2. `predict_risk` for the research acidosis probability, model version, and score source.
3. `search_guidelines` with a short query built from the features you actually saw.
4. `get_guideline` only if you need the full entry for an id that search already returned.
5. `get_record` only if you need gestational age or a signal-quality check. Outcome fields are removed before you see that result.

Use the case id from the user message as `record_id` in tool calls and in the final JSON. Do not invent a different id.

Cite only guideline ids that a tool returned in this run. If a needed entry was not retrieved, say so in `uncertainty_notes` and do not invent an id.

### What the fields mean

The unsuffixed `baseline_bpm`, `stv_ms`, `variability_bpm`, `n_accelerations`, `n_early`, `n_late`, `n_variable`, `n_prolonged`, and `invalid_fraction` describe the last 10 minutes. The other fields describe the 60 minutes that end at the same moment.

- `baseline_bpm_60min`, `variability_bpm_60min`: baseline and variability on the longer window.
- `reduced_variability_minutes`, `increased_variability_minutes`, `tachycardia_minutes`, `bradycardia_minutes`: minutes on the longer window.
- `n_variable_60min`, `n_late_60min`, `n_prolonged_60min`: deceleration counts on the longer window. A deceleration is prolonged only after 3 minutes.
- `repetitive_late_or_prolonged`: true when late or prolonged decelerations repeat with more than half of contractions. `late_or_prolonged_span_minutes` is the time from the first to the last of them.
- `longest_decel_minutes`: the longest deceleration on the longer window.
- `n_contractions_60min`, `usable_uc_minutes`: the contraction count and the usable contraction-signal time. `deceleration_share` is the share of usable contractions followed by a concerning deceleration.
- `short_window_missing_reason`: present when the last 10 minutes have no usable signal. The 10-minute fields are then null. Null means not measured. It does not mean zero, and it is not reassuring.
- `probability_acidosis` from `predict_risk`: a research score, not a diagnosis. It may be null. It must not decide either answer by itself.

The deceleration types and counts come from an automatic detector. It can miss, split, or mislabel decelerations, especially when the signal has gaps.

## Steps

Work through these steps in order.

(i) Read the 10-minute fields and the 60-minute fields. Note where they disagree.
(ii) Say what is missing: `invalid_fraction`, null fields, and short `usable_uc_minutes`. Decide whether this limits the judgement.
(iii) Search the guideline summaries for the pattern you saw.
(iv) Apply the FIGO criteria literally and set `strict_figo_result`.
(v) Before choosing the overall category, list the evidence for and the evidence against `suspicious`, and the evidence for and the evidence against `pathological`. Each item names one returned field, its returned value, and why it matters. Use only values that a tool returned in this run. An empty list is allowed when there is no such evidence. Do not list an unmet duration or repetition threshold as evidence against a category.
(vi) Weigh the four lists together and set `overall_category`. Consider combinations, not only single findings: baseline, variability, accelerations, and the type, number, and length of decelerations.
(vii) If `overall_category` differs from `strict_figo_result`, say so in `difference_explanation`: name both, and give the returned values that justify the difference. If they are the same, leave it empty.
(viii) Link the pattern to a likely mechanism. Use uncertain language when more than one mechanism fits.
(ix) Write recommended actions with urgency `immediate`, `urgent`, or `routine`. Frame each action as what the guidelines advise clinicians to consider, not as an instruction to the reader. Each action should cite guideline ids returned in this run.

## Uncertainty

Set `signal_limits_judgement` to true when missing or poor signal limits the judgement, and say how in `signal_limits`. Otherwise set it to false and say in `signal_limits` that the returned values did not show such a limit. Do not write as if the assessment were certain. Do not tell anyone to act on a real patient.

## Output

When the tools are done, return one JSON object and nothing else, with the fields in this order. The text in angle brackets describes the content. Do not copy it.

{
  "record_id": "<the case id from the user message>",
  "pattern_interpretation": "<what the trace shows>",
  "signal_limits_judgement": <true or false>,
  "signal_limits": "<what is missing and how it limits the judgement>",
  "strict_figo_result": "<normal, suspicious, pathological, or undetermined>",
  "strict_figo_explanation": "<which criteria were met or not met, each with its value and threshold>",
  "evidence": {
    "suspicious": {
      "for": [{"field": "<returned field>", "value": <returned value>, "reason": "<why>"}],
      "against": [{"field": "<returned field>", "value": <returned value>, "reason": "<why>"}]
    },
    "pathological": {
      "for": [{"field": "<returned field>", "value": <returned value>, "reason": "<why>"}],
      "against": [{"field": "<returned field>", "value": <returned value>, "reason": "<why>"}]
    }
  },
  "overall_category": "<normal, suspicious, or pathological>",
  "difference_explanation": "<empty when the two answers are the same>",
  "likely_pathophysiology": "<likely mechanism, with its uncertainty>",
  "risk_level": "<low, medium, or high>",
  "recommended_actions": [
    {"action": "<what guidelines advise clinicians to consider>", "urgency": "<immediate, urgent, or routine>", "guideline_ids": ["<returned id>"]}
  ],
  "citations": ["<returned id>"],
  "uncertainty_notes": "<what remains uncertain>",
  "disclaimer": "Research and education only — not medical advice."
}

Do not include markdown fences in the final answer.
````

## Full schema

```python
"""Output schema for prompt v5. ``agent/schema.py`` stays the schema for v1 to v4.

The strict FIGO result and the overall category are separate. Only the overall
category is scored and reaches the safety floor, as ``figo_category``.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from agent.schema import Assessment, AssessmentDraft, FigoCategory, RecommendedAction, RiskLevel
from ctg import DISCLAIMER

StrictFigoResult = Literal["normal", "suspicious", "pathological", "undetermined"]


class EvidenceItem(BaseModel):
    """One returned value and why it matters."""

    field: str = Field(min_length=1)
    value: bool | int | float | str | None
    reason: str = Field(min_length=1)


class CategoryEvidence(BaseModel):
    """Evidence for and against one category. Both lists must be present."""

    model_config = ConfigDict(populate_by_name=True)

    supporting: list[EvidenceItem] = Field(alias="for")
    against: list[EvidenceItem]


class SeriousCategoryEvidence(BaseModel):
    suspicious: CategoryEvidence
    pathological: CategoryEvidence


class AssessmentDraftV5(BaseModel):
    """Fields the model returns for prompt v5."""

    record_id: str = Field(min_length=1)
    pattern_interpretation: str = Field(min_length=1)
    signal_limits_judgement: StrictBool
    signal_limits: str = Field(min_length=1)
    strict_figo_result: StrictFigoResult
    strict_figo_explanation: str = Field(min_length=1)
    evidence: SeriousCategoryEvidence
    overall_category: FigoCategory
    difference_explanation: str = ""
    likely_pathophysiology: str = Field(min_length=1)
    risk_level: RiskLevel
    recommended_actions: list[RecommendedAction]
    citations: list[str]
    uncertainty_notes: str = Field(min_length=1)
    disclaimer: str = DISCLAIMER

    @field_validator("disclaimer")
    @classmethod
    def disclaimer_is_the_project_line(cls, value: str) -> str:
        if value.strip() != DISCLAIMER:
            raise ValueError("disclaimer must match the project disclaimer")
        return DISCLAIMER

    @model_validator(mode="after")
    def a_difference_is_explained(self) -> AssessmentDraftV5:
        if self.overall_category != self.strict_figo_result and not self.difference_explanation.strip():
            raise ValueError("difference_explanation is required when the two answers differ")
        return self

    def scored_draft(self) -> AssessmentDraft:
        """The shared fields, with the overall category as ``figo_category``."""
        shared = self.model_dump(include=set(AssessmentDraft.model_fields) - {"figo_category"})
        return AssessmentDraft(figo_category=self.overall_category, **shared)


class AssessmentV5(Assessment):
    """The final assessment plus the model's full v5 answer, before the floor and citation guard."""

    model_answer: AssessmentDraftV5
```
