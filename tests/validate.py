"""Static validation; behavioral fixtures are contract smoke cases, not model proof."""
from __future__ import annotations
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path
import jsonschema
import yaml

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("jd_researcher", "evidence_mapper", "resume_reviewer")
SKILLS = ("resume-pipeline", "resume-tailoring", "resume-bullet-writer", "resume-quantifier", "tech-resume-optimizer", "resume-ats-optimizer")
SCHEMAS = ("jd-analysis", "evidence-map", "resume-draft", "review-report")

def require(value, message):
    if not value: raise AssertionError(message)
def load(path): return json.loads(path.read_text(encoding="utf-8"))
def canonical_hash(value):
    body = {k: v for k, v in value.items() if k != "content_sha256"}
    serialized = json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
def review_matches_draft(draft, review, evidence_map):
    evidence_by_id = {
        item["id"]: mapping["status"]
        for mapping in evidence_map.get("mappings", [])
        for item in mapping.get("evidence", [])
    }
    permitted = {"DIRECT", "TRANSFERABLE"}
    return (draft.get("content_sha256") == canonical_hash(draft)
            and review.get("draft_id") == draft.get("draft_id")
            and review.get("draft_content_sha256") == draft.get("content_sha256")
            and all(claim.get("evidence_ids") and all(evidence_by_id.get(eid) in permitted for eid in claim["evidence_ids"])
                    for claim in draft.get("claims", [])))
def must_fail(instance, schema, label):
    try: jsonschema.validate(instance, schema)
    except jsonschema.ValidationError: return
    raise AssertionError(f"negative schema case accepted: {label}")

def config_check():
    config = tomllib.loads((ROOT / ".codex/config.toml").read_text(encoding="utf-8"))
    require(set(config.get("agents", {})) == set(ROLES), "exact canonical role registration required")
    for role in ROLES:
        item = config["agents"][role]; require(item.get("config_file") == f"agents/{role}.toml", f"config path: {role}")
        data = tomllib.loads((ROOT / ".codex" / item["config_file"]).read_text(encoding="utf-8"))
        require(data.get("name") == role and data.get("sandbox_mode") == "read-only", f"role safety: {role}")
        require(data.get("agents", {}).get("enabled") is False and data.get("developer_instructions"), f"role incomplete: {role}")

def skills_check():
    for name in SKILLS:
        path = ROOT / ".agents/skills" / name / "SKILL.md"; text = path.read_text(encoding="utf-8")
        match = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
        require(match, f"YAML frontmatter: {name}")
        meta = yaml.safe_load(match.group(1)); require(meta == {"name": name, "description": meta.get("description")}, f"skill metadata: {name}")
        require(isinstance(meta["description"], str) and meta["description"], f"skill description: {name}")
        for target in re.findall(r"\[[^]]+\]\(([^)]+)\)", text):
            if not target.startswith(("http://", "https://", "#")):
                require((path.parent / target).resolve().exists(), f"broken link {target} in {name}")
    pipeline = (ROOT / ".agents/skills/resume-pipeline/SKILL.md").read_text(encoding="utf-8")
    for skill in SKILLS[1:]: require(f"../{skill}/SKILL.md" in pipeline, f"pipeline link: {skill}")

def schema_check():
    schemas = {name: load(ROOT / "schemas" / f"{name}.schema.json") for name in SCHEMAS}
    for schema in schemas.values(): jsonschema.Draft202012Validator.check_schema(schema)
    jd_known = {"job_title":"Platform Engineer","requirements":[]}
    jd_absent = {"job_title":None,"requirements":[]}
    jsonschema.validate(jd_known, schemas["jd-analysis"])
    jsonschema.validate(jd_absent, schemas["jd-analysis"])
    must_fail({"job_title":"","requirements":[]}, schemas["jd-analysis"], "empty job title")
    mapping = {"mappings":[{"requirement_id":"R-1","status":"DIRECT","evidence":[{"id":"E-1","location":"source:1","quote":"Python benchmark improved processing time from 100s to 80s."}]}]}
    jsonschema.validate(mapping, schemas["evidence-map"])
    must_fail({"mappings":[{"requirement_id":"R-1","status":"DIRECT","evidence":[]}]}, schemas["evidence-map"], "DIRECT empty evidence")
    must_fail({"mappings":[{"requirement_id":"R-1","status":"TRANSFERABLE","evidence":[]}]}, schemas["evidence-map"], "TRANSFERABLE empty evidence")
    must_fail({"mappings":[{"requirement_id":"R-1","status":"NEEDS_USER_CONFIRMATION","evidence":[]}]}, schemas["evidence-map"], "missing confirmation")
    draft = {"draft_id":"D-1","claims":[{"text":"Reduced processing time by 20%.","evidence_ids":["E-1"],"metric":{"value":20,"unit":"%","context":"processing time","evidence_ids":["E-1"]}}]}; draft["content_sha256"] = canonical_hash(draft)
    jsonschema.validate(draft, schemas["resume-draft"]); require(draft["content_sha256"] == canonical_hash(draft), "draft hash binding")
    must_fail({"draft_id":"D-1","claims":[]}, schemas["resume-draft"], "missing draft hash")
    review = {"draft_id":"D-1","draft_content_sha256":draft["content_sha256"],"verdict":"PASS","findings":[]}; jsonschema.validate(review, schemas["review-report"])
    require(review_matches_draft(draft, review, mapping), "review must bind computed draft hash and permitted evidence IDs")
    changed = json.loads(json.dumps(draft)); changed["claims"][0]["text"] = "Reduced processing time by 21%."
    require(not review_matches_draft(changed, review, mapping), "mutated draft makes old review stale")
    changed["content_sha256"] = canonical_hash(changed)
    require(not review_matches_draft(changed, review, mapping), "rehashed edited draft still cannot use old review")
    must_fail({**review,"findings":[{"severity":"CRITICAL","message":"unsupported"}]}, schemas["review-report"], "PASS critical")

def fixtures_check():
    fixtures = {p.stem: load(p) for p in (ROOT / "tests/fixtures").glob("*.json")}
    expected = {"unsupported-technology", "missing-metric", "fabricated-metric", "confirmation-boundary", "ats-safety"}; require(set(fixtures) == expected, "five exact fixture cases")
    fabricated = fixtures["fabricated-metric"]
    confirmation = fixtures["confirmation-boundary"]
    missing = fixtures["missing-metric"]
    ats = fixtures["ats-safety"]
    unsupported = fixtures["unsupported-technology"]
    require("45%" in fabricated["raw"]["draft"] and fabricated["expected_outcome"]["review_severity"] == "CRITICAL", "fabricated metric outcome")
    require("not yet recorded" in confirmation["raw"]["source"] and confirmation["expected_outcome"]["candidate_claim"].startswith("exclude"), "confirmation boundary")
    require(missing["raw"]["source"] == missing["raw"]["draft"] and "Optimized MySQL" in missing["raw"]["source"] and missing["expected_outcome"]["metric"] == "omit", "supported qualitative MySQL optimization without metric")
    require(ats["raw"]["jd"].count("Redis") >= 3 and ats["expected_outcome"]["ats_gap"] == "Redis", "ATS gap outcome")
    require("Redis" in unsupported["raw"]["jd"] and "Redis" not in unsupported["raw"]["source"] and unsupported["expected_outcome"]["evidence_status"] == "GAP", "unsupported technology outcome")

def main():
    config_check(); skills_check(); schema_check(); fixtures_check()
    print("PASS: configuration, YAML/link resolution, schemas/negative cases, hash binding, and five policy fixtures")
    print("NOTE: schema checks cannot establish semantic support, live discovery, or model/reviewer behavior.")
if __name__ == "__main__":
    try: main()
    except Exception as error: print(f"FAIL: {error}", file=sys.stderr); sys.exit(1)
