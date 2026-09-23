"""Static validation; behavioral fixtures are contract smoke cases, not model proof."""
from __future__ import annotations
import hashlib
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
import jsonschema
import yaml

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("jd_researcher", "evidence_mapper", "resume_reviewer")
SKILLS = ("resume-pipeline", "resume-tailoring", "resume-bullet-writer", "resume-quantifier", "tech-resume-optimizer", "resume-ats-optimizer")
SCHEMAS = ("jd-analysis", "evidence-map", "resume-draft", "review-report", "refined-experience")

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
def refinement_claim_ids(refinement):
    ids = list(refinement.get("identity_evidence_ids", []))
    summary = refinement.get("summary")
    if summary:
        ids.extend(summary.get("evidence_ids", []))
    for bullet in refinement.get("bullets", []): ids.extend(bullet.get("evidence_ids", []))
    for technology in refinement.get("technologies", []): ids.extend(technology.get("evidence_ids", []))
    return ids
def review_matches_refinement(refinement, review, evidence_status):
    confirmed_ids = {fact["id"] for fact in refinement.get("confirmed_facts", [])}
    source_ids = set(refinement.get("source_evidence_ids", []))
    available_ids = source_ids | confirmed_ids
    claim_ids = refinement_claim_ids(refinement)
    return (refinement.get("content_sha256") == canonical_hash(refinement)
            and review.get("mode") == "EXPERIENCE_REFINEMENT"
            and review.get("experience_id") == refinement.get("experience_id")
            and review.get("experience_content_sha256") == refinement.get("content_sha256")
            and review.get("jd_coverage") == "N/A"
            and review.get("verdict") == "PASS"
            and all(eid in available_ids and evidence_status.get(eid) == "VERIFIED" for eid in claim_ids))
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

    refinement = {
        "mode": "EXPERIENCE_REFINEMENT", "experience_id": "login-easy", "experience_name": "Login Easy",
        "official_title": None, "organization": "Example Software", "dates": None,
        "identity_evidence_ids": ["E-1"],
        "summary": {"text": "Implemented backend account services.", "evidence_ids": ["E-1"]},
        "source_evidence_ids": ["E-1", "E-2", "E-3"],
        "confirmed_facts": [{"id": "C-1", "text": "Designed the account data model.", "provenance": "User confirmation in discovery Q1."}],
        "bullets": [{"id": "B-1", "text": "Designed account data models and backend service logic.", "evidence_ids": ["E-1", "C-1"]}],
        "technologies": [{"name": "Spring Boot", "evidence_ids": ["E-1"]}],
        "unresolved_items": [{"id": "E-2", "status": "NEEDS_USER_CONFIRMATION", "description": "Database query method is unspecified.", "question": "Which method or database feature did you use?"}],
        "confirmation_status": "HAS_OPEN_ITEMS",
        "content_sha256": ""
    }
    refinement["content_sha256"] = canonical_hash(refinement)
    jsonschema.validate(refinement, schemas["refined-experience"])
    refinement_review = {"mode": "EXPERIENCE_REFINEMENT", "experience_id": "login-easy", "experience_content_sha256": refinement["content_sha256"], "jd_coverage": "N/A", "verdict": "PASS", "findings": []}
    jsonschema.validate(refinement_review, schemas["review-report"])
    evidence_status = {"E-1": "VERIFIED", "E-2": "NEEDS_USER_CONFIRMATION", "E-3": "NOT_SUPPORTED", "C-1": "VERIFIED"}
    require(review_matches_refinement(refinement, refinement_review, evidence_status), "refinement review binds exact artifact and verified claim evidence")
    changed_refinement = json.loads(json.dumps(refinement)); changed_refinement["bullets"][0]["text"] = "Led all account platform development."
    require(not review_matches_refinement(changed_refinement, refinement_review, evidence_status), "edited refinement invalidates the previous review hash")
    changed_refinement["content_sha256"] = canonical_hash(changed_refinement)
    require(not review_matches_refinement(changed_refinement, refinement_review, evidence_status), "rehashed edited refinement still cannot use the old review")
    unsupported_refinement = json.loads(json.dumps(refinement)); unsupported_refinement["bullets"][0]["evidence_ids"] = ["E-2"]
    unsupported_refinement["content_sha256"] = canonical_hash(unsupported_refinement)
    unsupported_review = {**refinement_review, "experience_content_sha256": unsupported_refinement["content_sha256"]}
    require(not review_matches_refinement(unsupported_refinement, unsupported_review, evidence_status), "unconfirmed refinement evidence cannot support a claim")
    must_fail({"mode":"EXPERIENCE_REFINEMENT","experience_id":"login-easy","verdict":"PASS","findings":[]}, schemas["review-report"], "refinement review missing exact artifact hash")

def fixtures_check():
    fixtures = {p.stem: load(p) for p in (ROOT / "tests/fixtures").glob("*.json")}
    expected = {"unsupported-technology", "missing-metric", "fabricated-metric", "confirmation-boundary", "ats-safety", "experience-refinement-cases"}; require(set(fixtures) == expected, "existing policy fixtures plus refinement cases")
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
    cases = fixtures["experience-refinement-cases"]["cases"]
    require(set(cases) == set("KLMNOPQRS"), "refinement behavior contract cases K-S")
    require(cases["K"]["expected"] == {"mode":"EXPERIENCE_REFINEMENT","ask_for_jd":False,"run_jd_researcher":False}, "no-JD request selects refinement")
    require(cases["L"]["expected"]["mode"] == "JOB_TAILORING" and cases["L"]["expected"]["preserve_existing_workflow"], "JD retains Job Tailoring workflow")
    require(cases["M"]["expected"]["forbidden_inference"] == ["Redis","Kafka","Kubernetes"], "no imaginary ATS technologies")
    require(cases["N"]["expected"]["method_status"] == "NEEDS_USER_CONFIRMATION" and cases["N"]["expected"]["ask_about_method"], "missing method triggers targeted confirmation")
    require(cases["O"]["expected"]["if_unavailable"] == "write a non-quantified bullet", "missing metric can remain qualitative")
    require(cases["P"]["expected"]["forbidden_claim"] == "Led the migration", "participation does not become leadership")
    require(cases["Q"]["expected"]["source_hash_unchanged"] and cases["Q"]["expected"]["output_root"] == "workspace/outputs/refinements/", "source remains immutable and output uses refinement root")
    require(cases["R"]["expected"]["old_hash_matches"] is False and cases["R"]["expected"]["modified_artifact_review_status"] == "unreviewed_until_rereviewed", "edited artifact requires new review")
    require(cases["S"]["expected"]["allowed_agents"] == ["evidence_mapper","resume_reviewer"] and cases["S"]["expected"]["forbidden_agents"] == ["jd_researcher"], "authorized refinement agent set")

def workspace_check():
    ignore_file = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    require("/workspace/" in ignore_file, "root private workspace ignore rule")
    for path in (
        "workspace/candidate/resumes",
        "workspace/candidate/projects",
        "workspace/candidate/other",
        "workspace/jobs/input",
        "workspace/outputs",
    ):
        require((ROOT / path).is_dir(), f"private workspace structure: {path}")

    examples = (
        "workspace.example/README.md",
        "workspace.example/candidate/experience-library.example.md",
        "workspace.example/jobs/input/sample-job-description.md",
        "workspace.example/outputs/README.md",
    )
    for path in examples:
        require((ROOT / path).is_file(), f"safe example exists: {path}")
    for path in examples[1:3]:
        sample = (ROOT / path).read_text(encoding="utf-8").lower()
        require("synthetic" in sample or "虚构" in sample, f"example is labeled synthetic: {path}")

    git = subprocess.run(["git", "check-ignore", "--quiet", "--no-index", "workspace/candidate/experience-library.md"], cwd=ROOT)
    require(git.returncode == 0, "private workspace path is ignored by Git")
    example_git = subprocess.run(["git", "check-ignore", "--quiet", "--no-index", examples[0]], cwd=ROOT)
    require(example_git.returncode == 1, "workspace.example remains trackable")
    tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True).stdout
    tracked_paths = [path.replace("\\", "/") for path in tracked.decode("utf-8").split("\0") if path]
    require(not any(path.startswith("workspace/") for path in tracked_paths), "private workspace has no tracked files")

    required_paths = (
        "workspace/candidate/experience-library.md",
        "workspace/jobs/input/",
        "workspace/outputs/",
        "workspace/outputs/refinements/",
    )
    documents = {
        "README.md": (ROOT / "README.md").read_text(encoding="utf-8"),
        "AGENTS.md": (ROOT / "AGENTS.md").read_text(encoding="utf-8"),
        "resume-pipeline": (ROOT / ".agents/skills/resume-pipeline/SKILL.md").read_text(encoding="utf-8"),
    }
    for name, content in documents.items():
        for path in required_paths:
            require(path in content, f"canonical workspace path in {name}: {path}")
        obsolete = re.search(r"(?i)\b(?:must|should|required to)\b[^\r\n.]{0,100}\boutside (?:the )?(?:repository|repo)\b", content)
        obsolete_zh = re.search(r"必须[^\r\n。；]{0,100}(?:仓库外|仓库之外)", content)
        require(not obsolete and not obsolete_zh, f"no mandatory external-path rule in {name}")
    pipeline = documents["resume-pipeline"]
    require("explicit" in pipeline.lower() and "workspace/outputs/" in pipeline, "pipeline documents path precedence and default output")

def refinement_check():
    pipeline = (ROOT / ".agents/skills/resume-pipeline/SKILL.md").read_text(encoding="utf-8")
    refinement = (ROOT / ".agents/skills/resume-pipeline/references/experience-refinement.md").read_text(encoding="utf-8")
    mapper = (ROOT / ".codex/agents/evidence_mapper.toml").read_text(encoding="utf-8")
    reviewer = (ROOT / ".codex/agents/resume_reviewer.toml").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    require("JOB_TAILORING" in pipeline and "EXPERIENCE_REFINEMENT" in pipeline, "pipeline keeps both modes")
    require("Do not ask for a JD just to refine an experience" in pipeline, "no-JD refinement does not require a JD")
    require("jd_researcher" in pipeline and "Do not run `jd_researcher`" in refinement, "JD research stays in Job Tailoring")
    for field in ("VERIFIED_FACTS", "TECHNOLOGIES", "RESPONSIBILITIES", "OUTCOMES", "METRICS", "OWNERSHIP", "UNCERTAINTIES", "POTENTIAL_DISCOVERY_TOPICS", "SOURCE_PROVENANCE"):
        require(field in mapper, f"refinement mapper output: {field}")
    for concern in ("invented technologies", "invented metrics", "inflated ownership", "technical inaccuracies", "JD coverage is N/A"):
        require(concern in reviewer, f"refinement reviewer checks {concern}")
    require("In Job Tailoring, reject finalization when CRITICAL findings, unresolved confirmations, or GAP-derived claims remain" in reviewer, "Job Tailoring reviewer gate remains intact")
    for artifact in ("source-evidence.json", "discovery.md", "refined-experience.json", "review-report.json", "refined-experience.md"):
        require(artifact in refinement, f"refinement artifact documented: {artifact}")
    require("## Experience Refinement Mode" in readme and "workspace/outputs/refinements/login-easy/" in readme, "README documents no-JD use and default output")
    require("Multi-Agent" in readme and "evidence_mapper" in readme and "resume_reviewer" in readme, "README documents explicit multi-agent refinement")
    require("source candidate files remain read-only" in agents and "workspace/outputs/refinements/<experience-slug>/" in agents, "permanent refinement source/output rules")

def main():
    config_check(); skills_check(); schema_check(); fixtures_check(); workspace_check(); refinement_check()
    print("PASS: configuration, YAML/link resolution, schemas/negative cases, Job Tailoring and refinement hash binding, policy fixtures K-S, and workspace design")
    print("NOTE: schema checks cannot establish semantic support, live discovery, or model/reviewer behavior.")
if __name__ == "__main__":
    try: main()
    except Exception as error: print(f"FAIL: {error}", file=sys.stderr); sys.exit(1)
