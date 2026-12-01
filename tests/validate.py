"""Static validation; behavioral fixtures are contract smoke cases, not model proof."""
from __future__ import annotations
import json
import re
import subprocess
import sys
import tomllib
from datetime import datetime
from pathlib import Path
import jsonschema
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from scripts.artifact_utils import canonical_hash, validate_job, validate_refinement
from architecture_rules import (find_cycles, find_duplicate_definitions, find_forwarding_imports,
                                find_layer_violations, find_missing_entrypoints, find_rogue_writers,
                                read_modules)
ROLES = ("jd_researcher", "evidence_mapper", "resume_reviewer")
SKILLS = ("resume-pipeline", "resume-tailoring", "resume-bullet-writer", "resume-quantifier", "tech-resume-optimizer", "resume-ats-optimizer", "resume-layout")
SCHEMAS = ("jd-analysis", "evidence-map", "resume-draft", "review-report", "refined-experience", "evidence-catalog", "quality-plan")

# Rule ownership: every rule family names one authoritative document. The owner
# states the rule; other documents point at the owner instead of restating it.
INSTRUCTION_DOCS = {
    "agents": "AGENTS.md",
    "pipeline": ".agents/skills/resume-pipeline/SKILL.md",
    "evidence": ".agents/skills/resume-pipeline/references/evidence-contract.md",
    "runtime": ".agents/skills/resume-pipeline/references/runtime-operations.md",
    "refinement": ".agents/skills/resume-pipeline/references/experience-refinement.md",
    "completeness": ".agents/skills/resume-pipeline/references/content-completeness.md",
    "layout": ".agents/skills/resume-layout/SKILL.md",
    "readme": "README.md",
    "evidence_mapper": ".codex/agents/evidence_mapper.toml",
    "resume_reviewer": ".codex/agents/resume_reviewer.toml",
    "jd_researcher": ".codex/agents/jd_researcher.toml",
}

# Markers that prove each rule family still lives in its owner document.
RULE_OWNERS = {
    "authorization": ("agents", ("Multi-Agent authorization", "explicitly authorizes Multi-Agent")),
    "private_workspace": ("agents", ("workspace/candidate/experience-library.md",
                                     "workspace/candidate/refined-experiences/",
                                     "workspace/jobs/input/",
                                     "workspace/outputs/refinements/<experience-slug>/",
                                     "read-only by default")),
    "orchestration": ("pipeline", ("IMPROVE_EXPERIENCE", "APPLY_TO_JOB", "internal intent",
                                   "refined-experiences/", "experience-library.md",
                                   "<experience-slug>.review.json", "automatically persist",
                                   "NEEDS_USER_CONFIRMATION")),
    "truthfulness": ("evidence", ("TRUTH > RELEVANCE > IMPACT > WRITING QUALITY > ATS",
                                  "VERIFIED", "NOT_SUPPORTED", "DIRECT", "TRANSFERABLE",
                                  "GAP", "NEEDS_USER_CONFIRMATION")),
    "runtime": ("runtime", ("canonical_hash", "ensure_ascii=True", "allow_nan=False",
                            "run_state", "Invalidation rules")),
    "experience_workflow": ("refinement", ("does not need a JD", "Do not run `jd_researcher`",
                                           "source-evidence.json", "discovery.md",
                                           "refined-experience.json", "review-report.json",
                                           "reviewed_at", "refined-experience.md",
                                           "workspace/outputs/refinements/")),
    "visual_acceptance": ("layout", ("presentation-report.json", "visual_qa", "UNVERIFIED",
                                     "visual PASS")),
}

# A document that touches a rule must name the owner, so a reader can navigate
# to the single source instead of finding a second copy.
OWNER_REFERENCES = {
    "agents": ("resume-pipeline/SKILL.md", "evidence-contract.md"),
    "pipeline": ("evidence-contract.md", "runtime-operations.md", "experience-refinement.md",
                 "content-completeness.md", "resume-layout/SKILL.md"),
    "refinement": ("runtime-operations.md", "evidence-contract.md"),
    "layout": ("runtime-operations.md", "evidence-contract.md"),
    "readme": ("resume-pipeline/SKILL.md", "evidence-contract.md", "runtime-operations.md",
               "resume-layout/SKILL.md"),
    "evidence_mapper": ("resume-pipeline/SKILL.md", "evidence-contract.md"),
    "resume_reviewer": ("resume-pipeline/SKILL.md", "evidence-contract.md"),
    "jd_researcher": ("resume-pipeline/SKILL.md",),
}

# A rule with one exact wording has exactly one home. These markers must not be
# restated anywhere else in the instruction layer.
SINGLE_DEFINITION_MARKERS = (
    "TRUTH > RELEVANCE > IMPACT > WRITING QUALITY > ATS",
    "allow_nan=False",
)

def require(value, message):
    if not value: raise AssertionError(message)
def load(path): return json.loads(path.read_text(encoding="utf-8"))
def valid_review_timestamp(value):
    if not isinstance(value, str): return False
    try: parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError: return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None
def review_matches_draft(draft, review, evidence_map):
    return validate_job(draft, evidence_map=evidence_map, review=review, require_pass=True)["can_finalize"]

def refinement_claim_ids(refinement):
    ids = list(refinement.get("identity_evidence_ids", []))
    summary = refinement.get("summary")
    if summary:
        ids.extend(summary.get("evidence_ids", []))
    for bullet in refinement.get("bullets", []): ids.extend(bullet.get("evidence_ids", []))
    for technology in refinement.get("technologies", []): ids.extend(technology.get("evidence_ids", []))
    for metric in refinement.get("metrics", []): ids.extend(metric.get("evidence_ids", []))
    return ids
def review_matches_refinement(refinement, review, evidence_status):
    ids = refinement_claim_ids(refinement)
    return (validate_refinement(refinement, review, require_pass=True)["can_finalize"]
            and all(evidence_status.get(eid) == "VERIFIED" for eid in ids))

def must_fail(instance, schema, label, format_checker=None):
    try: jsonschema.validate(instance, schema, format_checker=format_checker)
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
        "source_evidence_ids": ["E-1", "E-3", "E-4"],
        "source_evidence": [
            {"id": "E-1", "status": "VERIFIED", "category": "RESPONSIBILITY", "fact": "Implemented backend account services.", "source_file": "workspace.example/candidate/experience-library.example.md", "source_location": "Login Easy, bullet 1", "quote": "Implemented account services for the sample product."},
            {"id": "E-3", "status": "VERIFIED", "category": "TECHNOLOGY", "fact": "Used Spring Boot for the sample service.", "source_file": "workspace.example/candidate/experience-library.example.md", "source_location": "Login Easy, bullet 2", "quote": "Built the service with Spring Boot."},
            {"id": "E-4", "status": "VERIFIED", "category": "METRIC", "fact": "Sample endpoint response time was 120 milliseconds.", "source_file": "workspace.example/candidate/experience-library.example.md", "source_location": "Login Easy, metric note", "quote": "Sample endpoint response time: 120 ms."}
        ],
        "confirmed_facts": [{"id": "C-1", "text": "Designed the account data model.", "confirmation_status": "CONFIRMED", "provenance": {"question": "What part of the account model did you design?", "answer": "I designed the account data model."}}],
        "bullets": [{"id": "B-1", "text": "Designed account data models and backend service logic.", "evidence_ids": ["E-1", "C-1"]}],
        "technologies": [{"name": "Spring Boot", "evidence_ids": ["E-3"]}],
        "metrics": [{"id": "M-1", "value": 120, "unit": "ms", "context": "sample endpoint response time", "evidence_ids": ["E-4"]}],
        "unresolved_items": [{"id": "Q-2", "status": "NEEDS_USER_CONFIRMATION", "description": "Database query method is unspecified.", "question": "Which method or database feature did you use?", "blocking": False}],
        "confirmation_status": "HAS_OPEN_ITEMS",
        "content_sha256": ""
    }
    refinement["content_sha256"] = canonical_hash(refinement)
    jsonschema.validate(refinement, schemas["refined-experience"])
    missing_source_ref = json.loads(json.dumps(refinement)); missing_source_ref["source_evidence"][0]["source_file"] = ""
    must_fail(missing_source_ref, schemas["refined-experience"], "refined fact missing source file")
    missing_metric_evidence = json.loads(json.dumps(refinement)); missing_metric_evidence["metrics"][0]["evidence_ids"] = []
    must_fail(missing_metric_evidence, schemas["refined-experience"], "refined metric missing evidence ID")
    refinement_review = {"mode": "EXPERIENCE_REFINEMENT", "experience_id": "login-easy", "experience_content_sha256": refinement["content_sha256"], "jd_coverage": "N/A", "reviewed_at": "2026-09-23T00:00:00Z", "verdict": "PASS", "findings": []}
    jsonschema.validate(refinement_review, schemas["review-report"])
    must_fail({key: value for key, value in refinement_review.items() if key != "reviewed_at"}, schemas["review-report"], "refinement review missing review timestamp")
    require(valid_review_timestamp(refinement_review["reviewed_at"]) and not valid_review_timestamp("not-a-timestamp"), "review timestamp must be a valid timezone-aware ISO date-time")
    pending_review = {"mode": "EXPERIENCE_REFINEMENT", "experience_id": "login-easy", "experience_content_sha256": refinement["content_sha256"], "jd_coverage": "N/A", "verdict": "PENDING", "findings": []}
    jsonschema.validate(pending_review, schemas["review-report"])
    evidence_status = {"E-1": "VERIFIED", "E-3": "VERIFIED", "E-4": "VERIFIED", "C-1": "VERIFIED"}
    require(review_matches_refinement(refinement, refinement_review, evidence_status), "refinement review binds exact artifact, provenance, confirmation, and verified claim evidence")
    require(not review_matches_refinement(refinement, pending_review, evidence_status), "pending independent review prevents persistence")
    changed_refinement = json.loads(json.dumps(refinement)); changed_refinement["bullets"][0]["text"] = "Led all account platform development."
    require(not review_matches_refinement(changed_refinement, refinement_review, evidence_status), "edited refinement invalidates the previous review hash")
    changed_refinement["content_sha256"] = canonical_hash(changed_refinement)
    require(not review_matches_refinement(changed_refinement, refinement_review, evidence_status), "rehashed edited refinement still cannot use the old review")
    unsupported_refinement = json.loads(json.dumps(refinement)); unsupported_refinement["bullets"][0]["evidence_ids"] = ["E-2"]
    unsupported_refinement["content_sha256"] = canonical_hash(unsupported_refinement)
    unsupported_review = {**refinement_review, "experience_content_sha256": unsupported_refinement["content_sha256"]}
    require(not review_matches_refinement(unsupported_refinement, unsupported_review, evidence_status), "unconfirmed refinement evidence cannot support a claim")
    blocking_refinement = json.loads(json.dumps(refinement)); blocking_refinement["unresolved_items"][0]["blocking"] = True
    blocking_refinement["content_sha256"] = canonical_hash(blocking_refinement)
    blocking_review = {**refinement_review, "experience_content_sha256": blocking_refinement["content_sha256"]}
    require(not review_matches_refinement(blocking_refinement, blocking_review, evidence_status), "blocking confirmation prevents persistence")
    critical_review = {**refinement_review, "findings": [{"severity": "CRITICAL", "message": "Unsupported claim"}]}
    require(not review_matches_refinement(refinement, critical_review, evidence_status), "critical review finding prevents persistence")
    failed_review = {**refinement_review, "verdict": "FAIL"}
    require(not review_matches_refinement(refinement, failed_review, evidence_status), "non-PASS review prevents persistence")
    missing_provenance = json.loads(json.dumps(refinement)); missing_provenance["source_evidence"][0]["source_file"] = ""
    missing_provenance["content_sha256"] = canonical_hash(missing_provenance)
    provenance_review = {**refinement_review, "experience_content_sha256": missing_provenance["content_sha256"]}
    require(not review_matches_refinement(missing_provenance, provenance_review, evidence_status), "source without provenance prevents persistence")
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
    require(set(cases) == {"K", "L", "M", "N", "O", "P", "Q", "R", "S", "T", "U", "V", "W", "X", "Y", "Z", "AA"}, "refinement and unified-pipeline behavior contract cases K-AA")
    require(cases["K"]["expected"] == {"intent":"IMPROVE_EXPERIENCE","ask_for_jd":False,"run_jd_researcher":False}, "no-JD request selects experience improvement")
    require(cases["L"]["expected"]["intent"] == "APPLY_TO_JOB" and cases["L"]["expected"]["preserve_existing_workflow"], "JD retains Job Tailoring workflow")
    require(cases["M"]["expected"]["forbidden_inference"] == ["Redis","Kafka","Kubernetes"], "no imaginary ATS technologies")
    require(cases["N"]["expected"]["method_status"] == "NEEDS_USER_CONFIRMATION" and cases["N"]["expected"]["ask_about_method"], "missing method triggers targeted confirmation")
    require(cases["O"]["expected"]["if_unavailable"] == "write a non-quantified bullet", "missing metric can remain qualitative")
    require(cases["P"]["expected"]["forbidden_claim"] == "Led the migration", "participation does not become leadership")
    require(cases["Q"]["expected"]["source_hash_unchanged"] and cases["Q"]["expected"]["output_root"] == "workspace/outputs/refinements/", "source remains immutable and output uses refinement root")
    require(cases["R"]["expected"]["old_hash_matches"] is False and cases["R"]["expected"]["modified_artifact_review_status"] == "unreviewed_until_rereviewed", "edited artifact requires new review")
    require(cases["S"]["expected"]["allowed_agents"] == ["evidence_mapper","resume_reviewer"] and cases["S"]["expected"]["forbidden_agents"] == ["jd_researcher"], "authorized refinement agent set")
    require(cases["T"]["expected"] == {"intent":"IMPROVE_EXPERIENCE","ask_for_jd":False,"run_jd_researcher":False}, "natural-language experience improvement needs no mode keyword or JD")
    require(cases["U"]["expected"]["intent"] == "APPLY_TO_JOB" and cases["U"]["expected"]["use_identified_jd"], "natural-language job request routes to identified JD")
    require(cases["V"]["expected"]["persist_without_user_promotion_request"] and cases["V"]["expected"]["review_path"].endswith(".review.json"), "safe PASS refinement automatically persists with review receipt")
    require(not cases["W"]["expected"]["canonical_asset_updated"] and not cases["W"]["expected"]["canonical_review_updated"], "failed or unreviewed refinement cannot persist")
    require(cases["X"]["expected"]["reuse_confirmed_facts"] and not cases["X"]["expected"]["ask_same_questions_again"], "tailoring reuses valid reviewed facts")
    require(cases["Y"]["expected"]["rewriting_allowed"] and cases["Y"]["expected"]["preserve_evidence_ids"] == ["E-1", "E-2"], "tailoring can change wording while preserving evidence")
    require(cases["Z"]["expected"]["status"] == "NEEDS_USER_CONFIRMATION" and not cases["Z"]["expected"]["use_led_claim"], "raw ownership conflict requires confirmation")
    require(cases["AA"]["expected"]["reuse_prior_confirmation"] and not cases["AA"]["expected"]["repeat_question"], "previously confirmed fact is not asked again")

def workspace_check():
    ignore_file = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    require("/workspace/" in ignore_file, "root private workspace ignore rule")
    # A fresh checkout need not contain private runtime directories.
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
    refined_git = subprocess.run(["git", "check-ignore", "--quiet", "--no-index", "workspace/candidate/refined-experiences/login-easy.json"], cwd=ROOT)
    require(refined_git.returncode == 0, "canonical refined asset path is ignored by Git")
    example_git = subprocess.run(["git", "check-ignore", "--quiet", "--no-index", examples[0]], cwd=ROOT)
    require(example_git.returncode == 1, "workspace.example remains trackable")
    tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True).stdout
    tracked_paths = [path.replace("\\", "/") for path in tracked.decode("utf-8").split("\0") if path]
    require(not any(path.startswith("workspace/") for path in tracked_paths), "private workspace has no tracked files")

    required_paths = (
        "workspace/candidate/experience-library.md",
        "workspace/candidate/refined-experiences/",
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

def instruction_texts():
    return {key: (ROOT / path).read_text(encoding="utf-8") for key, path in INSTRUCTION_DOCS.items()}

def instruction_ownership_check():
    """Each rule family has one owner; other documents point at it instead of copying it."""
    texts = instruction_texts()
    for family, (owner, markers) in RULE_OWNERS.items():
        require(owner in texts, f"rule owner document present: {family}")
        for marker in markers:
            require(marker in texts[owner], f"rule {family} stated by owner {owner}: {marker}")
    for document, references in OWNER_REFERENCES.items():
        for reference in references:
            require(reference in texts[document], f"{document} points to rule owner {reference}")
    for marker in SINGLE_DEFINITION_MARKERS:
        homes = [key for key, text in texts.items() if marker in text]
        require(len(homes) == 1, f"rule stated once, found in {homes}: {marker}")

def instruction_link_check():
    """Links and tool paths named in the instruction layer must resolve."""
    for key, path in INSTRUCTION_DOCS.items():
        if not path.endswith(".md"):
            continue
        file_path = ROOT / path
        for target in re.findall(r"\[[^]]+\]\(([^)]+)\)", file_path.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://", "#", "mailto:")):
                continue
            require((file_path.parent / target.split("#")[0]).resolve().exists(),
                    f"broken link {target} in {key}")

def referenced_entry_points_check():
    """Tool paths and CLI commands named in the instruction layer must exist."""
    texts = instruction_texts()
    joined = " ".join(texts.values())
    for module in sorted(set(re.findall(r"scripts\.([a-z_]+)", joined))):
        require((ROOT / "scripts" / f"{module}.py").is_file() or (ROOT / "scripts" / module / "__init__.py").is_file(),
                f"referenced module exists: scripts.{module}")
    for module in sorted(set(re.findall(r"-m\s+scripts\.([a-z_]+)", joined))):
        require((ROOT / "scripts" / f"{module}.py").is_file(), f"referenced CLI exists: scripts.{module}")

def architecture_check():
    """Structural rules that keep the module boundaries from eroding again."""
    modules = read_modules()
    require(modules, "production modules discovered")
    cycles = find_cycles(modules)
    require(not cycles, f"no import cycles: {cycles}")
    violations = find_layer_violations(modules)
    require(not violations, f"dependencies point downwards: {violations}")
    duplicates = find_duplicate_definitions(modules)
    require(not duplicates, f"one definition per symbol: {duplicates}")
    relays = find_forwarding_imports(modules)
    require(not relays, f"symbols are imported from their owner: {relays}")
    writers = find_rogue_writers(modules)
    require(not writers, f"only writer modules touch the filesystem: {writers}")
    entrypoints = find_missing_entrypoints(modules)
    require(not entrypoints, f"command modules stay executable: {entrypoints}")

def legacy_path_check():
    """The retired top-level data directories stay unused by code and Skills."""
    pattern = re.compile(r"(?<![\w/])(profile|jobs)/")
    sources = {}
    for path in sorted((ROOT / "scripts").rglob("*.py")):
        sources[str(path.relative_to(ROOT))] = path.read_text(encoding="utf-8")
    for path in sorted((ROOT / ".agents").rglob("*.md")):
        sources[str(path.relative_to(ROOT))] = path.read_text(encoding="utf-8")
    for path in sorted((ROOT / ".codex" / "agents").glob("*.toml")):
        sources[str(path.relative_to(ROOT))] = path.read_text(encoding="utf-8")
    for name, text in sources.items():
        found = pattern.search(text)
        require(found is None, f"retired directory referenced in {name}: {found.group(0) if found else ''}")

def invalidation_table_check():
    """The runtime reference states the same invalidation table as the code."""
    from scripts.run_state import INVALIDATION_TABLE
    reference = (ROOT / ".agents/skills/resume-pipeline/references/runtime-operations.md")
    text = reference.read_text(encoding="utf-8")
    for row in INVALIDATION_TABLE:
        require(f"| {row['change']} | {row['stages']} |" in text,
                f"runtime reference states the invalidation rule: {row['change']}")

def quality_hints_check():
    """The documented content-quality ranges equal the ranges the tool reports."""
    from scripts.content_quality import BULLET_BUDGET, LENGTH_SOFT_RANGE
    reference = (ROOT / ".agents/skills/resume-pipeline/references/content-completeness.md")
    sentences = [part.strip() for part in re.split(r"(?<=[.。])\s+", reference.read_text(encoding="utf-8"))]

    def ranges(sentence):
        return [(int(low), int(high)) for low, high in re.findall(r"(\d+)\s*[–—-]\s*(\d+)", sentence)]

    bullet = next((s for s in sentences if "distinct bullets" in s), "")
    length = next((s for s in sentences if "soft diagnostics" in s), "")
    require(bullet and length, "documented content-quality ranges present")
    require(ranges(bullet) == [BULLET_BUDGET["primary"], BULLET_BUDGET["secondary"]],
            "documented bullet budget equals the reported budget")
    require(ranges(length) == [LENGTH_SOFT_RANGE["zh-CN"], LENGTH_SOFT_RANGE["en"]],
            "documented length range equals the reported range")

def reference_reachability_check():
    """Every reference document must be linked from its own skill."""
    for skill_dir in sorted((ROOT / ".agents/skills").iterdir()):
        references = skill_dir / "references"
        if not skill_dir.is_dir() or not references.is_dir():
            continue
        documents = [(skill_dir / "SKILL.md").read_text(encoding="utf-8")]
        documents += [path.read_text(encoding="utf-8") for path in sorted(references.glob("*.md"))]
        linked = set()
        for text in documents:
            for target in re.findall(r"\[[^]]+\]\(([^)]+)\)", text):
                linked.add(Path(target.split("#")[0]).name)
        for path in sorted(references.glob("*.md")):
            require(path.name in linked, f"reference is reachable from its skill: {path.name}")

def instruction_contract_check():
    """Behavioural rules stay documented, now at their authoritative source."""
    texts = instruction_texts()
    pipeline, refinement = texts["pipeline"], texts["refinement"]
    mapper, reviewer, readme, agents = texts["evidence_mapper"], texts["resume_reviewer"], texts["readme"], texts["agents"]
    require("IMPROVE_EXPERIENCE" in pipeline and "APPLY_TO_JOB" in pipeline and "internal intent" in pipeline, "pipeline routes natural language to internal intents")
    require("does not need a JD" in refinement and "Do not run `jd_researcher`" in refinement, "experience improvement does not require or run JD research")
    require("jd_researcher" in pipeline and "Job Tailoring" in pipeline, "JD research stays in job-specific workflow")
    for field in ("EXPERIENCE_IDENTITY", "VERIFIED_FACTS", "TECHNOLOGIES", "RESPONSIBILITIES", "OUTCOMES", "METRICS", "OWNERSHIP", "UNCERTAINTIES", "DISCOVERY_OPPORTUNITIES", "SOURCE_PROVENANCE"):
        require(field in mapper, f"refinement mapper output: {field}")
    for concern in ("invented technologies", "invented metrics", "inflated ownership", "technical inaccuracies", "JD coverage is N/A"):
        require(concern in reviewer, f"refinement reviewer checks {concern}")
    require("Job Tailoring" in reviewer and "CRITICAL" in reviewer, "Job Tailoring reviewer gate remains intact")
    for artifact in ("source-evidence.json", "discovery.md", "refined-experience.json", "review-report.json", "reviewed_at", "refined-experience.md"):
        require(artifact in refinement, f"refinement artifact documented: {artifact}")
    for gate in ("PASS", "content_sha256", "blocking user confirmations", "automatically persist", "<experience-slug>.review.json"):
        require(gate in pipeline and gate in refinement, f"automatic persistence gate documents {gate}")
    require("workspace/candidate/refined-experiences/<experience-slug>.json" in pipeline, "canonical refined asset path")
    require("workspace/candidate/refined-experiences/<experience-slug>.review.json" in refinement, "hash-bound review receipt path")
    require("Reuse previously confirmed facts" in pipeline and "questions already answered" in refinement.lower(), "reuse prior confirmed facts")
    require("workspace/candidate/refined-experiences/" in pipeline and "experience-library.md" in pipeline and "resumes/" in pipeline and "projects/" in pipeline and "other/" in pipeline, "canonical candidate retrieval priority is documented")
    require("$resume-pipeline" in readme and "自然描述" in readme and "workspace/outputs/refinements/login-easy/" in readme, "README presents one natural-language entry and no-JD improvement")
    require(re.search(r"workspace/jobs/input/[\w.-]+\.md", readme), "README provides a job-specific example path")
    require(len(re.findall(r"^###\s+示例", readme, re.M)) == 2, "README has exactly two primary workflow examples")
    for internal in ("JOB_TAILORING", "EXPERIENCE_REFINEMENT", "PROMOTE_REFINEMENT"):
        require(internal not in readme, f"README does not require internal workflow syntax: {internal}")
    require("Multi-Agent" in readme and "evidence_mapper" in readme and "resume_reviewer" in readme, "README preserves explicit multi-agent authorization")
    require("Raw candidate sources and job descriptions are read-only by default" in agents and "workspace/outputs/refinements/<experience-slug>/" in agents, "permanent raw source/output rules")
    require("workspace/candidate/refined-experiences/" in agents and "raw-source conflict requires user confirmation" in agents, "permanent reusable asset and conflict rules")

def main():
    config_check(); skills_check(); schema_check(); fixtures_check(); workspace_check()
    instruction_ownership_check(); instruction_contract_check(); instruction_link_check()
    referenced_entry_points_check(); architecture_check(); legacy_path_check()
    invalidation_table_check(); quality_hints_check()
    reference_reachability_check()
    print("PASS: configuration, Skills/links, schemas, Job Tailoring regression, refinement provenance and hash binding, persistence gates, contracts K-AA, workspace design, rule ownership, and architecture rules")
    print("NOTE: routing and reviewer behavior remain instruction-level contracts; static checks cannot establish semantic support, live discovery, or independent review.")
if __name__ == "__main__":
    try: main()
    except Exception as error: print(f"FAIL: {error}", file=sys.stderr); sys.exit(1)
