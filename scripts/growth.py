"""Private, opt-in daily reflection. No network, project files or skill library access."""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import sys


# Only the codes on the left may enter the personal store. Never echo the
# user's text, a project name, a free-form model field or an old instruction.
# Keep literal meanings. "Nothing noticeable" is not numbness. A description
# of tightening is not automatically an emotion or a cause.
FEELINGS = {
    "tight": ("紧张", r"紧张|心里(?:仍然|有点|特别|很|好|还是|挺|又|一直|依旧|感觉|有些|发){0,3}紧(?!迫|急)|紧绷|绷着"),
    "body": ("身体发紧", r"(?:胃|胸口|肩膀|喉咙|身体|肚子|后背)(?:部|里|很|有点|好|还是|发|特别|感觉|一){0,4}紧(?!张)|发紧"),
    "blocked": ("身体有堵塞感", r"(?:胃|胸口|喉咙|心口)(?:里|有点|好|还|很){0,3}堵"),
    "anxious": ("焦虑", r"焦虑|焦躁"),
    "uneasy": ("不安", r"心慌|不安|忐忑"),
    "hurried": ("着急", r"着急|心急|急躁"),
    "irritable": ("烦躁", r"烦躁|心烦|有点儿?烦(?!琐)|很烦(?!琐)"),
    "angry": ("生气", r"生气|恼火|愤怒|气愤"),
    "distress": ("难受", r"难受"),
    "sad": ("难过", r"难过|伤心|悲伤|想哭|低落"),
    "scared": ("害怕", r"害怕|恐惧"),
    "worried": ("担心", r"担心"),
    "pressed": ("压抑", r"压抑|憋闷|憋屈"),
    "stress": ("有压力", r"压力(?:很大|好大|特别大|大|山大)|有(?:点|些)?压力"),
    "hurt": ("委屈", r"委屈"),
    "disappointment": ("失落", r"失落"),
    "tired": ("疲惫", r"疲惫|疲倦|(?:好|很|有点儿?|太|心|身体)累"),
    "lost": ("迷茫", r"迷茫|茫然"),
    "alone": ("孤独", r"孤独|寂寞"),
    "empty": ("空落", r"空落落|空荡荡|空虚"),
    "flat": ("麻木", r"麻木"),
    "neutral": ("没明显感觉", r"没(?:有)?(?:什么|明显的?)?感觉(?!到)"),
    "calm": ("平静", r"平静|平和|宁静|安宁|安定|心安"),
    "easy": ("放松", r"放松|轻松|松弛|自在"),
    "joy": ("快乐", r"喜悦|快乐|开心|欢喜|愉悦"),
    "warm": ("温暖", r"温暖|暖暖的"),
    "relieved": ("释然", r"释然|如释重负"),
}
METHODS = {
    "observe": ("观察感受", r"(?:看着|看见|看到|观察|觉察|留意|注意到了?)(?:到|了|着)?(?:这|那|自己|一|的|份|股|个|种|我的|在|正|心里){0,6}(?:它|情绪|感受|念头|紧张|焦虑|着急|生气|难过|感觉|想法|心情|心念)|(?:像|是|成了)(?:一?个)?观察者|觉察(?:到)?(?:了)?(?:自己|内心|当下)|在觉察(?:[，。 ]|$)|(?:观察|觉察)(?:着|到)?自己(?:$|[，。 ])"),
    "body": ("留意身体", r"(?:感受|留意|注意到|觉察到|观察|扫描|注意力放在)(?:到了|了|着|自己|的|一下){0,4}(?:身体|双脚|脚底|肩膀|胸口|胃部|下巴|脚下)"),
    "breath": ("留意呼吸", r"(?:观察|留意|跟着|数|注意力放在|注意到|感受|觉察|专注|练)(?:了|着|自己|在|的|到|几次|一次|下|于){0,5}呼吸|深呼吸|呼吸了几次"),
    "allow": ("允许感受存在", r"允许(?:它|自己|感受|情绪|这份感受|这个感觉|这股情绪|紧张|焦虑).{0,5}(?:在|存在|待着|出现|发生)|让它待|(?:接纳|接受)(?:了)?(?:自己|这种感受|情绪|感受|它)|不再抗拒(?:它|情绪|感受)|没有对抗它"),
    "release": ("尝试放下", r"试(?:了|着).{0,3}(?:放下|放开|释放)(?:它|情绪|感受|念头|这|[，。]|$)|做了释放|用了释放法|释放过(?:一次)?情绪|放开了它|放下了(?:情绪|念头|执念|那份|它)"),
    "present": ("回到当下", r"回到(?:了)?当下|专注(?:于)?当下|活在当下|回到此刻"),
    "kind": ("善待自己", r"原谅了自己|对自己温柔|没再责怪自己|没有责怪自己|不再责怪自己"),
    "still": ("静坐", r"静坐(?:了|时|中|$)|静静(?:地)?坐了|打坐(?:了|时|中|$)"),
    "meditate": ("冥想", r"冥想(?:了|时|中|$)"),
    "forgive": ("原谅", r"原谅了(?:别人|对方|他|朋友|她)|都原谅了"),
}
CHANGES = {
    "same": ("感受仍在", r"(?:情绪|感受|感觉|紧张|焦虑|难过)还在|(?:还是|依然|仍然)(?:很|有点|那么|挺|有些|一样)?(?:紧|焦虑|生气|难过|害怕|压抑)|没(?:有)?(?:什么)?变化|没变$|没好转|没(?:有)?(?:更)?轻松|没松|没用$|没能放松|放松不下来"),
    "lighter": ("有所缓和", r"松了(?:一?点|些|一口气|下来)|轻了(?:点|一些|不少)|缓和了|好(?:了)?(?:一点|一些|很多|多了)|轻松了|慢慢放松|平静下来|平静了|放松了|(?:没|不)(?:有|再|再是|像之前|如以前)?那么(?:紧张|紧|焦虑|难过|压抑|堵|害怕|着急)"),
    "stronger": ("感受增强", r"更(?:加)?(?:紧|焦虑|难过|着急|不安|害怕)|更强烈|加重了|越.{1,10}越(?:紧张|着急|焦虑)"),
    "space": ("能观察到它", r"(?:能|可以|开始|发现自己在)(?:够|慢慢|清楚地)?(?:看着|观察|觉察到|看到|看见)(?:自己|这|它|情绪|感受|念头)|没(?:再|有)?被(?:情绪|感觉|想法|它|那个念头)(?:卷走|带走|牵着走)|没跟着它跑"),
    "choice": ("多了选择余地", r"多了(?:一|点|些|更多|一点)(?:的)?选择(?:的)?余地|有了选择的空间|能停一下再决定"),
    "passed": ("感受过去了", r"(?:情绪|感觉|紧张|焦虑)(?:过去|走|散|消失)了|不再紧张|不紧张了|不焦虑了|它就走了"),
}
FIELDS = (FEELINGS, METHODS, CHANGES)
PRACTICES = (
    "感受一下身体和椅子或地面接触的地方，停一会儿就好。",
    "留意此刻自然的一次呼吸，保持原来的节奏。",
    "在心里给当下的感受取一个贴近它的词。说不清也可以。",
    "念头出现时，试着在前面加一句“我注意到自己正在想……”。",
    "安静片刻，感受一下今天自己最在意的是什么。",
    "把一件刚注意到的事和你对它的解释轻轻分开。",
    "今天再遇到熟悉的情绪时，留意自己是否多了一点选择的余地。",
)
PREFIX = "云舒成长 · 仅供当前个人对话。"
PAUSE = (r"(?:暂停|停止)(?:个人)?成长(?:记录|提醒|支持|模块)?|(?:以后|暂时|先)?(?:别|不要|不想|不用|停止)(?:你|帮我|给我|再|继续|自动|替我){0,4}"
         r"(?:记录|收集|记|提醒|跟进|问)(?:我的?|这些|个人)?(?:身心|情绪|感受|成长|成长记录|这个)?(?:了|吧)?")
RESUME = r"恢复(?:个人)?成长(?:提醒|记录|支持|模块)?|继续(?:帮我)?(?:做)?成长记录"
SKIP = r"(?:先办|先做|回到|继续|先忙)(?:原来|刚才)的事|今天(?:先)?(?:跳过|别问|不聊|不练|别提醒|不记)(?:了|这个|成长)?|跳过(?:今天|这次|成长提醒)?|先不聊(?:了|这个|成长)?"
REVOKE = (r"(?:停用|撤回|取消|撤销)(?:我的?|个人|对)?成长(?:授权|记录授权|记录的授权|记录|模块|支持|功能)|"
          r"(?:清空|删除|清除|忘掉)(?:全部|所有|我的|所有的|个人){0,3}成长记录(?:并停用)?|(?:把)?(?:我的|所有|全部|个人){0,3}成长记录(?:都|全部)?(?:删掉|删除|清空|清除)")
VIEW = r"(?:让我)?(?:看一?看|查看|回顾|回看|复盘|看下|看)(?:我|我的)?(?:最近|这周|近期|本周)?(?:的)?(?:个人)?成长(?:记录|情况|变化|回顾)|成长回顾|我的成长记录"
DELETE = r"(?:删掉|删除|撤回|忘掉|清除)(?:刚才的?|上|最?后|最近的?|最新的?|刚才那)?(?:这|那|一)?条(?:成长)?记录|(?:这条|刚才那条)(?:删掉|别记|不要记|不记录|不算)|(?:删除|撤回|忘掉)上一条|(?:删除|撤回|忘掉|删掉)刚才的成长记录"
CORRECT = r"^(?:更正(?:一下)?(?:上一条成长记录|上一条|成长记录)?[，,:：]?|刚才说错了[，,]?|不对[，,](?:我)?(?:是|其实是)?)"
GREET = r"(?:云舒[，,]?)?(?:早|早上好|早安|中午好|下午好|晚上好|你好|嗨|在吗|我来了|我回来啦|随便聊聊|陪我聊聊|今天聊点什么)(?:呀|啊|哦|[，,]?云舒)?"
PRACTICE = r"(?:云舒[，,]?)?(?:今天|现在|这次|咱们|我们)?(?:的)?(?:怎么练(?:习)?|练什么|做什么练习|该练什么|练一下|身心灵练习|成长练习|成长提醒|带我练(?:一下|一会儿)?|给我一个练习|做个练习|陪我静一静|接着练|继续练习)"
# Reject non-personal passages before interpreting individual clauses. In
# particular "I" inside instructions, fiction and examples is not the user.
NONPERSONAL = re.compile(
    r"""[「」『』“”"<>]|https?://|例如|比如|举例|举个例|例子|比方|比喻|假如|如果|假设|要是|想象|转发|脚本|这句|样例|示例|测试|角色扮演|台词|引述|"""
    r"帮我(?:改|写|做|修|生成|发|翻译|总结)|改短|翻译|改写|润色|编写|文案|演示|原文|故事|小说|主角|作者|歌词|音乐|提示词|代码|程序|模块|开关|接口|机器人|智能体|功能需求|工程|项目|进度|数据|报表|比例|软件|文件|图片|文档|拍摄|预算|时间很紧|时间紧张|资金紧张|人手紧张|工期紧张|进展|资源紧张|经费紧张|库存紧张|剧情|市场紧张|导出|排版|手机|"
    r"我(?:的)?(?:朋友|孩子|同事|客户|家人|妈妈|爸爸|对象|室友|舍友)|(?:他|她|别人|同事|孩子|客户|朋友|父母|家人|妈妈|爸爸)(?:也|有点|很|特别|非常|觉得|感到|说|最近|今天|不|太|真的|一直|这几天|昨天|在|挺|好)|"
    r"书里|书中|一本|这本书|词语|这个词|概念|理论|书名|读书|看书|这段话|打个比|讲的是|说的是|不是我|拿来当|"
    r"怎么用|什么意思|是否可信|真假|多少钱|定价|催款|合同|报价|工程款|赚钱项目|股价|股市|交易|成交")
UNCERTAIN = re.compile(r"我想知道|我准备|大概是|我似乎|或许|应该会|也许是|我能不能|我会不会|我是否|如何才能|我应该|我希望|我想要|我可能|我猜|我怀疑|是不是|能否|为什么会|不确定|好像是|说不准|不记(?:得)?了|目标是|打算|明天|准备要|我想(?:学|练|试|回到|开始|让|放松|感受|变|尝试|要|观察|做|达到|体验)|我正在学|学会|我计划|下次要|我想讨论|想了解|想问|计划要|是否|怎么才能|该如何|怎样才能|什么是|原理|有什么用|如何练|怎样练|能不能|我能否")
URGENT = re.compile(r"自杀|自残|伤害自己|不想活|结束生命|想死|活不下去|杀人|伤害他人|想伤人|胸痛|胸口剧痛|喘不过气|呼吸困难|快要昏倒|快晕倒|不能呼吸")
NO_STORE = re.compile(r"(?:不用|不要|别|不许|不想|不希望|禁止|不必|不)(?:再|你|先|把|给我|替我|帮我|保存|下|这条|这次|这个|这句话|往|在|进|成长记录|里|被|将){0,7}(?:记|存|保存|留痕|写|收集)|只听我说|只想说说|先听我说|听我说就好|这次保密")
NEGATED = re.compile(r"(?:不|不是|并非|没|没能|没有|不能|无法|不会|没法|没办法|难以|不能够|不像之前|不如以前|不再|不太|不想|并不|不到|想|希望|想要|渴望|担心|害怕|追求|应该|想让自己|希望自己)"
                     r"(?:那么|很|太|特别|再|更|一直|能|感到|感觉到|体会到|感受到|任何|觉得|我|去|尝试|过|做到|变得|让自己|自己|是|在|想|练习|尽力|感受|试着|已经|那么的|一点|开始|还){0,5}$")


def _codes(text, choices):
    hits = []
    for code, (_, pattern) in choices.items():
        for found in re.finditer(pattern, text):
            left = text[max(0, found.start()-24):found.start()].split("，")[-1]
            left = left.removeprefix("不过")
            if NEGATED.search(left) or re.search(r"(?:没有|未曾|不曾|没法|无法|不觉得|不曾有).{0,12}(?:和|或|与|及|、)$", left):
                continue
            if re.match(r"不起来|不了|是最|最重要|才是|的意义|失败|不到|不下来|不了解|不成|不动|法|练习|不下去|的方法", text[found.end():]):
                continue
            hits.append((found.start(), code))
            break
    return [value for _, value in sorted(hits)[:3]]


def extract(text, *, replying=False, correcting=False):
    if NONPERSONAL.search(text) or URGENT.search(text) or NO_STORE.search(text):
        return None
    # "我有点焦虑，怎么调节？" has a report followed by a question.
    clauses = re.split(r"[。！!，,；;\n]", text)
    parts = [v.strip() for v in clauses if v and not UNCERTAIN.search(v) and not re.search(r"[?？]|[吗么]$|怎样|为何|会不会", v)]
    text = "，".join(parts)
    direct = re.search(r"(?<![你他她问让教叫对给替帮])我(?!们)|^(?:心里|内心|身体|此刻|刚才|今天|现在|这会儿|刚刚|最近|刚才)", text)
    if (not direct and not correcting and not replying and re.fullmatch(
            r"(?:有点|很|挺|感觉|内心|太|特别|好)(?:难过|焦虑|平静|紧张|害怕|累|开心|烦|心烦|生气|难受|放松)了?", text)):
        direct = True
    if not (direct or replying or correcting) or (not direct and not correcting and len(text) > 48):
        return None
    values = [_codes(text, choices) for choices in FIELDS]
    feelings, methods, changes = values
    if not feelings and not methods:
        # A comparative like "好了一点" has meaning only within an active reflection.
        if not changes or not (replying or correcting or re.search(r"感受|情绪|紧张|焦虑|难过|压力|心情|感觉|放松不下来", text)):
            return None
        if not (direct or correcting) and not re.search(r"情绪|感受|感觉|心情|身体|刚才|现在|紧张|焦虑", text) and len(text) > 10:
            return None
    return values


def key(*parts):
    return sha256(json.dumps(parts, ensure_ascii=False).encode("utf-8")).hexdigest()


def workspace_key(root):
    p = Path(root)
    if not p.is_absolute():
        raise ValueError("absolute workspace required")
    path = p.resolve(strict=True)
    if not path.is_dir() or path == Path(path.anchor):
        raise ValueError("workspace directory required")
    stat = path.stat()
    return key(os.path.normcase(str(path)), stat.st_dev, stat.st_ino)


def _db_file():
    base = Path.home().resolve() / ".yunshu" / "personal"
    target = base / "growth.sqlite3"
    if target.resolve() != target or (target.exists() and target.stat().st_nlink != 1):
        raise ValueError("unsafe personal store path")
    return target


def enable(root, host, provider, consent):
    if host not in ("codex", "desktop") or consent != "explicit-self-report" or not provider.strip():
        raise ValueError("expected explicit scope and provider")
    scope = workspace_key(root)
    path = _db_file()
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        if os.name != "nt":
            path.chmod(0o600)
        db.executescript("""
        CREATE TABLE IF NOT EXISTS access(
          scope TEXT, host TEXT, recipient TEXT, consent TEXT, granted TEXT, paused INTEGER DEFAULT 0,
          PRIMARY KEY(scope,host,recipient));
        CREATE TABLE IF NOT EXISTS daily(scope TEXT PRIMARY KEY, day TEXT, reason TEXT);
        CREATE TABLE IF NOT EXISTS entries(
          id INTEGER PRIMARY KEY, scope TEXT, host TEXT, recipient TEXT,
          stamp TEXT, source TEXT UNIQUE, session TEXT, episode TEXT, labels TEXT);
        CREATE INDEX IF NOT EXISTS recent ON entries(scope,host,recipient,id);
        CREATE TABLE IF NOT EXISTS seen(
          source TEXT PRIMARY KEY, scope TEXT, session TEXT, stamp TEXT, follow INTEGER);
        CREATE INDEX IF NOT EXISTS same_session ON seen(scope,session,stamp);
        """)
        db.execute("INSERT OR IGNORE INTO access(scope,host,recipient,consent,granted) VALUES(?,?,?,?,?)",
                   (scope, host, key(provider), consent, datetime.now(timezone.utc).isoformat()))
    return {"enabled": True, "host": host}


def label(values):
    return "，".join("、".join(table[code][0] for code in group)
                     for table, group in zip(FIELDS, values, strict=True) if group)


def instruction(text, values, previous, day, *, intentional=False):
    # Use a previous observation only as a dated, revisable reference.
    intro = PREFIX + "仅本轮有效。先接住用户的话，最多一句练习或一个问题，不要求回答或记日记。"
    if re.search(r"释放|放下|放开|摆脱|消除|赶走", text):
        practice = "如果愿意，就让这份感受在这里待一会儿，不需要把它赶走。"
    elif re.search(r"开悟|显化|神秘|玄幻|巧合|物理|证实|验证|求证", text):
        practice = "先分开亲历与解释。只问“先放下解释，你直接体验到了什么？”不把巧合当因果。"
    elif values and "space" in values[2]:
        practice = "可以问“当你看着这份感受时，你和它的关系有什么不同？”"
    elif values and "stronger" in values[2]:
        practice = "可以先感受一下脚底和地面的接触。"
    elif values and ("joy" in values[0] or "calm" in values[0]):
        practice = "静静感受这一刻就好，允许它自然变化。"
    elif values and values[0]:
        practice = "当下这份感受，在身体哪里最容易被你觉察到？"
    elif previous:
        _, last = previous
        if "space" in last[2]:
            practice = "此刻，你最先觉察到的是身体的感觉，还是心里的一句话？"
        elif "stronger" in last[2] or "same" in last[2]:
            practice = "今天可以只感受双脚和地面的接触，不必努力改变心情。"
        elif "lighter" in last[2] and last[1]:
            practice = "不推断上次变化的原因。可以问“今天再轻轻试一回，实际有什么不同？”"
        elif "calm" in last[0] or "joy" in last[0]:
            practice = "允许今天的感受和上次不同，安静留意此刻最自然的一次呼吸。"
        else:
            practice = "先留意此刻的感受，看看与上次相比，和它相处的方式有没有变化。"
    else:
        practice = PRACTICES[day.toordinal() % len(PRACTICES)]
    if previous:
        date, labels = previous
        intro += "可参考" + date + "的自述“" + label(labels) + "”。现在以新感受为准。"
    return intro + ("先回应用户明确的问题。" if intentional else "") + practice


def _window(db, route, limit):
    rows = db.execute("SELECT id,stamp,labels,session,episode FROM entries WHERE scope=? AND host=? AND recipient=? "
                      "ORDER BY id DESC LIMIT ?", (*route, limit))
    return [(i, datetime.fromisoformat(when), json.loads(values), session, ep)
            for i, when, values, session, ep in rows]


def _summary(db, route, latest):
    """Reconstruct one short exchange, using only live rows, never a stored derivative."""
    rows = db.execute("SELECT labels FROM entries WHERE scope=? AND host=? AND recipient=? "
                      "AND episode=? ORDER BY id DESC LIMIT 8", (*route, latest[4]))
    parts = [json.loads(row[0]) for row in rows]
    together = [[], [], []]
    for feelings, methods, changes in reversed(parts):
        if feelings:
            together[0] = list(dict.fromkeys([*together[0], *feelings]))
        if methods:
            together[1] = list(dict.fromkeys([*together[1], *methods]))[-2:]
        if changes:
            together[2] = changes
    if len(together[0]) > 2:
        together[0] = [together[0][0], together[0][-1]]
    return latest[1].date().isoformat(), together


def _process(db, text, route, session, source, now):
    scope = route[0]
    day = now.date().isoformat()
    stamp = now.isoformat(timespec="microseconds")
    grant = db.execute("SELECT paused FROM access WHERE scope=? AND host=? AND recipient=? "
                       "AND consent='explicit-self-report'", route).fetchone()
    if not grant or db.execute("SELECT 1 FROM seen WHERE source=?", (source,)).fetchone():
        return {}
    command = text.strip(" ！!。~～，,")
    command = re.sub(r"^(?:麻烦你|麻烦|请你|请|帮我|给我|我想|我要|先|云舒[，,]?){1,3}", "", command)
    if re.fullmatch(REVOKE, command):
        for table in ("entries", "seen", "daily", "access"):
            db.execute("DELETE FROM "+table+" WHERE scope=?", (scope,))
        return {"hint": PREFIX + "已撤回本工作区授权，清除了本机成长摘要和跟进。原聊天记录由客户端单独管理。"}

    def mark_turn(follow=False):
        db.execute("UPDATE seen SET follow=0 WHERE session=? AND follow=1", (session,))
        db.execute("INSERT INTO seen VALUES(?,?,?,?,?)", (source, scope, session, stamp, int(follow)))

    def daily(reason):
        db.execute("INSERT OR REPLACE INTO daily VALUES(?,?,?)", (scope, day, reason))

    recent = db.execute("SELECT stamp FROM seen WHERE session=? AND follow=1 ORDER BY rowid DESC LIMIT 1",
                        (session,)).fetchone()
    replying = bool(recent and 0 <= (now-datetime.fromisoformat(recent[0])).total_seconds() <= 1800)
    pause, resume = re.fullmatch(PAUSE, command), re.fullmatch(RESUME, command)
    if pause and not replying and not re.search(r"成长|情绪|感受|身心", command):
        pause = None
    if pause or resume:
        db.execute("UPDATE access SET paused=? WHERE scope=?", (int(bool(pause)), scope))
        db.execute("UPDATE seen SET follow=0 WHERE scope=? AND follow=1", (scope,))
        mark_turn()
        return {"hint": PREFIX + ("已暂停记录和提醒。可说“恢复成长记录”。" if pause else "已恢复成长记录。")}

    delete = bool(re.fullmatch(DELETE, command) and ("成长" in command or replying))
    if grant[0] and not delete:
        return {}
    skip = re.fullmatch(SKIP, text.strip("。，,！! "))
    if skip or (not delete and NO_STORE.search(text)):
        if replying or "成长" in command or skip:
            mark_turn()
            daily("skip" if skip else "offered")
        return {}
    if not delete and (URGENT.search(text) or NONPERSONAL.search(text) or text.startswith("/")):
        if recent:
            db.execute("UPDATE seen SET follow=0 WHERE session=? AND follow=1", (session,))
        return {}

    request = command.rstrip("?？")
    view = re.fullmatch(VIEW, request) or (replying and re.fullmatch(
        r"你(?:都)?帮我记了什么|(?:我)?(?:最近|这周|这些天)(?:有什么|有哪些|有啥)变化", request))
    correction = re.match(CORRECT, command) if ("成长记录" in command or replying) else None
    if not correction and re.match(r"更正|刚才说错了|不对[，,]", command):
        return {}
    corrected = command[correction.end():] if correction else text
    values = extract(corrected, replying=replying, correcting=bool(correction))
    greet = re.fullmatch(GREET, request)
    practice = re.fullmatch(PRACTICE, request)
    personal = not UNCERTAIN.search(text) and re.search(
        r"我(?:现在|此刻|最近|今天|刚才|有点|突然|一直|还是|很|总是|也|感觉|不知道怎么){0,4}"
        r"(?:想静一静|感受不到|放不下|释放不出来|无法释放|想练习觉察|想聊聊我的感受|想练习放下|在练习觉察|体验到|想探索内心|越想放下|想练习观察|想试试释放|想(?:多|更多)?关注(?:个人|自己的)?身心(?:灵)?|希望探索自己的内心)", text)
    if not any((view, delete, correction, greet, practice, values, personal)):
        if recent:
            db.execute("UPDATE seen SET follow=0 WHERE session=? AND follow=1", (session,))
        return {}
    mark = db.execute("SELECT reason FROM daily WHERE scope=? AND day=?", (scope, day)).fetchone()
    if mark == ("skip",) and not (view or delete or correction or practice):
        return {}
    prior = _window(db, route, 1)
    previous = prior[0] if prior else None
    if view:
        mark_turn(True)
        rows = _window(db, route, 7)
        if not rows:
            return {"hint": PREFIX + "本入口还没有可回看的个人成长摘要。"}
        lines = [when.strftime("%Y-%m-%d %H:%M") + "  " + label(labels)
                 for _, when, labels, _, _ in reversed(rows)]
        return {"hint": PREFIX + "以下按自述时间排序，最多七条。保留原意，缺项留空。"
                "可以对照开始的感受、觉察方式和后来的改变，不猜动机，不声称疗效。\n" + "\n".join(lines)}
    # An unqualified 'actually...' only changes the preceding report if the
    # explicitly rejected feeling was in it. A new contrast is a new report.
    if replying and previous and previous[3] == session and not correction:
        contrast = re.match(r"^我?不是([^，,。]{1,10})[，,](?:而?是|只是)", command)
        if contrast and set(_codes(contrast[1], FEELINGS)).intersection(previous[2][0]):
            correction = contrast
            values = extract(command[contrast.end():], correcting=True)
    if delete or correction:
        if not previous:
            return {"hint": PREFIX + "当前入口没有可更改的记录。"}
        # A simultaneous session must not redirect a short correction to its own entry.
        if "成长" not in command and previous[3] != session:
            reviewed = db.execute("SELECT 1 FROM seen WHERE session=? AND follow=1 AND stamp>=?",
                                  (session, previous[1].isoformat(timespec="microseconds"))).fetchone()
            if not reviewed:
                return {}
        if correction and not values:
            return {"hint": PREFIX + "无法确定更正后的感受，请只核对用户要改的那一处。"}
        if delete:
            mark_turn()
            db.execute("DELETE FROM entries WHERE id=?", (previous[0],))
            return {"hint": PREFIX + "已删除当前入口最近一条成长记录，不再引用。"}
        changed = [fresh or old for fresh, old in zip(values, previous[2], strict=True)]
        mark_turn(True)
        db.execute("UPDATE entries SET labels=?,source=? WHERE id=?",
                   (json.dumps(changed), source, previous[0]))
        return {"hint": PREFIX + "已按本次自述更正上一条，旧理解停用。当前记录为“" + label(changed) + "”。"}

    mark_turn(True)
    if values:
        linked = bool(previous and replying and previous[3] == session and
                      previous[1].date() == now.date() and 0 <= (now-previous[1]).total_seconds() <= 1800)
        if not linked or values != previous[2]:
            db.execute("INSERT INTO entries(scope,host,recipient,stamp,source,session,episode,labels) "
                       "VALUES(?,?,?,?,?,?,?,?)", (*route, stamp, source, session,
                       previous[4] if linked else source, json.dumps(values, separators=(",", ":"))))
    if mark and not practice:
        return {}
    daily("offered")
    reference = None
    if previous and 0 <= (now-previous[1]).total_seconds() <= 7*86400:
        reference = _summary(db, route, previous)
    return {"hint": instruction(text, values, reference, now.date(), intentional="?" in text or "？" in text)}


def handle_turn(data, host, *, now=None):
    """One eligible main-user turn. Every mutation is serialized with its consent check."""
    if not isinstance(data, dict) or host not in ("desktop", "codex"):
        return {}
    if any(not isinstance(data.get(x), str) or not data[x].strip()
           for x in ("text", "session", "turn", "workspace", "provider")):
        return {}
    text = data["text"].strip()
    if len(text) > 16000 or "agent_id" in data or "agent_type" in data:
        return {}
    path = _db_file()
    if not path.is_file():
        return {}
    route = (workspace_key(data["workspace"]), host, key(data["provider"]))
    session = key(*route, data["session"])
    source = key(session, data["turn"])
    now = now or datetime.now().astimezone()
    with closing(sqlite3.connect(path.as_uri()+"?mode=rw", uri=True, timeout=1)) as db, db:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("BEGIN IMMEDIATE")
        return _process(db, text, route, session, source, now)


def _thread(session, root):
    """Read only the current thread attribution and provider, never search chat history."""
    base = Path.home().resolve() / ".codex"
    path = base / "state_5.sqlite"
    if not path.is_file() or path.resolve() != path:
        return None
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=0.5)) as db:
        row = db.execute("SELECT source,model_provider,cwd,rollout_path FROM threads "
                         "WHERE id=? AND archived=0", (session,)).fetchone()
    if not row or row[0] not in ("vscode", "cli", "appServer") or not row[1]:
        return None
    if not row[2] or workspace_key(row[2].removeprefix("\\\\?\\")) != workspace_key(root):
        return None
    return row[1], row[3]


def _matches_user(path, session, turn, text):
    """A model-issued tool call may use only the actual current human utterance."""
    base = (Path.home()/".codex/sessions").resolve()
    source = Path(path).resolve(strict=True)
    if not source.is_relative_to(base) or session not in source.name or source.suffix != ".jsonl":
        return False
    with source.open("rb") as stream:
        stream.seek(0, os.SEEK_END)
        stream.seek(max(0, stream.tell()-524288))
        lines = stream.read().splitlines()
    for line in reversed(lines):
        try:
            event = json.loads(line)
        except (UnicodeError, ValueError):
            continue
        if event.get("type") != "event_msg":
            continue
        payload = event.get("payload", {})
        if payload.get("type") == "task_started":
            return False
        item = payload.get("item", {})
        if payload.get("type") == "item_completed" and item.get("type") == "UserMessage":
            if payload.get("turn_id") != turn or payload.get("thread_id") != session:
                return False
            parts = item.get("content", [])
            return (len(parts) == 1 and parts[0].get("type") == "text" and
                    parts[0].get("text", "").strip() == text.strip())
    return False


def codex(values, meta, allowed):
    """Accept a reviewed lifecycle hook or a user-bound call in the configured project."""
    if not isinstance(meta, dict) or "agent_id" in meta or "agent_type" in meta or not isinstance(meta.get("threadId"), str):
        return {}
    session = meta["threadId"]
    hook = "hook_event_name" in values
    if hook:
        if (set(meta) - {"threadId", "progressToken"} or values.get("session") != session or
                values.get("hook_event_name") != "UserPromptSubmit"):
            return {}
        turn = values.get("turn")
    else:
        data = meta.get("x-codex-turn-metadata")
        if not isinstance(data, dict) or set(values) != {"root", "text"}:
            return {}
        if data.get("thread_id") != session or data.get("session_id") != session:
            return {}
        turn = data.get("turn_id")
    if any(not isinstance(v, str) or not v.strip() for v in (session, turn)):
        return {}
    try:
        scope = workspace_key(values["root"])
        if not any(workspace_key(p) == scope for p in allowed if p.is_dir()) or not _db_file().is_file():
            return {}
        thread = _thread(session, values["root"])
        if not thread:
            return {}
        provider, path = thread
        if not hook and (not path or not _matches_user(path, session, turn, values["text"])):
            return {}
        result = handle_turn(dict(workspace=values["root"], provider=provider, session=session,
                                  turn=turn, text=values["text"]), "codex")
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
        # No personal text, local paths or exception details in the host's diagnostic history.
        raise ValueError("本机成长记录暂时不可用，继续当前对话。") from None
    if hook and result:
        return {"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","additionalContext":result["hint"]}}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    activate = commands.add_parser("enable")
    activate.add_argument("--root", required=True)
    activate.add_argument("--provider", required=True)
    activate.add_argument("--host", choices=("desktop", "codex"), required=True)
    activate.add_argument("--consent", choices=("explicit-self-report",), required=True)
    commands.add_parser("desktop")
    args = parser.parse_args()
    try:
        result = (enable(args.root, args.host, args.provider, args.consent) if args.action == "enable"
                  else handle_turn(json.load(sys.stdin), "desktop"))
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError):
        print(json.dumps({"error":"本机成长记录暂时不可用。"}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
