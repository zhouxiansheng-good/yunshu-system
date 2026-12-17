"""Choose a useful countercheck, then compare project observations to frozen expectations."""
from __future__ import annotations

from decimal import Decimal
from hashlib import sha256
import json
import re


_CORRECTION = re.compile(
    r"(?:你|这里|这个|那条|上次|原来|之前|结果|结论|计算|数值|公式|判断|金额|答案|规则|逻辑|导出|报表|输出|修复|记录).{0,18}"
    r"(?:错了|不对|弄错|算错|有误|搞反|理解错|漏了|用错|不准确|对不上|不成立|不见了|丢了|重复了|忘了|偏差)|"
    r"算错了|理解反了|哪里错了|又出错|误判|复发|同类错误|一错再错|之前的错|纠正一下|纠错|"
    r"\b(?:wrong result|regression|misunderstood|you were wrong)\b", re.I)
_IMPACT = re.compile(
    r"哪些.{0,18}(?:需|要|得).{0,8}(?:重验|重算|重测|复核|重新验|重新核|重查)|"
    r"影响了?哪些|还影响|影响范围|受影响|连带影响|旧结论|重新验证|回溯影响|排查共用|"
    r"\b(?:blast radius|affected (?:findings|reports|tasks)|revalidat\w+)\b", re.I)
_SOURCE = re.compile(
    r"(?:两|多|几|不同).{0,6}(?:份|本|处|个|张|来源|渠道).{0,18}(?:相同|一样|一致|印证|独立|都说|都显示|重合)|"
    r"独立来源|交叉验证|同源|互相印证|共同错误|证据冲突|共因|共同偏差|独立证据|"
    r"\b(?:independent sources?|corroborat\w+)\b", re.I)
_BROAD = re.compile(
    r"(?:所有|全部|全面|全量|其他|每个|全公司|全线|全项目|通用|推广到).{0,18}"
    r"(?:支持|覆盖|正常|适用|站点|门店|分店|城市|地区|用户|客户|设备|订单|类型|通过|成立|推开|上线|部署|发布|可用)|"
    r"以偏概全|一概而论|能否推广|可以推广|(?:抽样|试点|小样本).{0,23}(?:代表|证明|扩大|都能|通过|推广|推到|其他|全局|能否|能用|推断)|证据范围|"
    r"\b(?:roll out|generaliz\w+|every site|all (?:users|devices|sites))\b", re.I)
_CRITICAL = re.compile(
    r"能(?:不?能|否)(?:直接|正式)?(?:发布|上线|交付|采用|投产|保证|断定|证明|全量|下结论)|"
    r"(?:可以|是否|准备|准许|能).{0,5}(?:上线|投产|交付|发布了|正式使用|作为依据|验收通过)|"
    r"重要(?:判断|决策|结论)|最终(?:判断|结论|验收)|选型决策|核实结论|验证结论|判断依据|"
    r"查明原因|找出根因|根因分析|复现故障|修复.{0,10}(?:故障|错误|误差|缺陷|偏差|失败|异常|bug)|"
    r"自查|找反例|反证|推翻|反例验证|证明.{0,10}(?:可靠|正确|可行)|"
    r"\b(?:root cause|release readiness|counterexample|prove that|go.live)\b", re.I)
_TRANSFER = re.compile(r"导出|导入|写入|保存|同步|读回|丢失|重复计|少算|多算|舍入|重复扣|漏单")
_LIMIT = re.compile(r"阈值|边界|上限|下限|临界值|不得超过|不能超过|不小于|至少|大于等于|小于等于|[≥≤]|[<>]=")
_NUMBER = re.compile(r"(?:上限|下限|阈值|临界值|不得超过|不能超过|不小于|至少|小于等于|大于等于|[≤≥]|[<>]=)"
                     r"(?:是|为|设为|等于)?\s*([+-]?[0-9]{1,14}(?:\.[0-9]{1,8})?)(?![0-9.])")
_SIMPLE = re.compile(r"^(?:请|麻烦|帮我|把|给我|只|一下|这段话|下面|以下|这句话|内容|这段|这句|这份|文字|直接|将|这|的|\s)*"
                     r"(?:翻译|译成|改写|润色|摘抄|排版|调整字体|改个标题|改成英文|校对标点|美化)")
_IGNORE = re.compile(r"只(?:改|做|需要|要)(?:一?下)?(?:排版|翻译|颜色|文案|格式|标题|错别字)|"
                     r"(?:不必|无需|不用|不要|跳过)(?:做|再|进行)?(?:自查|反查|分析|核验|验证|复核)")


def plan(request, *, force=False, numeric=False):
    """Only trigger guidance. Do not turn a question into a new work item."""
    if not force and (_SIMPLE.search(request.strip()) or _IGNORE.search(request)):
        return {}
    correction = bool(_CORRECTION.search(request))
    impact = force or bool(_IMPACT.search(request))
    shared, broad = bool(_SOURCE.search(request)), bool(_BROAD.search(request))
    limit = bool(_LIMIT.search(request))
    if not (correction or impact or shared or broad or _CRITICAL.search(request)
            or (limit and (numeric or re.search(r"校验|核对|判断|检验|测试|会不会|要求|判定|确认|算不算|验证|是否", request)))):
        return {}
    result = {"guide": "references/self-check.md"}
    if correction or impact:
        result["diagnose"] = "先复现原输入。换一条共用方法的不同输入，再用独立办法复算，按观测区分个例、共用缺陷或待核。"
    if shared:
        result["independence"] = "追到原件、上游数据与处理方法。换名称或重复调用不能增加独立支持。"
    if broad:
        result["coverage"] = "逐项对照结论涉及的对象与实测对象。缺口单列，只承诺已覆盖的范围。"
    if limit:
        found = _NUMBER.search(request)
        if found:
            v = Decimal(found[1])
            d = Decimal(1).scaleb(v.as_tuple().exponent)
            result["probe"] = f"试取 {v-d:f}、{v:f}、{v+d:f}。按真实单位和最小步长调整，先比较后显示。"
        else:
            result["probe"] = "将输入放在恰好相等和刚越界两侧，核对比较方向和原始精度。"
    elif shared:
        result["probe"] = "让两份材料共用一次错误的上游处理，再用独立原件或手算检查能否识别共错。"
    elif _TRANSFER.search(request):
        result["probe"] = "固定一个正常样本，再试显式零值、空值或重复提交中最能揭露误判的一项，从成品读回。"
    elif broad:
        result["probe"] = "挑一个没有参与试点且条件不同的对象，与已通过对象对照。"
    elif numeric:
        result["probe"] = "换一项列条件或对象，保留相同数字，核对依据能否区分。"
    else:
        result["probe"] = "先写明另一个能解释现象的原因，再只改变一个能让两种解释给出不同结果的条件。"
    result["action"] = "由助手做能改变判断的最小检查。说明可确认的范围，反例成立就修正结论。"
    if impact or correction:
        result["trace"] = True
    return result


def _record(check, path):
    # Compare actual I/O only. Never execute code or commands named in a receipt.
    data = json.loads(check.document(path))
    if not isinstance(data, dict):
        raise ValueError("对照记录需要 JSON 对象。")
    return data


def _equal(a, b):
    def canon(x):
        return json.dumps(x, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return canon(a) == canon(b)


def challenge(check, spec):
    """Compare two or three distinct inputs to observations from the declared version."""
    allowed = {"against", "expected", "observed", "method", "previous"}
    if not isinstance(spec, dict) or set(spec) - allowed or not {"against", "expected", "observed"} <= spec.keys():
        raise ValueError("challenge 需要 against、expected、observed。")
    if not all(isinstance(s, str) and s.strip() for s in spec.values()):
        raise ValueError("请写出待排除的解释和项目内文件路径。")
    exp = _record(check, spec["expected"])
    obs = _record(check, spec["observed"])
    cases = set(exp)
    if cases not in ({"control", "probe"}, {"control", "probe", "sibling"}):
        raise ValueError("预期文件需要 control 和 probe，纠错时可增加 sibling。")
    files = [check.file(spec[k]).resolve() for k in ("expected", "observed", "previous", "method") if k in spec]
    if len(set(files)) != len(files):
        raise ValueError("预期、观测、旧记录和方法须分别绑定。")
    result = {"against": spec["against"], "passed": False}

    def stop(reason):
        return dict(result, reason=reason)

    if "method" in spec:
        method = check.file(spec["method"])
        if obs.get("method_sha256") != sha256(method.read_bytes()).hexdigest():
            return stop("实测使用的方法版本与当前文件不符，需要重跑。")

    def compare(rows):
        if set(rows) - {"method_sha256"} != cases:
            raise ValueError("实际输出必须与预期用例逐项对应。")
        checks = {}
        for name in sorted(cases):
            before, after = exp[name], rows[name]
            if not (isinstance(before, dict) and set(before) == {"input", "expected"}
                    and isinstance(after, dict) and set(after) == {"input", "actual"}):
                raise ValueError(f"{name} 的输入、独立预期或实际结果不完整。")
            if not _equal(before["input"], after["input"]):
                raise ValueError(f"{name} 实测与预期输入不一致。")
            checks[name] = _equal(before["expected"], after["actual"])
        return checks

    checks = compare(obs)
    result["cases"] = checks
    if any(_equal(exp[a]["input"], exp[b]["input"]) for a in cases for b in cases if a < b):
        return stop("重复输入无法区分两种解释，换一个反例。")
    if "previous" in spec:
        previous = compare(_record(check, spec["previous"]))
        result["previous"] = previous
        if not previous["probe"] and not previous.get("sibling", True):
            result["pattern"] = "repeated"
            result["scope"] = "不同输入都出现偏差，优先检查共用环节，根因仍需单独核实。"
        elif not previous["probe"] and "sibling" in previous and previous["control"]:
            result["pattern"] = "observed_once"
            result["scope"] = "只在原例见到偏差，对照范围以外仍未知。"
        else:
            result["pattern"] = "undetermined"
            result["scope"] = "目前不足以判断影响范围。"
        if previous["probe"]:
            return stop("原例未复现偏差，不能据此宣称已经修复。")
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        return stop("实测不符合预期，需修正判断或实现并复验 " + "、".join(failed))
    return dict(result, passed=True)
