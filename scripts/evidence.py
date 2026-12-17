"""Evidence contracts, not a truth oracle or a host hook. Standard library only."""
from __future__ import annotations

import hashlib
import importlib.util
from functools import lru_cache
import json
import re
from pathlib import Path
import struct
import zlib

KINDS = ("claims", "reading", "visual", "discovery")
DISCOVERY_STAGES = ("prototype", "delivery")


@lru_cache(maxsize=3)
def review_module(name):
    if name not in ("claim_scope", "self_check", "recheck"):
        raise ValueError("Unknown review component.")
    spec = importlib.util.spec_from_file_location("yunshu_" + name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def need(condition, message):
    if not condition:
        raise ValueError(message)


def text(value, label):
    need(isinstance(value, str) and value.strip(), f"{label} must be nonempty text.")
    return value.strip()


def objects(value, label):
    need(isinstance(value, list) and value and all(isinstance(v, dict) for v in value),
         f"{label} must be a nonempty object array.")
    return value


def keyed(value, label, key="id"):
    result = {}
    for item in objects(value, label):
        name = text(item.get(key), f"{label}.{key}")
        need(name not in result, f"Duplicate {label} {key}: {name}")
        result[name] = item
    return result


def names(value, label):
    need(isinstance(value, list) and value, f"{label} must be a nonempty array.")
    result = [text(v, label) for v in value]
    need(len(set(result)) == len(result), f"Duplicate {label}.")
    return result


def signature(body):
    raw = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class Inspector:
    def __init__(self, root, file_info):
        self.root = root
        self.file_info = file_info
        self.files = {}
        self.problems = []

    def file(self, path):
        record = self.file_info(path)  # Host rejects traversal, absent files and escaping symlinks.
        self.files[record["path"]] = record
        return self.root / record["path"]

    def document(self, path):
        return self.file(path).read_text(encoding="utf-8-sig")

    def quote(self, doc, ref):
        need(isinstance(ref, dict), "An evidence reference must be an object.")
        start, end = ref.get("line_start"), ref.get("line_end")
        lines = doc.splitlines()
        need(type(start) is int and type(end) is int and 1 <= start <= end <= len(lines),
             "Evidence line range is outside the saved source.")
        quote = text(ref.get("quote"), "quote")
        text(ref.get("locator"), "locator (original page/section)")
        need(quote in "\n".join(lines[start - 1:end]), "Quote is absent from the cited source lines.")

    def result(self, kind, **summary):
        return {"kind": kind, "passed": not self.problems, "problems": self.problems, **summary}


def verify_envelope(root, path, file_info):
    envelope = json.loads((root / file_info(path)["path"]).read_text(encoding="utf-8-sig"))
    need(isinstance(envelope, dict), "Evidence receipt must be an object.")
    body = {k: v for k, v in envelope.items() if k != "seal"}
    need(envelope.get("schema") == 1 and envelope.get("seal") == signature(body), "Corrupt evidence receipt.")
    need(envelope.get("root") == str(root), "Evidence receipt belongs to another project root.")
    need(type(envelope.get("created_ns")) is int and envelope["created_ns"] > 0, "Invalid evidence timestamp.")
    objects(envelope.get("files"), "bound files")
    for record in envelope["files"]:
        need(file_info(record["path"])["sha256"] == record["sha256"], f"Evidence drift: {record['path']}")
    return envelope


# A normalized source line is a pipe-delimited row with its label in cell zero.
# Each declared span must come from the layout, never a guess based on a blank.
def table_line(lines, number):
    need(type(number) is int and number > 0, "A table line must be a positive integer.")
    if number > len(lines):
        return []
    raw = lines[number - 1].strip()
    if not (raw.startswith("|") and raw.endswith("|")):
        return []
    return [cell.strip() for cell in raw[1:-1].split("|")]


def compare_reference(check, path, headers, rows):
    """Compare a bounded transcription to a separately prepared, versioned small table."""
    expected = json.loads(check.document(path))
    need(isinstance(expected, dict) and set(expected) == {"headers", "rows"},
         "table.reference requires headers and rows.")
    heads = objects(expected["headers"], "reference.headers")
    data = expected["rows"]
    need(isinstance(data, list), "reference.rows must be an array.")
    if len(heads) != len(headers) or len(data) != len(rows):
        return "独立对照与当前转写的表头层数或数据行数不同"

    def normalized(value):
        value = value.translate(str.maketrans("（）", "()"))
        return re.sub(r"\s*([()])\s*", r"\1", " ".join(value.split()))

    def compare(line, observed, wanted, label):
        need(isinstance(wanted, list) and all(isinstance(v, str) for v in wanted),
             "Reference cells must be strings, including zero and blank cells.")
        if len(wanted) != len(observed):
            return f"第 {line} 行的单元格数量与独立对照不符"
        for i, (actual, target) in enumerate(zip(observed, wanted)):
            if normalized(target) != normalized(actual):
                return f"第 {line} 行{label}第 {i + 1} 格，原读「{actual}」，独立对照「{target}」"
        return None

    for (line, observed, spans), head in zip(headers, heads):
        need("cells" in head and set(head) <= {"cells", "spans"}, "Reference header requires cells.")
        difference = compare(line, observed, head["cells"], "表头")
        if difference:
            return difference
        if signature(head.get("spans", [1] * (len(observed) - 1))) != signature(spans):
            return f"第 {line} 行表头跨列归属与独立对照不符"
    for (line, observed), wanted in zip(rows, data):
        difference = compare(line, observed, wanted, "数据")
        if difference:
            return difference
    return None


def table_lookup(check, query, tables, docs, source_versions, refs):
    """Bind an observed input to one cell. Domain rules stay in the calling project."""
    need(isinstance(query, dict), "claim.lookup must be an object.")
    need(set(query) <= {"table", "measure", "unit", "where", "value", "column", "readback"},
         "Unknown lookup field. Check the declared measurement and readback.")
    tid = text(query.get("table"), "lookup.table")
    need(tid in tables, f"Unknown lookup table {tid}")
    table = tables[tid]
    sid = text(table.get("source"), "table.source")
    need(sid in docs, f"Unknown source for table {tid}")
    need(set(table) <= {"id", "source", "headers", "rows", "complete", "requires", "source_sha256", "reference"},
         f"Unknown field in table {tid}")
    need(type(table.get("complete", False)) is bool, "table.complete must be a boolean.")
    measure = text(query.get("measure"), "lookup.measure")
    unit = text(query.get("unit"), "lookup.unit")
    where = query.get("where")
    need(isinstance(where, dict), "lookup.where must map each header label to a string.")
    lines = docs[sid].splitlines()
    supporting = [r for r in refs if r["relation"] == "supports"]
    result = dict(table=tid, source=sid, source_sha256=source_versions[sid], where=where, measure=measure, unit=unit)

    def stop(state, reason):
        return dict(result, state=state, reason=reason)

    def context(key, *, footnote=False):
        matched = [r for r in supporting if r.get("context") == key]
        if len(matched) != 1:
            return None
        ref = matched[0]
        if ref["source"] == sid:
            if any(ref["line_start"] <= n <= ref["line_end"] for n in rows + header_lines):
                return None
        if footnote:
            quote = ref["quote"].strip()
            first = lines[ref["line_start"] - 1].strip() if ref["source"] == sid else ""
            if (not first.startswith(key) or not quote.startswith(key)
                    or not any(c.isalnum() for c in quote[len(key):])):
                return None
        if type(ref.get("applies")) is not bool or not isinstance(ref.get("reason"), str) or not ref["reason"].strip():
            return None
        result.setdefault("context", {})[key] = {
            k: ref[k] for k in ("source", "line_start", "line_end", "locator", "applies", "reason")
        }
        return ref["applies"]

    if "source_sha256" in table and table["source_sha256"] != source_versions[sid]:
        return stop("source_changed", "原件与转写时记录的版本不一致，请重新核对受影响的表格")
    rows = table.get("rows")
    need(isinstance(rows, list) and all(type(i) is int and i > 0 for i in rows),
         "table.rows must list the data line numbers.")
    if not rows:
        return stop("not_extracted", "还没有可核对的数据行")
    cells = [(i, table_line(lines, i)) for i in rows]
    if any(len(row) < 2 or not row[0] for _, row in cells):
        return stop("not_extracted", "数据行缺失或未还原，请核对表区与续页")
    width = len(cells[0][1]) - 1
    if len(set(rows)) != len(rows) or any(len(r) != width + 1 for _, r in cells):
        return stop("layout_conflict", "数据行重复或列数不一致，请按原表重新定位")

    axes = {}
    structure = []
    header_lines = []
    for header in objects(table.get("headers"), "table.headers"):
        need(set(header) <= {"line", "spans"}, "Unknown table header field.")
        number = header.get("line")
        heading = table_line(lines, number)
        if len(heading) < 2 or any(not label for label in heading):
            return stop("not_extracted", f"第 {number} 行表头不完整，不能推断空格归属")
        axis, *labels = heading
        spans = header.get("spans", [1] * len(labels))
        if (axis in axes or number in rows or not isinstance(spans, list) or len(spans) != len(labels)
                or any(type(n) is not int or n < 1 for n in spans) or sum(spans) != width):
            return stop("layout_conflict", f"第 {number} 行表头重复或跨列范围与数据列不一致")
        axes[axis] = [label for label, span in zip(labels, spans) for _ in range(span)]
        header_lines.append(number)
        structure.append((number, heading, spans))
    result["header_lines"] = header_lines
    if "reference" in table:
        result["reference"] = table["reference"]
        difference = compare_reference(check, table["reference"], structure, cells)
        if difference:
            return stop("reference_conflict", difference)
    pending = []
    required = table.get("requires", [])
    need(isinstance(required, list), "table.requires must be an array of context names.")
    for name in names(required, "table.requires") if required else []:
        applies = context(name)
        if applies is None:
            pending.append(name)
        elif not applies:
            return stop("inapplicable", f"项目依据「{name}」判定本项不适用")
    if set(where) != set(axes) or not all(isinstance(v, str) and v.strip() for v in where.values()):
        return stop("missing_condition", "需逐项确认条件及单位：" + "、".join(axes))
    matched = [(i, row) for i, row in cells if row[0] == f"{measure} {unit}"]
    if not matched:
        return stop("measure_unverified", f"未核到「{measure} {unit}」这一行，请检查对象、单位和续页")
    if len(matched) > 1:
        return stop("ambiguous", "同一对象与单位有多行，需按分组或版本再区分")
    number, row = matched[0]
    result["row_line"] = number
    candidates = [i for i in range(width) if all(axes[k][i] == v for k, v in where.items())]
    if len(candidates) > 1:
        return stop("ambiguous", "多列命中同一组条件，需要补充区分条件")
    if len(set(zip(*axes.values()))) != width:
        return stop("layout_conflict", "表头出现重复条件组合，请按原表核对跨列归属")
    if not candidates:
        if pending:
            return stop("missing_context", "还需核对条件或说明及其出处：" + "、".join(pending))
        if table.get("complete"):
            return stop("not_listed", "已核对的这张表未列该组合，请查相邻条款与其他适用依据")
        return stop("not_extracted", "现有摘录未命中，表格还未核全")
    column = candidates[0] + 1
    raw = row[column]
    result.update(column=column, raw=raw)
    cited = [ref for ref in supporting if ref["source"] == sid and ref["line_start"] == number
             and ref["line_end"] == number and ref["quote"].strip() == lines[number - 1].strip()]
    if not cited:
        return stop("row_unverified", f"请逐字引用第 {number} 行数据并标明原件位置")
    result["locator"] = cited[0]["locator"]
    if pending:
        return stop("missing_context", "还需核对条件或说明及其出处：" + "、".join(pending))
    if not raw:
        return stop("blank", "原格为空，请核对原页和图例")
    parsed = re.fullmatch(r"([+-]?[0-9]+(?:\.[0-9]+)?)\s*(〔[^〔〕]+〕|\[[^\[\]]+\]|\*+|[†‡])?", raw)
    if not parsed:
        return stop("symbol", "保留原格，需核对符号、比较方向或数值格式")
    value, mark = parsed.groups()
    if mark and context(mark, footnote=True) is None:
        return stop("missing_note", f"须核对脚注 {mark} 的原文、位置和适用情况")
    if type(query.get("column")) is not int or query["column"] != column:
        return stop("column_mismatch", f"按表头条件命中第 {column} 个数据列，请核对实际使用列")
    if query.get("value") != value:
        return stop("value_mismatch", f"原格为「{raw}」，请核对精度与实际使用值")

    if "readback" in query:
        record = json.loads(check.document(query["readback"]))
        need(isinstance(record, dict), "lookup.readback must point to a single JSON record.")
        expected = dict(table=tid, where=where, measure=measure, unit=unit, value=value,
                        column=column, source_sha256=source_versions[sid])
        if result.get("context"):
            expected["context"] = {k: v["applies"] for k, v in result["context"].items()}
        if "context" in record and "context" not in expected:
            expected["context"] = {}
        bad = [k for k, v in expected.items() if signature(record.get(k)) != signature(v)]
        if bad:
            return stop("readback_mismatch", "使用端与原格或版本不一致，请检查 " + ", ".join(bad))
        result["readback"] = query["readback"]
    conditions = "、".join(f"{k}={where[k]}" for k in axes)
    stated = f"{conditions}，{measure}原表读数为 {value} {unit}。"
    cited_at = f"{result['locator']}，第 {column} 个数据列。"
    return dict(result, state="verified", value=value, reading=stated + cited_at)


def claims(check, data):
    sources = keyed(data.get("sources"), "sources")
    docs = {}
    source_versions = {}
    for sid, source in sources.items():
        for field in ("origin", "date", "independence"):
            text(source.get(field), f"source {sid}.{field}")
        need(source.get("type") in {"primary", "secondary"}, "Source type must be primary/secondary.")
        docs[sid] = check.document(source.get("artifact"))
        original = check.file(source["original"]) if source.get("original") else check.root / source["artifact"]
        source_versions[sid] = check.files[original.relative_to(check.root).as_posix()]["sha256"]
    entries = keyed(data.get("claims"), "claims")
    tables = keyed(data["tables"], "tables") if "tables" in data else {}
    lookups, boundaries, challenges = {}, {}, {}
    scope_check = review_module("claim_scope")
    statements, unresolved, counts = set(), [], {}
    for cid, claim in entries.items():
        statement = text(claim.get("statement"), "statement")
        normalized = " ".join(statement.casefold().split())
        need(normalized not in statements, "Duplicate claim statement; merge its sources into one claim.")
        statements.add(normalized)
        need(type(claim.get("required")) is bool, "claim.required must be boolean.")
        status = claim.get("status")
        need(status in {"supported", "disputed", "unknown"}, "Unknown claim status.")
        refs = claim.get("evidence", [])
        need(isinstance(refs, list), "claim.evidence must be an array.")
        supports, against, cited = set(), set(), set()
        for ref in refs:
            need(isinstance(ref, dict) and ref.get("source") in sources, "Unknown evidence source.")
            sid = ref["source"]
            need(ref.get("relation") in {"supports", "contradicts"}, "Evidence relation must be supports/contradicts.")
            check.quote(docs[sid], ref)
            cited.add(sid)
            (supports if ref["relation"] == "supports" else against).add(sid)
        if "lookup" in claim:
            lookup = table_lookup(check, claim["lookup"], tables, docs, source_versions, refs)
            lookups[cid] = lookup
            if status == "supported" and lookup["state"] == "verified":
                # Bind the numerical assertion itself, not just a parallel lookup field.
                token = re.escape(lookup["value"]) + r"\s*" + re.escape(lookup["unit"])
                if not re.search(r"(?<![0-9.+-])" + token + r"(?![A-Za-z0-9_²³])", statement):
                    check.problems.append(f"{cid}: 原格已核到，请在取数断言中逐字保留该数值与单位")
            if status == "supported" and lookup["state"] != "verified":
                check.problems.append(f"{cid}: {lookup['state']} {lookup['reason']}")
        assessment = scope_check.assess(claim, sources, source_versions, refs)
        counts[cid] = assessment["count"]
        if assessment["detail"]:
            boundaries[cid] = assessment["detail"]
        if status == "supported":
            check.problems.extend(f"{cid}: {issue}" for issue in assessment["problems"])
        if "challenge" in claim:
            outcome = review_module("self_check").challenge(check, claim["challenge"])
            challenges[cid] = outcome
            if status == "supported" and not outcome["passed"]:
                check.problems.append(f"{cid}: " + outcome["reason"])
        if status == "supported":
            if "lookup" in claim and claim["required"] and sources[lookups[cid]["source"]]["type"] != "primary":
                check.problems.append(f"{cid}: 核心取数必须核对主来源的表格")
            if not supports:
                check.problems.append(f"{cid}: supported claim has no supporting quote")
            if claim["required"] and not any(sources[s]["type"] == "primary" for s in supports):
                check.problems.append(f"{cid}: required claim needs a primary source")
            minimum = claim.get("min_independent_sources", 1)
            need(type(minimum) is int and minimum > 0, "min_independent_sources must be positive.")
            if counts[cid] < minimum:
                check.problems.append(f"{cid}: only {counts[cid]} independent source groups; needs {minimum}")
            if against:
                resolution = claim.get("resolution", {})
                need(isinstance(resolution, dict), "resolution must be an object.")
                considered = resolution.get("sources", [])
                need(isinstance(considered, list) and all(isinstance(s, str) for s in considered), "resolution.sources must be an array.")
                if not (isinstance(resolution.get("reason"), str) and resolution["reason"].strip()
                        and cited <= set(considered) <= set(sources)):
                    check.problems.append(f"{cid}: opposing evidence needs a reasoned resolution covering all cited sources")
        else:
            unresolved.append({"id": cid, "status": status})
            if claim["required"]:
                check.problems.append(f"{cid}: required claim remains {status}")
    if tables:
        need({v["table"] for v in lookups.values()} == set(tables), "A declared table has no claim.lookup.")
    return check.result("claims", claims=len(entries), independent_sources=counts, unresolved=unresolved,
                        **({"lookups": lookups} if lookups else {}),
                        **({"boundaries": boundaries} if boundaries else {}),
                        **({"challenges": challenges} if challenges else {}))


def reading(check, data):
    doc = check.document(data.get("document"))
    if data.get("original"):
        check.file(data["original"])
    questions = keyed(data.get("questions"), "questions")
    for q in questions.values():
        text(q.get("question"), "question")
        need(type(q.get("required")) is bool, "question.required must be boolean.")
    reads = keyed(data.get("reads"), "reads", "reader")
    need(len(reads) == 2, "Dual reading requires exactly two distinct declared readers.")
    report_paths, answers = set(), []
    for read in reads.values():
        text(read.get("coverage"), "coverage (read pages/sections and gaps)")
        report = check.file(read.get("report"))
        need(report not in report_paths, "Readers must leave separate original reports.")
        report_paths.add(report)
        report_text = report.read_text(encoding="utf-8-sig")
        found = keyed(read.get("answers"), "answers", "question")
        need(set(found) == set(questions), "Each reader must answer every declared question, including not_found.")
        for answer in found.values():
            need(answer.get("status") in {"found", "not_found"}, "Reading status must be found/not_found.")
            wording = text(answer.get("answer"), "answer")
            need(wording in report_text, "Structured answer is absent from that reader's original report.")
            refs = answer.get("evidence", [])
            need(isinstance(refs, list), "Reading evidence must be an array.")
            if answer["status"] == "found":
                need(refs, "A found answer requires source quotes.")
            for ref in refs:
                check.quote(doc, ref)
        answers.append(found)
    comparisons = keyed(data.get("comparisons"), "comparisons", "question")
    need(set(comparisons) == set(questions), "Comparison must cover every declared question.")
    classifications, unresolved = {}, []
    for qid, comparison in comparisons.items():
        label = comparison.get("classification")
        need(label in {"match", "addition", "conflict"}, "Use match/addition/conflict.")
        if label == "match":
            need(answers[0][qid]["status"] == answers[1][qid]["status"], "Different finding statuses cannot be a match.")
        classifications[qid] = label
        text(comparison.get("resolution"), "resolution")
        need(type(comparison.get("confirmed")) is bool, "comparison.confirmed must be boolean.")
        refs = comparison.get("evidence", [])
        need(isinstance(refs, list), "Comparison evidence must be an array.")
        for ref in refs:
            check.quote(doc, ref)
        settled = comparison["confirmed"] and bool(refs)
        if not settled:
            unresolved.append(qid)
            if questions[qid]["required"]:
                check.problems.append(f"{qid}: required answer lacks original-source confirmation")
    return check.result("reading", readers=list(reads), questions=len(questions),
                        classifications=classifications, unresolved=unresolved)


def discovery(check, data):
    """Check declared readiness and provenance, not completeness of human intent."""
    stage = data.get("stage")
    need(stage in DISCOVERY_STAGES, "Discovery stage must be prototype/delivery.")
    for field in ("goal", "next_action"):
        text(data.get(field), field)
    names(data.get("journey"), "core user journey")
    names(data.get("acceptance"), "acceptance")
    scope = data.get("scope")
    need(isinstance(scope, dict), "scope must include in/out boundaries.")
    names(scope.get("in"), "scope.in")
    need(isinstance(scope.get("out"), list), "scope.out must be an array.")
    for item in scope["out"]:
        text(item, "scope.out")
    request = data.get("user_request")
    need(isinstance(request, dict), "user_request must cite the actual saved request.")
    check.quote(check.document(request.get("artifact")), request)
    entries = data.get("gaps")
    need(isinstance(entries, list), "gaps must be an array; use [] when no material gap remains.")
    gaps = keyed(entries, "gaps") if entries else {}
    unresolved, assumptions, questions, actions = [], [], [], []
    for gid, gap in gaps.items():
        question = text(gap.get("question"), "gap.question")
        category, impact = gap.get("category"), gap.get("impact")
        need(category in {"business", "technical", "fact"}, "gap.category must be business/technical/fact.")
        need(impact in {"low", "high"}, "gap.impact must be low/high.")
        blocks = names(gap.get("blocks"), "gap.blocks")
        need(set(blocks) <= set(DISCOVERY_STAGES), "Unknown blocked discovery stage.")
        strategy, status = gap.get("strategy"), gap.get("status")
        allowed = {"inspect": {"open", "resolved"}, "experiment": {"open", "resolved"},
                   "ask": {"open", "resolved"}, "assume": {"assumed"}, "defer": {"deferred"}}
        need(strategy in allowed and status in allowed[strategy], "Discovery strategy/status mismatch.")
        text(gap.get("reason"), "reason for the route and conclusion")
        refs = gap.get("evidence", [])
        need(isinstance(refs, list), "gap.evidence must be an array.")
        kinds = set()
        for ref in refs:
            need(isinstance(ref, dict) and ref.get("kind") in {"user", "reference", "observation"},
                 "Discovery evidence kind must be user/reference/observation.")
            check.quote(check.document(ref.get("artifact")), ref)
            kinds.add(ref["kind"])
        if strategy == "ask":
            # An unavailable fact can need user input; technical design should not.
            need(category != "technical", "Investigate technical choices instead of delegating design to the user.")
            text(gap.get("why_user"), "why existing evidence cannot settle this user question")
            options = gap.get("options", [])
            need(isinstance(options, list), "options must be an array.")
            for option in options:
                text(option, "option and consequence")
            text(gap.get("recommendation"), "recommendation or exact missing input")
        if status == "resolved":
            text(gap.get("conclusion"), "resolved conclusion")
            text(gap.get("method"), "actual investigation/decision method")
            if not refs:
                check.problems.append(f"{gid}: resolution requires actual source evidence")
            if (strategy == "ask" or category == "business") and "user" not in kinds:
                check.problems.append(f"{gid}: a business decision/user answer needs an actual user or approved-scope quote")
            if strategy == "experiment" and "observation" not in kinds:
                check.problems.append(f"{gid}: an experiment needs an observed result, not a proposed test")
            if strategy == "inspect" and category != "business" and not kinds.intersection({"reference", "observation"}):
                check.problems.append(f"{gid}: factual/technical inspection needs reference or observation evidence")
        elif status == "assumed":
            text(gap.get("conclusion"), "explicit default/assumption")
            text(gap.get("rollback"), "how to reverse the default")
            text(gap.get("revisit_when"), "when to revisit the assumption")
            if impact != "low" or gap.get("reversible") is not True or category == "fact":
                check.problems.append(f"{gid}: only low-impact reversible choices may default; facts cannot be invented")
            assumptions.append({"id": gid, "choice": gap["conclusion"], "revisit_when": gap["revisit_when"]})
        else:
            action = text(gap.get("next_action"), "next action for the unresolved gap")
            unresolved.append({"id": gid, "status": status, "blocks": blocks})
            actions.append({"id": gid, "action": action})
            if stage in blocks:
                check.problems.append(f"{gid}: {status} gap blocks {stage}")
            if strategy == "ask":
                questions.append({"id": gid, "question": question, "blocks_current_stage": stage in blocks,
                                  "why_user": gap["why_user"], "options": options,
                                  "recommendation": gap["recommendation"]})
    ready = not check.problems
    if ready:
        disposition = f"ready_for_{stage}"
    elif any(q["blocks_current_stage"] for q in questions):
        disposition = "needs_user"
    else:
        disposition = "needs_evidence"
    return check.result("discovery", stage=stage, disposition=disposition,
                        unresolved=unresolved, assumptions=assumptions, user_questions=questions,
                        next_actions=actions, next_action=data["next_action"])


def png_size(path):
    """Validate the complete non-interlaced 8-bit PNG used by common renderers.

    Structural/CRC/scanline checks do not judge appearance or prove capture provenance.
    """
    need(path.stat().st_size <= 64 * 1024 * 1024, "PNG exceeds the 64 MiB validation limit.")
    raw = path.read_bytes()
    need(raw.startswith(b"\x89PNG\r\n\x1a\n"), "Visual evidence must be an actual PNG.")
    offset, header, payload, ended = 8, None, bytearray(), False
    while offset + 12 <= len(raw):
        length = struct.unpack_from(">I", raw, offset)[0]
        tag = raw[offset + 4:offset + 8]
        end = offset + 12 + length
        need(end <= len(raw), "Truncated PNG chunk.")
        block = raw[offset + 8:offset + 8 + length]
        checksum = struct.unpack_from(">I", raw, offset + 8 + length)[0]
        need(zlib.crc32(tag + block) & 0xffffffff == checksum, "PNG CRC mismatch.")
        if header is None:
            need(tag == b"IHDR" and length == 13, "PNG needs IHDR first.")
            header = struct.unpack(">IIBBBBB", block)
        elif tag == b"IHDR":
            raise ValueError("Duplicate PNG IHDR.")
        if tag == b"IDAT":
            payload.extend(block)
        offset = end
        if tag == b"IEND":
            need(length == 0 and offset == len(raw), "Invalid PNG end.")
            ended = True
            break
    need(ended and header and payload, "Incomplete PNG.")
    width, height, depth, color, compression, filtering, interlace = header
    channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(color)
    need(width > 0 and height > 0 and depth == 8 and channels and compression == filtering == interlace == 0,
         "Use a non-interlaced 8-bit grayscale/RGB/RGBA PNG.")
    stride = 1 + width * channels
    size = stride * height
    need(size <= 128 * 1024 * 1024, "PNG decoded image exceeds 128 MiB.")
    decoder = zlib.decompressobj()
    try:
        scanlines = decoder.decompress(bytes(payload), size + 1)
    except zlib.error as exc:
        raise ValueError("PNG pixel data cannot be decoded.") from exc
    need(len(scanlines) == size and decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail,
         "PNG pixel data does not match its dimensions.")
    need(all(scanlines[i] <= 4 for i in range(0, size, stride)), "Invalid PNG scanline filter.")
    return [width, height]


def visual(check, data):
    baseline_path = data.get("baseline")
    baseline = verify_envelope(check.root, baseline_path, check.file_info)
    need(baseline.get("data", {}).get("kind") == "visual-baseline", "Visual capture requires a visual baseline.")
    report, records = inspect(check.root, baseline["data"], check.file_info)
    need(report == baseline.get("report") and records == baseline["files"], "Visual baseline bindings do not match its inputs.")
    check.file(baseline_path)
    for record in baseline["files"]:
        check.file(record["path"])
    views = names(baseline["data"].get("views"), "baseline views")
    entries = keyed(data.get("views"), "views", "view")
    need(set(entries) == set(views), "Visual evidence must cover exactly the baseline's declared views.")
    dimensions = {}
    for view, entry in entries.items():
        image = check.file(entry.get("image"))
        log = check.file(entry.get("render_log"))
        need(image.stat().st_mtime_ns >= baseline["created_ns"] and log.stat().st_mtime_ns >= baseline["created_ns"],
             "Screenshot/render log predates baseline; render again after recording the current inputs.")
        dimensions[view] = png_size(image)
        text(log.read_text(encoding="utf-8-sig"), "render log")
        text(entry.get("target"), "render target/page and viewport")
        text(entry.get("reviewer"), "reviewer")
        text(entry.get("assessment"), "assessment against user acceptance")
        need(entry.get("verdict") in {"pass", "fail", "unverified"}, "Visual verdict must be pass/fail/unverified.")
        need(entry.get("render_result") in {"pass", "fail"}, "render_result must be pass/fail.")
        issues = entry.get("issues")
        need(isinstance(issues, list) and all(isinstance(i, str) and i.strip() for i in issues), "issues must be a text array.")
        if entry["render_result"] != "pass" or entry["verdict"] != "pass" or issues:
            check.problems.append(f"{view}: rendering or visual acceptance has not passed")
    return check.result("visual", views=views, image_dimensions=dimensions)


def inspect(root: Path, data: dict, file_info):
    need(isinstance(data, dict), "Evidence input must be an object.")
    kind = data.get("kind")
    check = Inspector(root, file_info)
    if kind == "visual-baseline":
        for name in names(data.get("artifacts"), "visual input artifacts"):
            check.file(name)
        report = check.result(kind, views=names(data.get("views"), "views"))
    else:
        need(kind in KINDS, f"Evidence kind must be one of {KINDS}.")
        report = {"claims": claims, "reading": reading, "visual": visual, "discovery": discovery}[kind](check, data)
    return report, [check.files[key] for key in sorted(check.files)]
