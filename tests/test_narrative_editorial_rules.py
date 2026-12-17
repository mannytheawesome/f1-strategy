"""
Guard tests for the editorial-redesign phase E prompt rewrite (2026-12-17):
NARRATIVE_SYSTEM (engine/briefing.py) and PRERACE_SYSTEM (engine/prerace.py)
were rewritten to explicitly require a condition->cost->rule chain and an
uncertainty callout wherever a cited number has a real confidence/sample-
size marker in the data pack, per CLAUDE.md's "Editorial bar" entry.

These can't be tested by calling the LLM (no API key in this environment,
and prompt-following isn't something a unit test can verify anyway) -- what
CAN be tested, and is tested here: the discipline survives future edits
(a plain string check), and every pack field name the prompt tells the
model to reference is a real field this project's own pack-building code
actually sets -- not a typo or a stale reference to something renamed.
"""
import re

import engine.briefing as briefing
import engine.prerace as prerace


class TestPromptsRequireTheEditorialDiscipline:
    def test_narrative_system_requires_condition_cost_rule(self):
        assert "CONDITION" in briefing.NARRATIVE_SYSTEM
        assert "COST" in briefing.NARRATIVE_SYSTEM
        assert "RULE" in briefing.NARRATIVE_SYSTEM

    def test_narrative_system_requires_an_uncertainty_callout(self):
        assert "UNCERTAINTY" in briefing.NARRATIVE_SYSTEM
        assert "LOW-confidence" in briefing.NARRATIVE_SYSTEM

    def test_prerace_system_requires_condition_cost_rule(self):
        assert "CONDITION" in prerace.PRERACE_SYSTEM
        assert "COST" in prerace.PRERACE_SYSTEM
        assert "RULE" in prerace.PRERACE_SYSTEM

    def test_prerace_system_requires_an_uncertainty_callout(self):
        assert "UNCERTAINTY" in prerace.PRERACE_SYSTEM
        assert "LOW-confidence" in prerace.PRERACE_SYSTEM


_PROSE_STOPWORDS = {
    "when", "the", "pack", "itself", "marks", "a", "number", "confidence",
    "or", "sample", "size", "say", "so", "plainly", "rather", "than",
    "stating", "as", "settled", "fact", "meant", "backfilled", "from",
    "another", "compound", "measurement", "not", "fit", "directly",
    "gets", "visible", "hedge", "thin", "direction", "more", "never",
    "give", "it", "same", "flat", "certainty", "well", "sampled", "one",
    "trailing", "means", "rate", "was", "and", "data", "points", "rows",
    "flags", "figure", "caveated",
}


def _referenced_field_names(text: str) -> set[str]:
    """Every bare field-ish identifier named in the UNCERTAINTY bullet only
    (up to the next "- " bullet, or end of string), e.g.
    "pit_loss_source/pit_loss_n" -> {"pit_loss_source", "pit_loss_n"}.
    Drops the wildcard segment in deg_curves.*.confidence (not a real
    field name, just how a per-compound dict is described in prose)."""
    after = text.split("UNCERTAINTY:")[1]
    next_bullet = after.find("\n- ")
    clause = after if next_bullet == -1 else after[:next_bullet]
    clause = clause.replace(".*.", ".")
    return set(re.findall(r"\b[a-z][a-z_]*[a-z]\b", clause)) - _PROSE_STOPWORDS


class TestUncertaintyFieldNamesAreReal:
    def test_narrative_systems_referenced_fields_exist_in_its_own_pack(self):
        referenced = _referenced_field_names(briefing.NARRATIVE_SYSTEM)
        # Every one of these must appear as a real dict key somewhere in
        # the module that actually builds the debrief pack (or in
        # predictor.curves_to_dict, which build_briefing_data's deg_curves
        # field is built from).
        source = open(briefing.__file__).read()
        import engine.predictor as predictor
        source += open(predictor.__file__).read()
        missing = [f for f in referenced if f"\"{f}\"" not in source and f"'{f}'" not in source]
        assert missing == [], f"prompt references fields not found in source: {missing}"

    def test_prerace_systems_referenced_fields_exist_in_its_own_pack(self):
        referenced = _referenced_field_names(prerace.PRERACE_SYSTEM)
        source = open(prerace.__file__).read()
        import engine.predictor as predictor
        source += open(predictor.__file__).read()
        missing = [f for f in referenced if f"\"{f}\"" not in source and f"'{f}'" not in source]
        assert missing == [], f"prompt references fields not found in source: {missing}"


class TestDoorsSchemaCitesRealSampleSizes:
    def test_the_doors_field_description_mentions_the_sample_sizes(self):
        desc = prerace.PRERACE_SCHEMA["properties"]["the_doors"]["description"]
        assert "pass_threshold_n" in desc
        assert "sample_size" in desc


class TestPackVersionBumpedForThePromptChange:
    """A pure prompt-text change doesn't alter the pack shape, but the only
    cache-invalidation lever this project has is PACK_VERSION (gated
    entirely on equality, see build_briefing_data's cached.get("pack_version")
    == PACK_VERSION check) -- without a bump, every already-cached narrative
    written under the OLD prompt keeps being served forever."""

    def test_both_pack_versions_are_at_least_the_known_post_rewrite_floor(self):
        assert prerace.PACK_VERSION >= 52
        assert briefing.PACK_VERSION >= 20
