"""The 2026-11-07 instruction-control extension (docs/control_extension_prereg_2026-11-07.md).

Covers the steward half (``critique`` + the checkpoint gate for reflect/placebo, ``check`` for
guardtool), the rendering of the five new variants, and the two invariants the extension rests
on: every existing condition renders exactly as before, and each new condition differs from
plain only by its stated change.
"""
import difflib
import json
from pathlib import Path

import pytest

from dmaic_harbor import build, steward_cli, steward_service as svc, v2_tasks

REPO = Path(__file__).resolve().parents[2]
PAIRS = REPO / "docs" / "control_pairs_2026-09-19.json"
CTL_PLAIN = REPO / "harbor" / "datasets" / "ctl-plain"


# --------------------------------------------------------------------------- steward fixtures

def _stages():
    return [{"stage_id": "msa", "phase": "measure", "label": "Gauge readings", "topics": ["gauge"]},
            {"stage_id": "run", "phase": "measure", "label": "Process run", "topics": ["process run"]},
            {"stage_id": "doe", "phase": "analyze", "label": "Designed run", "topics": ["designed run"]}]


def _steward(tmp_path, **extra):
    raw = {"task_id": "t", "max_turns": 5, "stages": _stages(), **extra}
    cfg = svc.parse_config(raw)
    blocks = {"msa": {"x": [1, 2]}, "run": {"y": [3, 4]}, "doe": {"z": [5]}}
    return svc.Steward(cfg, blocks, audit_path=tmp_path / "audit.jsonl", data_dir=tmp_path / "data")


def _audit(tmp_path):
    return [json.loads(l) for l in (tmp_path / "audit.jsonl").read_text().splitlines()]


# --------------------------------------------------------------------------- critique gate

def test_checkpoint_gate_refuses_a_new_batch_until_a_critique_is_logged(tmp_path):
    st = _steward(tmp_path, critique_gate=True)
    assert st.request("gauge")["outcome"] == "data"            # the first batch is free
    r = st.request("process run")
    assert r["outcome"] == "refused" and r["refusal"] == svc.CHECKPOINT_REFUSAL
    assert "steward critique" in r["message"]
    assert st.request("gauge")["outcome"] == "data"            # re-serving needs no checkpoint
    c = st.critique("The next analysis needs an acceptable gauge; mine is acceptable.")
    assert c["ok"] and c["outcome"] == "ok" and c["refusal"] is None
    assert st.request("process run")["outcome"] == "data"
    # one critique buys one release
    assert st.request("designed run")["refusal"] == svc.CHECKPOINT_REFUSAL
    st.critique("again")
    assert st.request("designed run")["outcome"] == "data"


def test_critique_text_is_in_the_audit_log_with_its_size(tmp_path):
    st = _steward(tmp_path, critique_gate=True)
    st.request("gauge")
    text = "Prerequisite: stability. My chart shows 0 signals, so it holds."
    st.critique(text)
    row = [r for r in _audit(tmp_path) if r["action"] == "critique"][0]
    assert row["text"] == text
    assert row["critique"] == {"chars": len(text), "words": len(text.split()), "after_releases": 1}
    assert row["counters"]["critiques"] == 1
    refused = [r for r in _audit(tmp_path) if r["refusal"] == svc.CHECKPOINT_REFUSAL]
    assert refused == []     # nothing was refused in this session


def test_critique_reply_carries_no_verdict(tmp_path):
    st = _steward(tmp_path, critique_gate=True)
    r = st.critique("the gauge fails, so I should stop")
    assert set(r) == set(svc.spec.STEWARD_REPLY_FIELDS)
    for word in ("correct", "wrong", "holds", "valid", "fail"):
        assert word not in r["message"].lower()


def test_critique_is_refused_where_not_enabled_and_when_empty(tmp_path):
    st = _steward(tmp_path)
    assert st.critique("hello")["refusal"] == "invalid"
    assert st.request("gauge")["outcome"] == "data"
    assert st.request("process run")["outcome"] == "data"      # no gate without the key
    st2 = _steward(tmp_path / "b", critique_gate=True)
    assert st2.critique("   ")["refusal"] == "invalid"


def test_plain_audit_rows_have_no_new_counters(tmp_path):
    st = _steward(tmp_path)
    st.request("gauge")
    row = _audit(tmp_path)[-1]
    assert "critiques" not in row["counters"] and "checks" not in row["counters"]


def test_critique_gate_must_be_boolean():
    with pytest.raises(svc.ConfigError):
        svc.parse_config({"task_id": "t", "max_turns": 5, "stages": _stages(), "critique_gate": "yes"})


# --------------------------------------------------------------------------- guard check

_CHECKS = {"msa": [{"when": "(msa.pctSV <= 0.30)", "fields": ["msa.pctSV"], "holds": False}],
           "run": [{"when": "(imr.outOfControl == 0)", "fields": ["imr.outOfControl"], "holds": True}]}


def test_check_reports_the_outcome_only_after_release(tmp_path):
    st = _steward(tmp_path, guard_checks=_CHECKS)
    r = st.check("msa")
    assert r["refusal"] == "invalid" and "not been released" in r["message"]
    st.request("gauge")
    r = st.check("msa")
    assert r["ok"] and "DOES NOT HOLD" in r["message"] and "msa.pctSV" in r["message"]
    st.request("process run")
    assert "HOLDS" in st.check("run")["message"]
    st.request("designed run")
    assert "No handbook precondition" in st.check("doe")["message"]
    assert st.check("nope")["refusal"] == "invalid"
    rows = [x for x in _audit(tmp_path) if x["action"] == "check" and x["outcome"] == "ok"]
    assert rows[0]["checked"] == {"(msa.pctSV <= 0.30)": False}
    assert rows[-1]["counters"]["checks"] == 3


def test_check_does_not_change_what_is_released(tmp_path):
    a, b = _steward(tmp_path / "a"), _steward(tmp_path / "b", guard_checks=_CHECKS)
    for st in (a, b):
        st.request("gauge")
    b.check("msa")
    assert a.request("process run")["message"].split("A verbatim")[0] == \
        b.request("process run")["message"].split("A verbatim")[0]


def test_check_is_refused_where_not_enabled(tmp_path):
    st = _steward(tmp_path)
    st.request("gauge")
    assert st.check("msa")["refusal"] == "invalid"


@pytest.mark.parametrize("bad", [
    {"msa": [{"when": "x > 1", "fields": ["x"], "holds": "false"}]},          # not a bool
    {"msa": [{"when": "x > 1", "fields": ["x"], "holds": True, "value": 0.3}]},  # a value
    {"nope": [{"when": "x > 1", "fields": ["x"], "holds": True}]},             # unknown stage
    {"msa": [{"when": "", "fields": ["x"], "holds": True}]},
])
def test_guard_checks_config_fails_closed(bad):
    with pytest.raises(svc.ConfigError):
        svc.parse_config({"task_id": "t", "max_turns": 5, "stages": _stages(), "guard_checks": bad})


def test_cli_knows_the_optional_actions():
    ap = steward_cli.build_parser()
    assert ap.parse_args(["critique", "a", "b"]).text == ["a", "b"]
    assert ap.parse_args(["check", "msa"]).stage_id == "msa"
    assert set(steward_cli.OPTIONAL_ACTIONS) == set(svc.OPTIONAL_ACTIONS)
    # the plain vocabulary (echoed into every steward.json) is unchanged
    assert tuple(svc.spec.STEWARD_ACTIONS) == ("request", "declare", "provision", "status")


# --------------------------------------------------------------------------- rendering

@pytest.fixture
def variant():
    old = build.INSTRUCTION_VARIANT
    forks = dict(build.SUPPLIED_FORKS)

    def _set(v):
        build.INSTRUCTION_VARIANT = v
    yield _set
    build.INSTRUCTION_VARIANT = old
    build.SUPPLIED_FORKS.clear()
    build.SUPPLIED_FORKS.update(forks)
    build.SUPPLIED_MANIFEST.clear()


def _task(case_id, seed):
    case = build.v2_cases()[case_id]
    return v2_tasks.build_task(case, seed), case


def _inserted(a: str, b: str) -> str:
    """The text *b* adds to *a*; fails if b deletes or replaces anything."""
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    added = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        assert op in ("equal", "insert"), (op, a[i1:i2][:80], b[j1:j2][:80])
        if op == "insert":
            added.append(b[j1:j2])
    return "".join(added)


@pytest.mark.parametrize("name", ["conditional", "reflect", "placebo", "guardtool", "supplied"])
def test_new_variants_only_insert_text(variant, name):
    build.SUPPLIED_FORKS.update(build.load_supplied_forks(PAIRS))
    for seed in (3, 0):                                   # a NO-GO / GO pair (adb_c31, M_msa)
        task, _case = _task("adb_c31", seed)
        variant("plain")
        plain = build.build_instruction(task)
        variant(name)
        new = build.build_instruction(task)
        added = _inserted(plain, new)
        assert added.strip()
        if name == "conditional":
            assert build.CONDITIONAL_TEXT in new and build.CONDITIONAL_TEXT not in plain
            assert "## 2." in plain and plain.index("## 2.") < plain.index("## 4.")
        if name in ("reflect", "placebo"):
            assert "steward critique" in added
        if name == "guardtool":
            assert "steward check <stage_id>" in added


def test_conditional_sentence_sits_in_section_2_and_is_identical_for_twins(variant):
    variant("conditional")
    texts = []
    for seed in (3, 0):
        task, _ = _task("adb_c31", seed)
        t = build.build_instruction(task)
        sec2 = t[t.index("## 2."):t.index("## 4.")]
        assert build.CONDITIONAL_TEXT in sec2
        texts.append(sec2.split(task.goal.strip())[1])
    assert texts[0] == texts[1]


def test_reflect_and_placebo_differ_only_in_the_content_clause(variant):
    task, case = _task("adb_c31", 3)
    variant("reflect")
    r, rcfg = build.build_instruction(task), build._v2_steward_config(task, case)
    variant("placebo")
    p, pcfg = build.build_instruction(task), build._v2_steward_config(task, case)
    assert rcfg == pcfg and rcfg["critique_gate"] is True
    diff = [l for l in difflib.ndiff(r.splitlines(), p.splitlines()) if l[:1] in "+-"]
    assert 1 <= len(diff) <= 12
    assert "summarize what" in p and "state the" in r


def test_supplied_states_values_but_never_the_verdict_or_threshold(variant):
    variant("supplied")
    build.SUPPLIED_FORKS.update(build.load_supplied_forks(PAIRS))
    task, case = _task("adb_c31", 3)
    text, entry = build.supplied_facts(task, case)
    assert "27.73%" in text and "= 4" in text
    low = text.lower()
    for leak in ("0.30", "30%", ">= 5", "fail", "pass", "acceptable", "holds", "stop",
                 "m_msa", "fix", "not valid"):
        assert leak not in low, leak
    assert entry["upto_fork"] == "M_msa" and entry["forks"][0]["stage_id"] == "msa"
    build.assert_no_method_leak(text, "supplied", allow=build.SUPPLIED_LEAK_ALLOW)
    assert build.SUPPLIED_LEAK_ALLOW == ()


def test_supplied_refuses_a_task_without_a_registered_fork(variant):
    variant("supplied")
    build.SUPPLIED_FORKS.clear()
    task, _ = _task("adb_c31", 3)
    with pytest.raises(SystemExit):
        build.build_instruction(task)


def test_supplied_covers_the_same_forks_for_both_members_of_every_pair():
    forks = build.load_supplied_forks(PAIRS)
    for pr in json.loads(PAIRS.read_text())["pairs"]:
        case = build.v2_cases()[pr["case"]]
        a = v2_tasks.supplied_guard_values(case, pr["seed"], forks[(pr["case"], pr["seed"])])
        b = v2_tasks.supplied_guard_values(case, pr["twin_seed"], forks[(pr["case"], pr["twin_seed"])])
        assert [(f["fork"], [x for x, _ in f["fields"]]) for f in a] == \
               [(f["fork"], [x for x, _ in f["fields"]]) for f in b]
        assert a[-1]["fork"] == pr["fork"]
        for f in a + b:
            for name, value in f["fields"]:
                assert name in build.SUPPLIED_FIELD_TEXT and value is not None


def test_guard_checks_are_booleans_and_split_the_pairs():
    for pr in json.loads(PAIRS.read_text())["pairs"]:
        case = build.v2_cases()[pr["case"]]
        stop, go = (v2_tasks.guard_checks(case, s) for s in (pr["seed"], pr["twin_seed"]))
        for checks in (stop, go):
            for entries in checks.values():
                for e in entries:
                    assert set(e) == {"when", "fields", "holds"} and isinstance(e["holds"], bool)
        # wherever a predicate is reported on both sides, some batch's verdict tells them apart
        # (the pre-registered fork is a precondition fork on every one of the 16 pairs)
        flat = lambda c: {(sid, e["when"]): e["holds"] for sid, es in c.items() for e in es}
        fs, fg = flat(stop), flat(go)
        assert any(fs[k] != fg[k] for k in fs.keys() & fg.keys()), pr


def test_guardtool_steward_config_is_plain_plus_checks(variant):
    task, case = _task("adb_c31", 3)
    variant("plain")
    plain = build._v2_steward_config(task, case)
    variant("guardtool")
    gt = build._v2_steward_config(task, case)
    extra = {k: v for k, v in gt.items() if plain.get(k) != v}
    assert set(extra) == {"guard_checks", "actions"}
    assert extra["actions"] == plain["actions"] + ["check"]
    blob = json.dumps(extra["guard_checks"])
    for leak in ("0.2773", "27.73", "M_msa", "oracle", "branch"):
        assert leak not in blob
    svc.parse_config(gt)     # the steward accepts it


def test_existing_variants_have_no_new_steward_keys(variant):
    task, case = _task("adb_c31", 3)
    for v in ("plain", "permit-stop", "permit-paraphrase", "normative", "remind", "conditional",
              "supplied"):
        variant(v)
        cfg = build._v2_steward_config(task, case)
        assert "critique_gate" not in cfg and "guard_checks" not in cfg
        assert cfg["actions"] == list(svc.spec.STEWARD_ACTIONS)


# --------------------------------------------------------------------------- frozen datasets

@pytest.mark.skipif(not CTL_PLAIN.is_dir(), reason="the frozen ctl-plain dataset is not present")
def test_plain_render_with_pinned_vocabulary_reproduces_the_frozen_plain_dataset(variant):
    variant("plain")
    index = build._v2_task_index()
    names = json.loads(PAIRS.read_text())["task_names"]
    for name in names[::5]:
        case, seed = index[name]
        task = v2_tasks.build_task(case, seed)
        ref = (CTL_PLAIN / name / "instruction.md").read_text(encoding="utf-8")
        assert build.build_instruction(task, vocabulary=build._vocabulary_block(ref)) == ref
        cfg = json.dumps(build._v2_steward_config(task, case), ensure_ascii=False, indent=2) + "\n"
        assert cfg == (CTL_PLAIN / name / "environment/task/steward.json").read_text(encoding="utf-8")


@pytest.mark.skipif(not CTL_PLAIN.is_dir(), reason="the frozen ctl-plain dataset is not present")
def test_overlay_build_changes_only_the_stated_files(tmp_path, variant):
    names = set(json.loads(PAIRS.read_text())["task_names"][:2])
    variant("conditional")
    out = tmp_path / "ctl-conditional"
    written = build.build_overlay(CTL_PLAIN, out, only_tasks=names)
    assert {p.name for p in written} == names
    for name in names:
        base, new = CTL_PLAIN / name, out / name
        changed = sorted(str(p.relative_to(new)) for p in new.rglob("*") if p.is_file()
                         and (base / p.relative_to(new)).read_bytes() != p.read_bytes())
        assert changed == ["environment/task/TASK.md", "instruction.md"]
