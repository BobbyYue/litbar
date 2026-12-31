# -*- coding: utf-8 -*-
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import litbar_cli as cli


def extract_real_quote(file_path: Path, min_chars: int = 35) -> str:
    txt = file_path.read_text(encoding="utf-8")
    # Skip 3-line metadata header
    paras = [p.strip() for p in txt.split("\n\n") if p.strip() and not p.strip().startswith("【篇名】")]
    for p in paras:
        if cli.count_non_ws(p) >= min_chars:
            return p[:120].strip()
    return txt[-120:].strip()


class LitBarV3CorpusAndLiveStudyTests(unittest.TestCase):
    def test_corpus_has_at_least_20_authentic_full_texts_per_genre(self):
        self.assertEqual(cli.main(["list-corpus", "--check-minimums"]), 0)
        manifest = cli.load_manifest()
        counts = manifest["counts_by_genre"]
        for genre in ("profile", "fiction", "creative"):
            self.assertGreaterEqual(
                counts.get(genre, 0),
                20,
                f"Genre '{genre}' must have >= 20 full-text originals, got {counts.get(genre, 0)}",
            )
        self.assertGreaterEqual(manifest["total_exemplars"], 60)
        self.assertEqual(manifest.get("classical_chinese_count", 0), 0)
        self.assertGreaterEqual(manifest.get("nobel_laureates_count", 0), 25)
        # Ensure static lazy genres/ directory no longer exists
        self.assertFalse((cli.SKILL_ROOT / "genres").exists())

    def test_no_lazy_shortcut_blocks_cuts_before_reading_5_originals(self):
        manifest = cli.load_manifest()
        prof_pool = [r for r in manifest["exemplars"] if r["genre"] == "profile"]
        with tempfile.TemporaryDirectory() as tmp:
            w = Path(tmp)
            pf = w / "p.txt"
            pf.write_text("根据一手史料写一篇数学家人物特写", encoding="utf-8")
            self.assertEqual(cli.main(["init", str(w / "task"), "--prompt-file", str(pf), "--max-chars", "4500"]), 0)
            st = cli.load_state(w / "task")
            self.assertEqual(st["track"], "race")
            self.assertEqual(st["genre_id"], "profile")
            self.assertFalse(st["study_completed"])

            # 1) Calling prepare-cuts or register-cut before record-study MUST fail!
            self.assertEqual(cli.main(["prepare-cuts", str(w / "task")]), 2)
            dummy = w / "d.txt"
            dummy.write_text("测试", encoding="utf-8")
            self.assertEqual(cli.main(["register-cut", str(w / "task"), "--cut", "cut_a", "--file", str(dummy)]), 2)

            # Helper to build a study payload
            def make_study_payload(chosen_recs, fake_quote=False):
                studied = []
                for r in chosen_recs:
                    fp = cli.DEFAULT_CORPUS_DIR / r["path"]
                    q = "这是一段根本不在原著全文文件里的凭空编造假引文，用来测试未读拦截门禁！" if fake_quote else extract_real_quote(fp)
                    studied.append({
                        "id": r["id"],
                        "verbatim_quote": q,
                        "craft_observation": "开篇直接推近具体器物与日常反常细节，不写喜报通稿。",
                    })
                return {
                    "factual_lock": True,
                    "studied_exemplars": studied,
                    "task_bones": ["单根精神脊梁砍七成杂料", "微距小镜头开篇", "拆净记者提问话筒", "反高潮轻收尾"],
                    "cuts": [
                        {"id": "bio_spine", "label": "悖论主线切口", "brief": "围绕格律与随机推进"},
                        {"id": "bio_eyes", "label": "他者目击切口", "brief": "借家人与同行侧面切入"},
                        {"id": "bio_winter", "label": "低谷破局切口", "brief": "慢镜头写三次卡壳"},
                    ],
                    "voter_criteria": ["淘汰百科拼盘", "淘汰采访问答实录", "选最具原著克制质感的一篇"],
                    "trim_focus": ["拆话筒残余", "删提前直译潜台词句"],
                    "reader_questions": ["q1", "q2", "q3"],
                }

            # 2) Only 4 originals (< 5 required) MUST fail!
            sf_4 = w / "study_4.json"
            sf_4.write_text(json.dumps(make_study_payload(prof_pool[:4]), ensure_ascii=False), encoding="utf-8")
            self.assertEqual(cli.main(["record-study", str(w / "task"), "--study-file", str(sf_4)]), 2)

            # 3) 5 originals spanning < 3 distinct authors MUST fail!
            luxun_and_shiji = [r for r in prof_pool if r["author"] in ("鲁迅", "司马迁")][:5]
            if len(luxun_and_shiji) == 5:
                sf_2au = w / "study_2au.json"
                sf_2au.write_text(json.dumps(make_study_payload(luxun_and_shiji), ensure_ascii=False), encoding="utf-8")
                self.assertEqual(cli.main(["record-study", str(w / "task"), "--study-file", str(sf_2au)]), 2)

            # 4) 5 diverse originals with a fabricated/paraphrased quote MUST fail unread-file guard!
            diverse_5 = []
            seen_au = set()
            for r in prof_pool:
                if r["author"] not in seen_au:
                    diverse_5.append(r)
                    seen_au.add(r["author"])
                if len(diverse_5) == 5:
                    break
            sf_fake = w / "study_fake.json"
            sf_fake.write_text(json.dumps(make_study_payload(diverse_5, fake_quote=True), ensure_ascii=False), encoding="utf-8")
            self.assertEqual(cli.main(["record-study", str(w / "task"), "--study-file", str(sf_fake)]), 2)

            # 5) 5 genuinely read diverse originals with real verbatim quotes PASSES and unlocks cuts with tuning forks!
            sf_ok = w / "study_ok.json"
            ok_payload = make_study_payload(diverse_5, fake_quote=False)
            sf_ok.write_text(json.dumps(ok_payload, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(cli.main(["record-study", str(w / "task"), "--study-file", str(sf_ok)]), 0)

            cut_prompt_txt = (w / "task" / "prompts" / "bio_spine.prompt.md").read_text(encoding="utf-8")
            self.assertIn("原著音叉片段", cut_prompt_txt)
            self.assertIn(ok_payload["studied_exemplars"][0]["verbatim_quote"][:20], cut_prompt_txt)

            # 6) Complete the 3-cut race, Latin-Square vote, and double-blind guard
            for cid, txt in (
                ("bio_spine", "八行格律\n\n他在屏幕上调出八行方块字。客厅里没有沙发。"),
                ("bio_eyes", "不掏笔记\n\n巴黎那一周，两百页计算他一次笔记都没翻过。"),
                ("bio_winter", "长滩冬日\n\n2017年冬他搭火车去了长滩。"),
            ):
                cf = w / f"{cid}.txt"
                cf.write_text(txt, encoding="utf-8")
                self.assertEqual(cli.main(["register-cut", str(w / "task"), "--cut", cid, "--file", str(cf)]), 0)

            self.assertEqual(cli.main(["prepare-vote", str(w / "task")]), 0)
            # Verify strict prior isolation: Ordinary Reader gets ZERO tuning forks; Professional Editor gets tuning forks!
            reader1_txt = (w / "task" / "prompts" / "reader_1.prompt.md").read_text(encoding="utf-8")
            editor1_txt = (w / "task" / "prompts" / "editor_1.prompt.md").read_text(encoding="utf-8")
            self.assertIn("零理论先验", reader1_txt)
            self.assertNotIn("人类原著音叉片段", reader1_txt)
            self.assertIn("人类原著音叉片段", editor1_txt)

            # Test 6-seat dual-panel Latin-Square tally (3 readers + 3 editors)
            vf = w / "votes.json"
            vf.write_text(
                json.dumps({
                    "reader_1": {"first_choice": "Option_1", "second_choice": "Option_2", "reason": "真实抓人"},
                    "reader_2": {"first_choice": "Option_3", "second_choice": "Option_1", "reason": "顺畅好读"},
                    "reader_3": {"first_choice": "Option_2", "second_choice": "Option_3", "reason": "有余味"},
                    "editor_1": {"first_choice": "Option_1", "second_choice": "Option_2", "reason": "结构紧"},
                    "editor_2": {"first_choice": "Option_3", "second_choice": "Option_1", "reason": "事实准"},
                    "editor_3": {"first_choice": "Option_2", "second_choice": "Option_3", "reason": "零匠气"},
                }),
                encoding="utf-8",
            )
            self.assertEqual(cli.main(["tally-vote", str(w / "task"), "--votes", str(vf)]), 0)
            tally_st = cli.load_state(w / "task")["vote_tally"]
            self.assertEqual(tally_st["winning_cut"], "bio_spine")
            self.assertEqual(tally_st["panel_agreement"], "agreed")

            # Guard blocks >2 Q&A scaffolds and press clichés
            bad_qna = w / "bad_qna.txt"
            bad_qna.write_text("八行字\n\n张小珺问他怎么看，董倩追问他收入，在接受央视专访时他向记者表示没问题。", encoding="utf-8")
            self.assertEqual(cli.main(["register-revision", str(w / "task"), "--file", str(bad_qna)]), 2)
            self.assertEqual(cli.main(["prepare-guard", str(w / "task"), "--v2-file", str(bad_qna)]), 2)

            # Test iterative original-reviewer callback loop capped at max_revisions=3!
            # Round 1: editor finds remaining issue -> needs-next-revision (next_round=2)
            rev1 = w / "rev1.txt"
            rev1.write_text("八行格律\n\n他在屏幕前调出《锦瑟》。客厅里摆着旧木桌。", encoding="utf-8")
            self.assertEqual(cli.main(["register-revision", str(w / "task"), "--file", str(rev1)]), 0)
            # Cannot register Round 2 before recording Round 1 callback!
            self.assertEqual(cli.main(["register-revision", str(w / "task"), "--file", str(rev1)]), 2)

            cb1 = w / "cb1.json"
            cb1.write_text(
                json.dumps({
                    "editor": {"approved": False, "remaining_issues": ["木桌细节需核实"], "comment": "还差一处"},
                    "reader": {"approved": True, "remaining_issues": [], "comment": "好读"},
                }),
                encoding="utf-8",
            )
            self.assertEqual(cli.main(["record-callback", str(w / "task"), "--verdict-file", str(cb1)]), 0)
            self.assertTrue((w / "task" / "prompts" / "trim_round_2.prompt.md").exists())

            # Round 2: reader flags slight stiffness -> needs-next-revision (next_round=3)
            rev2 = w / "rev2.txt"
            rev2.write_text("八行格律\n\n他在屏幕前调出《锦瑟》。空客厅里没有沙发。", encoding="utf-8")
            self.assertEqual(cli.main(["register-revision", str(w / "task"), "--file", str(rev2)]), 0)
            cb2 = w / "cb2.json"
            cb2.write_text(
                json.dumps({
                    "editor": {"approved": True, "remaining_issues": [], "comment": "事实已净"},
                    "reader": {"approved": False, "remaining_issues": ["第二句稍急"], "comment": "再顺一下"},
                }),
                encoding="utf-8",
            )
            self.assertEqual(cli.main(["record-callback", str(w / "task"), "--verdict-file", str(cb2)]), 0)
            self.assertTrue((w / "task" / "prompts" / "trim_round_3.prompt.md").exists())

            # Round 3 (3rd edit): even if callback still nitpicks, max_revisions=3 hard-caps the loop and blocks any 4th edit!
            clean_v2 = w / "clean_v2.txt"
            clean_v2.write_text("八行格律\n\n他在屏幕前调出《锦瑟》。空客厅里依旧没有沙发。", encoding="utf-8")
            self.assertEqual(cli.main(["register-revision", str(w / "task"), "--file", str(clean_v2)]), 0)
            cb3 = w / "cb3.json"
            cb3.write_text(
                json.dumps({
                    "editor": {"approved": False, "remaining_issues": ["吹毛求疵"], "comment": "想改第四次"},
                    "reader": {"approved": True, "remaining_issues": [], "comment": "很顺"},
                }),
                encoding="utf-8",
            )
            self.assertEqual(cli.main(["record-callback", str(w / "task"), "--verdict-file", str(cb3)]), 0)

            # Attempting a 4th revision MUST be rejected by the 3-revision cap!
            rev4 = w / "rev4.txt"
            rev4.write_text("八行格律\n\n第四次修改必须被硬上限拦截。", encoding="utf-8")
            self.assertEqual(cli.main(["register-revision", str(w / "task"), "--file", str(rev4)]), 2)

            # prepare-guard automatically uses the latest registered revision (Round 3) without needing --v2-file
            self.assertEqual(cli.main(["prepare-guard", str(w / "task")]), 0)
            guard_rd = (w / "task" / "prompts" / "guard_reader_fwd.prompt.md").read_text(encoding="utf-8")
            guard_ed = (w / "task" / "prompts" / "guard_editor_fwd.prompt.md").read_text(encoding="utf-8")
            self.assertNotIn("人类原著音叉片段", guard_rd)
            self.assertIn("人类原著音叉片段", guard_ed)

            # If Editors applaud (2:0) but Ordinary Readers reject over-trimmed v2 (0:2) -> 2:2 rolls back to v1!
            gf_veto = w / "g_veto.json"
            gf_veto.write_text(
                json.dumps({
                    "editor_fwd": {"winner": "Sample_2"},
                    "editor_rev": {"winner": "Sample_1"},
                    "reader_fwd": {"winner": "Sample_1"},
                    "reader_rev": {"winner": "Sample_2"},
                }),
                encoding="utf-8",
            )
            self.assertEqual(cli.main(["finalize", str(w / "task"), "--guard-votes", str(gf_veto), "--out", str(w / "out1.txt")]), 0)
            self.assertEqual(cli.load_state(w / "task")["final"]["adopted"], "v1")
            self.assertIn("ordinary_readers_vetoed_overtrim", cli.load_state(w / "task")["final"]["reason"])

            # 4:0 (or 3:1 with neither panel losing) adopts v2!
            gf_win = w / "g_win.json"
            gf_win.write_text(
                json.dumps({
                    "editor_fwd": {"winner": "Sample_2"},
                    "editor_rev": {"winner": "Sample_1"},
                    "reader_fwd": {"winner": "Sample_2"},
                    "reader_rev": {"winner": "Sample_1"},
                }),
                encoding="utf-8",
            )
            self.assertEqual(cli.main(["finalize", str(w / "task"), "--guard-votes", str(gf_win), "--out", str(w / "out2.txt")]), 0)
            fin_st = cli.load_state(w / "task")["final"]
            self.assertEqual(fin_st["adopted"], "v2")
            self.assertEqual(fin_st["studied_exemplars_count"], 5)

    def test_add_exemplar_rejects_snippets_and_persists_full_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = Path(tmp)
            cdir = w / "corpus"
            short_f = w / "short.txt"
            short_f.write_text("太短的二手摘要", encoding="utf-8")
            self.assertEqual(
                cli.main(["add-exemplar", "--corpus-dir", str(cdir), "--genre", "scifi", "--id", "sf_01", "--title", "测试", "--author", "甲", "--file", str(short_f)]),
                2,
            )
            full_f = w / "full.txt"
            full_f.write_text("这是一篇完整的公有领域硬科幻短篇原著正文。" * 12, encoding="utf-8")
            self.assertEqual(
                cli.main(["add-exemplar", "--corpus-dir", str(cdir), "--genre", "scifi", "--id", "sf_01", "--title", "测试原著", "--author", "甲", "--file", str(full_f), "--tags", "硬科幻,太空"]),
                0,
            )
            m = cli.load_manifest(cdir)
            self.assertEqual(m["counts_by_genre"]["scifi"], 1)

    def test_trim_and_diagnose_safety_gates_and_eyecare_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = Path(tmp)
            pf = w / "p.txt"
            sf = w / "s.txt"
            pf.write_text("帮我改一下这篇短篇片段，删掉多余心理解释：", encoding="utf-8")
            sf.write_text("鲜奶\n\n看见陈敏我缩回手，怕自己显得太狼狈。我按了下黑屏手机，之所以这么做是想掩饰尴尬。", encoding="utf-8")
            self.assertEqual(cli.main(["init", str(w / "trim"), "--prompt-file", str(pf), "--source-file", str(sf)]), 0)
            self.assertEqual(cli.load_state(w / "trim")["track"], "trim")
            self.assertEqual(cli.main(["prepare-cuts", str(w / "trim")]), 2)

            fake_casual = w / "casual.txt"
            fake_casual.write_text("鲜奶\n\n怎么说呢，看见陈敏我缩回手，按了下黑屏手机。", encoding="utf-8")
            self.assertEqual(cli.main(["prepare-guard", str(w / "trim"), "--v2-file", str(fake_casual)]), 2)

            # HTML renderer check
            ms = w / "ms.txt"
            long_p = (
                "第一句测试长段落自动呼吸拆分是否一字不漏，确保在三十字窄版心下超过六行的密实段落都会被温和拆开而绝不会挤压眼球。"
                "第二句继续铺陈场景里的具体物件与动作细节，确保本段单独计算的总长度稳稳超过二百二十个汉字的自动呼吸拆分阈值。"
                "第三句写人物走上黑板前沉默了整整十五分钟，会议室里谁也没有出声打断他在脑海里高速运转的巨量组合心算。"
                "第四句写他忽然抬起手把黑板上的旧推导擦得干干净净，转过身拿起粉笔只留下一句平静的我们应该这么做。"
                "第五句验证拆分后的上下两段拼回后与原文逐字完全相等，没有任何一个标点或汉字丢失。"
            )
            ms.write_text(f"测试标题\n\n开篇短段落。\n\n* * *\n\n{long_p}", encoding="utf-8")
            out_h = w / "out.html"
            self.assertEqual(cli.main(["render-html", "--text", str(ms), "--out", str(out_h)]), 0)
            rendered = out_h.read_text(encoding="utf-8")
            self.assertIn("PingFang SC", rendered)
            self.assertIn("Noto Serif SC", rendered)
            self.assertIn("#f7f6f2", rendered)
            self.assertIn("text-indent: 2em", rendered)
            self.assertIn("text-align: justify", rendered)
            self.assertIn("text-spacing-trim: trim-start", rendered)
            self.assertIn('class="scene-break"', rendered)
            self.assertIn('class="weread-dock sans"', rendered)
            self.assertIn("#e4ede2", rendered)
            self.assertIn('data-spacing="grid"', rendered)
            p_texts = re.findall(r"<p(?:\s[^>]*)?>(.*?)</p>", rendered)
            self.assertGreaterEqual(len(p_texts), 3)
            self.assertEqual(cli.count_non_ws("开篇短段落。" + long_p), cli.count_non_ws("".join(p_texts)))

            # Multi-edition WeRead open-book spread rendering check
            ed_json = w / "editions.json"
            ed_json.write_text(
                json.dumps([
                    {"key": "final", "label": "定稿", "short_label": "定稿", "file": str(ms), "colophon_note": "版记审校说明"},
                    {"key": "d1", "label": "初稿一", "short_label": "初稿一", "file": str(sf), "is_draft": True},
                    {"key": "d2", "label": "初稿二", "short_label": "初稿二", "file": str(sf), "is_draft": True},
                ], ensure_ascii=False),
                encoding="utf-8",
            )
            out_ed = w / "out_ed.html"
            self.assertEqual(
                cli.main(["render-html", "--editions-json", str(ed_json), "--out", str(out_ed)]),
                0,
            )
            ed_rendered = out_ed.read_text(encoding="utf-8")
            self.assertIn('data-preset="weread"', ed_rendered)
            self.assertIn('data-mode="paged"', ed_rendered)
            self.assertIn('class="studio-bar sans hidden"', ed_rendered)
            self.assertIn('class="colophon-leaf sans"', ed_rendered)
            self.assertIn('id="toc-pop"', ed_rendered)
            self.assertIn('id="btn-foot-prev"', ed_rendered)
            self.assertIn('id="btn-foot-next"', ed_rendered)
            self.assertIn("runRealisticPageTurn", ed_rendered)
            self.assertIn("2 份初稿同页连读", ed_rendered)
            self.assertIn("版记审校说明", ed_rendered)
            for p_opt in ("weread", "classic", "duku", "modern", "vertical"):
                self.assertIn(f'data-preset-opt="{p_opt}"', ed_rendered)

            # Verify all 4 alternative publication presets + --showcase proofing bar + spread alias
            for preset_key, exp_mode, exp_marker in (
                ("classic", "scroll", 'data-preset="classic"'),
                ("duku", "scroll", 'class="margin-tag sans"'),
                ("modern", "scroll", 'class="reading-flow sans"'),
                ("vertical", "vertical", 'class="is-vertical"'),
            ):
                p_out = w / f"out_{preset_key}.html"
                self.assertEqual(
                    cli.main(["render-html", "--text", str(ms), "--preset", preset_key, "--out", str(p_out)]),
                    0,
                )
                p_html = p_out.read_text(encoding="utf-8")
                self.assertIn(f'data-preset="{preset_key}"', p_html)
                self.assertIn(f'data-mode="{exp_mode}"', p_html)
                self.assertIn(exp_marker, p_html)

            sh_out = w / "out_showcase.html"
            self.assertEqual(
                cli.main(["render-html", "--text", str(ms), "--preset", "spread", "--showcase", "--out", str(sh_out)]),
                0,
            )
            sh_html = sh_out.read_text(encoding="utf-8")
            self.assertIn('data-preset="weread"', sh_html)
            self.assertIn('class="studio-bar sans" id="studio-bar"', sh_html)

    def test_anti_collision_brief_and_ending_gates(self) -> None:
        # 1. Near-duplicate coordinator cut briefs must be rejected
        with self.assertRaises(ValueError):
            cli.check_cut_brief_independence(
                [
                    {"id": "cut_a", "label": "A", "brief": "从芝加哥空客厅切入写格律与方程，最后回到空客厅盘算养一条宠物蛇觉得好看。"},
                    {"id": "cut_b", "label": "B", "brief": "从芝加哥空客厅切入写合作者与火车，最后回到空客厅盘算养一条宠物蛇觉得好看。"},
                    {"id": "cut_c", "label": "C", "brief": "完全不同的童年围棋与长滩听海视角。"},
                ]
            )
        # Disjoint cut briefs must pass
        cli.check_cut_brief_independence(
            [
                {"id": "cut_a", "label": "A", "brief": "格律、纸面与脑内秩序，落回人类可读边界。"},
                {"id": "cut_b", "label": "B", "brief": "师友与同行目击群像，落回岔路口的分道。"},
                {"id": "cut_c", "label": "C", "brief": "纽约低谷里的职业去留与诚实抉择。"},
            ]
        )

        # 2. Converged endings across cuts must trigger ending_collision warning
        warns = cli.detect_cross_cut_collisions(
            {
                "a": {"text": "篇一\n\n开头写李商隐七律。\n\n那阵子他在空屋里盘算养一条宠物蛇，理由只是觉得蛇长得好，好看。"},
                "b": {"text": "篇二\n\n开头写黑板前沉默一刻钟。\n\n那阵子他动过一个新念头——想养一条宠物蛇，理由很简单，觉得蛇长得好，好看。"},
            }
        )
        self.assertTrue(any(w["type"] == "ending_collision" for w in warns))

        # 3. Genuinely independent openings & endings must yield zero collisions
        clean = cli.detect_cross_cut_collisions(
            {
                "a": {"text": "八行与两百页\n\n电脑屏幕上点开《锦瑟》。\n\n他只认一条规矩：“在出来人类可读版本前，我不会发表任何评论。”"},
                "b": {"text": "追一列火车\n\n洛杉矶南加大黑板前，岳海天和娜莫德推着算式。\n\n其余日子照旧回到书桌和白板前，看题、推演，继续和并肩的人讨论下一道题。"},
            }
        )
        self.assertEqual(clean, [])

    def test_all_105_corpus_files_pass_strict_hygiene_and_15_style_coverage(self) -> None:
        manifest = cli.load_manifest()
        self.assertEqual(manifest["total_exemplars"], 105)
        self.assertEqual(manifest["counts_by_genre"], {"creative": 35, "fiction": 35, "profile": 35})
        self.assertEqual(manifest["classical_chinese_count"], 0)
        self.assertGreaterEqual(manifest["nobel_laureates_count"], 42)

        all_styles = cli.get_all_style_map()
        self.assertEqual(len(all_styles), 15)
        counts_by_style = manifest.get("counts_by_style", {})
        for style_id, st_info in all_styles.items():
            self.assertGreaterEqual(
                counts_by_style.get(style_id, 0),
                5,
                f"Style '{style_id}' has fewer than 5 works ({counts_by_style.get(style_id, 0)})",
            )

        for rec in manifest["exemplars"]:
            rel = rec["path"]
            fp = cli.DEFAULT_CORPUS_DIR / rel
            self.assertTrue(fp.exists(), f"Missing corpus file: {rel}")
            self.assertTrue(all(ord(c) < 128 for c in fp.name), f"Non-ASCII filename: {rel}")
            self.assertIn(rec.get("style"), all_styles, f"Missing/invalid style on {rel}")
            self.assertEqual(all_styles[rec["style"]]["genre"], rec["genre"], f"Cross-genre style mismatch on {rel}")
            raw = fp.read_text(encoding="utf-8")
            cli.validate_exemplar_quality(raw, path_hint=rel)
            self.assertEqual(cli.sha256_text(raw), rec["sha256"], f"SHA256 drift on {rel}")

        # Specifically verify Poe's The Raven is the authentic 18-stanza poem rather than a wiki stub
        raven = (cli.DEFAULT_CORPUS_DIR / "creative/cre_23_poe_the_raven.txt").read_text(encoding="utf-8")
        self.assertGreater(cli.count_non_ws(raven), 4500)
        self.assertIn("Once upon a midnight dreary", raven)
        self.assertIn("Shall be lifted--nevermore!", raven)

        # Wiki interwiki / disambiguation stubs and license boilerplate leaks must be rejected
        wiki_stub = (
            "【篇名】Stub\n【作者】Anon\n【来源】wiki\n\n"
            + "Edition list and disambiguation index.\n" * 6
            + "\n".join(["bg:Гарванът", "cs:Havran", "de:Der Rabe", "es:El cuervo", "fr:Le Corbeau"])
        )
        with self.assertRaises(ValueError):
            cli.validate_exemplar_quality(wiki_stub, path_hint="creative/stub.txt")
        with self.assertRaises(ValueError):
            cli.validate_exemplar_quality("正常正文内容。" * 40, path_hint="fiction/中文文件名.txt")
        with self.assertRaises(ValueError):
            cli.validate_exemplar_quality(
                "【篇名】Leak\n【作者】Anon\n【来源】wiki\n\n" + ("现代白话正文片段。" * 30) + "\nPublic domainPublic domainfalsefalse",
                path_hint="fiction/leak.txt",
            )

        # Top-5 recommendations must cap oversized (>18k chars) works at <= 2
        for gid in ("profile", "fiction", "creative"):
            rec, _ = cli.recommend_from_corpus(manifest, gid, "测试推荐配比", top_k=10)
            heavy_top5 = sum(1 for r in rec[:5] if r.get("char_count", 0) > 18000)
            self.assertLessEqual(heavy_top5, 2, f"Genre {gid} top-5 overloaded with {heavy_top5} >18k texts")

    def test_15_style_taxonomy_filtering_and_prompt_routing(self) -> None:
        # 1. list-corpus --style and --group-by-style filtering
        self.assertEqual(cli.main(["list-corpus", "--style", "rhythm_lyric_rap"]), 0)
        self.assertEqual(cli.main(["list-corpus", "--genre", "fiction", "--group-by-style"]), 0)
        self.assertEqual(cli.main(["list-corpus", "--style", "nonexistent_style"]), 2)

        with tempfile.TemporaryDirectory() as tmp:
            w = Path(tmp)
            # 2. Explicit --style with --genre auto infers genre & groups study prompt by style shelves
            p_sci = w / "p_sci.txt"
            p_sci.write_text("写一个关于盲人国度里唯一明眼人的现代短篇故事。", encoding="utf-8")
            d_sci = w / "task_sci"
            self.assertEqual(
                cli.main(["init", str(d_sci), "--style", "allegory_speculative", "--prompt-file", str(p_sci)]),
                0,
            )
            st_sci = cli.load_state(d_sci)
            self.assertEqual(st_sci["genre_id"], "fiction")
            self.assertEqual(st_sci["matched_styles"], ["allegory_speculative"])
            study_md = (d_sci / "prompts/study_exemplars.prompt.md").read_text(encoding="utf-8")
            for f_style in cli.get_genre_styles("fiction"):
                self.assertIn(f_style["id"], study_md)

            # 3. Automatic prompt-based style detection boosts matching style into top-5 recommendations
            p_rap = w / "p_rap.txt"
            p_rap.write_text("写一段有强烈节奏和双押韵律的中文说唱 Cypher 词作。", encoding="utf-8")
            d_rap = w / "task_rap"
            self.assertEqual(cli.main(["init", str(d_rap), "--prompt-file", str(p_rap)]), 0)
            st_rap = cli.load_state(d_rap)
            self.assertEqual(st_rap["genre_id"], "creative")
            self.assertIn("rhythm_lyric_rap", st_rap["matched_styles"])
            rec_rap, _ = cli.recommend_from_corpus(cli.load_manifest(), "creative", p_rap.read_text(encoding="utf-8"), top_k=5)
            self.assertGreaterEqual(sum(1 for r in rec_rap if r.get("style") == "rhythm_lyric_rap"), 3)

    def test_state_blob_deduplication_diff_callbacks_and_tolerant_json(self) -> None:
        # 1. Tolerant JSON parsing handles Markdown code fences, surrounding prose, and trailing commas
        fenced = '这是我的评审结果：\n```json\n{\n  "approved": true,\n  "remaining_issues": [],\n  "comment": "通过",\n}\n```\n请查收。'
        parsed = cli.parse_tolerant_json(fenced)
        self.assertTrue(parsed["approved"])
        self.assertEqual(parsed["comment"], "通过")

        # 2. Blob deduplication shrinks state.json on disk while rehydrating transparently, and diff summary highlights edits
        with tempfile.TemporaryDirectory() as tmp:
            w = Path(tmp)
            pf = w / "p.txt"
            sf = w / "s.txt"
            pf.write_text("帮我修改下面这篇草稿，删掉多余解释：", encoding="utf-8")
            para_a = "第一段写荒山驿馆连夜飞来灵山除名严令，香火收紧莲台缺座，四众一马天明前必须划掉一个。" * 4
            para_b = "第二段写门闩落死油灯挑暗，贫僧合十坐稳旧蒲团，通关文牒压在包袱底下，其实心里有点犹豫。"
            para_c = "第三段写一万三千五百斤铁棒往青砖上一钉，悬在脑门三寸等神仙喊留情。" * 4
            sf.write_text(f"驿馆测试\n\n{para_a}\n\n{para_b}\n\n{para_c}", encoding="utf-8")

            task_dir = w / "trim_task"
            self.assertEqual(cli.main(["init", str(task_dir), "--prompt-file", str(pf), "--source-file", str(sf)]), 0)
            raw_disk_state = json.loads((task_dir / "state.json").read_text(encoding="utf-8"))
            self.assertIn("source_text_blob", raw_disk_state)
            self.assertIsNone(raw_disk_state["source_text"])
            self.assertIn("text_blob", raw_disk_state["v1"])
            self.assertNotIn("text", raw_disk_state["v1"])

            # Rehydrated state has full text intact
            loaded = cli.load_state(task_dir)
            self.assertIn("门闩落死油灯挑暗", loaded["v1"]["text"])
            self.assertIn("门闩落死油灯挑暗", loaded["source_text"])

            # Register a localized revision (editing only para_b) -> verify diff block & split callback files
            rev_f = w / "rev1.txt"
            para_b_clean = "第二段写门闩落死油灯挑暗，贫僧合十坐稳旧蒲团，通关文牒端正压在包袱底下。"
            rev_f.write_text(f"驿馆测试\n\n{para_a}\n\n{para_b_clean}\n\n{para_c}", encoding="utf-8")
            self.assertEqual(cli.main(["register-revision", str(task_dir), "--file", str(rev_f)]), 0)

            cb_ed_prompt = (task_dir / "prompts/callback_editor_r1.prompt.md").read_text(encoding="utf-8")
            self.assertIn("本轮段落级改动摘要", cb_ed_prompt)
            self.assertIn("共保留 3 段未动，定位到 1 处段落级变更", cb_ed_prompt)

            # Test --editor-file + --reader-file with raw fenced subagent replies
            ed_reply = w / "ed_raw.md"
            rd_reply = w / "rd_raw.md"
            ed_reply.write_text('```json\n{"approved": true, "remaining_issues": [], "comment": "已销项",}\n```', encoding="utf-8")
            rd_reply.write_text('评委回复：{"approved": true, "remaining_issues": [], "comment": "顺畅"}', encoding="utf-8")
            self.assertEqual(
                cli.main(["record-callback", str(task_dir), "--editor-file", str(ed_reply), "--reader-file", str(rd_reply)]),
                0,
            )

            # Test --guard-dir directory collection with fenced replies
            self.assertEqual(cli.main(["prepare-guard", str(task_dir)]), 0)
            gdir = w / "guard_replies"
            gdir.mkdir()
            (gdir / "editor_fwd.md").write_text('```json\n{"winner": "Sample_2", "reason": "更净"}\n```', encoding="utf-8")
            (gdir / "editor_rev.txt").write_text('{"winner": "Sample_1", "reason": "更准"}', encoding="utf-8")
            (gdir / "reader_fwd.json").write_text('{"winner": "Sample_2", "reason": "更顺"}', encoding="utf-8")
            (gdir / "reader_rev.md").write_text('结论：{"winner": "Sample_1", "reason": "好读"}', encoding="utf-8")
            out_txt = w / "final.txt"
            self.assertEqual(
                cli.main(["finalize", str(task_dir), "--guard-dir", str(gdir), "--out", str(out_txt)]),
                0,
            )
            self.assertEqual(cli.load_state(task_dir)["final"]["adopted"], "v2")
            self.assertLess((task_dir / "state.json").stat().st_size, 10000)

    def test_verse_typesetting_auto_toc_single_pass_tokens_and_colophon_dedup(self) -> None:
        rap_ms = (
            "一盏油灯五道闩\n\n"
            "引子 · 冷拍重鼓开场\n\n"
            "西行大半，荒山驿馆，灵山连夜飞来除名严令——\n"
            "香火收紧、莲台缺座，四众一马，必须划掉一个不等天明！\n\n"
            "* * *\n\n"
            "唐僧 · 慢拍木鱼低音\n\n"
            "门闩落死，油灯挑暗。\n"
            "包袱里压着通关文牒，哪怕遇到 __INITIAL_TITLE__ 占位串也原样显示。\n\n"
            "取经要的是万民认账。\n"
            "大唐御印盖在纸上，西天功果记在灵山账上。\n\n"
            "* * *\n\n"
            "孙悟空 · 急拍破空密押\n\n"
            "灯不用拨！老孙这双火眼夜里更亮堂。\n"
            "一万三千五百斤铁棒往青砖上一钉！\n\n"
            "路平嫌俺煞风景，风紧推俺去卖命。\n"
            "这棒子难的不是打死，是脑门三寸等神仙喊留情！"
        )
        prose_speakers_ms = (
            "驿站夜闩\n\n"
            "唐僧：阿弥陀佛，这趟差事叫东土求经，不叫神仙押镖。\n\n"
            "* * *\n\n"
            "孙悟空：关起门来，俺老孙就不装合掌听经的乖相了。"
        )
        editions = [
            {"key": "rap", "label": "说唱版", "short_label": "说唱版", "text": rap_ms},
            {"key": "prose", "label": "散文版", "short_label": "散文版", "text": prose_speakers_ms},
        ]
        rendered = cli.build_eyecare_html(
            kicker="LITBAR",
            notes_lines=["测试版记第一条", "测试版记第二条"],
            editions=editions,
        )
        # 1. Verse stanzas & auto-inferred TOC labels without manual act_notes
        self.assertIn('class="verse-head sans">引子 · 冷拍重鼓开场</div>', rendered)
        self.assertIn('class="verse-stanza"><p class="verse-line">', rendered)
        self.assertIn('data-toc-label="引子 · 冷拍重鼓开场"', rendered)
        self.assertIn('data-toc-label="唐僧 · 慢拍木鱼低音"', rendered)
        # 2. Prose uniform speaker prefixes auto-inferred for TOC
        self.assertIn('data-toc-label="第一席 · 唐僧"', rendered)
        self.assertIn('data-toc-label="第二席 · 孙悟空"', rendered)
        # 3. Single-pass token replacement safety: literal __INITIAL_TITLE__ inside manuscript is preserved
        self.assertIn("哪怕遇到 __INITIAL_TITLE__ 占位串也原样显示", rendered)
        # 4. Shared colophon deduplicated in static HTML (1 primary list + 1 secondary slot)
        self.assertEqual(rendered.count('class="colophon-list"'), 1)
        self.assertEqual(rendered.count('class="shared-colophon-slot"'), 1)

        # 5. Repository link & anchor health check (when run inside full git repository)
        if (cli.SKILL_ROOT / "README.md").exists() and (cli.SKILL_ROOT / "examples").exists():
            import rebuild_examples as reb
            self.assertEqual(reb.verify_repo_links(cli.SKILL_ROOT), [])


if __name__ == "__main__":
    unittest.main()
