from smogsense.agent.fallback import explain_action, pick_priorities, rules_narrative
from smogsense.agent.grounding import allowed_numbers, ungrounded_numbers
from smogsense.agent.runtime import ground_narrative
from smogsense.impact.engine import baseline_exposure, recommend_actions
from smogsense.models import HouseholdProfile, PlanNarrative, TimelineItem


def _ctx(report):
    p = HouseholdProfile(children=1, burns_incense_or_coils=True)
    b = baseline_exposure(p, report)
    acts = recommend_actions(p, report)
    return p, b, acts, allowed_numbers(report, b, acts, p)


def test_real_numbers_pass(winter_report):
    p, b, acts, allowed = _ctx(winter_report)
    a = acts[0]
    text = (
        f"AQI {winter_report.category.aqi}: cuts dose by {a.impact.exposure_reduction_pct}% "
        f"(~{round(a.impact.exposure_reduction_pct)}%), from {b.cigarettes_per_day} cigarettes."
    )
    assert ungrounded_numbers(text, allowed) == []


def test_invented_numbers_are_caught(winter_report):
    *_, allowed = _ctx(winter_report)
    assert ungrounded_numbers("This cuts exposure by 87.3% and saves 412 kg", allowed) == [
        "87.3",
        "412",
    ]


def test_everyday_numbers_are_fine(winter_report):
    *_, allowed = _ctx(winter_report)
    text = "Open windows for 15-20 minutes at 14:00; 2 children; in 2026."
    assert ungrounded_numbers(text, allowed) == []


def test_ground_narrative_replaces_only_bad_parts(winter_report):
    p, b, acts, allowed = _ctx(winter_report)
    rules = rules_narrative(winter_report, p, b, acts)
    first = acts[0]
    llm = PlanNarrative(
        headline="Today is fine.",
        health_note="Keep kids in; it is 999 times worse than usual.",
        timeline=[TimelineItem(time="14:00", activity="Walk", reason="Cleanest")] * 3,
        priority_action_ids=[first.id],
        action_explanations={first.id: "Cuts exposure by 93.7%!"},
        community_tip="Talk to neighbours.",
    )
    grounded, fixes = ground_narrative(llm, rules, allowed)
    assert fixes == 2
    assert grounded.headline == "Today is fine."
    assert grounded.health_note == rules.health_note
    assert grounded.action_explanations[first.id] == rules.action_explanations[first.id]
    # explanations exist for every action, even ones the LLM skipped
    assert set(grounded.action_explanations) >= {a.id for a in acts}


def test_fallback_explanations_cite_engine_numbers(winter_report):
    p, b, acts, allowed = _ctx(winter_report)
    for a in acts:
        assert ungrounded_numbers(explain_action(a), allowed) == [], a.id


def test_priorities_never_include_both_purifier_options(winter_report):
    p = HouseholdProfile(budget="high")
    acts = recommend_actions(p, winter_report)
    picks = {a.id for a in pick_priorities(acts)}
    assert not {"buy_purifier", "diy_filter_fan"} <= picks


def test_llm_schema_has_no_additional_properties():
    """The Gemini Developer API rejects `additionalProperties` in response schemas."""
    from smogsense.models import PlanDraft

    def keys(node):
        if isinstance(node, dict):
            for k, v in node.items():
                yield k
                yield from keys(v)
        elif isinstance(node, list):
            for v in node:
                yield from keys(v)

    assert "additionalProperties" not in set(keys(PlanDraft.model_json_schema()))


def test_plan_draft_converts_to_narrative():
    from smogsense.models import ActionExplanation, PlanDraft

    draft = PlanDraft(
        headline="h",
        health_note="n",
        timeline=[],
        priority_action_ids=["a"],
        action_explanations=[ActionExplanation(action_id="a", explanation="x")],
        community_tip="c",
    )
    assert draft.to_narrative().action_explanations == {"a": "x"}
