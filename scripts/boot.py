"""Read the current project and task with a compact startup view."""
from argparse import Namespace
from pathlib import Path
import re
import sys


_MODES = ("execute", "review", "skill-authoring", "recover")

# These global preferences are about particular kinds of output. Unknown keys,
# project defaults and their exceptions stay visible even without a keyword hit.
_CONTEXTUAL = {
    "product-images-copy-feynman-paraphrase": r"产品|商品|买家|电商",
    "maintained-feature-handbook": r"手册|说明书|使用说明|功能变更",
    "interactive-mechanism-explanations": r"讲解|说明原理|如何工作",
    "functional-ui-copy-and-direct-tone": r"界面|前端|交互|网站|说明|文档|安装|文字|交付",
    "examples-abstract-goal": r"举例|例子|例如|比喻",
    "priority-domains": r"能力建设|整理经验",
}


# Project-scoped historical leads. Match the user's current subject, never the
# expanded query containing a pending task. Reuse the board's validated heads.
_HISTORY = re.compile(
    r"上次|上回|之前|此前|以前|昨天|前面|上一版|记得|当时|原来|进展|进度|做到哪|搞好了|做好了|做完了|"
    r"完成了吗|好了吗|修好了|继续|接着|接续|\b(?:previous|last time|resume|continue|status)\b")
_FRESH = re.compile(
    r"(?:不(?:要|用|再|必|想)?|别|无需|禁止)(?:再|去)?(?:沿用|照搬|参考|继承|查|提|回顾|读取|调用|找|接着|用|按|加载|带入|回忆)|"
    r"从头|重新(?:来|做|开始|设计)|另做|新任务|忽略(?:旧|上次|之前|历史)|(?:其他|另一个|别的)项目|"
    r"只看(?:本次|当前|这次)|\b(?:ignore|forget|start over|from scratch|do not|don't)\b")
_LEAD = re.compile(
    r"^(?:请问|麻烦|请|帮我|给我|你|我们|我|还|能不能|能否|能|查查|看一下|看看|那个|这个|"
    r"提过|提到|说过|说的|决定的|确认的|上次|上回|之前|此前|以前|昨天|前面|上一版|"
    r"记得|当时|原来|继续|接着|接续|优化|改进|做一下|做|的|(?:previous|last time|resume|continue|status of)\b|\s)+")
# Keep 了 and 吗 as single tokens. Repeating overlapping alternatives
# can cause exponential backtracking on a long non-final suffix.
_TAIL = re.compile(
    r"(?:进展|进度|情况|搞好了|做好了|完成了|修好了|做完了|好了吗|到哪了|做到哪|怎么样|"
    r"做得|做的|怎么定的|怎么做的|怎么说的|还记得|原话|用的哪句话|是哪句话|有什么改进|"
    r"是什么|在哪里|了|吗|呢|呀|的|[，,。！？?!\s])+$")


def _topic(request):
    query = request.strip().casefold()
    if len(query) > 500 or not _HISTORY.search(query) or _FRESH.search(query):
        return ()
    # A follow-up may include an independent question. Do not combine its
    # terms with the subject of the history request.
    for clause in re.split(r"[，。！？,!?；;\n]", query):
        if not _HISTORY.search(clause):
            continue
        subject = _TAIL.sub("", _LEAD.sub("", clause.strip())).strip()
        if subject in {"", "云舒", "系统", "工作", "事情", "项目", "任务", "方案", "决定",
                       "内容", "记录", "哪里", "到哪", "到哪儿", "模型", "东西", "话题", "怎么"}:
            continue
        words = re.findall(r"[a-z0-9][a-z0-9_.-]*|[\u3400-\u9fff]+", subject)
        words = [w.removeprefix("的") for w in words if w not in ("云舒", "的", "和", "与")]
        if words and any(len(w) >= 2 for w in words):
            return tuple(dict.fromkeys(words))
    return ()


def related_completed_work(board, request, selected=None):
    """These references carry neither current authority nor artifact freshness."""
    if board["errors"] or selected:
        return []
    words = _topic(request)
    if not words:
        return []
    expressions = [re.compile(r"(?<![a-z0-9_.])" + re.escape(w) + r"(?![a-z0-9_]|\.\d)")
                   if w.isascii() else re.compile(re.escape(w)) for w in words]
    ranked = []
    for row in board["groups"]["completed"]:
        goal, summary = row["goal"].casefold(), row["summary"].casefold()
        score = 0
        for word, pattern in zip(words, expressions):
            if pattern.search(goal):
                score += 3
            elif pattern.search(summary):
                score += 2
            elif (len(word) >= 4 and word.endswith("系统") and
                  word[:-2] in summary):
                score += 1
            else:
                break
        else:
            ranked.append((score, row["created_at"], row["task"], row))
    if not ranked:
        return []
    ranked.sort(reverse=True)
    matches = []
    for score, _, _, row in ranked[:3]:
        if score != ranked[0][0]:
            break
        item = {k: row[k] for k in ("task", "phase", "snapshot", "created_at")}
        item["historical"] = True
        item["goal"] = row["goal"] if len(row["goal"]) <= 120 else row["goal"][:119] + "…"
        # A truncated condition or exception could reverse the meaning.
        if len(row["summary"]) <= 200:
            item["summary"] = row["summary"]
        matches.append(item)
    return matches


def needs_table_check(request):
    """Route questions about using a source value without touching ordinary output formatting."""
    if re.search(r"(?<![要能是别不])只(?:要|做|改|需)?(?:排版|美化|转格式|调整列宽)|(?:不要|无需|不用|不做|跳过)(?:再)?(?:核验|查表|取值|读表|核对数值)", request):
        return False
    return bool(re.search(
        r"查表(?:取值|计算|校核)|读表(?:取值|核验)|原表(?:未列|缺值)|合并表头|跨页续表|查不到对应值|"
        r"(?:规范|手册|规格|条文|参数表|表格|原表|表中|附表|对照表|限值表|脚注|价目表|费率表|标准表|表\s*[0-9])"
        r".{0,52}(?:数值|读数|取值|查值|缺值|额定值|上限|下限|限值|条件|查不到|不适用|查出|算出|核对|多少|校核|核验|插值|扣除)|"
        r"(?:根据|按|依据|对照|参考|查阅|从)[^，。！？\n]{0,28}表.{0,48}(?:多少|可用|适用|查值|取值|读数|限值|上限|下限|超限|应取|能否|是否符合)|"
        r"(?:核对|核验|查出|读出|提取|校核|按表|依据表|根据表|按原表).{0,44}(?:脚注|限值|净宽|参数值|取值|阈值|上限|下限|数值|计费|多少)",
        request, flags=re.S))


def support(startup, query):
    """Only route to existing resources. The host chooses actions and the plan."""
    result = {key: startup[key] for key in ("preferences", "experience", "trial", "external")}
    relevant = set(startup["matched_preferences"])
    visible, deferred = [], []
    for card in startup["preferences"]:
        pattern = _CONTEXTUAL.get(card["key"])
        if pattern and card["scope"] == "global" and card["id"] not in relevant and not re.search(pattern, query):
            deferred.append(card["key"])
        else:
            visible.append({k: card[k] for k in ("key", "scope", "instruction", "exceptions")})
    result["preferences"] = visible
    if deferred:
        result["on_demand"] = deferred
    if startup["project_context"]["state"] == "registered":
        result["project"] = startup["project_context"]
    for key in ("external_rule", "external_unavailable", "trial_rule"):
        if key in startup:
            result[key] = startup[key]
    resources = []
    root = Path(startup["skill_root"])
    if re.search(r"文件|目录|交付|命名|整理|导出|归档|folder|filename", query, re.I):
        resources.append(("naming", root / "references" / "naming.md"))
    if re.search(r"使用云舒系统|前端|界面|网站|网页|页面|审美|美学|视觉|排版|交互|布局|\bui\b", query, re.I):
        resources.append(("yunshu-aesthetics", root.parent / "yunshu-aesthetics" / "SKILL.md"))
    if needs_table_check(query):
        resources.append(("table-lookup", root / "references" / "table-lookup.md"))
    if resources:
        result["tools"] = [{"name": name, "path": str(path)} if path.is_file()
                           else {"name": name, "available": False} for name, path in resources]
    return result


def run(core, args):
    core.require(args.mode in _MODES, "Unknown boot mode.")
    root = core.root_path(args.root)
    core.require(root.is_dir(), "Project root must already exist.")
    project = core.identifier(args.project)
    query = request = core.text_field(args.query, "query")
    audit = getattr(args, "review_corrections", False)
    domains = [core.identifier(domain) for domain in core.strings(args.domain or [], "domain")]
    requested = None if args.task is None else core.identifier(args.task)

    recheck = core.strings(getattr(args, "recheck", None) or [], "recheck")
    adviser = core.evidence_module().review_module("self_check")
    review = adviser.plan(request, force=bool(recheck), numeric=needs_table_check(request))
    # Collect validated in-project heads on this same pass. No persistent reverse index.
    review_heads = [] if (review.get("trace") or requested or args.mode == "recover" or
                          re.fullmatch(r"(?:继续|接续|接着做|resume|continue)[。！! ]*", request, re.I)) else None
    full_board = core.task_board(Namespace(root=str(root), project=project, task=requested,
                                           review_heads=review_heads))
    board = core.task_board_module().compact(full_board)

    selection = board["selection"]
    task_id = board["recommendation"]
    if board["errors"] and not requested:
        selection = "inspect_board"
        task_id = None

    # The task board scopes even an explicit task to the requested project
    # before node reads the task's acceptance, blockers, or progress.
    node = None
    task = None
    if task_id:
        node = core.node_command(Namespace(
            root=str(root), task=task_id, node=None, level="node",
        ))
        row = next(row for group in full_board["groups"].values()
                   for row in group if row["task"] == task_id)
        core.require(node["parent"] == row["snapshot"], "Task changed during boot. Read current state again.")
        inspection = node["inspection"]
        task = {
            "id": task_id, "phase": node["current_phase"], "next": node["next_action"],
            "blockers": node["blockers"], "snapshot": node["parent"],
            "goal": node["goal"], "summary": node["last_output"],
            "decisions": node["decisions"], "commitments": node["commitments"],
            "remaining": [v for v in node["acceptance"] if v not in node["acceptance_met"]],
            "verification": node["verification"], "resume_digest": node["resume_digest"],
            "inspection": {
                "is_head": inspection["is_head"], "artifacts": inspection["artifacts"],
                "issues": len(inspection["issues"]), "state_changes": len(inspection["state_changes"]),
            },
        }

        if node["path_tracking"] is not None:
            task["path_tracking"] = len(node["path_tracking"]["planned_new_paths"])
        if node["delivery"]:
            task["delivery"] = True
        if node["rejected"]:
            task["rejected"] = node["rejected"]
        if node["artifacts"]:
            task["artifacts"] = node["artifacts"]
        # A lone task may coexist with an unrelated new request. Only extend
        # recall when the caller actually selects it or asks to resume.
        if requested or args.mode == "recover" or re.fullmatch(
                r"(?:继续|接着做|接续|接着来|继续做|上次的任务|resume|continue)[。！! ]*", query, re.I):
            if selection != "planned_candidate":
                domains = domains or node["domains"]
                query = "\n".join(dict.fromkeys([query, node["goal"], *node["commitments"]]))

    startup = core.start(Namespace(
        root=str(root), project=project, query=query, domain=domains, mode=args.mode,
        library=getattr(args, "library", None), offline=True, max_chars=sys.maxsize,
        limit=sys.maxsize, external_limit=sys.maxsize, trial_limit=sys.maxsize, board=board,
    ))

    rule_counts = {key: len(startup.get(key, [])) for key in
                   ("preferences", "experience", "trial", "external", "conflicts")}
    diagnostics_need_detail = node is not None and (
        not task["inspection"]["is_head"] or task["inspection"]["artifacts"] != "unchanged")
    detail_required = bool(board["errors"] or rule_counts["conflicts"] or diagnostics_need_detail)
    result = {
        "project": project, "mode": args.mode, "workflow": startup["workflow"]["path"],
        "selection": selection, "counts": board["counts"], "task": task,
        "rules": {**rule_counts, "detail_required": detail_required and not args.detail},
    }
    if board["errors"]:
        result["board_errors"] = len(board["errors"])
    if selection in ("choose_pending", "inspect_board"):
        result["candidates"] = board["candidates"]
        result["candidate_count"] = board["counts"]["pending"] or board["counts"]["planned"]
        result["decision"] = "核对看板记录，再明确任务。" if board["errors"] else "按原目标或编号接续，另有新目标时保留在办任务。"
        if len(result["candidates"]) < result["candidate_count"]:
            # A short complete list can fit in one call. Keep the original bounded
            # teaser for genuinely large boards and for error recovery.
            choices = full_board["groups"]["pending"] or full_board["groups"]["planned"]
            if len(choices) <= 20 and not detail_required and not args.detail:
                compact = [{k: v[k] for k in ("task", "goal", "phase", "priority")} for v in choices]
                if len(core.render_result({**result, "candidates": compact}, compact=True)) <= 3000:
                    result["candidates"] = compact
            detail_required |= len(result["candidates"]) < result["candidate_count"]
    elif selection == "planned_candidate":
        result["decision"] = "先核对用户当前目标、授权和该候选任务。"
    elif selection == "empty":
        result["decision"] = "当前没有可接续或计划中的任务。"
    if diagnostics_need_detail:
        result["decision"] = "先核对任务快照和产物变化，再采用已记录的下一步。"
    if task is not None:
        task.update(acceptance=node["acceptance"], authorization=node["authorization"])
    guidance = support(startup, query)
    if audit and board["errors"]:
        result["corrections_unavailable"] = "任务记录有错误，先核对来源。"
    if (full_board.get("feedback") or audit) and not board["errors"]:
        continuity = core.continuity_module()
        groups = continuity.fold(full_board.get("feedback", []))
        changes = continuity.review(groups, query)
        alignment = core.alignment_module().review(groups, request, requested, audit=audit)
        # Coalesce ordinary trials and intent corrections into one review opportunity.
        if changes.get("review") and alignment.get("review"):
            changes["review"]["groups"].extend(alignment.pop("review")["groups"])
        if alignment:
            guidance["alignment"] = startup["alignment"] = alignment
        if task and (notice := continuity.current_notice(groups, task_id)):
            task["trial_notice"] = notice
        if changes:
            guidance["preference_review"] = changes
            startup["preference_review"] = changes
    startup.pop("matched_preferences")
    if not args.detail and not detail_required:
        result["support"] = guidance
        if len(core.render_result(result, compact=True)) > 6000:
            result.pop("support")
            detail_required = True
    if not args.detail and detail_required and len(core.render_result(result, compact=True)) > 1600:
        # Expand whole records, never string fragments of an authorization or exception.
        if task:
            result["task"] = {k: task[k] for k in ("id", "phase", "snapshot", "inspection")}
        result.pop("candidates", None)
    result["rules"]["detail_required"] = detail_required and not args.detail
    if detail_required and not args.detail:
        result["detail"] = "执行、接续或应用规则前，用相同参数和 detail=true 读取完整规则与任务依据。"
    if args.detail:
        # Send the matched rules once. Keep full candidate choices only when
        # the caller still needs to make a selection.
        startup.pop("task_board")
        startup.pop("task_lookup", None)
        board_detail = {key: board[key] for key in ("errors", "housekeeping", "residue")}
        if not task_id:
            choices = full_board["groups"]["pending"] or full_board["groups"]["planned"]
            board_detail["candidates"] = [
                {key: candidate[key] for key in ("task", "goal", "phase", "priority")}
                for candidate in choices
            ]
        if "tools" in guidance:
            startup["tools"] = guidance["tools"]
        node_detail = None if node is None else {key: node[key] for key in
            ("node", "goal", "acceptance", "authorization", "inspection", "rejected", "source", "contract", "read_next",
              "path_tracking", "path_audit")}
        result.update(startup=startup, board=board_detail, node=node_detail)
    if not review and query != request:
        review = adviser.plan(query, numeric=needs_table_check(query))
    if review:
        result["self_check"] = review
        if review.get("trace"):
            if board["errors"] or review_heads is None:
                result["impact"] = {"unavailable": True, "notice": "先核对任务记录，再判断受影响范围。"}
            else:
                traced = requested if requested and any(h["task"] == requested for h in review_heads) else None
                result["impact"] = core.evidence_module().review_module("recheck").review(
                    core, root, project, review_heads, paths=recheck, task=traced, detail=args.detail)
    related = related_completed_work(full_board, request, requested)
    if related:
        result["related_work"] = related
        result["related_work_rule"] = "仅作历史线索。按需用原 task 核对决定和文件现状，本次要求优先。"
    return result
