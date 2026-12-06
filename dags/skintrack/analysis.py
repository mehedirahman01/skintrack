"""Ask Claude to analyse one selfie and return scores in a fixed format.

Used by scripts/analyze_photo.py (from Terminal) and, later, by the Airflow DAG.
"""

import base64
import json
from dataclasses import dataclass

import anthropic

PROMPT_VERSION = "v1"

# Every condition the AI scores on every photo (see docs/01_requirements.md).
CONDITIONS = {
    # pores and texture
    "enlarged_pores": "pores that are easy to see",
    "uneven_texture": "bumpy, 'orange peel' surface",
    "blackheads": "dark dots in pores",
    "whiteheads": "small closed white or skin-coloured bumps",
    "milia": "tiny hard white dots, often near the eyes",
    # breakouts
    "inflamed_spots": "red or pus-filled spots",
    "cysts_nodules": "large, deep, swollen bumps",
    # marks and tone
    "dark_spots": "brown spots, hyperpigmentation",
    "post_acne_marks": "flat red or brown marks left by old spots",
    "uneven_tone": "skin colour that varies across the face",
    "patchy_pigmentation": "larger darker patches, e.g. on cheeks or forehead",
    # redness
    "general_redness": "overall redness",
    "central_face_redness": "redness around nose and cheeks",
    "visible_veins": "small visible blood vessels",
    # oil and hydration
    "oiliness": "shine, greasy look",
    "dryness_flaking": "dry, flaky or rough patches",
    # scarring
    "acne_scars": "pitted or raised scars",
    # ageing and eyes
    "fine_lines": "fine lines",
    "wrinkles": "deeper lines and folds",
    "dark_circles": "darkness under the eyes",
    "puffiness": "swelling under the eyes",
}

PHOTO_ISSUES = ["no_face", "too_dark", "too_bright", "blurry", "too_far", "too_close",
                "angled", "makeup", "filter", "obstructed", "other"]

AREAS = ["forehead", "temples", "nose", "left_cheek", "right_cheek", "under_eyes",
         "around_mouth", "chin", "jawline", "whole_face"]

SYSTEM_PROMPT = f"""You analyse selfies for SkinTrack, a personal app that tracks how someone's
skin changes over weeks. Your scores are compared across many photos of the same person,
so be consistent: score only what is visible, the same way every time.

Return one item in "findings" for EVERY condition listed below (all of them, exactly once each), with:
- condition: the condition's name, exactly as written in the list
- score: 0 = not visible, 1 = barely, 2 = mild, 3 = moderate, 4 = strong, 5 = very strong
- confidence: how sure you are, given the photo (low / medium / high)
- areas: where on the face it shows, using only these words: {", ".join(AREAS)}
  (empty list if score is 0)
- note: at most 15 plain words; empty string if score is 0

Conditions:
{chr(10).join(f"- {key}: {desc}" for key, desc in CONDITIONS.items())}

Also report:
- photo_usable: is the photo good enough to score reliably
- photo_issues: what limits it, using only these words: {", ".join(PHOTO_ISSUES)}
  (empty list if none)
- skin_type_estimate: oily, dry, combination, normal, or unclear
- summary: 1 or 2 plain sentences on the most visible things, no jargon

Rules:
- Describe what you see. Do not diagnose medical conditions. If a pattern looks similar to a
  named condition (e.g. rosacea or melasma), you may say "looks similar to" in the note.
- Lighting, makeup, filters and camera angle change how skin looks. Lower your confidence
  when they get in the way, instead of guessing.
- If the photo shows no face, set photo_usable to false and score everything 0."""


# The fixed answer format. Claude's reply is guaranteed to match it.
# "Long format": one findings item per condition, instead of 21 separately named fields.
# A schema with 21 named fields, each with several fixed-choice fields, is rejected as
# "too large". So the schema guarantees the shape of each item, and _normalise() below
# checks the rest in our own code (every condition exactly once, scores 0-5, valid areas).
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "photo_usable": {"type": "boolean"},
        "photo_issues": {"type": "array", "items": {"type": "string"}},
        "skin_type_estimate": {
            "type": "string",
            "enum": ["oily", "dry", "combination", "normal", "unclear"],
        },
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "condition": {"type": "string", "enum": list(CONDITIONS)},
                    "score": {"type": "integer"},
                    "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
                    "areas": {"type": "array", "items": {"type": "string"}},
                    "note": {"type": "string"},
                },
                "required": ["condition", "score", "confidence", "areas", "note"],
                "additionalProperties": False,
            },
        },
        "summary": {"type": "string"},
    },
    "required": ["photo_usable", "photo_issues", "skin_type_estimate", "findings", "summary"],
    "additionalProperties": False,
}


# US dollars per million tokens (Anthropic list prices, Nov 2026).
PRICES = {
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50},
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00},
    "claude-opus-5-5": {"input": 4.00, "output": 20.00},
}
# Models that support the server-side fallback for the rare case a request is declined.
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5"}


@dataclass
class AnalysisResult:
    model: str
    prompt_version: str
    response: dict | None   # the AI's answer, or None if it failed
    is_valid: bool
    error: str | None
    input_tokens: int
    output_tokens: int
    cost_usd: float


def estimate_cost(model: str, usage) -> float:
    price = PRICES.get(model)
    if not price:
        return 0.0
    cached_read = getattr(usage, "cache_read_input_tokens", 0) or 0
    cached_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
    cost = (
        usage.input_tokens * price["input"]
        + cached_read * price["input"] * 0.1     # reading from the cache is ~90% cheaper
        + cached_write * price["input"] * 1.25   # writing to the cache costs a bit extra once
        + usage.output_tokens * price["output"]
    ) / 1_000_000
    return round(cost, 6)


def _check_each_condition_once(findings: list[dict]) -> list[str]:
    """Every condition in CONDITIONS must appear exactly once in the findings."""
    problems = []
    names = [f["condition"] for f in findings]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    missing = sorted(set(CONDITIONS) - set(names))
    if duplicates:
        problems.append(f"listed more than once: {duplicates}")
    if missing:
        problems.append(f"missing conditions: {missing}")
    return problems


def _check_finding(f: dict) -> list[str]:
    """Fix what can be fixed in one finding, and report what was wrong."""
    problems = []
    key = f["condition"]
    if not 0 <= f["score"] <= 5:
        problems.append(f"{key}: score {f['score']} is outside 0-5")
        f["score"] = max(0, min(5, f["score"]))
    unknown = [a for a in f["areas"] if a not in AREAS]
    if unknown:
        problems.append(f"{key}: unknown areas {unknown}")
        f["areas"] = [a for a in f["areas"] if a in AREAS]
    if f["score"] > 0 and not f["areas"]:
        problems.append(f"{key}: score {f['score']} but no areas")
    return problems


def _normalise(data: dict) -> tuple[dict, list[str]]:
    """Validate the findings and turn the long list into {condition: {...}} for easy use.

    Returns the cleaned answer and a list of problems (empty = valid).
    """
    findings = data.get("findings", [])
    problems = _check_each_condition_once(findings)
    unknown_issues = [i for i in data["photo_issues"] if i not in PHOTO_ISSUES]
    if unknown_issues:
        problems.append(f"unknown photo issues {unknown_issues}")
        data["photo_issues"] = [i for i in data["photo_issues"] if i in PHOTO_ISSUES] + ["other"]
    by_condition = {}
    for f in findings:
        problems += _check_finding(f)
        by_condition.setdefault(f["condition"], {k: v for k, v in f.items() if k != "condition"})

    cleaned = {
        "photo_quality": {"usable": data["photo_usable"], "issues": data["photo_issues"]},
        "skin_type_estimate": data["skin_type_estimate"],
        "conditions": {k: by_condition[k] for k in CONDITIONS if k in by_condition},
        "summary": data["summary"],
    }
    return cleaned, problems


def photo_request(jpeg_bytes: bytes, model: str, effort: str = "medium") -> dict:
    """Build the same scoring request for synchronous and batch inference."""
    return dict(
        model=model,
        max_tokens=16000,
        # The long, unchanging instructions go in the system prompt and are cached,
        # so repeated calls pay full price only for the new photo.
        system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {
                    "type": "base64",
                    "media_type": "image/jpeg",
                    "data": base64.standard_b64encode(jpeg_bytes).decode("utf-8"),
                }},
                {"type": "text", "text": "Analyse this selfie."},
            ],
        }],
        output_config={
            "effort": effort,
            "format": {"type": "json_schema", "schema": RESPONSE_SCHEMA},
        },
    )


def analyze_photo(jpeg_bytes: bytes, model: str = "claude-opus-5-5",
                  effort: str = "medium", client: anthropic.Anthropic | None = None) -> AnalysisResult:
    """Send one photo to Claude and return its structured analysis."""
    client = client or anthropic.Anthropic()
    request = photo_request(jpeg_bytes, model, effort)

    try:
        if model in FALLBACK_MODELS:
            # If this model declines, the API retries on a suitable fallback model in the same call.
            response = client.beta.messages.create(
                **request, betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        else:
            response = client.messages.create(**request)
    except anthropic.APIError as e:
        return AnalysisResult(model, PROMPT_VERSION, None, False, f"{type(e).__name__}: {e}", 0, 0, 0.0)

    return parse_photo_response(response, model)


def parse_photo_response(response, model: str, prompt_version: str = PROMPT_VERSION,
                         batch: bool = False) -> AnalysisResult:
    usage = response.usage
    cost = estimate_cost(model, usage)
    if batch:
        cost = round(cost / 2, 6)
    tokens_in = (usage.input_tokens + (getattr(usage, "cache_read_input_tokens", 0) or 0)
                 + (getattr(usage, "cache_creation_input_tokens", 0) or 0))

    def failed(reason: str) -> AnalysisResult:
        return AnalysisResult(model, prompt_version, None, False, reason,
                              tokens_in, usage.output_tokens, cost)

    if response.stop_reason == "refusal":
        return failed(f"declined: {getattr(response.stop_details, 'category', None)}")
    if response.stop_reason == "max_tokens":
        return failed("answer was cut off (max_tokens)")

    text = next((b.text for b in response.content if b.type == "text"), None)
    if text is None:
        return failed("no text in the answer")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return failed(f"answer was not valid JSON: {e}")

    cleaned, problems = _normalise(data)
    return AnalysisResult(model, prompt_version, cleaned, not problems,
                          "; ".join(problems) or None, tokens_in, usage.output_tokens, cost)
