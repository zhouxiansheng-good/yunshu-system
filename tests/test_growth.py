"""Synthetic private profiles only. Every check inspects the consumer or the saved rows."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
spec = importlib.util.spec_from_file_location("personal_growth", SCRIPTS / "growth.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


class Growth(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        mock = patch.object(Path, "home", return_value=self.home)
        mock.start()
        self.addCleanup(mock.stop)
        self.root = self.home / "示例 项目"
        self.root.mkdir()
        self.path = g._db_file()
        self.assertTrue(self.path.is_relative_to(self.home))
        self.start = datetime(2026, 3, 1, 12, tzinfo=timezone(timedelta(hours=8)))
        self.serial = 0
        self.enable()

    def enable(self, root=None, name="codex", provider="local"):
        return g.enable(str(root or self.root), name, provider, "explicit-self-report")

    def send(self, text, session="main", *, host="codex", provider="local",
             root=None, day=0, minute=None, turn=None, **extra):
        self.serial += 1
        now = self.start + timedelta(days=day, minutes=self.serial if minute is None else minute)
        payload = dict(workspace=str(root or self.root), text=text, session=session,
                       turn=str(turn or self.serial), provider=provider, **extra)
        return g.handle_turn(payload, host, now=now).get("hint", "")

    def rows(self, table="entries"):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT * FROM "+table).fetchall()

    def saved(self):
        return [g.label(json.loads(row[-1])) for row in self.rows()]

    def test_disabled_does_not_create_data(self):
        with patch.object(Path, "home", return_value=self.home/"fresh"):
            self.assertEqual(self.send("我很紧张"), "")
            self.assertFalse(g._db_file().parent.exists())
            for tag in ("", "unknown", "yes"):
                with self.assertRaises(ValueError):
                    g.enable(str(self.root), "desktop", "offline", tag)
            self.assertFalse(g._db_file().parent.exists())

    def test_personal_and_work_do_not_mix(self):
        event = "河边停留了十分钟"
        self.send("我在"+event+"，当下我很平静，感受着呼吸")
        self.assertEqual(self.saved(), ["平静，留意呼吸"])
        data = self.path.read_bytes()
        for raw in (event, str(self.root), "我很平静", "心灵", "人格", "main"):
            self.assertNotIn(raw.encode(), data)
        self.assertFalse(list(self.root.iterdir()))
        self.assertFalse((self.home/".yunshu/library").exists())
        self.assertNotIn(event, self.send("看看成长记录"))
        self.assertFalse(self.send("帮我修复导出按钮", session="work", day=1))
        library = self.home / "catalog"
        library.mkdir()
        (library/"library.json").write_text('{"schema":1,"cards":{}}', encoding="utf8")
        def run(*args):
            res = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS/"yunshu.py"),
                                  *args, "--library", str(library), "--project", "work", "--query", "留意呼吸"],
                                 capture_output=True, encoding="utf8", check=True)
            self.assertNotIn("留意呼吸", res.stdout)
            return json.loads(res.stdout)
        self.assertFalse(run("learn","recall","--offline","--preferences")["cards"])
        self.assertNotIn("growth", run("start","--brief","--root",str(self.root))["support"])
        self.assertFalse(list(self.root.iterdir()))

    def test_no_samples_tasks_goals_or_third_parties(self):
        for sentence in (
            "我明明该发报价，却又去调页面了", "我当时直接同意了，先把合同理好",
            "帮我修好导出按钮", "帮我发报价", "今天先做什么", "我注意到了一个错别字",
            "我觉得身心灵模块可以这样写", "我今天工期紧张", "我试着优化代码，现在好多了",
            "我半天没写完这个程序，情绪很差", "我刚刚把手机放下了", "我有点紧张，帮我改下报价单",
            "我写了一段讲情绪释放的文案", "我在看一本讲情绪的书，书里说要放下了",
            "我举的是开悟这个比方，不是要练习", "我刚才只是举个例子，我很焦虑是假设",
            "我希望自己更平静", "我想练习深呼吸", "我打算明天开始观察呼吸", "我的目标是每天深呼吸",
            "我想讨论开悟这个概念", "我能不能体会到喜悦", "我是不是在焦虑？",
            "我的朋友昨天特别难过", "我担心妈妈最近很累", "我跟朋友聊了聊，他很焦虑", "她觉得我难过",
            "请把我很焦虑这句改短", "请翻译“我很紧张”", "我在写一个故事：我很难过",
            "我看到报表没有变化", "我看见项目进度没变化", "我能感到平静吗？", "我打开令人放松的音乐",
        ):
            with self.subTest(sentence=sentence):
                self.assertFalse(self.send(sentence))
                self.assertFalse(self.saved())
        self.assertFalse(self.rows("daily"))
        self.assertTrue(self.send("我今天心里很紧，越想释放情绪越着急"))

    def test_negation_does_not_reverse_meaning(self):
        for s in ("我心里不紧张", "我没有焦虑和紧张", "我没有感受到平和和快乐", "我没办法放松",
                  "我无法体会到快乐", "我感觉不到平静", "我从来没生气过", "我并不开心", "我没法看到自己的情绪",
                  "我刚才没有在观察呼吸", "我没尝试过深呼吸", "我不觉得我很焦虑"):
            with self.subTest(s=s):
                self.assertIsNone(g.extract(s))
        self.assertEqual(g.label(g.extract("我心里不紧张，挺自在的")), "放松")
        self.assertEqual(g.label(g.extract("我不再那么紧张了")), "有所缓和")
        self.assertNotIn("放松", g.label(g.extract("我放松不下来")))
        self.assertEqual(g.label(g.extract("我没什么感觉")), "没明显感觉")

    def test_feeling_and_observation_are_independent(self):
        self.send("我仍然很紧张，不过已能观察自己的情绪")
        self.assertEqual(self.saved(), ["紧张，观察感受，感受仍在、能观察到它"])
        self.assertIn("感受仍在", self.send("早上好", "tomorrow", day=1))
        self.assertNotIn("有所缓和", self.send("看看成长记录", day=1))

    def test_one_prompt_not_a_checklist(self):
        hint = self.send("我有点焦虑，怎么调节？")
        self.assertEqual(hint.count("？"), 1)
        self.assertIn("先回应", hint)
        self.assertEqual(self.saved(), ["焦虑"])
        self.assertFalse(self.send("早安", "other"))
        self.assertFalse(self.send("我今天有点难过"))
        self.assertEqual(len(self.saved()), 2)
        self.assertIn("云舒成长", self.send("今天怎么练？"))

    def test_continuity_missing_change_kept_open(self):
        self.send("我很紧张")
        self.send("我留意了呼吸")
        self.assertNotIn("缓和", self.send("早上好", day=1))
        self.assertNotIn("有所缓和", self.send("看看成长记录", day=1))
        self.assertNotIn("紧张", self.send("早上好", day=8))

    def test_cross_day_follows_three_turns_and_does_not_assume_a_cause(self):
        self.send("我有点焦虑")
        self.assertFalse(self.send("我观察了呼吸"))
        self.assertFalse(self.send("好了一点"))
        hint = self.send("早", session="next", day=1)
        self.assertIn("焦虑，留意呼吸，有所缓和", hint)
        self.assertIn("2026-03-01", hint)
        self.assertFalse(self.send("你好", session="next2", day=1))
        self.assertNotIn("治愈", hint)

    def test_concurrent_day_and_replay(self):
        self.enable(name="desktop")
        def run(i):
            return self.send("早上好", session=str(i), host="desktop" if i%2 else "codex", turn=i+1)
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(bool(v) for v in pool.map(run, range(8))), 1)
        self.send("我有点焦虑", turn="uniq")
        self.send("我有点焦虑", turn="uniq")
        self.send("我有点焦虑", turn="repeat")
        self.assertEqual(self.saved(), ["焦虑"])
        self.assertIn("云舒成长", self.send("早上好", day=1))

    def test_local_midnight_and_silent_day(self):
        self.assertIn("云舒成长", self.send("早", minute=719))
        self.assertIn("云舒成长", self.send("早", minute=720))
        self.assertFalse(self.send("先办原来的事", day=2))
        self.assertFalse(self.send("我今天很难过", day=2))
        self.assertFalse(self.send("早安", "other", day=2))
        self.assertFalse(self.saved())
        self.assertIn("云舒成长", self.send("早", day=3))

    def test_privacy_controls_and_opt_out(self):
        for text in ("我很难过，但这条不想存", "我很焦虑，这件事不要写入成长记录",
                     "我很紧张，别把这条记下来", "我今天很累，不希望你记住",
                     "我很伤心，先听我说", "我紧张，先别保存这条"):
            self.assertFalse(self.send(text))
            self.assertFalse(self.saved())
        self.send("我平静了")
        self.assertIn("暂停", self.send("别再记录我的情绪"))
        self.assertFalse(self.send("我很紧张", "next", day=1))
        self.assertFalse(self.send("看看成长记录", "next", day=1))
        self.assertIn("恢复", self.send("恢复成长记录", day=1))
        self.assertNotIn("紧张", self.send("看看成长记录", day=1))
        self.assertIn("平静", self.send("看看成长记录", day=1))

    def test_work_does_not_change_yesterday(self):
        self.send("我很紧张，观察呼吸后轻松了一些")
        prior = self.saved()
        for phrase in ("更正一下，今天工程进度没有变化", "撤回上一条", "删除上一条",
                       "更正一下，是难过", "你都帮我记了什么", "首付款比例没有变化"):
            with self.subTest(phrase=phrase):
                self.assertFalse(self.send(phrase, "work", day=1))
                self.assertEqual(prior, self.saved())
        self.send("首付款比例没有变化")
        self.assertFalse(self.send("删除上一条"))
        self.assertEqual(prior, self.saved())

    def test_partial_correction_delete_and_replay(self):
        self.send("我很紧张，观察呼吸后轻松了一些", turn="first")
        self.assertIn("更正", self.send("更正一下，刚才是焦虑"))
        self.send("我很紧张，观察呼吸后轻松了一些", turn="first")
        self.assertEqual(self.saved(), ["焦虑，留意呼吸，有所缓和"])
        self.assertNotIn("紧张", self.send("看看成长记录"))
        self.assertIn("删除", self.send("这条别记"))
        self.assertEqual(self.saved(), [])
        self.assertNotIn("焦虑", self.send("早安", day=1))

    def test_new_statement_is_not_a_correction(self):
        self.send("我很紧张")
        self.send("我不是生气，是难过")
        self.assertEqual(self.saved(), ["紧张","难过"])

    def test_same_session_correction_overrides_old_fact(self):
        self.send("我很紧张")
        self.assertIn("更正", self.send("我不是紧张，是担心"))
        self.assertEqual(self.saved(), ["担心"])
        self.assertNotIn("紧张", self.send("早", day=1))

    def test_other_thread_cannot_redirect_an_edit(self):
        self.send("我有点焦虑", "one")
        self.send("我有点难过", "two")
        self.assertFalse(self.send("删除上一条", "one"))
        self.assertEqual(self.saved(), ["焦虑","难过"])

    def test_other_provider_and_directory_never_see_summary(self):
        self.send("我很平静")
        for args in (dict(provider="new"), dict(host="desktop"), dict(provider=""),
                     dict(agent_id="sub"), dict(agent_type="child")):
            self.assertFalse(self.send("看看成长记录", **args))
        self.enable(name="desktop")
        self.assertNotIn("平静", self.send("看看成长记录", host="desktop"))
        self.root.rename(self.home/"moved")
        self.root.mkdir()
        self.assertFalse(self.send("看看成长记录"))
        self.assertEqual(self.saved(), ["平静"])

    def test_revoke_scope_and_stop_both_ports(self):
        other=self.home/"other"
        other.mkdir()
        self.enable(other)
        self.enable(name="desktop")
        self.send("我有点焦虑")
        self.send("我有点开心", host="desktop")
        self.send("我今天有点累", root=other)
        self.assertIn("已撤回", self.send("请撤回我的成长授权"))
        self.assertFalse(self.send("看看成长记录"))
        self.assertFalse(self.send("我很紧张", host="desktop", day=1))
        self.assertIn("疲惫", self.send("看看成长记录", root=other))
        self.assertEqual(self.saved(), ["疲惫"])
        self.assertEqual(len(self.rows("access")), 1)

    def test_urgent_or_uncertain_language_no_routine_exercise(self):
        for s in ("我现在想伤害自己，我好难过", "我很害怕，现在喘不过气", "我只是想知道是否有过焦虑"):
            self.assertFalse(self.send(s))
        self.assertFalse(self.saved())

    def test_short_replies_have_a_context_and_expire(self):
        self.send("好了一点")
        self.assertFalse(self.saved())
        self.send("我留意身体", minute=1)
        self.send("好了一点", minute=35)
        self.assertEqual(self.saved(), ["留意身体"])
        self.send("我很紧张，\n我试着接纳自己，后来平静了。", minute=37)
        self.assertIn("允许感受存在", self.saved()[-1])
        self.assertIn("有所缓和", self.saved()[-1])


if __name__ == "__main__":
    unittest.main()
