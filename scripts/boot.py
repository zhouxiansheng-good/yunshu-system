"""Read the current project and task with a compact startup view."""
from argparse import Namespace
import sys


_MODES = ("execute", "review", "skill-authoring", "recover")


def run(core, args):
    core.require(args.mode in _MODES, "Unknown boot mode.")
    root = core.root_path(args.root)
    core.require(root.is_dir(), "Project root must already exist.")
    project = core.identifier(args.project)
    query = core.text_field(args.query, "query")
    domains = [core.identifier(domain) for domain in core.strings(args.domain or [], "domain")]
    requested = None if args.task is None else core.identifier(args.task)

    # Apply the existing recall and project rules. Text moves to the detail view
    # without changing how preferences, exclusions and conflicts are selected.
    startup = core.start(Namespace(
        root=str(root), project=project, query=query, domain=domains, mode=args.mode,
        library=getattr(args, "library", None), offline=True, max_chars=sys.maxsize,
        limit=sys.maxsize, external_limit=sys.maxsize, trial_limit=sys.maxsize,
    ))
    board = startup["task_board"]
    full_board = None
    if requested or args.detail:
        full_board = core.task_board(Namespace(root=str(root), project=project, task=requested))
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
        if full_board:
            row = next(row for group in full_board["groups"].values()
                       for row in group if row["task"] == task_id)
            core.require(node["parent"] == row["snapshot"], "Task changed during boot. Read current state again.")
        inspection = node["inspection"]
        task = {
            "id": task_id, "phase": node["current_phase"], "next": node["next_action"],
            "blockers": node["blockers"], "snapshot": node["parent"],
            "inspection": {
                "is_head": inspection["is_head"], "artifacts": inspection["artifacts"],
                "issues": len(inspection["issues"]), "state_changes": len(inspection["state_changes"]),
            },
        }

        if node["path_tracking"] is not None:
            task["path_tracking"] = len(node["path_tracking"]["planned_new_paths"])

    rule_counts = {key: len(startup.get(key, [])) for key in
                   ("preferences", "experience", "trial", "external", "conflicts")}
    context = startup["project_context"]
    diagnostics_need_detail = node is not None and (
        not task["inspection"]["is_head"] or task["inspection"]["artifacts"] != "unchanged")
    detail_required = (bool(board["errors"]) or bool(rule_counts["conflicts"]) or
                       any(rule_counts[key] for key in ("preferences", "experience", "trial", "external")) or
                       bool(startup.get("external_unavailable")) or context.get("state") == "registered" or
                       bool(diagnostics_need_detail) or bool(node and node["rejected"]))
    result = {
        "project": project, "mode": args.mode, "workflow": startup["workflow"]["path"],
        "selection": selection, "counts": board["counts"], "task": task,
        "rules": {**rule_counts, "detail_required": detail_required and not args.detail},
    }
    if board["errors"]:
        result["board_errors"] = len(board["errors"])
    if selection in ("choose_pending", "inspect_board"):
        result["candidates"] = [{key: item[key] for key in ("task", "phase")}
                                for item in board["candidates"]]
        result["candidate_count"] = board["counts"]["pending"] or board["counts"]["planned"]
        result["decision"] = "核对看板记录，再明确任务。" if board["errors"] else "先明确要接续哪一项。"
    elif selection == "planned_candidate":
        result["decision"] = "先核对用户当前目标、授权和该候选任务。"
    elif selection == "empty":
        result["decision"] = "当前没有可接续或计划中的任务。"
    if diagnostics_need_detail:
        result["decision"] = "先核对任务快照和产物变化，再采用已记录的下一步。"
    if task is not None:
        # Keep task conditions usable in a small project. Never shorten an
        # authorization or an acceptance rule to meet the compact reply target.
        conditions = {"acceptance": node["acceptance"], "authorization": node["authorization"]}
        task.update(conditions)
        if not args.detail and len(core.render_result(result, compact=True)) > 1800:
            for key in conditions:
                task.pop(key)
            detail_required = True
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
        node_detail = None if node is None else {key: node[key] for key in
            ("node", "goal", "acceptance", "authorization", "inspection", "rejected", "source", "contract", "read_next",
              "path_tracking", "path_audit")}
        result.update(startup=startup, board=board_detail, node=node_detail)
    return result
