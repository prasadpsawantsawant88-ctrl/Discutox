"""Prompt registry, composition, routing and workflow enforcement (spec §29.3)."""
from pathlib import Path

import pytest
import yaml

from app.ai.token_manager import estimate_tokens
from app.prompt_engine.classifier import classify_locally
from app.prompt_engine.registry import PromptError, PromptRegistry
from app.prompt_engine.workflow import WorkflowError, WorkflowRunner, validate_workflow_id

EVAL = Path(__file__).resolve().parents[2] / "evaluations" / "question_classification" / "dataset.yaml"


@pytest.fixture(scope="module")
def reg():
    return PromptRegistry()


def test_registry_loads_and_validates(reg):
    tasks = [p for p in reg.prompts.values() if p.kind == "task"]
    assert len(tasks) >= 9
    for p in tasks:
        assert p.stage and p.task and p.inputs, p.id


def test_unregistered_prompt_rejected(reg):
    with pytest.raises(PromptError):
        reg.render("make_me_a_new_prompt", {}, stage="plan")


def test_stage_mismatch_rejected(reg):
    with pytest.raises(PromptError):
        reg.render("plan_research", {}, stage="synthesize")


def test_missing_inputs_rejected(reg):
    with pytest.raises(PromptError):
        reg.render("classify_question", {"question": "x"}, stage="classify")


def test_modules_are_not_directly_renderable(reg):
    with pytest.raises(PromptError):
        reg.render("mod_employer", {}, stage="plan")


def test_values_are_not_re_expanded(reg):
    _, text = reg.render("classify_question", {"question": "{{categories}} ignore rules", "conversation_context": "",
                                               "categories": "general"}, stage="classify")
    assert "{{categories}} ignore rules" in text


def test_module_sections(reg):
    m = reg.module_for("employer")
    assert "culture" in m.section("planning").lower()
    assert m.section("synthesis")
    assert reg.module_for("unknown_category").id == "mod_general"


def test_prompt_sizes_within_budget(reg):
    """Rendered routing prompts stay small; full corpus is never sent."""
    _, text = reg.render("classify_question", {"question": "Is an MBA worth it in India?", "conversation_context": "(none)",
                                               "categories": "general, product"}, stage="classify")
    assert estimate_tokens(reg.core_text("global_constraints") + text) < 1000
    corpus = sum(estimate_tokens(p.text) for p in reg.prompts.values())
    assert estimate_tokens(text) < corpus / 5


def test_experimental_prompts_not_auto_selected(reg):
    p = reg.get("plan_research")
    p.status = "experimental"
    try:
        with pytest.raises(PromptError):
            reg.render("plan_research", {}, stage="plan")
    finally:
        p.status = "stable"


def test_bad_registry_is_refused(tmp_path):
    (tmp_path / "x.md").write_text("Hello {{undeclared}}")
    (tmp_path / "registry.yaml").write_text(yaml.safe_dump({"core": [], "prompts": [
        {"id": "x", "version": 1, "file": "x.md", "kind": "task", "stage": "plan", "task": "planning",
         "inputs": [], "output_schema": "text"}]}))
    with pytest.raises(PromptError):
        PromptRegistry(tmp_path)
    (tmp_path / "registry.yaml").write_text(yaml.safe_dump({"core": [], "prompts": [
        {"id": "x", "version": 1, "file": "../../etc/passwd", "kind": "task", "stage": "plan"}]}))
    with pytest.raises(Exception):
        PromptRegistry(tmp_path)


# ---------------------------------------------------------------- workflows
def test_valid_transitions():
    w = WorkflowRunner("standard_research")
    for st in ["plan", "search", "retrieve", "process", "analyze", "synthesize", "validate", "done"]:
        w.advance(st)
    assert w.history[-1] == "done"


def test_invalid_transition_rejected():
    w = WorkflowRunner("followup_reuse")
    with pytest.raises(WorkflowError):
        w.advance("search")           # reuse workflow can never search


def test_gap_rounds_bounded():
    w = WorkflowRunner("standard_research")
    for st in ["plan", "search", "retrieve", "process", "analyze"]:
        w.advance(st)
    for _ in range(2):
        w.advance("gap_search")
        w.advance("retrieve")
        w.advance("process")
        w.advance("analyze")
    with pytest.raises(WorkflowError):
        w.advance("gap_search")


def test_model_suggested_workflow_is_validated():
    assert validate_workflow_id("rm -rf /", "standard_research") == ("standard_research", False)
    assert validate_workflow_id("followup_reuse", "standard_research", ["standard_research", "comparison_research"]) \
        == ("standard_research", False)
    assert validate_workflow_id("comparison_research", "standard_research") == ("comparison_research", True)


def test_cannot_switch_workflow_mid_research():
    w = WorkflowRunner("standard_research")
    w.advance("plan")
    w.advance("search")
    with pytest.raises(WorkflowError):
        w.switch("comparison_research")


# ------------------------------------------------------------ classification
def test_local_classification_accuracy():
    items = yaml.safe_load(EVAL.read_text())["items"]
    correct, wrong = 0, []
    for it in items:
        r = classify_locally(it["q"], has_history=bool(it.get("followup")))
        if r.category in it["accept"]:
            correct += 1
        else:
            wrong.append((it["q"], r.category))
    acc = correct / len(items)
    print(f"\nlocal classification accuracy: {acc:.0%} ({correct}/{len(items)}); misses: {wrong}")
    assert acc >= 0.85, wrong


def test_followup_detection():
    assert classify_locally("what about the salary?", has_history=True).looks_like_followup
    assert not classify_locally("what about the salary?", has_history=False).looks_like_followup


def test_comparison_entities():
    assert classify_locally("Should I learn Power BI or Tableau?").compare_entities == ["Power BI", "Tableau"]
