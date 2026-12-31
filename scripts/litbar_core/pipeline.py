# -*- coding: utf-8 -*-
"""LitBar 4-stage editorial workflow state machine (content-addressed blobs, diff-assisted callbacks, tolerant JSON)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from typing import Any

from .corpus import (
    detect_preferred_styles,
    get_all_style_map,
    get_genre_styles,
    length_tier_of,
    load_manifest,
    recommend_from_corpus,
    validate_exemplar_quality,
)
from .scanner import (
    MIN_DISTINCT_AUTHORS_PER_RUN,
    MIN_EXEMPLARS_PER_RUN,
    build_revision_diff_summary,
    check_cut_brief_independence,
    count_non_ws,
    detect_cross_cut_collisions,
    detect_track_and_genre,
    load_tolerant_json_file,
    normalize_for_substring,
    scan_text,
    sha256_text,
)

_BLOB_THRESHOLD_CHARS = 200


def _store_blob(blobs_dir: Path, text: str) -> str:
    sha = sha256_text(text)
    blobs_dir.mkdir(parents=True, exist_ok=True)
    bpath = blobs_dir / f"{sha}.txt"
    if not bpath.exists():
        bpath.write_text(text, encoding="utf-8")
    return sha


def _read_blob(blobs_dir: Path, sha: str) -> str:
    bpath = blobs_dir / f"{sha}.txt"
    if not bpath.exists():
        raise ValueError(f"Missing content-addressed manuscript blob: {bpath}")
    return bpath.read_text(encoding="utf-8")


def _dehydrate_for_disk(obj: Any, blobs_dir: Path, is_root: bool = False) -> Any:
    if isinstance(obj, list):
        return [_dehydrate_for_disk(x, blobs_dir, is_root=False) for x in obj]
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            if is_root and k == "source_text" and isinstance(v, str) and len(v) >= _BLOB_THRESHOLD_CHARS:
                out["source_text"] = None
                out["source_text_blob"] = _store_blob(blobs_dir, v)
            elif not is_root and k == "text" and isinstance(v, str) and len(v) >= _BLOB_THRESHOLD_CHARS:
                out["text_blob"] = _store_blob(blobs_dir, v)
            else:
                out[k] = _dehydrate_for_disk(v, blobs_dir, is_root=False)
        return out
    return obj


def _rehydrate_from_disk(obj: Any, blobs_dir: Path, is_root: bool = False) -> Any:
    if isinstance(obj, list):
        return [_rehydrate_from_disk(x, blobs_dir, is_root=False) for x in obj]
    if isinstance(obj, dict):
        out = {k: _rehydrate_from_disk(v, blobs_dir, is_root=False) for k, v in obj.items()}
        if is_root and out.get("source_text") is None and out.get("source_text_blob"):
            out["source_text"] = _read_blob(blobs_dir, str(out["source_text_blob"]))
        if not is_root and "text" not in out and out.get("text_blob"):
            out["text"] = _read_blob(blobs_dir, str(out["text_blob"]))
        return out
    return obj


def load_state(work_dir: Path) -> dict:
    work_dir = Path(work_dir)
    p = work_dir / "state.json"
    if not p.exists():
        raise ValueError(f"Task not initialized in {work_dir}")
    raw = json.loads(p.read_text(encoding="utf-8"))
    return _rehydrate_from_disk(raw, work_dir / "blobs", is_root=True)


def save_state(work_dir: Path, state: dict) -> None:
    work_dir = Path(work_dir)
    slim = _dehydrate_for_disk(state, work_dir / "blobs", is_root=True)
    (work_dir / "state.json").write_text(json.dumps(slim, ensure_ascii=False, indent=2), encoding="utf-8")


def write_prompt(work_dir: Path, filename: str, content: str) -> str:
    pdir = Path(work_dir) / "prompts"
    pdir.mkdir(parents=True, exist_ok=True)
    target = pdir / filename
    target.write_text(content, encoding="utf-8")
    return str(target)


def get_latin_orders(cut_ids: list[str] | tuple[str, ...]) -> tuple[tuple[str, str, str], ...]:
    a, b, c = cut_ids[0], cut_ids[1], cut_ids[2]
    return ((a, b, c), (b, c, a), (c, a, b))


def default_reviewer_personas(genre_id: str) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    if genre_id == "profile":
        readers = [
            {
                "id": "reader_1",
                "role": "跨界好奇心普通读者",
                "background": "非被写人物所在行业的普通上班族，点开文章只想看懂这个人究竟是个怎样活生生的人；一看到百度百科式履历罗列、难懂术语轰炸或官方喜报腔就会直接划走。",
            },
            {
                "id": "reader_2",
                "role": "反感造神吹捧的理性青年读者",
                "background": "有理工或职场实务背景的年轻读者，平时极反感外行硬吹、苦情煽情和强行拔高金句，只认具体处境和扎实细节。",
            },
            {
                "id": "reader_3",
                "role": "大众深度故事订阅读者",
                "background": "习惯在通勤或周末读人物故事的普通读者，看重主线顺不顺畅、人物性情立不立得住、读完能不能记住两三个鲜活画面。",
            },
        ]
    elif genre_id == "creative":
        readers = [
            {
                "id": "reader_1",
                "role": "刷屏秒划的年轻普通受众",
                "background": "在手机信息流里刷内容的年轻读者，前三句抓不住注意力就划走，最烦正确的废话、两头讨好的公关端水腔和爹味说教。",
            },
            {
                "id": "reader_2",
                "role": "挑剔口语听感的现场观众",
                "background": "习惯在心里把词句念出声来的普通听众/观众，只关心节奏顺不顺嘴、包袱响不响、有没有硬凹造型的尴尬感。",
            },
            {
                "id": "reader_3",
                "role": "反套路的互联网日常读者",
                "background": "看过太多营销号和网帖模板的普通网民，对陈词滥调免疫，只给真正有刺、有画面、不装腔的表达投票。",
            },
        ]
    else:
        readers = [
            {
                "id": "reader_1",
                "role": "有相似生活经历的同龄都市读者",
                "background": "25—33 岁普通上班族，经历过租房、加班与现实情感拉扯；完全凭日常直觉看里面的人和事像不像真人在过日子、能不能打动自己，讨厌悬浮矫情也讨厌冷冰冰端架子。",
            },
            {
                "id": "reader_2",
                "role": "快节奏通勤手机读者",
                "background": "常在地铁或睡前用手机看故事的普通读者，耐心有限；最看重开头抓不抓人、故事顺不顺畅，遇到频繁绕弯跳切看不懂或啰嗦水词就想关掉。",
            },
            {
                "id": "reader_3",
                "role": "挑剔人情常理的写实故事读者",
                "background": "社会阅历较丰富、爱看真实故事的普通读者，不吃狗血网文巧合与廉价治愈鸡汤，只看人物反应合不合人情常理、读完心里有没有后劲。",
            },
        ]

    editors = [
        {
            "id": "editor_1",
            "role": "文学期刊叙事结构主编",
            "focus": "专审切口立意、主线推进呼吸感与材料取舍比例；严查流水账拼盘、网帖段子串烧，以及破坏情绪累积的机械频繁跳切。",
        },
        {
            "id": "editor_2",
            "role": "现实逻辑与事实核查责编",
            "focus": "死磕时间线账目、生活消费常识、空间动线与人物行为合理性；纪实稿严查采访话筒残余与越界脑补，虚构稿严查违背日常经验的假细节。",
        },
        {
            "id": "editor_3",
            "role": "现代语感与去 AI 匠气主笔",
            "focus": "以本轮实读的人类原著音叉为标尺，专杀密集造作比喻、替人物直译潜台词的心理旁白、烂熟网文套话，以及结尾刻意工整的物象空镜升华。",
        },
    ]
    return readers, editors


def build_live_study_prompt(
    work_dir: Path,
    corpus_dir: Path,
    genre_id: str,
    genre_name: str,
    user_prompt: str,
    recommended: list[dict],
    full_pool: list[dict],
    matched_styles: list[dict] | None = None,
) -> dict[str, str]:
    is_nonfiction = genre_id == "profile" or bool(re.search(r"特写|传记|非虚构|纪实|特稿|调查报道", user_prompt))
    study_template = {
        "factual_lock": is_nonfiction,
        "max_qna_scaffolds": 2 if is_nonfiction else None,
        "forbid_press_cliches": True if is_nonfiction else False,
        "studied_exemplars": [
            {
                "id": rec["id"],
                "file_path": str((corpus_dir / rec["path"]).resolve()),
                "title": rec["title"],
                "author": rec["author"],
                "verbatim_quote": "（必填：从该原著全文文件中原封不动摘录一段 >=25 字的真实原文片段，程序将做逐字子串核验，伪造未读必报错）",
                "craft_observation": "（读完该篇全文后，针对本次具体写作题材提炼出的镜头距离、结构砍削或收尾方法）",
            }
            for rec in recommended[:5]
        ],
        "task_bones": [
            "（从以上 >=5 篇原著原文中跨作者提炼、专门针对【本次具体题目】的正向结构章法 1）",
            "（正向结构章法 2）",
            "（正向结构章法 3）",
            "（正向结构章法 4）",
        ],
        "cuts": [
            {"id": "cut_alpha", "label": "本篇专属切口一名称", "brief": "结合刚读的原著骨相，为本篇题材量身定制的第一种结构切入法"},
            {"id": "cut_beta", "label": "本篇专属切口二名称", "brief": "为本篇题材量身定制的第二种互斥结构切入法"},
            {"id": "cut_gamma", "label": "本篇专属切口三名称", "brief": "为本篇题材量身定制的第三种互斥结构切入法"},
        ],
        "voter_criteria": [
            "硬边界与反套路一票否决项（如人物特写严禁做成百度百科标签拼盘、严禁满篇记者问他答）；",
            "淘汰背离原著质感的 AI 匠气项（如强行道具首尾象征、段尾金句总结、直译心理动机）；",
            "对标本次实读 >=5 篇原著语感与结构分寸的正向选优标准。",
        ],
        "reader_personas": default_reviewer_personas(genre_id)[0],
        "editor_personas": default_reviewer_personas(genre_id)[1],
        "trim_focus": [
            "写后单向减法重点剪除的赘肉 1；",
            "写后单向减法重点剪除的赘肉 2。",
        ],
        "reader_questions": [
            "零背景读者回读问题 1",
            "零背景读者回读问题 2（遮住解释句看动作能否自明）",
            "零背景读者回读问题 3",
        ],
    }
    tpl_path = work_dir / "study_record_template.json"
    tpl_path.write_text(json.dumps(study_template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    rec_lines = []
    for i, r in enumerate(recommended, start=1):
        abs_p = (corpus_dir / r["path"]).resolve()
        nobel_badge = " [诺贝尔文学奖]" if r.get("nobel") else ""
        tier = length_tier_of(r.get("char_count", 0))
        st_badge = f"【{r.get('style_name', r.get('style', ''))}】" if r.get("style") else ""
        rec_lines.append(
            f"{i}. `{r['id']}` | {st_badge}《{r['title']}》— {r['author']}{nobel_badge} [{r['lang']}, {r['char_count']}字/{tier}] 标签:{','.join(r.get('tags', []))}\n"
            f"   全文路径: `{abs_p}`"
        )

    # Group full genre pool by style category so the agent can pick or blend styles cleanly
    g_styles = get_genre_styles(genre_id)
    grouped_blocks: list[str] = []
    if g_styles:
        placed_ids: set[str] = set()
        for st in g_styles:
            st_items = [r for r in full_pool if r.get("style") == st["id"]]
            if not st_items:
                continue
            for r in st_items:
                placed_ids.add(r["id"])
            lines = [
                f"  - `{r['id']}`: 《{r['title']}》（{r['author']}{' · 诺奖' if r.get('nobel') else ''}，{r['lang']}，{r['char_count']}字） -> `{(corpus_dir / r['path']).resolve()}`"
                for r in st_items
            ]
            grouped_blocks.append(
                f"#### [{st['id']}] {st['label']}（{len(st_items)} 篇）— {st.get('description', '')}\n" + "\n".join(lines)
            )
        leftover = [r for r in full_pool if r["id"] not in placed_ids]
        if leftover:
            lines = [
                f"  - `{r['id']}`: 《{r['title']}》（{r['author']}，{r['char_count']}字） -> `{(corpus_dir / r['path']).resolve()}`"
                for r in leftover
            ]
            grouped_blocks.append("#### [other] 其他扩展原著\n" + "\n".join(lines))
        pool_block = "\n\n".join(grouped_blocks)
    else:
        all_lines = [
            f"- `{r['id']}`: 《{r['title']}》（{r['author']}{' · 诺奖' if r.get('nobel') else ''}，{r['char_count']}字） -> `{(corpus_dir / r['path']).resolve()}`"
            for r in full_pool
        ]
        pool_block = "\n".join(all_lines) if all_lines else "（空）"

    rec_block = "\n".join(rec_lines) if rec_lines else "（当前题材库暂无预置篇目，请先从网络拉取 >=5 篇经典原著全文并用 add-exemplar 入库后阅读）"
    style_hint = ""
    if matched_styles:
        st_names = " + ".join(f"`{s['id']}`（{s['label']}）" for s in matched_styles)
        style_hint = f"\n【自动匹配的目标风格流派】：{st_names}（推荐从主匹配风格选 3–4 篇，再跨相邻风格搭 1–2 篇互补声部）\n"

    body = (
        f"# 每次必读原著自学习任务（{genre_name} · 严禁跳过原著直接套口诀！）\n\n"
        "【硬性门禁】本任务已彻底关闭“静态规则卡捷径”。在进入三切口起草前，你必须：\n"
        f"1. 从下方按风格分类的原著全文库（本类共 {len(full_pool)} 篇）中挑选最契合【本次具体人物/题材与风格气质】的 **至少 {MIN_EXEMPLARS_PER_RUN} 篇原著**（覆盖 **至少 {MIN_DISTINCT_AUTHORS_PER_RUN} 位不同作者**；若外部有更贴切的名作，也可现抓全文通过 `add-exemplar` 入库）；\n"
        "2. **真正调用 `read_file` 并行打开这 >=5 篇原著的完整原文通读**，感受真名作的开篇镜头、材料砍削比例、句子呼吸与收尾轻重；\n"
        "3. 从每篇读过的原著里**原封不动摘出一段 >=25 字的真实代表性原文（`verbatim_quote`）**作为本轮起草与盲选的“语感音叉”（`record-study` 会逐字做文件子串校验，未读硬编必被程序拦截报错！）；\n"
        "4. 跨作者抽取出专门针对**本次具体题目**的结构骨相（`task_bones`）与 **3 个本篇量身定制的互斥切口（`cuts`）**，填写 JSON 并运行 `litbar_cli.py record-study <work_dir> --study-file <json>` 解锁三切口起草。\n"
        f"{style_hint}\n"
        f"=== 用户本次写作请求 ===\n{user_prompt}\n\n"
        f"=== 按风格流派与短中长均衡优先推荐的原著候选（Top {len(recommended)}） ===\n{rec_block}\n\n"
        f"=== 本题材完整原著全文库（共 {len(full_pool)} 篇 · 按 5 大风格流派归类，可按需自由选配） ===\n{pool_block}\n\n"
        f"=== study_record.json 提交模板（已生成于 {tpl_path}） ===\n"
        f"{json.dumps(study_template, ensure_ascii=False, indent=2)}\n"
    )
    p_path = write_prompt(work_dir, "study_exemplars.prompt.md", body)
    return {"study_prompt": p_path, "study_template": str(tpl_path)}


def format_tuning_forks(studied_exemplars: list[dict], limit: int = 5) -> str:
    chunks = []
    for idx, ex in enumerate(studied_exemplars[:limit], start=1):
        q = ex["verbatim_quote"].strip()
        obs = ex["craft_observation"].strip()
        chunks.append(
            f"{idx}. 《{ex['title']}》（{ex['author']}）原著音叉片段：\n"
            f"   > {q}\n"
            f"   *本篇借鉴骨相*：{obs}"
        )
    return "\n\n".join(chunks)


def build_cut_prompts(work_dir: Path, state: dict, human_pick: bool = False) -> dict[str, str]:
    study = state.get("study")
    if not study:
        raise ValueError("Lazy shortcut blocked: you MUST read >= 5 full-text originals and run 'record-study' before 'prepare-cuts'!")

    max_note = f"严格控制在 {state['max_chars']} 个非空白字符以内（含标题与标点）。" if state.get("max_chars") else "篇幅凝练克制。"
    slice_note = (
        "【真人选切口小样模式】本次只需写出工作标题 + 开篇核心切入片段（150–220 字即可停笔），供作者 10 秒点选方向。"
        if human_pick
        else f"请直接完成完整作品（只输出纯净标题与正文段落，段间空一行，单段尽量控制在 3–5 行 / 180 字以内保持呼吸感，{max_note}）。"
    )
    bones_str = "\n".join(f"{i}. {b}" for i, b in enumerate(study["task_bones"], start=1))
    forks_str = format_tuning_forks(study["studied_exemplars"])

    if state.get("source_text"):
        src_header = (
            "=== 一手核实史料与目击场景档案（只选与当前切口咬合的 4–6 幕深写，严禁全盘塞成百科拼盘，严禁虚构事实） ==="
            if study.get("factual_lock")
            else "=== 原始素材 / 待重构底稿 ==="
        )
        source_block = f"\n\n{src_header}\n{state['source_text']}"
    else:
        source_block = ""

    paths = {}
    for cut in study["cuts"]:
        cid, label, brief = cut["id"], cut["label"], cut["brief"]
        body = (
            f"# 隔离起草任务 · {state['genre_name']} · {label}（{cid}）\n\n"
            f"【本路专属切口硬要求】{brief}\n\n"
            f"【本轮实读 {len(study['studied_exemplars'])} 篇名作原著校准的语感音叉（对齐镜头距离与克制语感，严禁抄袭词句与情节）】\n"
            f"{forks_str}\n\n"
            f"【本篇跨作者结构骨相（必守）】\n{bones_str}\n\n"
            "【真独立视角与原生收尾铁律】只按你这一个切口的命题自由选材、自主决定标题、开篇与收尾落点；"
            "严禁套用模板化起承转合，也严禁直接照搬一手报道原文的结尾收束点（或把某个猎奇/可爱生活怪癖当作万能“松弛留白”收尾）。"
            "结尾必须只从本篇自己的叙事主轴里自然长出来。\n\n"
            f"【交付纪律】{slice_note}绝不把指令、切口名称或替人物直译动机的解释词（如“怕自己显得/其实心里/之所以”）写进正文。\n\n"
            f"=== 用户原始请求 ===\n{state['prompt']}{source_block}\n"
        )
        paths[cid] = write_prompt(work_dir, f"{cid}.prompt.md", body)
    return paths


def build_trim_and_reader_prompts(work_dir: Path, state: dict, v1_text: str, v1_scan: dict) -> dict[str, str]:
    max_note = f"字数上限：{state['max_chars']} 字。" if state.get("max_chars") else ""
    study = state.get("study") or {}
    is_factual = bool(study.get("factual_lock")) or state.get("genre_id") == "profile"

    if state["track"] == "trim":
        track_rule = (
            f"【纯减法剪刀轨硬约束】原稿共 {v1_scan['char_count']} 字，核心骨架已成立。若需修改，只准做减法砍除多余解释、段尾总结句或套话；"
            f"严禁另起炉灶扩写新支线，改后总字数不得超过 {int(v1_scan['char_count'] * 1.05) + 10} 字。"
        )
    else:
        track_rule = (
            f"【赛马优胜稿单向减法精修】当前稿共 {v1_scan['char_count']} 字。{max_note}"
            "若已干净扎实、零硬伤且无匠气赘肉，可直接判定保持原稿（keep_v1）；若有局部解释冗余、话筒残余或点题尾巴，只做微创减法砍除，绝不把鲜活细节磨平。"
        )

    default_focus = [
        "道具 100% 强迫首尾回收句或结尾重复点题尾巴；",
        "连续段尾金句总结余味与拔高赞歌；",
        "心理翻译官病（遮住“怕自己显得/其实心里/之所以”后单看动作原话已够清楚的，整句删净）；",
        "残留的“某记者问、他答”采访话筒脚手架与新闻喜报套话（若有）。",
    ]
    focus_list = study.get("trim_focus") or default_focus
    focus_str = "\n".join(f"{i}. {tf}" for i, tf in enumerate(focus_list, start=1))
    source_ref = (
        f"\n\n=== 一手事实核对底档（严禁改出底档之外的虚构细节） ===\n{state['source_text']}"
        if (is_factual and state.get("source_text"))
        else ""
    )
    panel_notes_block = ""
    vt = state.get("vote_tally") or {}
    if vt.get("decoded_picks"):
        r_notes, e_notes = [], []
        for k, info in vt["decoded_picks"].items():
            rsn = str(info.get("reason", "")).strip()
            if not rsn:
                continue
            if k.startswith("reader_"):
                r_notes.append(f"- [{k} · {info.get('role', '普通读者')}]: {rsn}")
            elif k.startswith("editor_"):
                e_notes.append(f"- [{k} · {info.get('role', '专业编辑')}]: {rsn}")
        if r_notes or e_notes:
            panel_notes_block = (
                "\n\n=== 双席位盲选评审真实反馈（修剪时须兼顾：修掉编辑指出的硬伤赘肉，同时绝不把普通读者喜欢的可读性与感染力改干巴） ===\n"
                + ("【普通读者席直觉反馈】\n" + "\n".join(r_notes) + "\n" if r_notes else "")
                + ("【专业编辑席审稿反馈】\n" + "\n".join(e_notes) + "\n" if e_notes else "")
            )
    trim_body = (
        f"# 隔离减法编辑与微创除草任务（{state['genre_name']}）\n\n"
        f"{track_rule}\n\n"
        f"【必查减法清单】\n{focus_str}\n\n"
        "【两条铁律护栏】\n"
        "- 只准靠删句与顺气破除工整，严禁新塞“怎么说呢/害/算了吧”等表演式口头禅演松弛；\n"
        "- 保护野生真金子：跳切转场、现实突兀巧合、用完即弃的日常闲笔、有处境支撑的直白情绪、人物鲜活自嘲或他者目击原话，一律保护不动。\n\n"
        f"=== 确定性预检扫描报告 ===\n{json.dumps(v1_scan, ensure_ascii=False, indent=2)}"
        f"{panel_notes_block}\n\n"
        f"=== 用户原始请求 ===\n{state['prompt']}{source_ref}\n\n"
        f"=== 当前待检稿件（{v1_scan['char_count']}字） ===\n{v1_text}\n"
    )

    default_rqs = [
        "按阅读顺序，留在你脑子里最清晰的 2–3 个具体画面是什么？哪一处看不清说话人、动作归属或像百科/采访拼盘？",
        "有没有哪几句像作者跳出来替人物解释动机、总结哲理或唱赞歌——如果把这句遮住，光看前后动作和原话反而更有力量？请直接引出原句。",
        "有没有哪处物件、比喻或结尾呼应让你觉得像刻意凑出来的文学道具？",
    ]
    rqs = study.get("reader_questions") or default_rqs
    rq_str = "\n".join(f"{i}. {q}" for i, q in enumerate(rqs, start=1))
    reader_body = (
        "# 隔离盲测读者回读任务（零背景提示）\n\n"
        f"你未见过作者提示词与构思，请仅凭下方正文如实回答以下问题：\n{rq_str}\n\n"
        f"=== 作品正文 ===\n{v1_text}\n"
    )
    return {
        "trim_review": write_prompt(work_dir, "trim_review.prompt.md", trim_body),
        "blind_reader": write_prompt(work_dir, "blind_reader.prompt.md", reader_body),
    }


def build_diagnose_prompt(work_dir: Path, state: dict) -> str:
    body = (
        "# 隔离文学编辑静默排雷诊断任务\n\n"
        "请严格基于文本证据回答用户的审稿/诊断请求（遵守“只诊断、不重写、不打分”等用户边界）：\n"
        "1. 重点排查是否存在：道具 100% 强迫首尾回收、段尾金句节拍器、心理翻译官直译潜台词、百科拼盘/记者问答话筒脚手架、或密集造作比喻堆砌；若存在，给出只删不加的减法动刀原则。\n"
        "2. 坚决保护野生好表达：跳切转场、现实突兀巧合、限知视角动机留白、用完即弃的日常闲笔、有处境支撑的直白情绪、人物鲜活喜剧夸张，只要物理动作归属清晰，一律不得误判为缺陷。\n"
        "3. 【静默诊断边界】面向用户的回复只讨论当前文本中真实存在的问题；若稿件并未触发某项禁令，严禁在回复末尾预先背诵或延伸提醒未出现的规则条款与反例词。\n\n"
        f"=== 用户请求 ===\n{state['prompt']}\n"
    )
    return write_prompt(work_dir, "diagnose.prompt.md", body)


def cmd_init(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    corpus_dir = Path(args.corpus_dir).resolve()
    manifest = load_manifest(corpus_dir)

    prompt_text = Path(args.prompt_file).read_text(encoding="utf-8").strip()
    source_text = Path(args.source_file).read_text(encoding="utf-8").strip() if args.source_file else None

    req_style = getattr(args, "style", "auto") or "auto"
    if req_style != "auto" and args.genre == "auto":
        all_styles = get_all_style_map()
        if req_style not in all_styles:
            raise ValueError(f"Unknown style '{req_style}'. Valid styles: {sorted(all_styles.keys())}")
        inferred_genre = all_styles[req_style]["genre"]
    else:
        inferred_genre = args.genre

    track, genre_id, genre_name = detect_track_and_genre(
        prompt_text,
        bool(source_text),
        requested_track=args.track,
        requested_genre=inferred_genre,
    )
    matched_styles = detect_preferred_styles(genre_id, prompt_text, requested_style=req_style) if track == "race" else []

    state = {
        "version": 3,
        "track": track,
        "genre_id": genre_id,
        "genre_name": genre_name,
        "requested_style": req_style,
        "matched_styles": [s["id"] for s in matched_styles],
        "corpus_dir": str(corpus_dir),
        "prompt": prompt_text,
        "source_text": source_text,
        "max_chars": args.max_chars,
        "max_revisions": max(1, int(args.max_revisions)),
        "human_pick": bool(args.human_pick),
        "study_completed": False,
        "study": None,
        "cuts": {},
        "vote_tally": None,
        "v1": None,
        "revisions": [],
        "v2": None,
        "final": None,
    }

    if track == "race":
        rec, full_pool = recommend_from_corpus(manifest, genre_id, prompt_text, top_k=10, preferred_style=req_style)
        generated = build_live_study_prompt(
            work_dir,
            corpus_dir,
            genre_id,
            genre_name,
            prompt_text,
            rec,
            full_pool,
            matched_styles=matched_styles,
        )
    elif track == "trim":
        base_txt = source_text if source_text else prompt_text
        sc = scan_text(base_txt)
        state["v1"] = {"origin": "trim_source", "text": base_txt, "sha256": sha256_text(base_txt), "scan": sc}
        generated = build_trim_and_reader_prompts(work_dir, state, base_txt, sc)
    else:
        generated = {"diagnose": build_diagnose_prompt(work_dir, state)}

    save_state(work_dir, state)
    print(
        json.dumps(
            {
                "status": "initialized",
                "track": track,
                "genre_id": genre_id,
                "genre_name": genre_name,
                "matched_styles": [{"id": s["id"], "label": s["label"]} for s in matched_styles],
                "requires_live_exemplar_reading": track == "race",
                "min_exemplars_to_read": MIN_EXEMPLARS_PER_RUN if track == "race" else 0,
                "prompts": generated,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_record_study(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    state = load_state(work_dir)
    if state["track"] != "race":
        raise ValueError(f"record-study is only used on 'race' track (current: {state['track']})")

    corpus_dir = Path(state["corpus_dir"])
    manifest = load_manifest(corpus_dir)
    by_id = {r["id"]: r for r in manifest.get("exemplars", [])}

    payload = load_tolerant_json_file(args.study_file)
    studied = payload.get("studied_exemplars")
    if not isinstance(studied, list) or len(studied) < MIN_EXEMPLARS_PER_RUN:
        got = len(studied) if isinstance(studied, list) else 0
        raise ValueError(
            f"Anti-shortcut gate: you MUST read >= {MIN_EXEMPLARS_PER_RUN} full-text original masterpieces for this run (got {got})."
        )

    verified_list = []
    seen_paths = set()
    authors = set()
    for idx, item in enumerate(studied, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"studied_exemplars[{idx}] must be an object")
        ex_id = item.get("id", "")
        if ex_id and ex_id in by_id:
            rec = by_id[ex_id]
            fpath = (corpus_dir / rec["path"]).resolve()
            title = rec["title"]
            author = rec["author"]
        elif item.get("file_path"):
            fpath = Path(item["file_path"]).resolve()
            title = str(item.get("title", "")).strip()
            author = str(item.get("author", "")).strip()
        else:
            raise ValueError(f"studied_exemplars[{idx}] must provide a valid corpus 'id' or existing 'file_path'")

        if not fpath.exists():
            raise ValueError(f"Original file does not exist on disk: {fpath}")
        if str(fpath) in seen_paths:
            raise ValueError(f"Duplicate exemplar file in studied_exemplars: {fpath}")
        seen_paths.add(str(fpath))

        full_text = fpath.read_text(encoding="utf-8")
        validate_exemplar_quality(full_text)

        vquote = str(item.get("verbatim_quote", "")).strip()
        if count_non_ws(vquote) < 25:
            raise ValueError(
                f"Exemplar '{title}' verbatim_quote is too short (< 25 non-ws chars); quote an authentic passage from the full text."
            )
        if normalize_for_substring(vquote) not in normalize_for_substring(full_text):
            raise ValueError(
                f"Unread-file guard triggered on '{title}' ({fpath.name}): verbatim_quote was NOT found in the original text! "
                "You must actually open and read the full-text file via read_file instead of paraphrasing from memory."
            )
        obs = str(item.get("craft_observation", "")).strip()
        if count_non_ws(obs) < 12:
            raise ValueError(f"Exemplar '{title}' requires a concrete 'craft_observation' (>= 12 chars)")
        if not title or not author:
            raise ValueError(f"Exemplar #{idx} requires 'title' and 'author'")

        authors.add(author)
        verified_list.append({
            "id": ex_id or fpath.stem,
            "file_path": str(fpath),
            "file_sha256": sha256_text(full_text),
            "file_chars": count_non_ws(full_text),
            "title": title,
            "author": author,
            "verbatim_quote": vquote,
            "craft_observation": obs,
        })

    if len(authors) < MIN_DISTINCT_AUTHORS_PER_RUN:
        raise ValueError(
            f"Anti-mimicry gate: the >= {MIN_EXEMPLARS_PER_RUN} read originals must span >= {MIN_DISTINCT_AUTHORS_PER_RUN} distinct authors "
            f"(got {len(authors)}: {sorted(authors)}) so cross-author structure cancels out single-author surface catchphrases."
        )

    bones = payload.get("task_bones")
    if not isinstance(bones, list) or len(bones) < 3:
        raise ValueError("study_file requires >= 3 cross-author 'task_bones' tailored to this task")

    cuts = payload.get("cuts")
    if not isinstance(cuts, list) or len(cuts) != 3:
        raise ValueError("study_file requires exactly 3 task-tailored divergent 'cuts'")
    cut_ids = []
    for c in cuts:
        if not isinstance(c, dict) or not c.get("id") or not c.get("label") or not c.get("brief"):
            raise ValueError("Each cut requires 'id', 'label', and 'brief'")
        cid = str(c["id"]).strip()
        if not re.match(r"^[a-z][a-z0-9_]{1,30}$", cid):
            raise ValueError(f"Invalid cut id '{cid}'")
        cut_ids.append(cid)
    if len(set(cut_ids)) != 3:
        raise ValueError(f"Cut ids must be distinct: {cut_ids}")
    check_cut_brief_independence(cuts)

    for fld, mlen in (("voter_criteria", 2), ("trim_focus", 2), ("reader_questions", 3)):
        val = payload.get(fld)
        if not isinstance(val, list) or len(val) < mlen:
            raise ValueError(f"study_file requires >= {mlen} items in '{fld}'")

    is_profile = state["genre_id"] == "profile"
    factual_lock = True if is_profile else bool(payload.get("factual_lock", False))
    max_qna = 2 if is_profile else payload.get("max_qna_scaffolds")
    forbid_cliches = True if is_profile else bool(payload.get("forbid_press_cliches", False))

    def_readers, def_editors = default_reviewer_personas(state["genre_id"])
    raw_readers = payload.get("reader_personas")
    if raw_readers is not None:
        if not isinstance(raw_readers, list) or len(raw_readers) != 3:
            raise ValueError("reader_personas must be a list of exactly 3 ordinary reader personas")
        reader_personas = []
        for idx, rp in enumerate(raw_readers, start=1):
            if not isinstance(rp, dict) or not rp.get("role") or not rp.get("background"):
                raise ValueError("Each item in reader_personas requires 'role' and 'background'")
            reader_personas.append({
                "id": f"reader_{idx}",
                "role": str(rp["role"]).strip(),
                "background": str(rp["background"]).strip(),
            })
    else:
        reader_personas = def_readers

    raw_editors = payload.get("editor_personas")
    if raw_editors is not None:
        if not isinstance(raw_editors, list) or len(raw_editors) != 3:
            raise ValueError("editor_personas must be a list of exactly 3 professional editor personas")
        editor_personas = []
        for idx, ep in enumerate(raw_editors, start=1):
            if not isinstance(ep, dict) or not ep.get("role") or not ep.get("focus"):
                raise ValueError("Each item in editor_personas requires 'role' and 'focus'")
            editor_personas.append({
                "id": f"editor_{idx}",
                "role": str(ep["role"]).strip(),
                "focus": str(ep["focus"]).strip(),
            })
    else:
        editor_personas = def_editors

    state["study_completed"] = True
    state["study"] = {
        "studied_count": len(verified_list),
        "distinct_authors": sorted(authors),
        "factual_lock": factual_lock,
        "max_qna_scaffolds": max_qna,
        "forbid_press_cliches": forbid_cliches,
        "studied_exemplars": verified_list,
        "task_bones": bones,
        "cuts": cuts,
        "voter_criteria": payload["voter_criteria"],
        "reader_personas": reader_personas,
        "editor_personas": editor_personas,
        "trim_focus": payload["trim_focus"],
        "reader_questions": payload["reader_questions"],
    }
    cut_prompts = build_cut_prompts(work_dir, state, human_pick=state["human_pick"])
    save_state(work_dir, state)
    print(
        json.dumps(
            {
                "status": "study-verified-and-cuts-unlocked",
                "studied_count": len(verified_list),
                "distinct_authors": sorted(authors),
                "cuts": cut_ids,
                "cut_prompts": cut_prompts,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_prepare_cuts(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    state = load_state(work_dir)
    if state["track"] != "race":
        raise ValueError(f"Track '{state['track']}' forbids 3-cut expansion; use prepare-trim directly.")
    if not state.get("study_completed") or not state.get("study"):
        raise ValueError(
            f"Lazy shortcut blocked: you MUST read >= {MIN_EXEMPLARS_PER_RUN} full-text original masterpieces and run 'record-study' before 'prepare-cuts'!"
        )
    state["human_pick"] = bool(args.human_pick)
    paths = build_cut_prompts(work_dir, state, human_pick=bool(args.human_pick))
    save_state(work_dir, state)
    print(json.dumps({"status": "cuts-prepared", "prompts": paths}, ensure_ascii=False, indent=2))
    return 0


def cmd_register_cut(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    state = load_state(work_dir)
    if state["track"] != "race" or not state.get("study_completed") or not state.get("study"):
        raise ValueError("Cannot register-cut before completing live >=5 exemplar reading ('record-study')")
    expected_ids = [c["id"] for c in state["study"]["cuts"]]
    if args.cut not in expected_ids:
        raise ValueError(f"Cut '{args.cut}' does not match this task's studied cuts {expected_ids}")
    text = Path(args.file).read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError("Cut text is empty")
    sc = scan_text(text)
    over_limit = bool(state.get("max_chars") and sc["char_count"] > state["max_chars"])
    state["cuts"][args.cut] = {
        "cut": args.cut,
        "text": text,
        "sha256": sha256_text(text),
        "char_count": sc["char_count"],
        "over_max_chars": over_limit,
        "scan": sc,
    }
    save_state(work_dir, state)
    print(json.dumps({"status": "cut-registered", "cut": args.cut, "char_count": sc["char_count"], "over_max_chars": over_limit}, ensure_ascii=False))
    return 0


def cmd_prepare_vote(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    state = load_state(work_dir)
    if not state.get("study_completed") or not state.get("study"):
        raise ValueError("Cannot prepare-vote without completed exemplar study")
    study = state["study"]
    cut_ids = [c["id"] for c in study["cuts"]]
    missing = [cid for cid in cut_ids if cid not in state["cuts"]]
    if missing:
        raise ValueError(f"Missing registered cuts before voting: {missing}")

    def_readers, def_editors = default_reviewer_personas(state["genre_id"])
    reader_personas = study.get("reader_personas") or def_readers
    editor_personas = study.get("editor_personas") or def_editors

    latin_orders = get_latin_orders(cut_ids)
    voter_prompts = {}
    reader_prompts = {}
    editor_prompts = {}
    order_map = {}
    persona_map = {}

    for idx, order_tuple in enumerate(latin_orders, start=1):
        rid = f"reader_{idx}"
        rp = reader_personas[idx - 1]
        order_map[rid] = {"Option_1": order_tuple[0], "Option_2": order_tuple[1], "Option_3": order_tuple[2]}
        persona_map[rid] = {"panel": "reader", "role": rp["role"], "detail": rp["background"]}
        c1, c2, c3 = (state["cuts"][cid] for cid in order_tuple)
        r_body = (
            f"# 普通目标读者盲测投票（{state['genre_name']} · {rid}：{rp['role']} · 顺位已轮转匿名）\n\n"
            f"【你的真实读者身份与阅读习惯】{rp['background']}\n\n"
            "【重要边界：零理论先验】你只是一名真实的普通读者，不是文学评论家，也不是命题阅卷老师，手里没有任何写作评分细则。"
            "请完全凭你日常看故事/看文章的真实直觉，读完下方 3 篇同题材匿名作品（`Option_1`、`Option_2`、`Option_3`），不要偏心排在前面的样本，返回 JSON：\n"
            '`{"first_choice": "Option_X", "second_choice": "Option_Y", "reason": "..."}`（第一与第二顺位必须不同）。\n\n'
            "请只按你最真实的阅读感受投票，并在 `reason` 中用大白话直说：\n"
            "1. 哪一篇最抓你、让你一口气读完不想划走，里面的人和事最像活生生的真人、读完心里最有后劲？\n"
            "2. 哪一篇让你读到一半走神、觉得闷、绕弯子看不懂，或者觉得假、尬、像硬编出来的段子？\n\n"
            f"=== Option_1（{c1['char_count']}字） ===\n{c1['text']}\n\n"
            f"=== Option_2（{c2['char_count']}字） ===\n{c2['text']}\n\n"
            f"=== Option_3（{c3['char_count']}字） ===\n{c3['text']}\n"
        )
        p_str = write_prompt(work_dir, f"{rid}.prompt.md", r_body)
        voter_prompts[rid] = p_str
        reader_prompts[rid] = p_str

    max_note = f"【硬字数上限：{state['max_chars']} 字，超限稿直接降档】\n" if state.get("max_chars") else ""
    criteria_lines = "\n".join(f"{i}. {vc}" for i, vc in enumerate(study["voter_criteria"], start=1))
    forks_str = format_tuning_forks(study["studied_exemplars"], limit=5)

    for idx, order_tuple in enumerate(latin_orders, start=1):
        eid = f"editor_{idx}"
        ep = editor_personas[idx - 1]
        order_map[eid] = {"Option_1": order_tuple[0], "Option_2": order_tuple[1], "Option_3": order_tuple[2]}
        persona_map[eid] = {"panel": "editor", "role": ep["role"], "detail": ep["focus"]}
        c1, c2, c3 = (state["cuts"][cid] for cid in order_tuple)
        e_body = (
            f"# 专业编辑部盲选评审（{state['genre_name']} · {eid}：{ep['role']} · 顺位已轮转匿名）\n\n"
            f"【你的专业编辑席位职责】{ep['focus']}\n\n"
            "请立足你的编辑专业职责，并以本轮实读的人类名作原著片段为审美标尺，对比下方 3 份匿名候选稿（`Option_1`、`Option_2`、`Option_3`），不要偏心排在前面的样本，返回 JSON：\n"
            '`{"first_choice": "Option_X", "second_choice": "Option_Y", "reason": "..."}`（第一与第二顺位必须不同）。\n\n'
            f"{max_note}{criteria_lines}\n\n"
            f"=== 审美标尺：本轮实读 {len(study['studied_exemplars'])} 篇人类原著音叉片段 ===\n{forks_str}\n\n"
            f"=== 用户原始请求 ===\n{state['prompt']}\n\n"
            f"=== Option_1（{c1['char_count']}字） ===\n{c1['text']}\n\n"
            f"=== Option_2（{c2['char_count']}字） ===\n{c2['text']}\n\n"
            f"=== Option_3（{c3['char_count']}字） ===\n{c3['text']}\n"
        )
        p_str = write_prompt(work_dir, f"{eid}.prompt.md", e_body)
        voter_prompts[eid] = p_str
        editor_prompts[eid] = p_str

    collision_warnings = detect_cross_cut_collisions({cid: state["cuts"][cid] for cid in cut_ids})
    state["cross_cut_collision_warnings"] = collision_warnings
    state["latin_order_map"] = order_map
    state["voter_personas"] = persona_map
    save_state(work_dir, state)
    print(
        json.dumps(
            {
                "status": "vote-prepared",
                "panel_mode": "dual_reader_editor_6seat",
                "cross_cut_collision_warnings": collision_warnings,
                "reader_prompts": reader_prompts,
                "editor_prompts": editor_prompts,
                "voter_prompts": voter_prompts,
                "order_map": order_map,
                "personas": persona_map,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def tally_latin_votes(
    cuts: dict,
    order_map: dict,
    raw_votes: dict,
    max_chars: int | None = None,
    persona_map: dict | None = None,
) -> dict:
    first_map_key = next(iter(order_map))
    active_keys = tuple(order_map[first_map_key].values())
    is_dual = "reader_1" in order_map and "editor_1" in order_map

    if is_dual:
        expected_vids = ("reader_1", "reader_2", "reader_3", "editor_1", "editor_2", "editor_3")
    else:
        expected_vids = ("voter_1", "voter_2", "voter_3")

    first_counts = {ck: 0 for ck in active_keys}
    borda_scores = {ck: 0 for ck in active_keys}
    reader_first = {ck: 0 for ck in active_keys}
    reader_borda = {ck: 0 for ck in active_keys}
    editor_first = {ck: 0 for ck in active_keys}
    editor_borda = {ck: 0 for ck in active_keys}
    decoded_picks = {}

    for vid in expected_vids:
        if vid not in raw_votes:
            raise ValueError(f"Missing vote from {vid}")
        v = raw_votes[vid]
        omap = order_map[vid]
        fc_raw, sc_raw = v.get("first_choice"), v.get("second_choice")
        if fc_raw not in omap or sc_raw not in omap:
            raise ValueError(f"Invalid Option choice in {vid}: {v}")
        fc = omap[fc_raw]
        sc = omap[sc_raw]
        if sc == fc:
            sc = next(ck for ck in omap.values() if ck != fc)

        first_counts[fc] += 1
        borda_scores[fc] += 2
        borda_scores[sc] += 1

        pinfo = (persona_map or {}).get(vid, {})
        if vid.startswith("reader_"):
            reader_first[fc] += 1
            reader_borda[fc] += 2
            reader_borda[sc] += 1
        elif vid.startswith("editor_"):
            editor_first[fc] += 1
            editor_borda[fc] += 2
            editor_borda[sc] += 1

        decoded_picks[vid] = {
            "panel": pinfo.get("panel", "reader" if vid.startswith("reader_") else "editor"),
            "role": pinfo.get("role", vid),
            "first_cut": fc,
            "second_cut": sc,
            "reason": v.get("reason", ""),
        }

    eligible = [ck for ck in active_keys if not (max_chars and cuts[ck]["char_count"] > max_chars)]
    pool = eligible if eligible else list(active_keys)

    if is_dual:
        dual_support = {ck: min(reader_borda[ck], editor_borda[ck]) for ck in active_keys}
        ranked = sorted(
            pool,
            key=lambda ck: (
                borda_scores[ck],
                first_counts[ck],
                dual_support[ck],
                editor_borda[ck],
                -cuts[ck]["char_count"],
            ),
            reverse=True,
        )
        winner = ranked[0]
        reader_top = max(pool, key=lambda ck: (reader_borda[ck], reader_first[ck], -cuts[ck]["char_count"]))
        editor_top = max(pool, key=lambda ck: (editor_borda[ck], editor_first[ck], -cuts[ck]["char_count"]))
        panel_agreement = "agreed" if reader_top == editor_top else f"diverged_reader_{reader_top}_vs_editor_{editor_top}"
        consensus = (
            "6/6_unanimous"
            if first_counts[winner] == 6
            else (
                f"{first_counts[winner]}/6_dual_consensus"
                if reader_top == editor_top
                else f"dual_balanced_borda_{borda_scores[winner]}_of_12"
            )
        )
        return {
            "panel_mode": "dual_reader_editor_6seat",
            "winning_cut": winner,
            "consensus": consensus,
            "panel_agreement": panel_agreement,
            "reader_panel": {"top_cut": reader_top, "first_counts": reader_first, "borda_scores": reader_borda},
            "editor_panel": {"top_cut": editor_top, "first_counts": editor_first, "borda_scores": editor_borda},
            "first_counts": first_counts,
            "borda_scores": borda_scores,
            "dual_panel_support": dual_support,
            "all_cuts_exceeded_max_chars": not bool(eligible),
            "decoded_picks": decoded_picks,
        }

    ranked = sorted(
        pool,
        key=lambda ck: (first_counts[ck], borda_scores[ck], -cuts[ck]["char_count"]),
        reverse=True,
    )
    winner = ranked[0]
    consensus = (
        "3/3_unanimous"
        if first_counts[winner] == 3
        else ("2/3_majority" if first_counts[winner] == 2 else "borda_tiebreak")
    )
    return {
        "winning_cut": winner,
        "consensus": consensus,
        "first_counts": first_counts,
        "borda_scores": borda_scores,
        "all_cuts_exceeded_max_chars": not bool(eligible),
        "decoded_picks": decoded_picks,
    }


def _collect_json_files_from_dir(directory: Path, keys: tuple[str, ...]) -> dict[str, Any]:
    collected: dict[str, Any] = {}
    for k in keys:
        for ext in (".json", ".txt", ".md"):
            cand = directory / f"{k}{ext}"
            if cand.exists():
                collected[k] = load_tolerant_json_file(cand)
                break
    return collected


def cmd_tally_vote(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    state = load_state(work_dir)
    if args.human_choice:
        if args.human_choice not in state["cuts"]:
            raise ValueError(f"Cut '{args.human_choice}' not registered")
        win_ck = args.human_choice
        tally = {"winning_cut": win_ck, "consensus": "human_selected"}
    else:
        if getattr(args, "votes_dir", None):
            raw_votes = _collect_json_files_from_dir(
                Path(args.votes_dir),
                ("reader_1", "reader_2", "reader_3", "editor_1", "editor_2", "editor_3", "voter_1", "voter_2", "voter_3"),
            )
        elif args.votes:
            raw_votes = load_tolerant_json_file(args.votes)
        else:
            raise ValueError("Provide --votes JSON file, --votes-dir, or --human-choice")
        tally = tally_latin_votes(
            state["cuts"],
            state["latin_order_map"],
            raw_votes,
            state.get("max_chars"),
            state.get("voter_personas"),
        )
        win_ck = tally["winning_cut"]
    chosen = state["cuts"][win_ck]
    state["vote_tally"] = tally
    state["v1"] = {
        "origin": win_ck,
        "text": chosen["text"],
        "sha256": chosen["sha256"],
        "scan": chosen["scan"],
    }
    trim_prompts = build_trim_and_reader_prompts(work_dir, state, chosen["text"], chosen["scan"])
    save_state(work_dir, state)
    print(json.dumps({"status": "v1-selected", "tally": tally, "next_prompts": trim_prompts}, ensure_ascii=False, indent=2))
    return 0


def cmd_prepare_trim(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    state = load_state(work_dir)
    if args.source_file:
        txt = Path(args.source_file).read_text(encoding="utf-8").strip()
        sc = scan_text(txt)
        state["v1"] = {"origin": "supplied_source", "text": txt, "sha256": sha256_text(txt), "scan": sc}
    if not state.get("v1"):
        raise ValueError("No v1 manuscript registered yet")
    prompts = build_trim_and_reader_prompts(work_dir, state, state["v1"]["text"], state["v1"]["scan"])
    save_state(work_dir, state)
    print(json.dumps({"status": "trim-prepared", "v1_scan": state["v1"]["scan"], "prompts": prompts}, ensure_ascii=False, indent=2))
    return 0


def _validate_revision_candidate(state: dict, v2_text: str, allow_expansion: bool = False) -> dict:
    if not state.get("v1"):
        raise ValueError("Cannot validate revision without v1")
    if not v2_text:
        raise ValueError("Revision text is empty")
    v1 = state["v1"]
    v2_scan = scan_text(v2_text)
    v1_chars = v1["scan"]["char_count"]
    v2_chars = v2_scan["char_count"]
    study = state.get("study") or {}

    if state.get("max_chars") and v2_chars > state["max_chars"]:
        raise ValueError(f"v2 exceeds max_chars ({v2_chars} > {state['max_chars']}); trim further before guard.")
    if state["track"] == "trim" and not allow_expansion:
        limit = int(v1_chars * 1.05) + 10
        if v2_chars > limit:
            raise ValueError(
                f"Trim track forbids expansion bloat: v2 ({v2_chars} chars) > allowed {limit} chars (v1={v1_chars}). Cut instead of adding scenes."
            )
    if len(v2_scan["performative_casual_hits"]) > len(v1["scan"]["performative_casual_hits"]):
        raise ValueError(
            f"v2 injected performative casual filler {v2_scan['performative_casual_hits']}; remove fake casualness."
        )

    max_qna = study.get("max_qna_scaffolds", 2 if state.get("genre_id") == "profile" else None)
    if max_qna is not None and len(v2_scan["qna_scaffold_hits"]) > int(max_qna):
        raise ValueError(
            f"v2 exceeds max_qna_scaffolds ({len(v2_scan['qna_scaffold_hits'])} > {max_qna}): {v2_scan['qna_scaffold_hits']}; dissolve Q&A into narrative scenes."
        )
    forbid_cliches = study.get("forbid_press_cliches", state.get("genre_id") == "profile")
    if forbid_cliches and v2_scan["press_cliche_hits"]:
        raise ValueError(
            f"v2 contains press-release clichés {v2_scan['press_cliche_hits']}; remove slogan boilerplate."
        )
    return v2_scan


def cmd_register_revision(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    state = load_state(work_dir)
    if not state.get("v1"):
        raise ValueError("Cannot register-revision without v1")

    max_revs = int(state.get("max_revisions") or 3)
    revs = state.setdefault("revisions", [])
    if revs and revs[-1].get("callback_verdict") is None:
        raise ValueError(
            f"Revision round {revs[-1]['round']} has not completed callback review yet; run 'record-callback' before registering another revision."
        )
    if len(revs) >= max_revs:
        raise ValueError(
            f"Maximum revision limit reached ({len(revs)}/{max_revs}); stop revising and proceed directly to 'prepare-guard'."
        )

    rev_text = Path(args.file).read_text(encoding="utf-8").strip()
    rev_scan = _validate_revision_candidate(state, rev_text, allow_expansion=bool(args.allow_expansion))
    round_num = len(revs) + 1
    prev_text = revs[-1]["text"] if revs else state["v1"]["text"]
    prev_chars = count_non_ws(prev_text)

    study = state.get("study") or {}
    gname = state.get("genre_name", "文学作品")
    def_readers, def_editors = default_reviewer_personas(state.get("genre_id", "fiction"))
    r_persona = (study.get("reader_personas") or def_readers)[0]
    editor_list = study.get("editor_personas") or def_editors
    e_fact = editor_list[1] if len(editor_list) > 1 else editor_list[0]

    vt = state.get("vote_tally") or {}
    prior_editor_notes, prior_reader_notes = [], []
    for k, info in (vt.get("decoded_picks") or {}).items():
        rsn = str(info.get("reason", "")).strip()
        if not rsn:
            continue
        if k.startswith("editor_"):
            prior_editor_notes.append(f"- [{k} · {info.get('role', '专业编辑')}]: {rsn}")
        elif k.startswith("reader_"):
            prior_reader_notes.append(f"- [{k} · {info.get('role', '普通读者')}]: {rsn}")

    if revs:
        last_cb = revs[-1].get("callback_verdict") or {}
        if last_cb.get("editor", {}).get("remaining_issues"):
            prior_editor_notes.append(
                f"- [上一轮（第{round_num - 1}轮）原班编辑未销项清单]: "
                + "；".join(last_cb["editor"]["remaining_issues"])
            )
        if last_cb.get("reader", {}).get("remaining_issues"):
            prior_reader_notes.append(
                f"- [上一轮（第{round_num - 1}轮）原班读者未销项清单]: "
                + "；".join(last_cb["reader"]["remaining_issues"])
            )

    ed_history_block = "\n".join(prior_editor_notes) if prior_editor_notes else "（请对照生活常识、时空账目与去 AI 匠气要求逐项核查）"
    rd_history_block = "\n".join(prior_reader_notes) if prior_reader_notes else "（请凭普通读者的真实直觉核查顺畅度与生活感染力）"
    diff_summary = build_revision_diff_summary(prev_text, rev_text)

    cb_ed_body = (
        f"# 原班专业编辑回访销项复核（{gname} · 第 {round_num}/{max_revs} 轮修改复核 · {e_fact['role']}）\n\n"
        f"【你的编辑席位职责】{e_fact['focus']}\n\n"
        "【严禁客套顺坡下驴（反讨好铁律）】你正在对修改后的稿件做**错题销项验收**。请对照下方「此前原班编辑指出的问题记录」与「本轮段落级改动摘要」，逐字检查最新修改稿：\n"
        "1. 此前指出的所有具体问题（包括地理交通换乘、家电/器物前后穿帮、时间线算术、消费常识、空间人物关系、网文套话与结尾空镜等）是否**每一条都真正修干净了**？\n"
        "2. 修改处有没有改出新的逻辑漏洞、常识错误或语句断茬？\n"
        "只要仍有 **任何 1 处** 未修净的硬伤或新引入的破绽，必须将 `approved` 设为 `false`，并在 `remaining_issues` 中精确列出残余问题原句与改法提示；只有全部销项无误才可设为 `true`。\n"
        '返回 JSON：`{"approved": true | false, "remaining_issues": ["..."], "comment": "..."}`。\n\n'
        f"=== 此前原班编辑指出的问题记录 ===\n{ed_history_block}\n\n"
        f"=== 本轮段落级改动摘要（自动对比上一版，供快速定位修改处；仍请结合下方完整新稿核查上下文） ===\n{diff_summary}\n\n"
        f"=== 上一版稿件（{prev_chars}字） ===\n{prev_text}\n\n"
        f"=== 本轮（第 {round_num} 轮）修改稿（{rev_scan['char_count']}字） ===\n{rev_text}\n"
    )
    cb_ed_path = write_prompt(work_dir, f"callback_editor_r{round_num}.prompt.md", cb_ed_body)

    cb_rd_body = (
        f"# 原班普通读者回访体验复核（{gname} · 第 {round_num}/{max_revs} 轮修改复核 · {r_persona['role']}）\n\n"
        f"【你的真实读者身份】{r_persona['background']}\n\n"
        "【重要边界：零理论先验 & 防改干巴】你不是文学评论家，手里没有评分细则。作者根据反馈对这篇作品做了第 "
        f"{round_num} 轮修改，请作为原班普通读者重读下方最新修改稿，只检查两件事：\n"
        "1. 之前让读者觉得出戏、不合日常常识或发假的地方，现在读起来顺畅自然了吗？\n"
        "2. **防越改越干巴检查**：修改有没有不小心把原本最打动你的生活细节或情绪后劲给删没了，导致读起来变得干巴、生硬或跳脱？\n"
        "如果还有让你明显出戏的地方，或者你觉得改得比上一版干巴了，请直率地将 `approved` 设为 `false` 并在 `remaining_issues` 里用大白话说清楚；如果既顺畅又保留了感染力，设为 `true`。\n"
        '返回 JSON：`{"approved": true | false, "remaining_issues": ["..."], "comment": "..."}`。\n\n'
        f"=== 此前普通读者席的真实阅读反馈 ===\n{rd_history_block}\n\n"
        f"=== 上一版稿件（{prev_chars}字） ===\n{prev_text}\n\n"
        f"=== 本轮（第 {round_num} 轮）修改稿（{rev_scan['char_count']}字） ===\n{rev_text}\n"
    )
    cb_rd_path = write_prompt(work_dir, f"callback_reader_r{round_num}.prompt.md", cb_rd_body)

    rev_entry = {
        "round": round_num,
        "text": rev_text,
        "sha256": sha256_text(rev_text),
        "char_count": rev_scan["char_count"],
        "scan": rev_scan,
        "callback_prompts": {"editor": cb_ed_path, "reader": cb_rd_path},
        "callback_verdict": None,
    }
    revs.append(rev_entry)
    state["v2"] = {"round": round_num, "text": rev_text, "sha256": rev_entry["sha256"], "scan": rev_scan}
    save_state(work_dir, state)
    print(
        json.dumps(
            {
                "status": "revision-registered",
                "round": round_num,
                "max_revisions": max_revs,
                "char_count": rev_scan["char_count"],
                "callback_prompts": {"editor": cb_ed_path, "reader": cb_rd_path},
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_record_callback(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    state = load_state(work_dir)
    revs = state.get("revisions") or []
    if not revs:
        raise ValueError("No registered revision found; run 'register-revision' first.")
    curr = revs[-1]
    max_revs = int(state.get("max_revisions") or 3)

    if getattr(args, "editor_file", None) and getattr(args, "reader_file", None):
        verdict = {
            "editor": load_tolerant_json_file(args.editor_file),
            "reader": load_tolerant_json_file(args.reader_file),
        }
    elif getattr(args, "verdict_file", None):
        verdict = load_tolerant_json_file(args.verdict_file)
    else:
        raise ValueError("Provide --verdict-file or both --editor-file and --reader-file")

    ed_v = verdict.get("editor") or {}
    rd_v = verdict.get("reader") or {}
    if "approved" not in ed_v or "approved" not in rd_v:
        raise ValueError("Callback verdict JSON requires 'editor.approved' and 'reader.approved'")

    ed_ok = bool(ed_v["approved"])
    rd_ok = bool(rd_v["approved"])
    ed_issues = [str(x).strip() for x in (ed_v.get("remaining_issues") or []) if str(x).strip()]
    rd_issues = [str(x).strip() for x in (rd_v.get("remaining_issues") or []) if str(x).strip()]

    curr["callback_verdict"] = {
        "editor": {"approved": ed_ok, "remaining_issues": ed_issues, "comment": str(ed_v.get("comment", ""))},
        "reader": {"approved": rd_ok, "remaining_issues": rd_issues, "comment": str(rd_v.get("comment", ""))},
    }

    round_num = curr["round"]
    if ed_ok and rd_ok:
        save_state(work_dir, state)
        print(
            json.dumps(
                {
                    "status": "callback-approved",
                    "round": round_num,
                    "max_revisions": max_revs,
                    "next_action": "prepare-guard",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if round_num >= max_revs:
        save_state(work_dir, state)
        print(
            json.dumps(
                {
                    "status": "max-revisions-cap-reached",
                    "round": round_num,
                    "max_revisions": max_revs,
                    "remaining_editor_issues": ed_issues,
                    "remaining_reader_issues": rd_issues,
                    "next_action": "prepare-guard",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    next_round = round_num + 1
    max_note = f"严格控制在 {state['max_chars']} 字以内。" if state.get("max_chars") else ""
    next_trim_body = (
        f"# 第 {next_round}/{max_revs} 轮定向微创修补任务（原班评委回访未销项清单）\n\n"
        f"上一轮（第 {round_num} 轮）修改稿经原班专业编辑与原班普通读者回访复核，尚有以下未销项问题或过度修剪反馈。"
        f"请仅针对下方清单做精准微创修补（{max_note}严禁新塞‘怎么说呢/害/算了吧’等伪松弛词，严禁无故大改已获认可的段落）：\n\n"
        "=== 原班专业编辑未销项硬伤清单 ===\n"
        + ("\n".join(f"- {x}" for x in ed_issues) if ed_issues else f"- {ed_v.get('comment', '无')}")
        + "\n\n=== 原班普通读者体验与防改干巴反馈 ===\n"
        + ("\n".join(f"- {x}" for x in rd_issues) if rd_issues else f"- {rd_v.get('comment', '无')}")
        + f"\n\n=== 初选原稿 v1（供核对是否有不该误删的鲜活细节） ===\n{state['v1']['text']}\n\n"
        + f"=== 当前待修补的第 {round_num} 轮稿件（{curr['char_count']}字） ===\n{curr['text']}\n"
    )
    next_prompt_path = write_prompt(work_dir, f"trim_round_{next_round}.prompt.md", next_trim_body)
    save_state(work_dir, state)
    print(
        json.dumps(
            {
                "status": "needs-next-revision",
                "round": round_num,
                "next_round": next_round,
                "max_revisions": max_revs,
                "remaining_editor_issues": ed_issues,
                "remaining_reader_issues": rd_issues,
                "next_trim_prompt": next_prompt_path,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_prepare_guard(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    state = load_state(work_dir)
    if not state.get("v1"):
        raise ValueError("Cannot run prepare-guard without v1")
    v1 = state["v1"]
    if args.v2_file:
        v2_text = Path(args.v2_file).read_text(encoding="utf-8").strip()
    elif state.get("v2") and state["v2"].get("text"):
        v2_text = state["v2"]["text"].strip()
    else:
        raise ValueError("Provide --v2-file or register at least one revision via 'register-revision' before 'prepare-guard'")

    v2_scan = _validate_revision_candidate(state, v2_text, allow_expansion=bool(args.allow_expansion))
    v1_chars = v1["scan"]["char_count"]
    v2_chars = v2_scan["char_count"]
    study = state.get("study") or {}

    state["v2"] = {
        "round": (state.get("v2") or {}).get("round", len(state.get("revisions") or []) or 1),
        "text": v2_text,
        "sha256": sha256_text(v2_text),
        "scan": v2_scan,
    }
    guard_prompts = {}
    gname = state.get("genre_name", "文学作品")
    def_readers, def_editors = default_reviewer_personas(state.get("genre_id", "fiction"))
    r_persona = (study.get("reader_personas") or def_readers)[0]
    e_persona = (study.get("editor_personas") or def_editors)[2]

    forks_block = ""
    if study.get("studied_exemplars"):
        forks_block = f"\n=== 审美参照：本轮实读人类原著音叉片段 ===\n{format_tuning_forks(study['studied_exemplars'], limit=3)}\n"

    editor_guard_criteria = (
        f"1. 遵守「{gname}」硬约束（字数上限、事实/事件准确性、无套话口号）；\n"
        "2. 谁在语感克制与节奏上更接近真实名作、彻底剪除了多余解释/话筒脚手架/生活逻辑破绽/结尾强行点题，同时完整保留了最鲜活的细节与留白呼吸，谁就胜出。"
    )
    for direction, s1_txt, s1_c, s2_txt, s2_c in (
        ("fwd", v1["text"], v1_chars, v2_text, v2_chars),
        ("rev", v2_text, v2_chars, v1["text"], v1_chars),
    ):
        ed_key = f"editor_{direction}"
        ed_body = (
            f"# 改前改后防改坏双盲评审 · 专业编辑席（{gname} · {ed_key}：{e_persona['role']}）\n\n"
            f"【专业编辑职责】{e_persona['focus']}\n\n"
            "下方是同一作品的两个匿名版本 `Sample_1` 与 `Sample_2`（顺序已打乱）。请立足专业编辑视角独立盲评并返回 JSON：\n"
            '`{"winner": "Sample_1" | "Sample_2" | "tie", "reason": "..."}`。\n\n'
            f"评判标准：\n{editor_guard_criteria}\n{forks_block}\n"
            f"=== 用户原始请求 ===\n{state['prompt']}\n\n"
            f"=== Sample_1（{s1_c}字） ===\n{s1_txt}\n\n"
            f"=== Sample_2（{s2_c}字） ===\n{s2_txt}\n"
        )
        guard_prompts[ed_key] = write_prompt(work_dir, f"guard_{ed_key}.prompt.md", ed_body)

        rd_key = f"reader_{direction}"
        rd_body = (
            f"# 改前改后防改坏双盲评审 · 普通读者席（{gname} · {rd_key}：{r_persona['role']}）\n\n"
            f"【你的真实读者身份】{r_persona['background']}\n\n"
            "【重要边界：零理论先验】你不是文学编辑或阅卷老师，手里没有任何写作理论细则。下方是同一篇作品的两个匿名版本 `Sample_1` 与 `Sample_2`（顺序已打乱）。"
            "请纯粹按普通读者的真实阅读感受盲评并返回 JSON：\n"
            '`{"winner": "Sample_1" | "Sample_2" | "tie", "reason": "..."}`。\n\n'
            "请只问自己一件事：哪一版读起来更顺畅自然、更有真实的生活感染力、更少让你觉得假或出戏的地方？（防止文章被改得干巴生硬或失去情绪后劲）\n\n"
            f"=== Sample_1（{s1_c}字） ===\n{s1_txt}\n\n"
            f"=== Sample_2（{s2_c}字） ===\n{s2_txt}\n"
        )
        guard_prompts[rd_key] = write_prompt(work_dir, f"guard_{rd_key}.prompt.md", rd_body)

    save_state(work_dir, state)
    print(
        json.dumps(
            {
                "status": "guard-prepared",
                "guard_mode": "dual_reader_editor_4vote",
                "v1_chars": v1_chars,
                "v2_chars": v2_chars,
                "prompts": guard_prompts,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _normalize_guard_pick(val: Any) -> str | None:
    if not isinstance(val, str):
        return None
    s = val.strip()
    if s.lower() == "tie":
        return "tie"
    if s in ("Sample_1", "Sample_2"):
        return s
    return None


def _decode_pair(guard_votes: dict, fwd_key: str, rev_key: str) -> tuple[str, str, int, int]:
    fwd_raw = _normalize_guard_pick(guard_votes.get(fwd_key, {}).get("winner"))
    rev_raw = _normalize_guard_pick(guard_votes.get(rev_key, {}).get("winner"))
    if fwd_raw not in ("Sample_1", "Sample_2", "tie") or rev_raw not in ("Sample_1", "Sample_2", "tie"):
        raise ValueError(f"Invalid guard_votes payload for ({fwd_key}, {rev_key}): {guard_votes}")
    fwd_pick = "v1" if fwd_raw == "Sample_1" else ("v2" if fwd_raw == "Sample_2" else "tie")
    rev_pick = "v2" if rev_raw == "Sample_1" else ("v1" if rev_raw == "Sample_2" else "tie")
    v2_w = (1 if fwd_pick == "v2" else 0) + (1 if rev_pick == "v2" else 0)
    v1_w = (1 if fwd_pick == "v1" else 0) + (1 if rev_pick == "v1" else 0)
    return fwd_pick, rev_pick, v2_w, v1_w


def resolve_guard_winner(v1: dict, v2: dict, guard_votes: dict, max_chars: int | None = None) -> dict:
    v1_over = bool(max_chars and v1["scan"]["char_count"] > max_chars)
    v2_over = bool(max_chars and v2["scan"]["char_count"] > max_chars)
    if v2_over and not v1_over:
        return {"adopted": "v1", "reason": "v2_exceeded_max_chars"}
    if v1_over and not v2_over:
        return {"adopted": "v2", "reason": "v2_fixed_max_chars_violation"}

    if "editor_fwd" in guard_votes and "reader_fwd" in guard_votes:
        ef, er, ed_v2, ed_v1 = _decode_pair(guard_votes, "editor_fwd", "editor_rev")
        rf, rr, rd_v2, rd_v1 = _decode_pair(guard_votes, "reader_fwd", "reader_rev")
        total_v2 = ed_v2 + rd_v2
        total_v1 = ed_v1 + rd_v1
        details = {
            "guard_mode": "dual_reader_editor_4vote",
            "editor_panel": {"fwd": ef, "rev": er, "v2_wins": ed_v2, "v1_wins": ed_v1},
            "reader_panel": {"fwd": rf, "rev": rr, "v2_wins": rd_v2, "v1_wins": rd_v1},
            "total_v2_wins": total_v2,
            "total_v1_wins": total_v1,
        }
        if total_v2 >= 3 and ed_v2 >= ed_v1 and rd_v2 >= rd_v1:
            return {"adopted": "v2", "reason": f"v2_won_dual_panel_{total_v2}_{total_v1}", **details}
        if rd_v1 > rd_v2 and ed_v2 > ed_v1:
            return {"adopted": "v1", "reason": f"rollback_ordinary_readers_vetoed_overtrim_{total_v2}_{total_v1}", **details}
        return {"adopted": "v1", "reason": f"rollback_to_v1_dual_score_{total_v2}_{total_v1}", **details}

    fwd_pick, rev_pick, v2_wins, v1_wins = _decode_pair(guard_votes, "fwd", "rev")
    if v2_wins == 2:
        return {"adopted": "v2", "reason": "v2_won_2_0_double_blind", "fwd": fwd_pick, "rev": rev_pick}
    return {"adopted": "v1", "reason": f"rollback_to_v1_score_{v2_wins}_{v1_wins}", "fwd": fwd_pick, "rev": rev_pick}


def cmd_finalize(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    state = load_state(work_dir)
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if state["track"] == "diagnose":
        if not args.diag_file:
            raise ValueError("Diagnose track requires --diag-file")
        diag_txt = Path(args.diag_file).read_text(encoding="utf-8").strip()
        sc = scan_text(diag_txt)
        if sc["rule_echo_leaks"]:
            raise ValueError(f"Silent-diagnosis boundary violated; remove leaked rule boilerplate: {sc['rule_echo_leaks']}")
        out_path.write_text(diag_txt + "\n", encoding="utf-8")
        state["final"] = {"adopted": "diagnose", "out": str(out_path), "char_count": sc["char_count"]}
        save_state(work_dir, state)
        print(json.dumps({"status": "delivered", **state["final"]}, ensure_ascii=False, indent=2))
        return 0

    if not state.get("v1"):
        raise ValueError("Missing v1 manuscript")
    v1 = state["v1"]

    if args.keep_v1:
        if state.get("max_chars") and v1["scan"]["char_count"] > state["max_chars"]:
            raise ValueError(f"v1 exceeds max_chars ({v1['scan']['char_count']} > {state['max_chars']}); cannot keep_v1 without trimming.")
        chosen_ver, chosen_txt, decision = "v1", v1["text"], {"adopted": "v1", "reason": "zero_defect_early_exit"}
    else:
        if getattr(args, "guard_dir", None):
            gvotes = _collect_json_files_from_dir(
                Path(args.guard_dir),
                ("editor_fwd", "editor_rev", "reader_fwd", "reader_rev", "fwd", "rev"),
            )
        elif args.guard_votes:
            gvotes = load_tolerant_json_file(args.guard_votes)
        else:
            raise ValueError("Provide --guard-votes, --guard-dir after prepare-guard, or pass --keep-v1 for zero-defect early exit.")
        if not state.get("v2"):
            raise ValueError("Missing v2 manuscript; run 'register-revision' or 'prepare-guard' first.")
        decision = resolve_guard_winner(v1, state["v2"], gvotes, state.get("max_chars"))
        chosen_ver = decision["adopted"]
        chosen_txt = state["v2"]["text"] if chosen_ver == "v2" else v1["text"]

    out_path.write_text(chosen_txt + "\n", encoding="utf-8")
    state["final"] = {
        **decision,
        "revisions_used": len(state.get("revisions") or []),
        "max_revisions": int(state.get("max_revisions") or 3),
        "out": str(out_path),
        "char_count": count_non_ws(chosen_txt),
        "sha256": sha256_text(chosen_txt),
        "studied_exemplars_count": state["study"]["studied_count"] if state.get("study") else 0,
    }
    save_state(work_dir, state)
    print(json.dumps({"status": "delivered", **state["final"]}, ensure_ascii=False, indent=2))
    return 0
