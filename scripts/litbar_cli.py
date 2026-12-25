#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LitBar CLI v3: Mandatory >=5 full-text exemplar reading per run (from 20+/genre corpus), 3-cut Latin-square race, subtractive double-blind guard, eye-care HTML."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
from pathlib import Path
import re
import sys
import unicodedata

SKILL_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CORPUS_DIR = SKILL_ROOT / "corpus"

TRACKS = ("race", "trim", "diagnose")
MIN_CORPUS_PER_GENRE = 20
MIN_EXEMPLARS_PER_RUN = 5
MIN_DISTINCT_AUTHORS_PER_RUN = 3

PSYCH_SIGNALS = (
    "怕自己显得", "怕显得", "其实心里", "其实我心里", "其实他心里", "其实她心里",
    "现在回头看", "回头想想", "之所以", "大概是觉得", "大概是因为", "也许是因为",
    "像是在证明", "像是在提醒", "像是在宣告", "仿佛在提醒", "仿佛在诉说", "仿佛在宣告",
    "某种意义上", "从某种意义上", "说白了就是", "说到底就是", "那是一种说不清的",
    "像某种无声的", "像一道无声的", "就像我们之间",
)
PERFORMATIVE_SIGNALS = ("怎么说呢", "说真的吧", "害，", "算了吧，其实")
PRESS_CLICHE_SIGNALS = (
    "历史性突破", "零的突破", "站上世界之巅", "摘得桂冠",
    "打破了刻板印象", "书写了属于自己的传奇", "向世界证明了", "奏响了时代最强音",
)

PSYCH_RE = re.compile("|".join(re.escape(s) for s in sorted(PSYCH_SIGNALS, key=len, reverse=True)))
PERF_RE = re.compile("|".join(re.escape(s) for s in sorted(PERFORMATIVE_SIGNALS, key=len, reverse=True)))
PRESS_CLICHE_RE = re.compile("|".join(re.escape(s) for s in sorted(PRESS_CLICHE_SIGNALS, key=len, reverse=True)))
ENDING_SIMILE_RE = re.compile(
    r"(?:就像|仿佛|如同|好似)[^。！？!?\n]{0,28}(?:岁月|青春|时光|命运|人生|告别|防线|牵挂|距离|答案|雨季)"
)
RULE_ECHO_RE = re.compile(
    r"(?:不要|严禁|切忌|禁止)[^。！？!?\n]{0,30}(?:野狗|口头禅|表演松弛|演松弛|伪松弛)"
)
QNA_SCAFFOLD_RE = re.compile(
    r"(?:记者|主持人|媒体人|访谈者|主播|张小珺|董倩)[^。！？!?\n]{0,20}(?:问他|问她|问道|追问|提问|问起|问过|问[：:，“\"])"
    r"|(?:在接受|接受)[^。！？!?\n]{0,22}(?:专访|采访)时"
    r"|(?:对|向)(?:记者|主持人|媒体)[^。！？!?\n]{0,12}(?:回忆|坦言|表示|透露)"
    r"|^记者[：:]",
    re.MULTILINE,
)

GENRE_KEYWORDS = {
    "profile": (
        "纪实人物特写与传记",
        ("人物特写", "人物传记", "人物小传", "纪实特写", "非虚构人物", "传记文章", "科学家特写", "名人传记", "人物报道", "写一篇新的", "特写"),
    ),
    "creative": (
        "高张力创意表达·杂文吐槽·对白·叙事韵文",
        ("创意文案", "品牌文案", "活动文案", "叙事文案", "角色对白", "角色独白", "台词对决", "battle", "说唱", "rap", "韵文", "吐槽", "脱口秀", "毒舌", "杂文", "檄文"),
    ),
    "fiction": (
        "虚构小说与文学散文",
        ("短篇小说", "微型小说", "小说", "故事", "叙事散文", "文学散文", "人物片段", "流水账", "梗概", "提纲打卡"),
    ),
}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def count_non_ws(text: str) -> int:
    return sum(not c.isspace() for c in unicodedata.normalize("NFC", text or ""))


def normalize_for_substring(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFC", text or "") if not c.isspace())


def split_paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", (text or "").strip()) if p.strip()]


def load_manifest(corpus_dir: Path = DEFAULT_CORPUS_DIR) -> dict:
    mpath = corpus_dir / "manifest.json"
    if not mpath.exists():
        return {"version": 1, "min_read_per_run": MIN_EXEMPLARS_PER_RUN, "counts_by_genre": {}, "total_exemplars": 0, "exemplars": []}
    return json.loads(mpath.read_text(encoding="utf-8"))


def save_manifest(corpus_dir: Path, records: list[dict]) -> dict:
    records.sort(key=lambda r: (r["genre"], r["id"]))
    counts: dict[str, int] = {}
    for r in records:
        counts[r["genre"]] = counts.get(r["genre"], 0) + 1
    manifest = {
        "version": 1,
        "min_read_per_run": MIN_EXEMPLARS_PER_RUN,
        "counts_by_genre": counts,
        "total_exemplars": len(records),
        "exemplars": records,
    }
    corpus_dir.mkdir(parents=True, exist_ok=True)
    (corpus_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def detect_track_and_genre(
    prompt_text: str,
    has_source_draft: bool = False,
    requested_track: str = "auto",
    requested_genre: str = "auto",
) -> tuple[str, str, str]:
    p = (prompt_text or "").strip()

    # Detect genre first
    if requested_genre != "auto":
        gid = requested_genre
        gname = GENRE_KEYWORDS.get(gid, (gid,))[0]
    else:
        gid = "fiction"
        gname = GENRE_KEYWORDS["fiction"][0]
        if re.search(r"人物特写|人物传记|人物小传|纪实特写|非虚构人物|传记文章|科学家特写|名人传记|人物报道|写一篇.{0,18}特写", p):
            gid, gname = "profile", GENRE_KEYWORDS["profile"][0]
        elif any(kw in p.lower() for kw in GENRE_KEYWORDS["creative"][1]):
            gid, gname = "creative", GENRE_KEYWORDS["creative"][0]

    if requested_track != "auto":
        return (requested_track, gid, gname)

    if re.search(r"只诊断|只评价|只点评|不重写|不改稿|审稿意见.{0,8}(?:对吗|同意吗|站得住|怎么看)", p):
        return ("diagnose", gid, gname)

    is_create = bool(re.search(r"根据以下|使用以下|搜集|重写|新写|写一篇|写一段|从零写|流水账|梗概|提纲打卡", p))
    is_edit = bool(re.search(r"修改下面|改一下这篇|帮我改掉|删掉啰嗦|去匠气|更有真实感", p)) and not is_create

    if is_edit or (has_source_draft and not is_create and gid != "profile"):
        return ("trim", gid, gname)
    return ("race", gid, gname)


def recommend_from_corpus(manifest: dict, genre_id: str, prompt_text: str, top_k: int = 10) -> tuple[list[dict], list[dict]]:
    pool = [r for r in manifest.get("exemplars", []) if r["genre"] == genre_id]
    if not pool:
        pool = list(manifest.get("exemplars", []))

    p_low = (prompt_text or "").lower()

    def score_item(rec: dict) -> tuple[int, int, int]:
        hits = 0
        for t in rec.get("tags", []):
            for tok in re.split(r"[、/·\s]+", t):
                if len(tok) >= 2 and tok.lower() in p_low:
                    hits += 3
        if rec["author"].lower() in p_low or rec["title"].lower() in p_low:
            hits += 5
        nobel_bonus = 1 if rec.get("nobel") else 0
        # Prefer Nobel laureates & modern vernacular works, then moderate length
        return (hits, nobel_bonus, -abs(rec.get("char_count", 10000) - 11000))

    ranked = sorted(pool, key=score_item, reverse=True)
    # Ensure diverse authors in top recommendations
    selected: list[dict] = []
    author_counts: dict[str, int] = {}
    for rec in ranked:
        au = rec["author"]
        if author_counts.get(au, 0) >= 2 and len(selected) < top_k:
            continue
        selected.append(rec)
        author_counts[au] = author_counts.get(au, 0) + 1
        if len(selected) >= top_k:
            break
    return selected, pool


def scan_text(text: str) -> dict:
    paras = split_paragraphs(text)
    content_paras = [p for p in paras if not re.match(r"^(\*\s*){3,}$|^(-+\s*)$", p)]
    body_paras = content_paras[1:] if len(content_paras) > 2 and count_non_ws(content_paras[0]) <= 24 else content_paras
    lengths = [count_non_ws(p) for p in body_paras]
    even_pacing = False
    cv = None
    if len(lengths) >= 4:
        mean_len = sum(lengths) / len(lengths)
        if mean_len >= 38:
            variance = sum((x - mean_len) ** 2 for x in lengths) / len(lengths)
            cv = round(math.sqrt(variance) / mean_len, 3)
            even_pacing = cv < 0.18

    wall_paras = [idx + 1 for idx, ln in enumerate(lengths) if ln > 240]

    psych_hits = []
    for sent_m in re.finditer(r"[^。！？!?\n]+(?:[。！？!?]|$)", text):
        s_start, s_end = sent_m.span()
        sent = sent_m.group()
        m = PSYCH_RE.search(sent)
        if m:
            line_start = text.rfind("\n", 0, s_start) + 1
            line_end_idx = text.find("\n", s_end)
            line_end = len(text) if line_end_idx < 0 else line_end_idx
            without_text = (text[line_start:s_start] + text[s_end:line_end]).strip()
            psych_hits.append({
                "signal": m.group(),
                "sentence": sent.strip(),
                "paragraph_without_sentence": without_text if without_text else "(整段仅此句)",
                "offset": s_start + m.start(),
            })

    perf_hits = [m.group() for m in PERF_RE.finditer(text)]
    ending_echo = []
    if body_paras:
        last_p = body_paras[-1]
        for m in ENDING_SIMILE_RE.finditer(last_p):
            ending_echo.append(m.group())

    rule_echo = [m.group() for m in RULE_ECHO_RE.finditer(text)]
    qna_hits = [m.group().strip() for m in QNA_SCAFFOLD_RE.finditer(text)]
    press_cliches = [m.group() for m in PRESS_CLICHE_RE.finditer(text)]
    return {
        "char_count": count_non_ws(text),
        "paragraph_count": len(paras),
        "body_paragraph_lengths": lengths,
        "wall_paragraph_indices": wall_paras,
        "length_cv": cv,
        "even_pacing_warning": even_pacing,
        "psych_explanation_hits": psych_hits,
        "performative_casual_hits": perf_hits,
        "ending_simile_echo_hits": ending_echo,
        "rule_echo_leaks": rule_echo,
        "qna_scaffold_hits": qna_hits,
        "microphone_scaffold_warning": len(qna_hits) > 2,
        "press_cliche_hits": press_cliches,
    }


def load_state(work_dir: Path) -> dict:
    p = work_dir / "state.json"
    if not p.exists():
        raise ValueError(f"Task not initialized in {work_dir}")
    return json.loads(p.read_text(encoding="utf-8"))


def save_state(work_dir: Path, state: dict) -> None:
    (work_dir / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def write_prompt(work_dir: Path, filename: str, content: str) -> str:
    pdir = work_dir / "prompts"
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
        rec_lines.append(
            f"{i}. `{r['id']}` | 《{r['title']}》— {r['author']}{nobel_badge} [{r['lang']}, {r['char_count']}字] 标签:{','.join(r.get('tags', []))}\n"
            f"   全文路径: `{abs_p}`"
        )
    all_lines = [
        f"- `{r['id']}`: 《{r['title']}》（{r['author']}{' · 诺奖' if r.get('nobel') else ''}，{r['char_count']}字） -> `{(corpus_dir / r['path']).resolve()}`"
        for r in full_pool
    ]

    rec_block = "\n".join(rec_lines) if rec_lines else "（当前题材库暂无预置篇目，请先从网络拉取 >=5 篇经典原著全文并用 add-exemplar 入库后阅读）"
    pool_block = "\n".join(all_lines) if all_lines else "（空）"

    body = (
        f"# 每次必读原著自学习任务（{genre_name} · 严禁跳过原著直接套口诀！）\n\n"
        "【硬性门禁】本任务已彻底关闭“静态规则卡捷径”。在进入三切口起草前，你必须：\n"
        f"1. 从下方原著全文库（共 {len(full_pool)} 篇）中挑选最契合【本次具体人物/题材气质】的 **至少 {MIN_EXEMPLARS_PER_RUN} 篇原著**（覆盖 **至少 {MIN_DISTINCT_AUTHORS_PER_RUN} 位不同作者**；若外部有更贴切的名作，也可现抓全文通过 `add-exemplar` 入库）；\n"
        "2. **真正调用 `read_file` 并行打开这 >=5 篇原著的完整原文通读**，感受真名作的开篇镜头、材料砍削比例、句子呼吸与收尾轻重；\n"
        "3. 从每篇读过的原著里**原封不动摘出一段 >=25 字的真实代表性原文（`verbatim_quote`）**作为本轮起草与盲选的“语感音叉”（`record-study` 会逐字做文件子串校验，未读硬编必被程序拦截报错！）；\n"
        "4. 跨作者抽取出专门针对**本次具体题目**的结构骨相（`task_bones`）与 **3 个本篇量身定制的互斥切口（`cuts`）**，填写 JSON 并运行 `litbar_cli.py record-study <work_dir> --study-file <json>` 解锁三切口起草。\n\n"
        f"=== 用户本次写作请求 ===\n{user_prompt}\n\n"
        f"=== 按题材气质优先推荐的原著全文候选（Top {len(recommended)}） ===\n{rec_block}\n\n"
        f"=== 本题材完整原著全文库目录（共 {len(full_pool)} 篇，可自由替换选读） ===\n{pool_block}\n\n"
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


def _char_trigrams(text: str) -> set[str]:
    cleaned = re.sub(r"[\s\W_]+", "", text or "", flags=re.UNICODE)
    if len(cleaned) < 3:
        return {cleaned} if cleaned else set()
    return {cleaned[i : i + 3] for i in range(len(cleaned) - 2)}


def _trigram_jaccard(a: str, b: str) -> float:
    ta, tb = _char_trigrams(a), _char_trigrams(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def check_cut_brief_independence(cuts: list[dict]) -> None:
    """Prevent coordinator from pasting overlapping beat-by-beat outlines or identical endings across cuts."""
    for i in range(len(cuts)):
        for j in range(i + 1, len(cuts)):
            ci, cj = cuts[i], cuts[j]
            sim = _trigram_jaccard(str(ci.get("brief", "")), str(cj.get("brief", "")))
            if sim >= 0.35:
                raise ValueError(
                    f"Anti-collision gate: cut briefs '{ci['id']}' and '{cj['id']}' overlap too heavily "
                    f"(trigram Jaccard={sim:.2f} >= 0.35). Give each cut a genuinely independent lens and DO NOT "
                    "pre-fill shared beat-by-beat outlines or identical closing anecdotes across cuts."
                )


def _last_sentence(para: str) -> str:
    parts = [s.strip() for s in re.split(r"[。！？!?]", para or "") if s.strip()]
    return parts[-1] if parts else (para or "").strip()


def detect_cross_cut_collisions(registered_cuts: dict[str, dict]) -> list[dict]:
    """Detect when supposedly independent cuts converge on near-identical opening or closing paragraphs/sentences."""
    items = list(registered_cuts.items())
    warnings: list[dict] = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            cid_a, da = items[i]
            cid_b, db = items[j]
            pa = [p.strip() for p in re.split(r"\n\s*\n", (da.get("text") or "").strip()) if p.strip() and p.strip() != "---"]
            pb = [p.strip() for p in re.split(r"\n\s*\n", (db.get("text") or "").strip()) if p.strip() and p.strip() != "---"]
            if len(pa) < 2 or len(pb) < 2:
                continue
            open_sim = _trigram_jaccard(pa[1], pb[1])
            close_para_sim = _trigram_jaccard(pa[-1], pb[-1])
            close_sent_sim = _trigram_jaccard(_last_sentence(pa[-1]), _last_sentence(pb[-1]))
            close_tail_sim = _trigram_jaccard(pa[-1][-60:], pb[-1][-60:])
            close_sim = max(close_para_sim, close_sent_sim, close_tail_sim)
            if open_sim >= 0.22:
                warnings.append({
                    "type": "opening_collision",
                    "cuts": [cid_a, cid_b],
                    "similarity": round(open_sim, 3),
                    "detail": f"Opening paragraphs of '{cid_a}' and '{cid_b}' overlap noticeably.",
                })
            if close_sim >= 0.22:
                warnings.append({
                    "type": "ending_collision",
                    "cuts": [cid_a, cid_b],
                    "similarity": round(close_sim, 3),
                    "detail": f"Closing paragraphs/sentences of '{cid_a}' and '{cid_b}' converged on the same beat/prop.",
                })
    return warnings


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


def cmd_list_corpus(args: argparse.Namespace) -> int:
    corpus_dir = Path(args.corpus_dir).resolve()
    manifest = load_manifest(corpus_dir)
    items = manifest.get("exemplars", [])
    if args.genre:
        items = [r for r in items if r["genre"] == args.genre]
    if args.check_minimums:
        counts = manifest.get("counts_by_genre", {})
        for req_g in ("profile", "fiction", "creative"):
            cnt = counts.get(req_g, 0)
            if cnt < MIN_CORPUS_PER_GENRE:
                raise ValueError(f"Genre '{req_g}' has only {cnt} originals (< required {MIN_CORPUS_PER_GENRE})")
            # Verify every file exists on disk
        for r in manifest.get("exemplars", []):
            fp = corpus_dir / r["path"]
            if not fp.exists() or count_non_ws(fp.read_text(encoding="utf-8")) < 140:
                raise ValueError(f"Missing or truncated corpus file: {fp}")
    print(
        json.dumps(
            {
                "corpus_dir": str(corpus_dir),
                "min_read_per_run": MIN_EXEMPLARS_PER_RUN,
                "counts_by_genre": manifest.get("counts_by_genre", {}),
                "total_exemplars": manifest.get("total_exemplars", 0),
                "matching_count": len(items),
                "exemplars": items if args.verbose else [
                    {"id": r["id"], "genre": r["genre"], "title": r["title"], "author": r["author"], "chars": r["char_count"], "tags": r.get("tags", [])}
                    for r in items
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_add_exemplar(args: argparse.Namespace) -> int:
    corpus_dir = Path(args.corpus_dir).resolve()
    manifest = load_manifest(corpus_dir)
    raw_txt = Path(args.file).read_text(encoding="utf-8").strip()
    if count_non_ws(raw_txt) < 140:
        raise ValueError("Exemplar text is too short (< 140 chars); must be genuine full-text original, not a snippet.")
    if not re.match(r"^[a-z][a-z0-9_]{1,48}$", args.id):
        raise ValueError(f"Invalid exemplar id '{args.id}'")

    rel_path = f"{args.genre}/{args.id}.txt"
    dest = corpus_dir / rel_path
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not raw_txt.startswith("【篇名】"):
        header = f"【篇名】{args.title}\n【作者】{args.author}\n【来源】{args.source_url or 'local'}\n\n"
        full_content = header + raw_txt + "\n"
    else:
        full_content = raw_txt + "\n"
    dest.write_text(full_content, encoding="utf-8")

    tags = [t.strip() for t in (args.tags or "").split(",") if t.strip()]
    rec = {
        "id": args.id,
        "genre": args.genre,
        "title": args.title,
        "author": args.author,
        "lang": args.lang,
        "tags": tags,
        "char_count": count_non_ws(full_content),
        "sha256": sha256_text(full_content),
        "path": rel_path,
        "source_url": args.source_url or "local",
    }
    existing = [r for r in manifest.get("exemplars", []) if r["id"] != args.id]
    existing.append(rec)
    updated = save_manifest(corpus_dir, existing)
    print(json.dumps({"status": "exemplar-added", "exemplar": rec, "counts_by_genre": updated["counts_by_genre"]}, ensure_ascii=False, indent=2))
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    corpus_dir = Path(args.corpus_dir).resolve()
    manifest = load_manifest(corpus_dir)

    prompt_text = Path(args.prompt_file).read_text(encoding="utf-8").strip()
    source_text = Path(args.source_file).read_text(encoding="utf-8").strip() if args.source_file else None

    track, genre_id, genre_name = detect_track_and_genre(
        prompt_text,
        bool(source_text),
        requested_track=args.track,
        requested_genre=args.genre,
    )

    state = {
        "version": 3,
        "track": track,
        "genre_id": genre_id,
        "genre_name": genre_name,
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
        rec, full_pool = recommend_from_corpus(manifest, genre_id, prompt_text, top_k=10)
        generated = build_live_study_prompt(work_dir, corpus_dir, genre_id, genre_name, prompt_text, rec, full_pool)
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

    payload = json.loads(Path(args.study_file).read_text(encoding="utf-8"))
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
        if count_non_ws(full_text) < 140:
            raise ValueError(f"Exemplar file too short to be a genuine full-text work: {fpath}")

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


def cmd_scan(args: argparse.Namespace) -> int:
    text = Path(args.file).read_text(encoding="utf-8")
    print(json.dumps(scan_text(text), ensure_ascii=False, indent=2))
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

    # 1) Ordinary Reader Panel (3 seats, 3x3 cyclic Latin Square, ZERO literary tuning-fork / rule priors!)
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

    # 2) Professional Editor Panel (3 differentiated editorial seats, 3x3 cyclic Latin Square, WITH tuning forks & craft rules)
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


def cmd_tally_vote(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    state = load_state(work_dir)
    if args.human_choice:
        if args.human_choice not in state["cuts"]:
            raise ValueError(f"Cut '{args.human_choice}' not registered")
        win_ck = args.human_choice
        tally = {"winning_cut": win_ck, "consensus": "human_selected"}
    else:
        if not args.votes:
            raise ValueError("Provide --votes JSON file or --human-choice")
        raw_votes = json.loads(Path(args.votes).read_text(encoding="utf-8"))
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
    # Use editor_2 (reality/fact-check editor) + editor_3 (anti-AI prose editor) responsibilities for thorough callback check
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
                f"- [上一轮（第{round_num-1}轮）原班编辑未销项清单]: "
                + "；".join(last_cb["editor"]["remaining_issues"])
            )
        if last_cb.get("reader", {}).get("remaining_issues"):
            prior_reader_notes.append(
                f"- [上一轮（第{round_num-1}轮）原班读者未销项清单]: "
                + "；".join(last_cb["reader"]["remaining_issues"])
            )

    ed_history_block = "\n".join(prior_editor_notes) if prior_editor_notes else "（请对照生活常识、时空账目与去 AI 匠气要求逐项核查）"
    rd_history_block = "\n".join(prior_reader_notes) if prior_reader_notes else "（请凭普通读者的真实直觉核查顺畅度与生活感染力）"

    cb_ed_body = (
        f"# 原班专业编辑回访销项复核（{gname} · 第 {round_num}/{max_revs} 轮修改复核 · {e_fact['role']}）\n\n"
        f"【你的编辑席位职责】{e_fact['focus']}\n\n"
        "【严禁客套顺坡下驴（反讨好铁律）】你正在对修改后的稿件做**错题销项验收**。请对照下方「此前原班编辑指出的问题记录」，逐字检查最新修改稿：\n"
        "1. 此前指出的所有具体问题（包括地理交通换乘、家电/器物前后穿帮、时间线算术、消费常识、空间人物关系、网文套话与结尾空镜等）是否**每一条都真正修干净了**？\n"
        "2. 修改处有没有改出新的逻辑漏洞、常识错误或语句断茬？\n"
        "只要仍有 **任何 1 处** 未修净的硬伤或新引入的破绽，必须将 `approved` 设为 `false`，并在 `remaining_issues` 中精确列出残余问题原句与改法提示；只有全部销项无误才可设为 `true`。\n"
        '返回 JSON：`{"approved": true | false, "remaining_issues": ["..."], "comment": "..."}`。\n\n'
        f"=== 此前原班编辑指出的问题记录 ===\n{ed_history_block}\n\n"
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

    verdict = json.loads(Path(args.verdict_file).read_text(encoding="utf-8"))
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


def _decode_pair(guard_votes: dict, fwd_key: str, rev_key: str) -> tuple[str, str, int, int]:
    fwd_raw = guard_votes.get(fwd_key, {}).get("winner")
    rev_raw = guard_votes.get(rev_key, {}).get("winner")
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
        if not state.get("v2") or not args.guard_votes:
            raise ValueError("Provide --guard-votes after prepare-guard, or pass --keep-v1 for zero-defect early exit.")
        gvotes = json.loads(Path(args.guard_votes).read_text(encoding="utf-8"))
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


def split_long_paragraph_if_needed(para: str, threshold: int = 185) -> list[str]:
    if count_non_ws(para) <= threshold or "\n" in para:
        return [para]
    sents = [s.strip() for s in re.findall(r"[^。！？!?]+(?:[。！？!?][”’\"']?|$)", para) if s.strip()]
    if len(sents) < 3:
        return [para]
    mid = len(sents) // 2
    left = "".join(sents[:mid]).strip()
    right = "".join(sents[mid:]).strip()
    return [left, right] if (left and right) else [para]


PRESET_KEYS = ("weread", "classic", "duku", "modern", "vertical", "spread")
CN_ACT_NUMS = ("一", "二", "三", "四", "五", "六", "七", "八", "九", "十")


def _render_manuscript_blocks(
    body_blocks: list[str],
    auto_split_walls: bool = True,
    scene_breaks: set[int] | None = None,
    act_notes: dict[int, tuple[str, str]] | None = None,
) -> str:
    rendered_blocks: list[str] = []
    sb_set = scene_breaks or set()
    notes_map = act_notes or {}
    has_multi_acts = bool(sb_set) or bool(notes_map) or any(
        re.match(r"^(\*\s*){3,}$|^(-+\s*)$", b) for b in body_blocks
    )
    act_seq = 1
    need_act_open = True

    def emit_act_marker(act_idx: int, block_idx: int, is_first: bool) -> None:
        cn = CN_ACT_NUMS[act_idx - 1] if act_idx <= len(CN_ACT_NUMS) else str(act_idx)
        note_pair = notes_map.get(block_idx)
        if note_pair:
            m_title, m_sub = note_pair
        elif has_multi_acts:
            m_title, m_sub = f"第{cn}幕", ""
        else:
            m_title, m_sub = "正文", ""
        toc_title = "正文开篇" if (not has_multi_acts and is_first) else (f"{m_title} · {m_sub}" if m_sub else m_title)
        dots_html = "" if is_first else '<div class="scene-break" role="separator" aria-label="场景转换">· · ·</div>'
        if has_multi_acts:
            sub_small = f"<small>{html.escape(m_sub)}</small>" if m_sub else ""
            margin_html = f'<div class="margin-tag sans" aria-hidden="true">{html.escape(m_title)}{sub_small}</div>'
            mod_html = f'<div class="mod-act sans" aria-hidden="true">{act_idx:02d} · {html.escape(m_title)}</div>'
        else:
            margin_html = ""
            mod_html = ""
        cls = "act-marker act-first" if is_first else "act-marker"
        rendered_blocks.append(
            f'<div class="{cls}" data-act="{act_idx}" '
            f'data-act-head="{html.escape(m_title)}" '
            f'data-toc-label="{html.escape(toc_title)}">'
            f"{dots_html}{margin_html}{mod_html}</div>"
        )

    non_sep_blocks = [b for b in body_blocks if not re.match(r"^(\*\s*){3,}$|^(-+\s*)$", b)]
    multi_line_cnt = sum(
        1 for b in non_sep_blocks if len([ln for ln in b.splitlines() if ln.strip()]) >= 2
    )
    is_verse_work = multi_line_cnt >= 5 and multi_line_cnt >= len(non_sep_blocks) * 0.5

    for idx, blk in enumerate(body_blocks):
        if idx > 0 and idx in sb_set and not need_act_open:
            act_seq += 1
            emit_act_marker(act_seq, idx, is_first=False)
            need_act_open = True

        if re.match(r"^(\*\s*){3,}$|^(-+\s*)$", blk):
            if rendered_blocks and not need_act_open:
                act_seq += 1
                emit_act_marker(act_seq, idx, is_first=False)
                need_act_open = True
            continue

        if idx == 0 and need_act_open:
            emit_act_marker(1, 0, is_first=True)

        has_explicit_lines = len([ln for ln in blk.splitlines() if ln.strip()]) >= 2
        sub_paras = (
            [blk]
            if (is_verse_work or has_explicit_lines or not auto_split_walls)
            else split_long_paragraph_if_needed(blk)
        )
        for sp in sub_paras:
            lines = [html.escape(ln.strip()) for ln in sp.splitlines() if ln.strip()]
            if is_verse_work:
                if need_act_open and len(lines) == 1 and count_non_ws(sp) <= 24:
                    rendered_blocks.append(f'<div class="verse-head sans">{lines[0]}</div>')
                    need_act_open = False
                else:
                    v_lines = "".join(f'<p class="verse-line">{ln}</p>' for ln in lines)
                    rendered_blocks.append(f'<div class="verse-stanza">{v_lines}</div>')
                    need_act_open = False
            elif len(lines) >= 2:
                joined = "<br />".join(lines)
                rendered_blocks.append(f'<blockquote class="poem poem-font">{joined}</blockquote>')
                need_act_open = False
            else:
                p_classes: list[str] = []
                if need_act_open:
                    p_classes.append("act-start")
                if count_non_ws(sp) <= 45 and (
                    sp.startswith(("“", '"', "「", "『"))
                    or ("：“" in sp and sp.endswith(("”", '"', "」", "』")))
                ):
                    p_classes.append("short-dialogue")
                cls_attr = f' class="{" ".join(p_classes)}"' if p_classes else ""
                need_act_open = False
                rendered_blocks.append(f"<p{cls_attr}>{html.escape(sp)}</p>")

    return "\n            ".join(rendered_blocks)


_PUBLICATION_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>__PAGE_TITLE__</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Noto+Serif+SC:wght@400;500;600&display=swap" rel="stylesheet" media="print" onload="this.media='all'" />
  <noscript><link href="https://fonts.googleapis.com/css2?family=Noto+Serif+SC:wght@400;500;600&display=swap" rel="stylesheet" /></noscript>
  <style>
    /* WeRead 4 Signature Eye-Care Book Paper Palettes + Per-Preset Authentic Stock Overrides */
    #reader-root[data-paper="stone"] {
      --bg: #e2dfd7; --paper: #f7f6f2; --paper-edge: #ebe8e0; --card: #efede7;
      --ink: #2b2a28; --title: #171715; --muted: #868279;
      --line: #e3e0d7; --accent: #4d6453; --active: #e6e3da;
      --dock-bg: rgba(247, 246, 242, 0.92); --dock-border: #d8d4ca;
      --spine-mid: rgba(24, 20, 14, 0.095); --spine-soft: rgba(24, 20, 14, 0.03); --spine-hi: rgba(255, 255, 255, 0.42);
    }
    #reader-root[data-preset="duku"][data-paper="stone"] {
      --bg: #e2dacb; --paper: #f4efe4; --paper-edge: #e8dfd0; --card: #ebe3d3;
      --ink: #2f2a24; --title: #1d1915; --muted: #7d7264;
      --line: #dcd2c0; --accent: #8a6440; --active: #e2d8c6;
      --dock-bg: rgba(244, 239, 228, 0.92); --dock-border: #cfc4b0;
    }
    #reader-root[data-preset="modern"][data-paper="stone"] {
      --bg: #e6e8ea; --paper: #f9f9f8; --paper-edge: #eceeef; --card: #f0f1f2;
      --ink: #242628; --title: #111315; --muted: #72767b;
      --line: #e1e3e6; --accent: #2c587c; --active: #e5e8eb;
      --dock-bg: rgba(249, 249, 248, 0.92); --dock-border: #d5d8dc;
    }
    #reader-root[data-preset="vertical"][data-paper="stone"] {
      --bg: #dfd7c6; --paper: #f3ede0; --paper-edge: #e6decb; --card: #eae1cf;
      --ink: #2b251f; --title: #191511; --muted: #7b7062;
      --line: #d9ceb9; --accent: #9b3d30; --active: #e1d7c3;
      --dock-bg: rgba(243, 237, 224, 0.92); --dock-border: #cec2ab;
    }
    #reader-root[data-paper="warm"] {
      --bg: #dcd2c0; --paper: #f2eadb; --paper-edge: #e6dcc9; --card: #eae0ce;
      --ink: #332e28; --title: #1f1b17; --muted: #857b6d;
      --line: #dfd5c3; --accent: #7b5d3e; --active: #e3d8c5;
      --dock-bg: rgba(242, 234, 219, 0.92); --dock-border: #cfc4b0;
      --spine-mid: rgba(34, 24, 12, 0.11); --spine-soft: rgba(34, 24, 12, 0.035); --spine-hi: rgba(255, 252, 245, 0.36);
    }
    #reader-root[data-paper="green"] {
      --bg: #cedbcf; --paper: #e4ede2; --paper-edge: #d7e3d5; --card: #dbe6d9;
      --ink: #263128; --title: #162018; --muted: #6c7c6f;
      --line: #cfe0cd; --accent: #3d6647; --active: #d3e1d1;
      --dock-bg: rgba(228, 237, 226, 0.92); --dock-border: #bfd0bd;
      --spine-mid: rgba(16, 30, 18, 0.095); --spine-soft: rgba(16, 30, 18, 0.03); --spine-hi: rgba(255, 255, 255, 0.34);
    }
    #reader-root[data-paper="night"] {
      --bg: #121316; --paper: #1e1e21; --paper-edge: #18191c; --card: #26272b;
      --ink: #b9bbc2; --title: #dfe1e7; --muted: #787a84;
      --line: #2d2e34; --accent: #86a38c; --active: #2e3037;
      --dock-bg: rgba(32, 33, 37, 0.94); --dock-border: #34363d;
      --spine-mid: rgba(0, 0, 0, 0.52); --spine-soft: rgba(0, 0, 0, 0.2); --spine-hi: rgba(255, 255, 255, 0.035);
    }

    * { box-sizing: border-box; }
    html, body { margin: 0; padding: 0; text-rendering: optimizeLegibility; }
    body.paged-lock { overflow: hidden; height: 100vh; }
    .sans { font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif; -webkit-font-smoothing: antialiased; }
    .serif { font-family: "Source Han Serif SC", "Noto Serif CJK SC", "Noto Serif SC", "STZhongsong", "Songti SC", "SimSun", Georgia, serif; -webkit-font-smoothing: auto; }
    .kaiti { font-family: "Kaiti SC", "STKaiti", "BiauKai", "Source Han Serif SC", "Songti SC", serif; -webkit-font-smoothing: auto; }
    .poem-font { font-family: "Kaiti SC", "STKaiti", "Source Han Serif SC", "Noto Serif SC", "Songti SC", serif; -webkit-font-smoothing: auto; }

    /* Optional Top Proofing Studio Bar (--showcase Mode Only; Hidden by Default) */
    .studio-bar {
      position: sticky; top: 0; z-index: 62; width: 100%;
      background: #201f1d; color: #ddd8ce; border-bottom: 1px solid #35332f;
      padding: 8px 16px 7px; flex-shrink: 0;
    }
    .studio-bar.hidden { display: none; }
    .studio-inner { max-width: 1040px; margin: 0 auto; }
    .preset-tabs { display: flex; flex-wrap: wrap; gap: 5px; }
    button.preset-tab {
      font-family: inherit; font-size: 12px; line-height: 1.35;
      padding: 4px 10px; border-radius: 4px;
      border: 1px solid #3b3934; background: #2a2825; color: #b7b1a6;
      cursor: pointer; transition: all 0.15s ease;
    }
    button.preset-tab:hover { color: #f2eee6; border-color: #57534b; }
    button.preset-tab.active {
      background: #ebe4d6; color: #1b1916; border-color: #ebe4d6; font-weight: 600;
    }
    .studio-spec {
      margin-top: 5px; font-size: 11.5px; color: #9f998e; line-height: 1.45;
    }

    #reader-root {
      --fs: __INITIAL_FS__;
      --lh: __INITIAL_LH__;
      width: 100%; min-height: 100vh; background: var(--bg); color: var(--ink);
      transition: background 0.24s ease, color 0.24s ease;
      display: flex; flex-direction: column;
    }
    #reader-root.is-paged,
    #reader-root.is-vertical {
      height: 100vh; overflow: hidden;
    }

    /* Hairline Reading Progress Bar */
    .prog-wrap { position: fixed; top: 0; left: 0; right: 0; z-index: 55; height: 2px; background: transparent; pointer-events: none; }
    .studio-bar:not(.hidden) + .prog-wrap { position: relative; flex-shrink: 0; }
    #progress-bar { height: 100%; width: 0; background: var(--accent); opacity: 0.68; transition: width 0.16s ease-out; }

    /* Desk Canvas: Holds Open Book + Side Floating WeRead Dock (Zero Overlap!) */
    .desk-wrap {
      flex: 1; min-height: 0; width: 100%; max-width: 1120px; margin: 0 auto;
      padding: 18px 18px 20px;
      display: flex; align-items: center; justify-content: center; gap: 14px;
    }
    #reader-root:not(.is-paged):not(.is-vertical) .desk-wrap {
      align-items: flex-start; padding: 28px 18px 56px;
    }

    /* ==========================================================================
       OPEN-BOOK HARDCOVER SHEET & 5 PUBLICATION PRESET SHEETS
       ========================================================================== */
    .book-sheet {
      flex: 1; min-width: 0; max-width: 980px; background: var(--paper);
      border: 1px solid var(--line); border-radius: 6px; position: relative;
      transition: background 0.24s ease, border-color 0.24s ease, box-shadow 0.24s ease;
    }
    #reader-root:not(.is-paged):not(.is-vertical) .book-sheet {
      max-width: 740px; padding: 34px 68px 76px;
      box-shadow: 0 2px 6px rgba(18, 15, 10, 0.04), 0 20px 48px -20px rgba(18, 15, 10, 0.12);
    }
    #reader-root[data-preset="classic"]:not(.is-paged) .book-sheet {
      max-width: 750px; border-radius: 3px;
    }
    #reader-root[data-preset="duku"]:not(.is-paged) .book-sheet {
      max-width: 840px; padding: 34px 64px 80px; border-radius: 4px;
    }
    #reader-root[data-preset="modern"] .book-sheet {
      border-radius: 0;
    }
    #reader-root[data-preset="modern"]:not(.is-paged) .book-sheet {
      max-width: 720px; padding: 30px 58px 72px;
    }
    #reader-root.is-paged .book-sheet {
      height: 100%; max-height: 820px; min-height: 460px;
      padding: 18px 52px 16px;
      display: flex; flex-direction: column; justify-content: space-between;
      /* Stacked multi-leaf physical book edge effect */
      box-shadow:
        -3px 0 0 -1px var(--paper-edge), -4px 0 0 -1px var(--line),
        -6px 0 0 -2px var(--paper-edge), -7px 0 0 -2px var(--line),
        3px 0 0 -1px var(--paper-edge), 4px 0 0 -1px var(--line),
        6px 0 0 -2px var(--paper-edge), 7px 0 0 -2px var(--line),
        0 22px 52px -18px rgba(15, 12, 8, 0.2);
    }
    #reader-root.is-paged[data-spread-cols="1"] .book-sheet {
      max-width: 680px; padding: 20px 56px 18px;
    }
    #reader-root.is-vertical .book-sheet {
      height: 100%; max-height: 820px; min-height: 460px; max-width: 980px;
      padding: 20px 38px 16px; border-radius: 4px;
      display: flex; flex-direction: column; justify-content: space-between;
      box-shadow: 0 20px 48px -18px rgba(18, 15, 10, 0.16);
    }

    /* Central Book Spine Crease & Subtle 3D Page Curvature (2-Column Spread Only) */
    .spine-overlay { display: none; }
    #reader-root.is-paged[data-spread-cols="2"] .spine-overlay {
      display: block; pointer-events: none;
      position: absolute; top: 0; bottom: 0; left: 50%; width: 64px;
      transform: translateX(-50%); z-index: 16;
      background: linear-gradient(90deg,
        rgba(0,0,0,0) 0%,
        var(--spine-soft) 32%,
        var(--spine-mid) 49.5%,
        var(--spine-hi) 51%,
        var(--spine-soft) 68%,
        rgba(0,0,0,0) 100%);
    }
    #reader-root.is-paged[data-spread-cols="2"] .spine-overlay::after {
      content: ""; position: absolute; top: 0; bottom: 0; left: 50%; width: 1px;
      background: var(--line); opacity: 0.85;
    }

    /* Outer Margin Tactile Page-Turn Paddles (Subtle Always-Visible Ear Buttons, Never Cover Text!) */
    .margin-zone { display: none; }
    #reader-root.is-paged .margin-zone {
      display: flex; align-items: center; justify-content: center;
      position: absolute; top: 50%; transform: translateY(-50%);
      width: 34px; height: 72px; border-radius: 17px; z-index: 24;
      border: 1px solid transparent; background: transparent;
      cursor: pointer; user-select: none; color: var(--muted);
      font-size: 18px; opacity: 0.34;
      transition: opacity 0.2s ease, background 0.2s ease, border-color 0.2s ease, color 0.2s ease;
    }
    #reader-root.is-paged .margin-zone:hover {
      opacity: 0.92; color: var(--title); background: var(--card); border-color: var(--line);
    }
    #reader-root.is-paged .margin-zone.disabled { pointer-events: none; opacity: 0 !important; }
    .margin-prev { left: 7px; }
    .margin-next { right: 7px; }

    /* ==========================================================================
       TRUE SYMMETRIC RUNNING HEADERS & VISIBLE FOOTER NAV BARS (书眉与地脚页码翻页栏)
       ========================================================================== */
    .book-head {
      display: grid; grid-template-columns: 1fr 68px 1fr; align-items: center;
      min-height: 24px; font-size: 12px; color: var(--muted);
      letter-spacing: 0.06em; flex-shrink: 0; user-select: none; z-index: 18;
    }
    #reader-root:not(.is-paged) .book-head,
    #reader-root.is-paged[data-spread-cols="1"] .book-head {
      display: flex; justify-content: space-between;
    }
    .head-left {
      text-align: left; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
      opacity: 0; transition: opacity 0.2s ease;
    }
    .head-left.visible { opacity: 0.72; }
    .head-gutter { pointer-events: none; }
    #reader-root:not(.is-paged) .head-gutter,
    #reader-root.is-paged[data-spread-cols="1"] .head-gutter { display: none; }
    .head-right {
      text-align: right; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
      opacity: 0.68; font-size: 11.5px;
    }

    .book-foot, .vertical-foot {
      display: none; align-items: center;
      min-height: 34px; padding-top: 8px; border-top: 1px solid var(--line);
      font-size: 12px; color: var(--muted);
      letter-spacing: 0.04em; flex-shrink: 0; user-select: none; z-index: 22;
    }
    .book-foot { grid-template-columns: 1fr 68px 1fr; }
    #reader-root.is-paged .book-foot { display: grid; }
    #reader-root.is-paged[data-spread-cols="1"] .book-foot {
      display: flex; justify-content: space-between; gap: 12px;
    }
    #reader-root.is-vertical .vertical-foot {
      display: flex; justify-content: space-between; gap: 12px;
    }
    .foot-side {
      display: flex; align-items: center; justify-content: space-between; gap: 10px; min-width: 0;
    }
    #reader-root.is-paged[data-spread-cols="1"] .foot-side-left { flex: 0 0 auto; }
    #reader-root.is-paged[data-spread-cols="1"] .foot-side-right { flex: 1; justify-content: space-between; }
    #reader-root.is-paged[data-spread-cols="1"] .folio-left { display: none; }
    #reader-root.is-paged[data-spread-cols="1"] .folio-right { margin: 0 auto; }
    .folio-gutter { pointer-events: none; }
    #reader-root.is-paged[data-spread-cols="1"] .folio-gutter { display: none; }

    .folio-left, .folio-right {
      font-size: 12px; color: var(--muted); opacity: 0.86;
      font-variant-numeric: tabular-nums; white-space: nowrap;
    }
    button.foot-page-btn {
      font-family: inherit; font-size: 12px; font-weight: 500;
      padding: 4px 12px; border-radius: 14px;
      border: 1px solid var(--line); background: var(--card); color: var(--ink);
      cursor: pointer; display: inline-flex; align-items: center; gap: 4px;
      white-space: nowrap;
      transition: background 0.16s ease, color 0.16s ease, border-color 0.16s ease, opacity 0.16s ease;
    }
    button.foot-page-btn:hover:not(:disabled) {
      background: var(--active); color: var(--title); border-color: var(--muted);
    }
    button.foot-page-btn:disabled {
      opacity: 0.32; cursor: default; background: transparent;
    }

    /* ==========================================================================
       BASELINE-SNAPPED READING STAGE, GENTLE 3D SPINE FLIP & 5 PRESET GRIDS
       ========================================================================== */
    .stage-center {
      flex: 1; min-height: 0; width: 100%;
      display: flex; align-items: center; justify-content: center;
    }
    #reader-root:not(.is-paged):not(.is-vertical) .stage-center { display: block; }

    .reading-viewport {
      width: 100%; max-width: 31em; margin: 0 auto; position: relative;
      font-size: var(--fs);
    }
    #reader-root[data-preset="duku"]:not(.is-paged) .reading-viewport { max-width: 660px; }
    #reader-root[data-preset="modern"]:not(.is-paged) .reading-viewport { max-width: 32em; }
    @media (min-width: 740px) {
      #reader-root[data-preset="duku"]:not(.is-paged) .edition-pane {
        padding-left: 148px; position: relative;
      }
    }
    #reader-root.is-paged .reading-viewport {
      max-width: 100%; overflow: visible;
    }
    #reader-root.is-paged[data-spread-cols="1"] .reading-viewport {
      max-width: 32em;
    }
    .flow-clip { width: 100%; height: 100%; }
    #reader-root.is-paged .flow-clip { overflow: hidden; position: relative; }

    #reader-root.is-paged .reading-flow {
      width: var(--stage-w, 100%);
      height: var(--stage-h, 100%);
      column-width: var(--col-w, 380px);
      column-gap: var(--col-gap, 68px);
      column-fill: auto;
      will-change: transform;
    }

    /* Preset 5: Taiwan Vertical Right-to-Left Literary Paperback (洪范古典直排) */
    #reader-root.is-vertical .reading-viewport {
      max-width: 100%; width: 100%; height: 100%;
      margin: 6px 0;
      overflow-x: auto; overflow-y: hidden;
      writing-mode: vertical-rl; text-orientation: mixed;
      scrollbar-width: thin;
    }
    #reader-root.is-vertical .flow-clip { width: auto; height: 100%; overflow: visible; }
    #reader-root.is-vertical .reading-flow { height: 100%; padding: 8px 16px 8px 28px; }

    /* Smooth 3D Physical Book-Leaf Turn Overlay */
    .flip-stage {
      position: absolute; inset: 0; pointer-events: none; z-index: 20;
      perspective: 2600px; overflow: visible;
    }
    .flip-base-cover {
      position: absolute; top: 0; bottom: 0; overflow: hidden;
      background: var(--paper); z-index: 1;
    }
    .flip-under-shadow {
      position: absolute; top: 0; bottom: 0; pointer-events: none; z-index: 2;
      transition: opacity 0.54s cubic-bezier(0.30, 0.06, 0.18, 1);
    }
    .flip-spine-crease {
      position: absolute; top: 0; bottom: 0; left: 50%; width: 64px;
      transform: translateX(-50%); pointer-events: none; z-index: 3;
      background: linear-gradient(90deg,
        rgba(0,0,0,0) 0%,
        var(--spine-soft) 32%,
        var(--spine-mid) 49.5%,
        var(--spine-hi) 51%,
        var(--spine-soft) 68%,
        rgba(0,0,0,0) 100%);
    }
    .flip-spine-crease::after {
      content: ""; position: absolute; top: 0; bottom: 0; left: 50%; width: 1px;
      background: var(--line); opacity: 0.85;
    }
    .flip-leaf {
      position: absolute; top: 0; bottom: 0; z-index: 4;
      transform-style: preserve-3d;
      will-change: transform;
      transition: transform 0.54s cubic-bezier(0.30, 0.06, 0.18, 1), opacity 0.46s ease;
    }
    .leaf-face {
      position: absolute; inset: 0; overflow: hidden;
      background: var(--paper);
      backface-visibility: hidden; -webkit-backface-visibility: hidden;
    }
    .leaf-back {
      transform: rotateY(180deg);
    }
    .leaf-edge-shadow {
      position: absolute; inset: 0; pointer-events: none; z-index: 3;
      transition: opacity 0.54s cubic-bezier(0.30, 0.06, 0.18, 1);
    }
    .reading-flow-clone {
      width: var(--stage-w, 100%);
      height: var(--stage-h, 100%);
      column-width: var(--col-w, 380px);
      column-gap: var(--col-gap, 68px);
      column-fill: auto;
    }

    .edition-pane.hidden { display: none; }
    .edition-pane.stacked-sep {
      margin-top: calc(3 * var(--lh)); padding-top: var(--lh); border-top: 1px solid var(--line);
    }
    #reader-root.is-paged .edition-pane.stacked-sep {
      break-before: column; margin-top: 0; padding-top: 0; border-top: none;
    }
    #reader-root.is-vertical .edition-pane.stacked-sep {
      margin-top: 0; padding-top: 0; border-top: none;
      margin-right: 3.2em; padding-right: 1.6em; border-right: 1px solid var(--line);
    }

    /* Title Page Sinkage — Snapped to Exact 7 * var(--lh) Rows in Paged Mode, Customized per Preset */
    .title-page {
      padding: 58px 0 44px; text-align: center; break-inside: avoid; break-after: avoid;
    }
    #reader-root.is-paged .title-page {
      height: calc(7 * var(--lh)); padding: var(--lh) 0 0;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
    }
    .genre-stamp, .vertical-seal { display: none; }
    .edition-kicker {
      font-size: 11px; color: var(--muted); letter-spacing: 0.16em;
      padding-left: 0.16em; margin-bottom: 10px; line-height: 1.4;
    }
    h1.book-title {
      color: var(--title); font-size: 1.68em; line-height: 1.35;
      margin: 0; font-weight: 600; letter-spacing: 0.18em; padding-left: 0.18em;
    }
    h1.book-title.long-title { letter-spacing: 0.05em; padding-left: 0.05em; font-size: 1.48em; }
    .book-subtitle {
      font-size: 0.84em; line-height: 1.7; color: var(--muted);
      margin: 10px auto 0; max-width: 24em;
    }
    .title-meta-whisper {
      font-size: 11.5px; color: var(--muted); opacity: 0.68;
      letter-spacing: 0.14em; padding-left: 0.14em; margin-top: 14px; line-height: 1;
    }
    .title-rule {
      width: 24px; height: 1px; background: var(--accent);
      opacity: 0.45; margin: 14px auto 0;
    }

    /* Duku Title Page: Flush-left modernist sinkage + heavy short top rule */
    #reader-root[data-preset="duku"]:not(.is-paged) .title-page {
      text-align: left; padding: 44px 0 38px;
    }
    #reader-root[data-preset="duku"]:not(.is-paged) .title-page::before {
      content: ""; display: block; width: 34px; height: 2.5px;
      background: var(--title); margin-bottom: 18px; opacity: 0.82;
    }
    #reader-root[data-preset="duku"]:not(.is-paged) h1.book-title {
      padding-left: 0; letter-spacing: 0.1em; font-size: 1.8em;
    }
    #reader-root[data-preset="duku"]:not(.is-paged) .book-subtitle { margin-left: 0; }
    #reader-root[data-preset="duku"]:not(.is-paged) .title-meta-whisper { padding-left: 0; }
    #reader-root[data-preset="duku"]:not(.is-paged) .title-rule { display: none; }

    /* Modern Magazine Title Page: Sans masthead + full bottom border */
    #reader-root[data-preset="modern"]:not(.is-paged) .title-page {
      text-align: left; padding: 30px 0 24px; margin-bottom: 26px;
      border-bottom: 1.5px solid var(--title);
    }
    #reader-root[data-preset="modern"]:not(.is-paged) .genre-stamp {
      display: block; font-size: 11px; letter-spacing: 0.18em;
      color: var(--accent); font-weight: 600; margin-bottom: 10px;
    }
    #reader-root[data-preset="modern"] h1.book-title {
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", sans-serif;
      padding-left: 0; letter-spacing: 0.01em; font-size: 1.84em; font-weight: 600;
    }
    #reader-root[data-preset="modern"]:not(.is-paged) .book-subtitle { margin-left: 0; }
    #reader-root[data-preset="modern"]:not(.is-paged) .title-meta-whisper { padding-left: 0; }
    #reader-root[data-preset="modern"]:not(.is-paged) .title-rule { display: none; }

    /* Taiwan Vertical Title Page: Right-side vertical sinkage + Cinnabar Red Seal */
    #reader-root.is-vertical .title-page {
      display: block; height: auto; text-align: left; padding: 24px 18px 0 44px;
    }
    #reader-root.is-vertical h1.book-title {
      display: block; padding-left: 0; letter-spacing: 0.22em; font-size: 1.72em;
    }
    #reader-root.is-vertical .vertical-seal {
      display: inline-block; margin-right: 12px; margin-top: 8px;
      border: 1px solid var(--accent); color: var(--accent);
      font-size: 11px; letter-spacing: 0.18em; padding: 6px 3px 4px;
      border-radius: 1px; line-height: 1.25; opacity: 0.88;
    }
    #reader-root.is-vertical .title-meta-whisper {
      margin-top: 0; margin-right: 12px; padding-left: 0;
    }
    #reader-root.is-vertical .title-rule { display: none; }

    /* W3C clreq Book Prose + Exact Integer Baseline Registration + Per-Preset Rhythms */
    .book-prose p {
      margin: 0;
      text-indent: 2em;
      font-size: var(--fs);
      line-height: var(--lh);
      letter-spacing: 0.014em;
      text-align: justify;
      text-justify: inter-ideograph;
      line-break: strict;
      word-break: normal;
      overflow-wrap: break-word;
      text-spacing-trim: trim-start;
      text-autospace: normal;
      widows: 2;
      orphans: 2;
    }
    #reader-root[data-spacing="airy"] .book-prose p {
      margin-bottom: 0.28em;
    }
    #reader-root:not(.is-paged):not(.is-vertical) .book-prose p {
      hanging-punctuation: first allow-end;
    }
    /* Classic《收获》Single-Column Literary Rhythm */
    #reader-root[data-preset="classic"]:not(.is-paged) .book-prose p {
      line-height: 1.84;
      margin-bottom: 0.26em;
    }
    /* Duku《读库》Airy 1.98 Line-Height + Flush Act-Start + 2-Line Drop Cap */
    #reader-root[data-preset="duku"]:not(.is-paged) .book-prose p {
      line-height: 1.98;
      letter-spacing: 0.025em;
      margin-bottom: 0.38em;
    }
    #reader-root[data-preset="duku"]:not(.is-paged) .book-prose p.act-start {
      text-indent: 0;
    }
    #reader-root[data-preset="duku"]:not(.is-paged) .book-prose p.act-start::first-letter {
      float: left; font-size: 2.38em; line-height: 0.88;
      padding: 0.07em 0.14em 0.02em 0; color: var(--title); font-weight: 600;
    }
    /* Modern《单读》Flush-Left Zero-Indent + Clustered Dialogue */
    #reader-root[data-preset="modern"] .book-prose p {
      text-indent: 0;
    }
    #reader-root[data-preset="modern"]:not(.is-paged) .book-prose p {
      line-height: 1.78;
      letter-spacing: 0.01em;
      margin-bottom: 0.84em;
    }
    #reader-root[data-preset="modern"]:not(.is-paged) .book-prose p.short-dialogue {
      margin-bottom: 0.36em;
    }
    /* Taiwan Vertical《洪范》Right-to-Left Columns */
    #reader-root.is-vertical .book-prose p {
      margin: 0 0 0 0.42em;
      text-indent: 2em;
      line-height: 1.94;
      letter-spacing: 0.03em;
    }

    /* Scene Breaks & Preset Marginalia — Snapped to Exact 2 * var(--lh) Rows in Paged Mode! */
    .act-marker { position: relative; break-after: avoid; }
    .margin-tag, .mod-act { display: none; }
    .act-marker.act-first { height: 0; overflow: hidden; margin: 0; padding: 0; }
    .act-marker:not(.act-first) {
      height: calc(2 * var(--lh)); margin: 0;
      display: flex; align-items: center; justify-content: center;
      break-inside: avoid; break-after: avoid;
    }
    .scene-break {
      text-align: center; color: var(--muted); font-size: 0.86em;
      letter-spacing: 0.65em; padding-left: 0.65em;
      line-height: 1; opacity: 0.72; user-select: none;
    }
    /* Duku Left Marginalia & 2-Line Air Transition */
    #reader-root[data-preset="duku"]:not(.is-paged) .act-marker.act-first {
      height: auto; overflow: visible;
    }
    #reader-root[data-preset="duku"]:not(.is-paged) .act-marker:not(.act-first) {
      display: block; height: 2.1em;
    }
    #reader-root[data-preset="duku"]:not(.is-paged) .scene-break { display: none; }
    #reader-root[data-preset="duku"]:not(.is-paged) .margin-tag {
      display: block; font-size: 11.5px; line-height: 1.55;
      color: var(--muted); letter-spacing: 0.04em;
    }
    @media (min-width: 740px) {
      #reader-root[data-preset="duku"]:not(.is-paged) .margin-tag {
        position: absolute; left: -148px; bottom: -1.65em; width: 120px;
        text-align: right; border-top: 1px solid var(--line); padding-top: 6px;
      }
      #reader-root[data-preset="duku"]:not(.is-paged) .act-first .margin-tag {
        bottom: -1.75em;
      }
    }
    @media (max-width: 739px) {
      #reader-root[data-preset="duku"]:not(.is-paged) .margin-tag {
        margin: 1.2em 0 0.5em; padding-top: 6px; border-top: 1px solid var(--line);
        display: inline-block;
      }
    }
    #reader-root[data-preset="duku"] .margin-tag small {
      display: block; font-size: 10.5px; opacity: 0.75; margin-top: 2px;
    }
    /* Modern Magazine Geometric 01 / 02 / 03 / 04 Section Headers */
    #reader-root[data-preset="modern"]:not(.is-paged) .act-marker.act-first {
      height: auto; overflow: visible;
    }
    #reader-root[data-preset="modern"]:not(.is-paged) .act-marker:not(.act-first) {
      display: block; height: auto;
    }
    #reader-root[data-preset="modern"]:not(.is-paged) .scene-break { display: none; }
    #reader-root[data-preset="modern"]:not(.is-paged) .mod-act {
      display: flex; align-items: center; gap: 10px;
      margin: 2.1em 0 1em; font-size: 12px; font-weight: 600;
      letter-spacing: 0.14em; color: var(--accent);
    }
    #reader-root[data-preset="modern"]:not(.is-paged) .act-first .mod-act { margin-top: 0; }
    #reader-root[data-preset="modern"]:not(.is-paged) .mod-act::after {
      content: ""; width: 24px; height: 1px; background: var(--line);
    }
    /* Taiwan Vertical Scene Break */
    #reader-root.is-vertical .act-marker:not(.act-first) {
      height: auto; width: calc(2 * var(--lh));
    }
    #reader-root.is-vertical .scene-break {
      padding-left: 0; padding-top: 0.65em; letter-spacing: 0.65em;
    }

    blockquote.poem {
      margin: var(--lh) 0; padding: calc(0.5 * var(--lh)) 1.1em; background: var(--card);
      border-left: 2px solid var(--line); border-radius: 2px;
      text-indent: 0; text-align: center; letter-spacing: 0.08em;
      line-height: var(--lh); font-size: 0.95em; break-inside: avoid;
    }

    /* Full-Length Lyric / Rap / Verse Anthology Stanzas (Baseline-Registered Flush Left) */
    .verse-head {
      height: calc(2 * var(--lh)); margin: 0;
      display: flex; align-items: center;
      font-size: 0.82em; font-weight: 600; color: var(--accent);
      letter-spacing: 0.12em; user-select: none;
      break-inside: avoid; break-after: avoid;
    }
    #reader-root.is-vertical .verse-head {
      height: auto; width: calc(2 * var(--lh));
      justify-content: flex-start; letter-spacing: 0.16em;
    }
    .verse-stanza {
      margin: 0 0 var(--lh) 0; padding: 0;
      break-inside: avoid;
    }
    #reader-root.is-vertical .verse-stanza {
      margin: 0 0 0 1.35em;
    }
    .book-prose .verse-stanza p.verse-line {
      margin: 0 !important;
      text-indent: 0 !important;
      text-align: left !important;
      font-size: var(--fs);
      line-height: var(--lh);
      letter-spacing: 0.018em;
    }
    #reader-root:not(.is-paged):not(.is-vertical) .book-prose .verse-stanza p.verse-line {
      line-height: 1.9;
    }

    /* Ending Silence Ornament + Dedicated Back-Matter Colophon Leaf (封底独立版记页) */
    .end-ornament {
      height: calc(2 * var(--lh));
      display: flex; align-items: center; justify-content: center;
      color: var(--muted); font-size: 11px; opacity: 0.45;
      letter-spacing: 0.3em; padding-left: 0.3em; user-select: none;
      break-before: avoid;
    }
    #reader-root.is-vertical .end-ornament {
      height: auto; width: calc(2 * var(--lh)); padding-left: 0; padding-top: 0.3em;
    }
    .colophon-leaf {
      margin-top: var(--lh); padding-top: 20px; border-top: 1px solid var(--line);
      font-size: 12.5px; color: var(--muted); line-height: 1.8;
    }
    #reader-root.is-paged .colophon-leaf {
      break-before: column;
      margin-top: 0; padding-top: var(--lh); border-top: none;
    }
    #reader-root.is-vertical .colophon-leaf {
      margin-top: 0; padding-top: 0; border-top: none;
      margin-right: 1.6em; padding-right: 18px; border-right: 1px solid var(--line);
    }
    .colophon-head {
      font-size: 14px; color: var(--title); font-weight: 600;
      letter-spacing: 0.22em; margin: 0 0 14px; padding-bottom: 10px;
      border-bottom: 1px solid var(--line);
    }
    #reader-root.is-vertical .colophon-head {
      border-bottom: none; border-left: 1px solid var(--line);
      padding-bottom: 0; padding-left: 10px; margin: 0 0 0 14px;
    }
    .colophon-stat { font-size: 12px; color: var(--muted); margin-bottom: 10px; font-weight: 500; }
    .colophon-ed-note { margin: 0 0 12px; color: var(--muted); line-height: 1.78; text-align: justify; }
    .colophon-list { margin: 10px 0 0; padding-left: 16px; }
    #reader-root.is-vertical .colophon-list { padding-left: 0; padding-top: 16px; }
    .colophon-list li + li { margin-top: 6px; }
    #reader-root.is-vertical .colophon-list li + li { margin-top: 0; margin-left: 6px; }

    /* ==========================================================================
       WEREAD FLOATING SIDE DOCK & POPOVER DRAWERS (微信读书右侧悬浮工具坞)
       ========================================================================== */
    .weread-dock {
      width: 46px; flex-shrink: 0;
      display: flex; flex-direction: column; align-items: center; gap: 8px;
      position: relative; z-index: 45; user-select: none;
    }
    #reader-root:not(.is-paged):not(.is-vertical) .weread-dock {
      position: sticky; top: 36px;
    }
    .dock-group {
      width: 46px; background: var(--dock-bg); backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
      border: 1px solid var(--dock-border); border-radius: 23px;
      padding: 6px 4px; display: flex; flex-direction: column; align-items: center; gap: 4px;
      box-shadow: 0 6px 20px -6px rgba(15, 12, 8, 0.12);
    }
    button.dock-btn {
      width: 36px; height: 36px; border-radius: 18px; border: none;
      background: transparent; color: var(--muted); cursor: pointer;
      font-family: inherit; font-size: 11.5px; font-weight: 500; line-height: 1.15;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      padding: 0; transition: background 0.15s ease, color 0.15s ease;
    }
    button.dock-btn:hover:not(:disabled) { background: var(--card); color: var(--title); }
    button.dock-btn.active, button.dock-btn.open {
      background: var(--active); color: var(--title); font-weight: 600;
    }
    button.dock-btn:disabled { opacity: 0.28; cursor: default; }
    .dock-arrow { font-size: 16px; line-height: 1; }

    /* Popover Panels Anchored Beside the Dock */
    .dock-item-wrap { position: relative; display: flex; justify-content: center; width: 100%; }
    .popover {
      position: absolute; right: calc(100% + 14px); top: -6px; z-index: 60;
      background: var(--paper); border: 1px solid var(--dock-border); border-radius: 10px;
      box-shadow: 0 14px 38px rgba(0, 0, 0, 0.18); padding: 14px 16px;
      min-width: 264px; color: var(--ink);
    }
    .popover.hidden { display: none; }
    .pop-title {
      font-size: 12px; font-weight: 600; color: var(--title);
      letter-spacing: 0.06em; margin-bottom: 10px; padding-bottom: 8px;
      border-bottom: 1px solid var(--line);
      display: flex; justify-content: space-between; align-items: center;
    }

    /* TOC Drawer (目录 + 动态页码) */
    .toc-popover { min-width: 268px; }
    .toc-list { display: flex; flex-direction: column; gap: 3px; max-height: 320px; overflow-y: auto; }
    button.toc-row {
      width: 100%; text-align: left; font-family: inherit; font-size: 12.5px;
      padding: 8px 10px; border-radius: 6px; border: none; background: transparent;
      color: var(--ink); cursor: pointer;
      display: flex; justify-content: space-between; align-items: baseline; gap: 12px;
      transition: background 0.14s ease;
    }
    button.toc-row:hover { background: var(--card); }
    button.toc-row.current { background: var(--active); color: var(--title); font-weight: 600; }
    .toc-pg { font-size: 11px; color: var(--muted); font-variant-numeric: tabular-nums; white-space: nowrap; }

    /* Progress Scrubber Popover (进度滑块) */
    .prog-popover { min-width: 272px; top: auto; bottom: -6px; }
    .scrub-row { display: flex; align-items: center; gap: 10px; margin: 6px 0 8px; }
    input.scrub-range { flex: 1; accent-color: var(--accent); cursor: pointer; }
    .scrub-foot { display: flex; justify-content: space-between; align-items: center; font-size: 11.5px; color: var(--muted); }
    button.text-link-btn {
      font-family: inherit; font-size: 11.5px; border: none; background: transparent;
      color: var(--accent); cursor: pointer; padding: 2px 4px;
    }
    button.text-link-btn:disabled { opacity: 0.35; cursor: default; }

    /* Aa Typography, 5-Preset Switcher & Paper Panel */
    .aa-popover { min-width: 308px; }
    .aa-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 7px 0; }
    .aa-row + .aa-row { border-top: 1px solid var(--line); }
    .aa-lbl { font-size: 12px; color: var(--muted); white-space: nowrap; align-self: flex-start; padding-top: 4px; }
    .btn-group { display: inline-flex; gap: 5px; flex-wrap: wrap; justify-content: flex-end; }
    button.pill {
      font-family: inherit; font-size: 11.5px; padding: 4px 9px; border-radius: 5px;
      border: 1px solid var(--line); background: transparent; color: var(--muted); cursor: pointer;
      transition: all 0.14s ease;
    }
    button.pill:hover { color: var(--title); }
    button.pill.active { background: var(--active); color: var(--title); border-color: var(--muted); font-weight: 600; }

    /* WeRead 4 Color Swatches */
    .swatch-group { display: inline-flex; gap: 8px; align-items: center; }
    button.swatch {
      width: 26px; height: 26px; border-radius: 13px; cursor: pointer;
      border: 1.5px solid rgba(0, 0, 0, 0.14); padding: 0; position: relative;
      transition: transform 0.14s ease, box-shadow 0.14s ease;
    }
    button.swatch:hover { transform: scale(1.06); }
    button.swatch.active {
      border-color: var(--accent);
      box-shadow: 0 0 0 2px var(--paper), 0 0 0 3.5px var(--accent);
    }
    .sw-stone { background: #f7f6f2; }
    .sw-warm { background: #f2eadb; }
    .sw-green { background: #e4ede2; }
    .sw-night { background: #1e1e21; border-color: rgba(255,255,255,0.22); }

    /* Edition Switcher Popover */
    .ed-popover { min-width: 286px; padding: 10px; }
    .ed-item {
      width: 100%; text-align: left; font-family: inherit; background: transparent;
      border: 1px solid transparent; border-radius: 6px; padding: 8px 10px;
      cursor: pointer; display: block; color: var(--ink);
    }
    .ed-item + .ed-item { margin-top: 3px; }
    .ed-item:hover { background: var(--card); }
    .ed-item.active { background: var(--active); border-color: var(--line); }
    .ed-item-top { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; font-size: 12.5px; font-weight: 600; color: var(--title); }
    .ed-item-cnt { font-size: 11px; color: var(--muted); font-weight: 400; }
    .ed-item-tag { display: block; font-size: 11px; color: var(--muted); margin-top: 3px; line-height: 1.45; }

    /* Responsive Narrow Window / Mobile Layout (< 740px: Dock Moves Cleanly to Bottom Bar) */
    @media (max-width: 740px) {
      .margin-zone { display: none !important; }
      .desk-wrap {
        flex-direction: column; padding: 0; gap: 0;
      }
      #reader-root:not(.is-paged):not(.is-vertical) .desk-wrap { padding: 0 0 56px; }
      .book-sheet,
      #reader-root:not(.is-paged):not(.is-vertical) .book-sheet,
      #reader-root[data-preset="classic"]:not(.is-paged) .book-sheet,
      #reader-root[data-preset="duku"]:not(.is-paged) .book-sheet,
      #reader-root[data-preset="modern"]:not(.is-paged) .book-sheet,
      #reader-root.is-paged .book-sheet,
      #reader-root.is-paged[data-spread-cols="1"] .book-sheet,
      #reader-root.is-vertical .book-sheet {
        width: 100%; max-width: 100%; max-height: none; border-radius: 0;
        border-left: none; border-right: none; border-top: none; box-shadow: none;
        padding: 14px 22px 12px;
      }
      #reader-root:not(.is-paged):not(.is-vertical) .book-sheet { padding: 20px 22px 44px; }
      .weread-dock {
        width: 100%; flex-direction: row; justify-content: center;
        padding: 6px 10px 8px; background: var(--dock-bg);
        border-top: 1px solid var(--line);
      }
      #reader-root:not(.is-paged):not(.is-vertical) .weread-dock {
        position: fixed; bottom: 0; top: auto; left: 0; right: 0;
      }
      .dock-group {
        width: auto; flex-direction: row; border-radius: 20px; padding: 3px 6px; box-shadow: none;
      }
      .dock-item-wrap { width: auto; }
      .popover, .prog-popover {
        right: auto; left: 50%; transform: translateX(-50%);
        top: auto; bottom: calc(100% + 12px); min-width: 286px;
      }
    }
  </style>
</head>
<body class="__INITIAL_BODY_CLASS__">
  <div id="reader-root" class="__INITIAL_ROOT_CLASS__" data-paper="stone" data-preset="__DEFAULT_PRESET__" data-mode="__DEFAULT_MODE__" data-spread-cols="__INITIAL_SPREAD_COLS__" data-spacing="__INITIAL_SPACING__">
    <nav class="studio-bar sans__STUDIO_HIDDEN_CLS__" id="studio-bar" aria-label="出版物五套版式打样切换台">
      <div class="studio-inner">
        <div class="preset-tabs" role="tablist">
          <button type="button" class="preset-tab" data-preset-opt="weread" onclick="setPreset('weread')">★ 微信读书·双页对开（默认）</button>
          <button type="button" class="preset-tab" data-preset-opt="classic" onclick="setPreset('classic')">① 《收获》经典单栏</button>
          <button type="button" class="preset-tab" data-preset-opt="duku" onclick="setPreset('duku')">② 《读库》宽边眉注</button>
          <button type="button" class="preset-tab" data-preset-opt="modern" onclick="setPreset('modern')">③ 《单读》都会杂志</button>
          <button type="button" class="preset-tab" data-preset-opt="vertical" onclick="setPreset('vertical')">④ 台版洪范·古典直排</button>
        </div>
        <div class="studio-spec" id="preset-spec-text"></div>
      </div>
    </nav>
    <div class="prog-wrap"><div id="progress-bar"></div></div>

    <div class="desk-wrap">
      <main class="book-sheet" id="book-sheet">
        <div class="spine-overlay" aria-hidden="true"></div>
        <div class="margin-zone margin-prev sans" id="margin-prev" onclick="turnPage(-1)" title="上一页 (←)">‹</div>
        <div class="margin-zone margin-next sans" id="margin-next" onclick="turnPage(1)" title="下一页 (→)">›</div>

        <header class="book-head sans" id="book-head">
          <div class="head-left serif" id="head-left-title">__INITIAL_TITLE__</div>
          <div class="head-gutter" aria-hidden="true"></div>
          <div class="head-right sans" id="head-right-scene"></div>
        </header>

        <div class="stage-center" id="stage-center">
          <div class="reading-viewport" id="reading-viewport">
            <div class="flow-clip" id="flow-clip">
              <div class="reading-flow __INITIAL_FONT_CLASS__" id="reading-flow">
__PANES_HTML__
              </div>
            </div>
          </div>
        </div>

        <footer class="book-foot sans" id="book-foot" aria-label="书页页码与翻页导航">
          <div class="foot-side foot-side-left">
            <button type="button" class="foot-page-btn" id="btn-foot-prev" onclick="turnPage(-1)">‹ 上一页</button>
            <span class="folio-left serif" id="folio-left">第 1 页</span>
          </div>
          <div class="folio-gutter" aria-hidden="true"></div>
          <div class="foot-side foot-side-right">
            <span class="folio-right serif" id="folio-right">第 2 页 / 共 2 页</span>
            <button type="button" class="foot-page-btn" id="btn-foot-next" onclick="turnPage(1)">下一页 ›</button>
          </div>
        </footer>

        <footer class="vertical-foot sans" id="vertical-foot" aria-label="直排卷轴导航">
          <button type="button" class="foot-page-btn" onclick="scrollVertical(-1)">← 向左展读</button>
          <span class="folio-right serif" id="vertical-folio">直排右起 · 支持滚轮与方向键展卷</span>
          <button type="button" class="foot-page-btn" onclick="scrollVertical(1)">向右回卷 →</button>
        </footer>
      </main>

      <aside class="weread-dock sans" aria-label="阅读工具坞">
        <div class="dock-group">
          <div class="dock-item-wrap">
            <button type="button" class="dock-btn pop-trig" onclick="togglePop('toc-pop', event)" title="目录与页码跳转">目录</button>
            <div class="popover toc-popover hidden" id="toc-pop">
              <div class="pop-title"><span>目录</span><span id="toc-total-lbl" style="font-weight:400;color:var(--muted);"></span></div>
              <div class="toc-list" id="toc-list"></div>
            </div>
          </div>

__EDITION_DOCK_HTML__

          <button type="button" class="dock-btn" id="btn-col-toggle" onclick="toggleSpreadCols()" title="切换双页对开 / 单页宽幅">双栏</button>
          <button type="button" class="dock-btn" id="btn-mode-toggle" onclick="toggleScrollPaged()" title="切换仿真翻页 / 上下滚动">滚屏</button>

          <div class="dock-item-wrap">
            <button type="button" class="dock-btn pop-trig" onclick="togglePop('aa-pop', event)" title="出版范式、字体、字号与护眼纸色">Aa</button>
            <div class="popover aa-popover hidden" id="aa-pop">
              <div class="pop-title"><span>版式与纸色</span><span id="paper-name-lbl" style="font-weight:400;color:var(--muted);">羊皮白</span></div>
              <div class="aa-row">
                <span class="aa-lbl">范式</span>
                <div class="btn-group">
                  <button type="button" class="pill" data-preset-opt="weread" onclick="setPreset('weread')" title="默认：微信读书双页仿真对开 + 3D平缓翻页">微信对开</button>
                  <button type="button" class="pill" data-preset-opt="classic" onclick="setPreset('classic')" title="备选：《收获》经典纯文学单栏">收获单栏</button>
                  <button type="button" class="pill" data-preset-opt="duku" onclick="setPreset('duku')" title="备选：《读库》左宽右窄眉注精装">读库眉注</button>
                  <button type="button" class="pill" data-preset-opt="modern" onclick="setPreset('modern')" title="备选：《单读》现代都会无缩进电子刊">单读杂志</button>
                  <button type="button" class="pill" data-preset-opt="vertical" onclick="setPreset('vertical')" title="备选：台版洪范古典直排右翻">洪范直排</button>
                </div>
              </div>
              <div class="aa-row">
                <span class="aa-lbl">主题</span>
                <div class="swatch-group">
                  <button type="button" class="swatch sw-stone active" data-tone="stone" onclick="setPaper('stone')" title="羊皮白 / 原书纸"></button>
                  <button type="button" class="swatch sw-warm" data-tone="warm" onclick="setPaper('warm')" title="麦秸黄"></button>
                  <button type="button" class="swatch sw-green" data-tone="green" onclick="setPaper('green')" title="豆沙绿"></button>
                  <button type="button" class="swatch sw-night" data-tone="night" onclick="setPaper('night')" title="深邃夜"></button>
                </div>
              </div>
              <div class="aa-row">
                <span class="aa-lbl">字体</span>
                <div class="btn-group">
                  <button type="button" class="pill" data-fn="serif" onclick="setFont('serif')">书刊宋</button>
                  <button type="button" class="pill" data-fn="kaiti" onclick="setFont('kaiti')">人文楷</button>
                  <button type="button" class="pill" data-fn="sans" onclick="setFont('sans')">屏显黑</button>
                </div>
              </div>
              <div class="aa-row">
                <span class="aa-lbl">字号</span>
                <div class="btn-group">
                  <button type="button" class="pill" data-sz="small" onclick="setSizeTier('small')">小</button>
                  <button type="button" class="pill" data-sz="std" onclick="setSizeTier('std')">标准</button>
                  <button type="button" class="pill" data-sz="med" onclick="setSizeTier('med')">适中</button>
                  <button type="button" class="pill" data-sz="large" onclick="setSizeTier('large')">大</button>
                </div>
              </div>
              <div class="aa-row" id="aa-spacing-row">
                <span class="aa-lbl">排法</span>
                <div class="btn-group">
                  <button type="button" class="pill" data-sp="grid" onclick="setSpacing('grid')">印前对行</button>
                  <button type="button" class="pill" data-sp="airy" onclick="setSpacing('airy')">微距呼吸</button>
                </div>
              </div>
            </div>
          </div>

          <button type="button" class="dock-btn" id="btn-quick-night" onclick="toggleQuickNight()" title="日间 / 墨夜护眼切换">墨夜</button>
        </div>

        <div class="dock-group" id="dock-nav-group">
          <div class="dock-item-wrap">
            <button type="button" class="dock-btn pop-trig" id="btn-prog-trig" onclick="togglePop('prog-pop', event)" title="阅读进度跳页">进度</button>
            <div class="popover prog-popover hidden" id="prog-pop">
              <div class="pop-title"><span>跳转书页</span><span id="scrub-page-lbl" style="font-weight:400;color:var(--muted);">1 / 1</span></div>
              <div class="scrub-row">
                <input type="range" class="scrub-range" id="scrub-range" min="1" max="1" value="1" oninput="onScrubInput(this.value)" />
              </div>
              <div class="scrub-foot">
                <span id="scrub-pct-lbl">0%</span>
                <button type="button" class="text-link-btn" id="btn-scrub-back" onclick="restoreBeforeScrub()" disabled>回到刚才页</button>
              </div>
            </div>
          </div>
          <button type="button" class="dock-btn dock-arrow" id="btn-dock-prev" onclick="turnPage(-1)" title="上一页 (←)">‹</button>
          <button type="button" class="dock-btn dock-arrow" id="btn-dock-next" onclick="turnPage(1)" title="下一页 (→)">›</button>
        </div>
      </aside>
    </div>
  </div>
  <script>
    const EDITION_META = __EDITION_META_JSON__;
    const PAPER_NAMES = { stone: '羊皮白', warm: '麦秸黄', green: '豆沙绿', night: '深邃夜' };
    const SIZE_TIERS = {
      small: { fs: 15.5, lh: 29 },
      std:   { fs: 16.5, lh: 31 },
      med:   { fs: 18.0, lh: 34 },
      large: { fs: 19.5, lh: 37 }
    };
    const PRESET_SPECS = {
      weread: {
        mode: 'paged', preferTwoCols: true, font: 'serif', tier: 'std', spacing: 'grid',
        desc: '默认 · 微信读书双页仿真对开：印前整数基线对行 · 540ms 双面 3D 书脊平缓翻页 · 地脚对称页码翻页栏 + 外白边耳标'
      },
      classic: {
        mode: 'scroll', preferTwoCols: false, font: 'serif', tier: 'med', spacing: 'airy',
        desc: '备选① ·《收获》经典文学单栏：书刊宋 18px · 31字黄金行宽 · 首行缩进两字 + 微段距 · W3C clreq 两端对齐与标点挤压'
      },
      duku: {
        mode: 'scroll', preferTwoCols: false, font: 'serif', tier: 'med', spacing: 'airy',
        desc: '备选② ·《读库》宽边眉注精装：左宽右窄不对称版心 · 左侧悬挂场次眉批 · 节首顶格双行首字下沉 · 27字短行大行距'
      },
      modern: {
        mode: 'scroll', preferTwoCols: false, font: 'sans', tier: 'std', spacing: 'airy',
        desc: '备选③ ·《单读》都会电子杂志：屏显黑体 · 杂志刊头线 + 01–04 几何章号 · 全篇顶格无缩进 + 连续短对话自动聚拢'
      },
      vertical: {
        mode: 'vertical', preferTwoCols: false, font: 'serif', tier: 'med', spacing: 'airy',
        desc: '备选④ · 台版洪范古典直排：传统直排右起（vertical-rl）· 24字短列不累颈 · 朱砂书印扉页 + 道林暖纸横卷展读'
      }
    };

    let userPickedPaper = false;
    let lastDayPaper = 'stone';
    let currentPreset = '__DEFAULT_PRESET__';
    let currentMode = '__DEFAULT_MODE__';
    let currentEdition = '__INITIAL_EDITION__';
    let preferTwoCols = __PREFER_TWO_COLS__;
    let currentFont = '__INITIAL_FONT_CLASS__';
    let currentTier = '__INITIAL_TIER__';
    let currentSpacing = '__INITIAL_SPACING__';
    let pageIdx = 0;
    let totalUnits = 1;
    let totalCols = 1;
    let spreadCols = __INITIAL_SPREAD_COLS__;
    let currStageW = 760;
    let currStageH = 589;
    let currColW = 346;
    let currColGap = 68;
    let unitStride = 828;
    let activeFlipCleanup = null;
    let tocAnchors = [];
    let preScrubPageIdx = null;
    let wheelCooldownUntil = 0;
    let touchStartX = null;
    let touchStartY = null;

    function lumFromColor(s) {
      if (!s) return null;
      s = s.trim();
      if (s.startsWith('#')) {
        const h = s.slice(1);
        const f = h.length === 3 ? h.split('').map(c => c + c).join('') : h;
        if (f.length >= 6) {
          return (0.299 * parseInt(f.slice(0,2),16) + 0.587 * parseInt(f.slice(2,4),16) + 0.114 * parseInt(f.slice(4,6),16)) / 255;
        }
      }
      const m = s.match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)/i);
      return m ? (0.299 * Number(m[1]) + 0.587 * Number(m[2]) + 0.114 * Number(m[3])) / 255 : null;
    }
    function isHostDark() {
      const r = document.documentElement;
      if (r.classList.contains('dark')) return true;
      if (r.classList.contains('light')) return false;
      const lum = lumFromColor(getComputedStyle(r).getPropertyValue('--background'));
      if (lum !== null) return lum < 0.45;
      return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    }

    function applyPaper(tone) {
      if (tone !== 'night') lastDayPaper = tone;
      document.getElementById('reader-root').setAttribute('data-paper', tone);
      document.querySelectorAll('[data-tone]').forEach(b => b.classList.toggle('active', b.dataset.tone === tone));
      const lbl = document.getElementById('paper-name-lbl');
      if (lbl) lbl.textContent = PAPER_NAMES[tone] || '';
      const qn = document.getElementById('btn-quick-night');
      if (qn) {
        qn.textContent = tone === 'night' ? '日间' : '墨夜';
        qn.classList.toggle('active', tone === 'night');
      }
    }
    function setPaper(tone) { userPickedPaper = true; applyPaper(tone); }
    function toggleQuickNight() {
      const curr = document.getElementById('reader-root').getAttribute('data-paper');
      setPaper(curr === 'night' ? lastDayPaper : 'night');
    }

    function applyFontRaw(fn) {
      currentFont = fn;
      const flow = document.getElementById('reading-flow');
      flow.classList.toggle('serif', fn === 'serif');
      flow.classList.toggle('kaiti', fn === 'kaiti');
      flow.classList.toggle('sans', fn === 'sans');
      document.querySelectorAll('[data-fn]').forEach(x => x.classList.toggle('active', x.dataset.fn === fn));
    }
    function setFont(fn) {
      const ratio = getReadingRatio();
      applyFontRaw(fn);
      if (currentMode === 'paged') recalcPages(ratio);
    }

    function applySizeTierRaw(tier) {
      if (!SIZE_TIERS[tier]) return;
      currentTier = tier;
      const root = document.getElementById('reader-root');
      root.style.setProperty('--fs', SIZE_TIERS[tier].fs + 'px');
      root.style.setProperty('--lh', SIZE_TIERS[tier].lh + 'px');
      document.querySelectorAll('[data-sz]').forEach(x => x.classList.toggle('active', x.dataset.sz === tier));
    }
    function setSizeTier(tier) {
      if (!SIZE_TIERS[tier]) return;
      const ratio = getReadingRatio();
      applySizeTierRaw(tier);
      if (currentMode === 'paged') recalcPages(ratio);
    }

    function applySpacingRaw(sp) {
      currentSpacing = sp;
      document.getElementById('reader-root').setAttribute('data-spacing', sp);
      document.querySelectorAll('[data-sp]').forEach(x => x.classList.toggle('active', x.dataset.sp === sp));
    }
    function setSpacing(sp) {
      const ratio = getReadingRatio();
      applySpacingRaw(sp);
      if (currentMode === 'paged') recalcPages(ratio);
    }

    function syncPresetPills() {
      document.querySelectorAll('[data-preset-opt]').forEach(b => {
        b.classList.toggle('active', b.getAttribute('data-preset-opt') === currentPreset);
      });
      const specEl = document.getElementById('preset-spec-text');
      if (specEl && PRESET_SPECS[currentPreset]) {
        specEl.textContent = PRESET_SPECS[currentPreset].desc;
      }
      const spRow = document.getElementById('aa-spacing-row');
      if (spRow) {
        spRow.style.display = (currentPreset === 'weread' || currentMode === 'paged') ? '' : 'none';
      }
    }

    function closeAllPops() {
      document.querySelectorAll('.popover').forEach(p => p.classList.add('hidden'));
      document.querySelectorAll('.pop-trig').forEach(b => b.classList.remove('open'));
    }
    function togglePop(id, ev) {
      if (ev) ev.stopPropagation();
      const el = document.getElementById(id);
      if (!el) return;
      const willOpen = el.classList.contains('hidden');
      closeAllPops();
      if (willOpen) {
        if (id === 'prog-pop') preScrubPageIdx = pageIdx;
        if (id === 'toc-pop') renderTocList();
        el.classList.remove('hidden');
        const btn = el.parentElement.querySelector('.pop-trig');
        if (btn) btn.classList.add('open');
      }
    }

    function getVerticalProgress() {
      const vp = document.getElementById('reading-viewport');
      const flow = document.getElementById('reading-flow');
      const maxRange = Math.max(1, vp.scrollWidth - vp.clientWidth);
      const vpRect = vp.getBoundingClientRect();
      const flowRect = flow.getBoundingClientRect();
      const traveled = Math.max(0, flowRect.right - vpRect.right);
      return Math.min(1, Math.max(0, traveled / maxRange));
    }

    function snapVerticalToElement(el) {
      const vp = document.getElementById('reading-viewport');
      if (!vp || !el) return;
      const vpRect = vp.getBoundingClientRect();
      const eRect = el.getBoundingClientRect();
      vp.scrollLeft += (eRect.right - vpRect.right) + 12;
      updateChrome();
    }

    function snapVerticalToStart(targetRatio) {
      const vp = document.getElementById('reading-viewport');
      const activePane = document.querySelector('.edition-pane:not(.hidden)');
      const anchor = activePane ? (activePane.querySelector('.title-page') || activePane) : vp.firstElementChild;
      if (!anchor) return;
      snapVerticalToElement(anchor);
      if (typeof targetRatio === 'number' && targetRatio > 0) {
        const maxRange = Math.max(0, vp.scrollWidth - vp.clientWidth);
        vp.scrollLeft -= Math.round(targetRatio * maxRange);
      }
      updateChrome();
    }

    function scrollVertical(dir) {
      if (currentMode !== 'vertical') return;
      const vp = document.getElementById('reading-viewport');
      const step = Math.max(200, Math.round(vp.clientWidth * 0.82));
      vp.scrollBy({ left: dir * step, behavior: 'smooth' });
    }

    function getReadingRatio() {
      if (currentMode === 'vertical') return getVerticalProgress();
      if (currentMode === 'paged') {
        return totalUnits <= 1 ? 0 : pageIdx / (totalUnits - 1);
      }
      const d = document.documentElement;
      const maxScroll = Math.max(1, d.scrollHeight - window.innerHeight);
      return Math.min(1, Math.max(0, (window.scrollY || d.scrollTop) / maxScroll));
    }

    function collectActiveTocAnchors() {
      const panes = Array.from(document.querySelectorAll('.edition-pane:not(.hidden)'));
      const list = [];
      panes.forEach(pane => {
        const multi = panes.length > 1;
        const pTitle = pane.querySelector('h1.book-title');
        const prefix = multi && pTitle ? ('《' + pTitle.textContent.trim() + '》 ') : '';
        pane.querySelectorAll('[data-toc-label]').forEach(el => {
          list.push({
            el,
            label: prefix + el.getAttribute('data-toc-label'),
            headLabel: el.getAttribute('data-act-head') || el.getAttribute('data-toc-label'),
            colIdx: 0,
            unitIdx: 0
          });
        });
      });
      return list;
    }

    function getActiveSceneForRightCol(rightColIdx) {
      if (!tocAnchors.length) return '';
      let active = tocAnchors[0].headLabel || '';
      for (const a of tocAnchors) {
        if (a.colIdx <= rightColIdx) active = a.headLabel || a.label;
        else break;
      }
      return active;
    }

    function renderTocList() {
      const box = document.getElementById('toc-list');
      const totLbl = document.getElementById('toc-total-lbl');
      if (!box) return;
      if (totLbl) {
        totLbl.textContent = currentMode === 'paged'
          ? ('共 ' + totalCols + ' 页')
          : (currentMode === 'vertical' ? '直排右起' : '滚动模式');
      }
      const currRightCol = spreadCols === 2 ? Math.min(totalCols - 1, pageIdx * 2 + 1) : pageIdx;
      let currentAnchorIdx = 0;
      if (currentMode === 'paged') {
        tocAnchors.forEach((a, i) => { if (a.colIdx <= currRightCol) currentAnchorIdx = i; });
      }
      box.innerHTML = '';
      tocAnchors.forEach((a, i) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'toc-row' + (currentMode === 'paged' && i === currentAnchorIdx ? ' current' : '');
        const sp1 = document.createElement('span');
        sp1.textContent = a.label;
        const sp2 = document.createElement('span');
        sp2.className = 'toc-pg';
        sp2.textContent = currentMode === 'paged' ? ('第 ' + (a.colIdx + 1) + ' 页') : '';
        btn.appendChild(sp1);
        btn.appendChild(sp2);
        btn.onclick = () => {
          closeAllPops();
          if (currentMode === 'paged') {
            goToUnit(a.unitIdx, true);
          } else if (currentMode === 'vertical') {
            snapVerticalToElement(a.el);
          } else {
            a.el.scrollIntoView({ behavior: 'smooth', block: 'start' });
          }
        };
        box.appendChild(btn);
      });
    }

    function updateChrome() {
      const headL = document.getElementById('head-left-title');
      const headR = document.getElementById('head-right-scene');
      const folioL = document.getElementById('folio-left');
      const folioR = document.getElementById('folio-right');
      const vFolio = document.getElementById('vertical-folio');
      const bar = document.getElementById('progress-bar');
      const mPrev = document.getElementById('margin-prev');
      const mNext = document.getElementById('margin-next');
      const fPrev = document.getElementById('btn-foot-prev');
      const fNext = document.getElementById('btn-foot-next');
      const dPrev = document.getElementById('btn-dock-prev');
      const dNext = document.getElementById('btn-dock-next');
      const colBtn = document.getElementById('btn-col-toggle');
      const modeBtn = document.getElementById('btn-mode-toggle');
      const navGrp = document.getElementById('dock-nav-group');

      if (modeBtn) {
        modeBtn.style.display = currentMode === 'vertical' ? 'none' : '';
        modeBtn.textContent = currentMode === 'paged' ? '滚屏' : '翻页';
      }
      if (colBtn) {
        colBtn.style.display = currentMode === 'paged' ? '' : 'none';
        colBtn.textContent = preferTwoCols ? '双栏' : '单栏';
        colBtn.classList.toggle('active', preferTwoCols && spreadCols === 2);
      }
      if (navGrp) navGrp.style.display = currentMode === 'paged' ? '' : 'none';

      if (currentMode === 'paged') {
        const atStart = pageIdx <= 0;
        const atEnd = pageIdx >= totalUnits - 1;
        if (headL) headL.classList.toggle('visible', pageIdx >= 1);

        const leftPageNum = spreadCols === 2 ? (pageIdx * 2 + 1) : (pageIdx + 1);
        const rightPageNum = spreadCols === 2 ? (pageIdx * 2 + 2) : null;
        const rightColIdx = spreadCols === 2 ? Math.min(totalCols - 1, pageIdx * 2 + 1) : pageIdx;

        if (headR) headR.textContent = getActiveSceneForRightCol(rightColIdx);

        if (spreadCols === 2) {
          if (folioL) folioL.textContent = '第 ' + leftPageNum + ' 页';
          if (folioR) {
            folioR.textContent = (rightPageNum && rightPageNum <= totalCols)
              ? ('第 ' + rightPageNum + ' 页 · 共 ' + totalCols + ' 页')
              : ('共 ' + totalCols + ' 页');
          }
        } else {
          if (folioL) folioL.textContent = '';
          if (folioR) folioR.textContent = '第 ' + (pageIdx + 1) + ' / ' + totalUnits + ' 页';
        }

        const pct = totalUnits <= 1 ? 100 : Math.round(((pageIdx + 1) / totalUnits) * 100);
        if (bar) bar.style.width = pct + '%';

        if (mPrev) mPrev.classList.toggle('disabled', atStart);
        if (mNext) mNext.classList.toggle('disabled', atEnd);
        if (fPrev) fPrev.disabled = atStart;
        if (fNext) fNext.disabled = atEnd;
        if (dPrev) dPrev.disabled = atStart;
        if (dNext) dNext.disabled = atEnd;

        const rng = document.getElementById('scrub-range');
        if (rng) { rng.max = String(totalUnits); rng.value = String(pageIdx + 1); }
        const sLbl = document.getElementById('scrub-page-lbl');
        if (sLbl) {
          sLbl.textContent = spreadCols === 2
            ? ('第 ' + leftPageNum + (rightPageNum && rightPageNum <= totalCols ? '–' + rightPageNum : '') + ' / ' + totalCols + ' 页')
            : ((pageIdx + 1) + ' / ' + totalUnits + ' 页');
        }
        const sPct = document.getElementById('scrub-pct-lbl');
        if (sPct) sPct.textContent = pct + '%';
      } else if (currentMode === 'vertical') {
        const ratio = getVerticalProgress();
        const pct = Math.round(ratio * 100);
        if (headL) headL.classList.toggle('visible', ratio > 0.04);
        if (headR) headR.textContent = '古典直排 · 右起';
        if (vFolio) vFolio.textContent = '直排右起 · 已读 ' + pct + '%（支持滚轮与 ←/→ 展卷）';
        if (bar) bar.style.width = pct + '%';
      } else {
        const y = window.scrollY || document.documentElement.scrollTop || 0;
        if (headL) headL.classList.toggle('visible', y > 160);
        if (headR) headR.textContent = '全文连读';
        const d = document.documentElement;
        const pct = Math.min(100, Math.max(0, (y / Math.max(1, d.scrollHeight - window.innerHeight)) * 100));
        if (bar) bar.style.width = pct + '%';
      }
    }

    function cancelActiveFlip() {
      if (activeFlipCleanup) {
        activeFlipCleanup();
        activeFlipCleanup = null;
      }
    }

    function createFlowCloneForCol(colIdx) {
      const flow = document.getElementById('reading-flow');
      const wrap = document.createElement('div');
      wrap.className = flow.className.replace('reading-flow', 'reading-flow-clone');
      wrap.style.setProperty('--stage-w', currStageW + 'px');
      wrap.style.setProperty('--stage-h', currStageH + 'px');
      wrap.style.setProperty('--col-w', currColW + 'px');
      wrap.style.setProperty('--col-gap', currColGap + 'px');
      const colPitch = currColW + currColGap;
      wrap.style.transform = 'translate3d(' + (-colIdx * colPitch) + 'px, 0, 0)';
      document.querySelectorAll('#reading-flow > .edition-pane:not(.hidden)').forEach(sec => {
        const c = sec.cloneNode(true);
        c.removeAttribute('id');
        wrap.appendChild(c);
      });
      return wrap;
    }

    function buildHalfPageContent(colIdx, side) {
      const box = document.createElement('div');
      box.style.position = 'absolute';
      box.style.inset = '0';
      box.style.background = 'var(--paper)';
      box.style.overflow = 'hidden';
      if (colIdx >= 0 && colIdx < totalCols) {
        const inner = document.createElement('div');
        inner.style.position = 'absolute';
        inner.style.top = '0';
        inner.style.height = currStageH + 'px';
        inner.style.width = currColW + 'px';
        inner.style.overflow = 'hidden';
        inner.style.left = (side === 'right' ? Math.round(currColGap / 2) : 0) + 'px';
        inner.appendChild(createFlowCloneForCol(colIdx));
        box.appendChild(inner);
      }
      return box;
    }

    function runRealisticPageTurn(oldIdx, newIdx) {
      cancelActiveFlip();
      const vp = document.getElementById('reading-viewport');
      const flow = document.getElementById('reading-flow');
      if (!vp || !flow) return;

      const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      const isNight = document.getElementById('reader-root').getAttribute('data-paper') === 'night';
      const forward = newIdx > oldIdx;

      // Position live reading-flow immediately at destination spread underneath
      flow.style.transform = 'translate3d(' + (-newIdx * unitStride) + 'px, 0, 0)';
      updateChrome();
      if (reducedMotion) return;

      const stage = document.createElement('div');
      stage.className = 'flip-stage';

      if (spreadCols === 2) {
        const halfW = currStageW / 2;
        const oldLeftCol = oldIdx * 2;
        const oldRightCol = oldIdx * 2 + 1;
        const newLeftCol = newIdx * 2;
        const newRightCol = newIdx * 2 + 1;

        // 1. Cover the half that only gets covered at the second half of the flip
        const baseCover = document.createElement('div');
        baseCover.className = 'flip-base-cover';
        baseCover.style.width = halfW + 'px';
        baseCover.style.left = forward ? '0px' : (halfW + 'px');
        baseCover.appendChild(
          forward
            ? buildHalfPageContent(oldLeftCol, 'left')
            : buildHalfPageContent(oldRightCol, 'right')
        );
        stage.appendChild(baseCover);

        // 2. Soft ambient shadow on the uncovered half underneath the lifting page
        const underShadow = document.createElement('div');
        underShadow.className = 'flip-under-shadow';
        underShadow.style.width = halfW + 'px';
        underShadow.style.left = forward ? (halfW + 'px') : '0px';
        const shAlpha = isNight ? 0.34 : 0.10;
        underShadow.style.background = forward
          ? ('linear-gradient(90deg, rgba(0,0,0,' + shAlpha + ') 0%, rgba(0,0,0,0.02) 65%, rgba(0,0,0,0) 100%)')
          : ('linear-gradient(270deg, rgba(0,0,0,' + shAlpha + ') 0%, rgba(0,0,0,0.02) 65%, rgba(0,0,0,0) 100%)');
        underShadow.style.opacity = '1';
        stage.appendChild(underShadow);

        const spineCrease = document.createElement('div');
        spineCrease.className = 'flip-spine-crease';
        stage.appendChild(spineCrease);

        // 3. Dual-sided 3D turning leaf hinged directly along the central book spine!
        const leaf = document.createElement('div');
        leaf.className = 'flip-leaf';
        leaf.style.width = halfW + 'px';
        if (forward) {
          leaf.style.left = halfW + 'px';
          leaf.style.transformOrigin = 'left center';
          leaf.style.transform = 'rotateY(0deg)';
        } else {
          leaf.style.left = '0px';
          leaf.style.transformOrigin = 'right center';
          leaf.style.transform = 'rotateY(0deg)';
        }

        const front = document.createElement('div');
        front.className = 'leaf-face leaf-front';
        front.appendChild(
          forward
            ? buildHalfPageContent(oldRightCol, 'right')
            : buildHalfPageContent(oldLeftCol, 'left')
        );
        const frontShade = document.createElement('div');
        frontShade.className = 'leaf-edge-shadow';
        frontShade.style.background = forward
          ? 'linear-gradient(90deg, rgba(0,0,0,0.05) 0%, rgba(0,0,0,0) 28%, rgba(0,0,0,0.04) 100%)'
          : 'linear-gradient(270deg, rgba(0,0,0,0.05) 0%, rgba(0,0,0,0) 28%, rgba(0,0,0,0.04) 100%)';
        frontShade.style.opacity = '0';
        front.appendChild(frontShade);

        const back = document.createElement('div');
        back.className = 'leaf-face leaf-back';
        back.appendChild(
          forward
            ? buildHalfPageContent(newLeftCol, 'left')
            : buildHalfPageContent(newRightCol, 'right')
        );
        const backShade = document.createElement('div');
        backShade.className = 'leaf-edge-shadow';
        backShade.style.background = forward
          ? 'linear-gradient(270deg, rgba(0,0,0,0.06) 0%, rgba(0,0,0,0) 30%)'
          : 'linear-gradient(90deg, rgba(0,0,0,0.06) 0%, rgba(0,0,0,0) 30%)';
        backShade.style.opacity = '1';
        back.appendChild(backShade);

        leaf.appendChild(front);
        leaf.appendChild(back);
        stage.appendChild(leaf);
        vp.appendChild(stage);

        void leaf.offsetWidth;
        requestAnimationFrame(() => {
          leaf.style.transform = forward ? 'rotateY(-180deg)' : 'rotateY(180deg)';
          underShadow.style.opacity = '0';
          frontShade.style.opacity = '1';
          backShade.style.opacity = '0';
        });
      } else {
        // Single-column book sheet gentle left-hinged page turn
        const leaf = document.createElement('div');
        leaf.className = 'flip-leaf';
        leaf.style.left = '0px';
        leaf.style.width = currStageW + 'px';
        leaf.style.transformOrigin = 'left center';

        const front = document.createElement('div');
        front.className = 'leaf-face leaf-front';
        front.appendChild(buildHalfPageContent(forward ? oldIdx : newIdx, 'left'));
        front.style.boxShadow = isNight
          ? '12px 0 28px rgba(0,0,0,0.45)'
          : '10px 0 24px rgba(20,16,10,0.12)';
        leaf.appendChild(front);

        if (forward) {
          leaf.style.transform = 'rotateY(0deg)';
          leaf.style.opacity = '1';
        } else {
          const baseCover = document.createElement('div');
          baseCover.className = 'flip-base-cover';
          baseCover.style.left = '0px';
          baseCover.style.width = currStageW + 'px';
          baseCover.appendChild(buildHalfPageContent(oldIdx, 'left'));
          stage.appendChild(baseCover);
          leaf.style.transform = 'rotateY(-92deg)';
          leaf.style.opacity = '0.4';
        }
        stage.appendChild(leaf);
        vp.appendChild(stage);

        void leaf.offsetWidth;
        requestAnimationFrame(() => {
          if (forward) {
            leaf.style.transform = 'rotateY(-96deg)';
            leaf.style.opacity = '0';
          } else {
            leaf.style.transform = 'rotateY(0deg)';
            leaf.style.opacity = '1';
          }
        });
      }

      let timer = null;
      const cleanup = () => {
        if (timer) { clearTimeout(timer); timer = null; }
        if (stage.parentNode) stage.parentNode.removeChild(stage);
      };
      timer = setTimeout(() => {
        cleanup();
        if (activeFlipCleanup === cleanup) activeFlipCleanup = null;
      }, 560);
      activeFlipCleanup = cleanup;
    }

    function applyPageTransform(animate) {
      cancelActiveFlip();
      const flow = document.getElementById('reading-flow');
      flow.style.transform = 'translate3d(' + (-pageIdx * unitStride) + 'px, 0, 0)';
      updateChrome();
    }

    function recalcPages(targetRatio) {
      cancelActiveFlip();
      const root = document.getElementById('reader-root');
      const stageCenter = document.getElementById('stage-center');
      const vp = document.getElementById('reading-viewport');
      const flow = document.getElementById('reading-flow');
      tocAnchors = collectActiveTocAnchors();

      if (currentMode !== 'paged') {
        vp.style.width = '';
        vp.style.height = '';
        flow.style.transform = '';
        flow.style.removeProperty('--stage-w');
        flow.style.removeProperty('--stage-h');
        flow.style.removeProperty('--col-w');
        flow.style.removeProperty('--col-gap');
        updateChrome();
        return;
      }

      // 1. Measure available stage dimensions & snap height to exact integer multiple of --lh!
      vp.scrollLeft = 0;
      vp.style.width = '';
      vp.style.height = '100%';
      const cRect = stageCenter.getBoundingClientRect();
      const availH = Math.max(240, Math.floor(cRect.height || stageCenter.clientHeight));
      const sheetW = Math.max(240, Math.floor(cRect.width || stageCenter.clientWidth));

      const canTwoCols = preferTwoCols && sheetW >= 540;
      spreadCols = canTwoCols ? 2 : 1;
      root.setAttribute('data-spread-cols', String(spreadCols));

      const vpRect = vp.getBoundingClientRect();
      const rawW = Math.max(220, Math.floor(canTwoCols ? sheetW : Math.min(sheetW, vpRect.width || sheetW)));
      const lh = SIZE_TIERS[currentTier] ? SIZE_TIERS[currentTier].lh : 31;
      const rows = Math.max(7, Math.floor(availH / lh));
      const stageH = rows * lh;

      const gap = canTwoCols ? 68 : 64;
      const stageW = canTwoCols ? (Math.floor(rawW / 2) * 2) : rawW;
      const colW = canTwoCols ? ((stageW - gap) / 2) : stageW;
      currStageW = stageW;
      currStageH = stageH;
      currColW = colW;
      currColGap = gap;
      vp.style.width = stageW + 'px';
      vp.style.height = stageH + 'px';

      flow.style.transform = 'translate3d(0, 0, 0)';
      flow.style.setProperty('--stage-w', stageW + 'px');
      flow.style.setProperty('--stage-h', stageH + 'px');
      flow.style.setProperty('--col-w', colW + 'px');
      flow.style.setProperty('--col-gap', gap + 'px');

      const colPitch = colW + gap;
      const sw = flow.scrollWidth;
      totalCols = Math.max(1, Math.round((sw + gap) / colPitch));
      if (canTwoCols) {
        totalUnits = Math.max(1, Math.ceil(totalCols / 2));
        unitStride = stageW + gap;
      } else {
        totalUnits = totalCols;
        unitStride = colPitch;
      }

      // 2. Map every TOC scene & colophon leaf to its exact column & spread index!
      const flowLeft = flow.getBoundingClientRect().left;
      tocAnchors.forEach(item => {
        const r = item.el.getBoundingClientRect();
        const cIdx = Math.max(0, Math.min(totalCols - 1, Math.floor((r.left - flowLeft + colW * 0.5) / colPitch)));
        item.colIdx = cIdx;
        item.unitIdx = canTwoCols ? Math.floor(cIdx / 2) : cIdx;
      });

      if (typeof targetRatio === 'number' && !Number.isNaN(targetRatio)) {
        pageIdx = Math.min(totalUnits - 1, Math.max(0, Math.round(targetRatio * (totalUnits - 1))));
      } else {
        pageIdx = Math.min(totalUnits - 1, Math.max(0, pageIdx));
      }
      applyPageTransform(false);
    }

    function goToUnit(idx, animate) {
      if (currentMode !== 'paged') return;
      const clamped = Math.min(totalUnits - 1, Math.max(0, idx));
      if (clamped === pageIdx) return;
      const prevIdx = pageIdx;
      pageIdx = clamped;
      if (animate) {
        runRealisticPageTurn(prevIdx, clamped);
      } else {
        applyPageTransform(false);
      }
    }

    function turnPage(delta) {
      goToUnit(pageIdx + delta, true);
    }

    function onScrubInput(val) {
      const target = Math.max(0, parseInt(val, 10) - 1);
      const backBtn = document.getElementById('btn-scrub-back');
      if (backBtn && preScrubPageIdx !== null) backBtn.disabled = (target === preScrubPageIdx);
      goToUnit(target, false);
    }

    function restoreBeforeScrub() {
      if (preScrubPageIdx === null) return;
      goToUnit(preScrubPageIdx, true);
      const backBtn = document.getElementById('btn-scrub-back');
      if (backBtn) backBtn.disabled = true;
    }

    function toggleSpreadCols() {
      if (currentMode !== 'paged') return;
      const ratio = getReadingRatio();
      preferTwoCols = !preferTwoCols;
      closeAllPops();
      recalcPages(ratio);
    }

    function applyModeState(mode, ratio) {
      currentMode = mode;
      const root = document.getElementById('reader-root');
      root.setAttribute('data-mode', mode);
      root.classList.toggle('is-paged', mode === 'paged');
      root.classList.toggle('is-vertical', mode === 'vertical');
      document.body.classList.toggle('paged-lock', mode === 'paged' || mode === 'vertical');
      syncPresetPills();
      if (mode === 'paged') {
        window.scrollTo(0, 0);
        requestAnimationFrame(() => recalcPages(ratio));
      } else if (mode === 'vertical') {
        recalcPages(null);
        window.scrollTo(0, 0);
        requestAnimationFrame(() => snapVerticalToStart(ratio));
      } else {
        document.getElementById('reading-viewport').scrollLeft = 0;
        recalcPages(null);
        requestAnimationFrame(() => {
          const d = document.documentElement;
          const r = (typeof ratio === 'number' && !Number.isNaN(ratio)) ? ratio : 0;
          const targetY = Math.round(r * Math.max(0, d.scrollHeight - window.innerHeight));
          window.scrollTo({ top: targetY, behavior: 'auto' });
          updateChrome();
        });
      }
    }

    function setMode(mode) {
      if (mode !== 'scroll' && mode !== 'paged' && mode !== 'vertical') return;
      const ratio = getReadingRatio();
      closeAllPops();
      applyModeState(mode, ratio);
    }

    function toggleScrollPaged() {
      if (currentMode === 'vertical') return;
      setMode(currentMode === 'paged' ? 'scroll' : 'paged');
    }

    function setPreset(preset) {
      if (preset === 'spread') preset = 'weread';
      const spec = PRESET_SPECS[preset];
      if (!spec) return;
      const ratio = getReadingRatio();
      currentPreset = preset;
      preferTwoCols = spec.preferTwoCols;
      const root = document.getElementById('reader-root');
      root.setAttribute('data-preset', preset);
      applyFontRaw(spec.font);
      applySizeTierRaw(spec.tier);
      applySpacingRaw(spec.spacing);
      closeAllPops();
      applyModeState(spec.mode, ratio);
    }

    function setEdition(target) {
      currentEdition = target;
      document.querySelectorAll('.ed-item').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.target === target);
      });
      const panes = document.querySelectorAll('.edition-pane');
      let shownDrafts = 0;
      panes.forEach(p => {
        p.classList.remove('stacked-sep');
        const kickerEl = p.querySelector('.edition-kicker');
        if (target === 'all_drafts') {
          const isDraft = p.dataset.isDraft === '1';
          p.classList.toggle('hidden', !isDraft);
          if (kickerEl) kickerEl.style.display = '';
          if (isDraft) {
            if (shownDrafts > 0) p.classList.add('stacked-sep');
            shownDrafts += 1;
          }
        } else {
          const active = p.dataset.edition === target;
          p.classList.toggle('hidden', !active);
          if (kickerEl) kickerEl.style.display = p.dataset.isDraft === '1' ? '' : 'none';
        }
      });
      const meta = EDITION_META[target] || { shortLabel: '版本', title: '' };
      const rt = document.getElementById('head-left-title');
      if (rt && meta.title) rt.textContent = meta.title;
      closeAllPops();
      pageIdx = 0;
      if (currentMode === 'paged') {
        recalcPages(0);
      } else if (currentMode === 'vertical') {
        requestAnimationFrame(() => snapVerticalToStart(0));
      } else {
        window.scrollTo({ top: 0, behavior: 'smooth' });
        updateChrome();
      }
    }

    document.addEventListener('click', (e) => {
      if (!e.target.closest('.dock-item-wrap')) closeAllPops();
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') { closeAllPops(); return; }
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (currentMode === 'vertical') {
        if (e.key === 'ArrowLeft') { e.preventDefault(); scrollVertical(-1); }
        else if (e.key === 'ArrowRight') { e.preventDefault(); scrollVertical(1); }
        return;
      }
      if (currentMode !== 'paged') return;
      if (e.key === 'ArrowRight' || e.key === 'PageDown' || (e.key === ' ' && !e.shiftKey)) {
        e.preventDefault(); turnPage(1);
      } else if (e.key === 'ArrowLeft' || e.key === 'PageUp' || (e.key === ' ' && e.shiftKey)) {
        e.preventDefault(); turnPage(-1);
      } else if (e.key === 'Home') {
        e.preventDefault(); goToUnit(0, true);
      } else if (e.key === 'End') {
        e.preventDefault(); goToUnit(totalUnits - 1, true);
      }
    });

    document.getElementById('book-sheet').addEventListener('wheel', (e) => {
      if (currentMode === 'vertical') {
        if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) {
          e.preventDefault();
          document.getElementById('reading-viewport').scrollLeft -= e.deltaY;
          updateChrome();
        }
        return;
      }
      if (currentMode !== 'paged') return;
      const mag = Math.abs(e.deltaY) >= Math.abs(e.deltaX) ? e.deltaY : e.deltaX;
      if (Math.abs(mag) < 12) return;
      e.preventDefault();
      const now = Date.now();
      if (now < wheelCooldownUntil) return;
      wheelCooldownUntil = now + 420;
      turnPage(mag > 0 ? 1 : -1);
    }, { passive: false });

    document.getElementById('reading-viewport').addEventListener('scroll', () => {
      if (currentMode === 'vertical') updateChrome();
    }, { passive: true });

    document.getElementById('book-sheet').addEventListener('touchstart', (e) => {
      if (currentMode !== 'paged' || e.touches.length !== 1) return;
      touchStartX = e.touches[0].clientX;
      touchStartY = e.touches[0].clientY;
    }, { passive: true });

    document.getElementById('book-sheet').addEventListener('touchend', (e) => {
      if (currentMode !== 'paged' || touchStartX === null) return;
      const dx = e.changedTouches[0].clientX - touchStartX;
      const dy = e.changedTouches[0].clientY - touchStartY;
      touchStartX = null; touchStartY = null;
      if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy) * 1.2) {
        turnPage(dx < 0 ? 1 : -1);
      }
    }, { passive: true });

    function syncTheme() { if (!userPickedPaper) applyPaper(isHostDark() ? 'night' : 'stone'); }
    syncTheme();
    window.addEventListener('themechange', syncTheme);
    window.addEventListener('scroll', updateChrome, { passive: true });

    if (window.ResizeObserver) {
      let roTimer = null;
      const ro = new ResizeObserver(() => {
        if (currentMode !== 'paged') return;
        clearTimeout(roTimer);
        roTimer = setTimeout(() => recalcPages(null), 50);
      });
      ro.observe(document.getElementById('stage-center'));
    } else {
      window.addEventListener('resize', () => { if (currentMode === 'paged') recalcPages(null); });
    }

    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(() => { if (currentMode === 'paged') recalcPages(null); });
    }

    applyFontRaw(currentFont);
    applySizeTierRaw(currentTier);
    applySpacingRaw(currentSpacing);
    applyModeState(currentMode, 0);
  </script>
</body>
</html>
"""


_PRESET_DEFAULTS = {
    "weread":   {"mode": "paged",    "two_cols": True,  "font": "serif", "tier": "std", "fs": "16.5px", "lh": "31px", "spacing": "grid"},
    "classic":  {"mode": "scroll",   "two_cols": False, "font": "serif", "tier": "med", "fs": "18px",   "lh": "34px", "spacing": "airy"},
    "duku":     {"mode": "scroll",   "two_cols": False, "font": "serif", "tier": "med", "fs": "18px",   "lh": "34px", "spacing": "airy"},
    "modern":   {"mode": "scroll",   "two_cols": False, "font": "sans",  "tier": "std", "fs": "16.5px", "lh": "31px", "spacing": "airy"},
    "vertical": {"mode": "vertical", "two_cols": False, "font": "serif", "tier": "med", "fs": "18px",   "lh": "34px", "spacing": "airy"},
}


def build_eyecare_html(
    raw_text: str = "",
    subtitle: str = "",
    kicker: str = "LITBAR",
    notes_lines: list[str] | None = None,
    untitled: bool = False,
    auto_split_walls: bool = True,
    default_mode: str = "auto",
    default_preset: str = "weread",
    showcase: bool = False,
    editions: list[dict] | None = None,
    page_title_override: str = "",
) -> str:
    if default_mode not in ("auto", "scroll", "paged", "vertical"):
        raise ValueError(f"Unsupported default_mode: {default_mode}")
    if default_preset not in PRESET_KEYS:
        raise ValueError(f"Unsupported default_preset: {default_preset}")
    canon_preset = "weread" if default_preset == "spread" else default_preset
    p_cfg = _PRESET_DEFAULTS[canon_preset]
    if canon_preset == "vertical":
        resolved_mode = "vertical"
    elif default_mode == "auto":
        resolved_mode = p_cfg["mode"]
    else:
        resolved_mode = "paged" if default_mode == "vertical" else default_mode

    prefer_two_cols = "true" if p_cfg["two_cols"] else "false"
    init_spread_cols = "2" if (resolved_mode == "paged" and p_cfg["two_cols"]) else "1"
    init_root_cls = "is-paged" if resolved_mode == "paged" else ("is-vertical" if resolved_mode == "vertical" else "")
    init_body_cls = "paged-lock" if resolved_mode in ("paged", "vertical") else ""
    studio_hidden_cls = "" if showcase else " hidden"

    norm_editions: list[dict] = []
    if editions:
        for idx, ed in enumerate(editions):
            ed_raw = (ed.get("text") or "").strip()
            paras = split_paragraphs(ed_raw)
            if not paras:
                raise ValueError(f"Edition #{idx} has empty text")
            if ed.get("untitled", untitled):
                ed_title = ed.get("title") or ""
                body_blocks = paras
            else:
                ed_title = ed.get("title") or paras[0]
                body_blocks = paras[1:]
            chars = count_non_ws(ed_raw)
            norm_editions.append(
                {
                    "key": ed.get("key") or f"ed_{idx + 1}",
                    "label": ed.get("label") or ed_title or f"版本 {idx + 1}",
                    "short_label": ed.get("short_label") or ed.get("label") or ed_title or f"版本 {idx + 1}",
                    "tag": ed.get("tag") or "",
                    "kicker_label": ed.get("kicker_label") or "",
                    "title": ed_title,
                    "subtitle": ed.get("subtitle") or "",
                    "chars": chars,
                    "mins": max(1, round(chars / 400)),
                    "is_draft": bool(ed.get("is_draft", False)),
                    "colophon_note": ed.get("colophon_note") or "",
                    "body_html": _render_manuscript_blocks(
                        body_blocks,
                        auto_split_walls=bool(ed.get("auto_split_walls", auto_split_walls)),
                        scene_breaks=set(ed.get("scene_breaks") or ()),
                        act_notes={int(k): tuple(v) for k, v in (ed.get("act_notes") or {}).items()},
                    ),
                }
            )
    else:
        paras = split_paragraphs(raw_text)
        if not paras:
            raise ValueError("Cannot render empty manuscript")
        if untitled:
            title = ""
            body_blocks = paras
        else:
            title = paras[0]
            body_blocks = paras[1:]
        chars = count_non_ws(raw_text)
        norm_editions.append(
            {
                "key": "main",
                "label": title or "正文",
                "short_label": title or "正文",
                "tag": "",
                "kicker_label": "",
                "title": title,
                "subtitle": subtitle,
                "chars": chars,
                "mins": max(1, round(chars / 400)),
                "is_draft": False,
                "colophon_note": "",
                "body_html": _render_manuscript_blocks(body_blocks, auto_split_walls=auto_split_walls),
            }
        )

    panes_html_parts: list[str] = []
    edition_meta: dict[str, dict[str, str]] = {}
    shared_items_html = ""
    if notes_lines:
        li_joined = "".join(f"<li>{html.escape(n)}</li>" for n in notes_lines if n.strip())
        shared_items_html = f'\n                <ul class="colophon-list">{li_joined}</ul>'

    stamp_text = html.escape(kicker or "LITBAR") + " · 现代文学特辑"
    for idx, ed in enumerate(norm_editions):
        hidden_cls = "" if idx == 0 else " hidden"
        title_cls = "book-title serif long-title" if count_non_ws(ed["title"]) > 8 else "book-title serif"
        title_block = ""
        if ed["title"] or ed["subtitle"]:
            kicker_div = ""
            if ed["kicker_label"]:
                disp = "" if (ed["is_draft"] and idx == 0) else ' style="display:none;"'
                kicker_div = f'\n                <div class="edition-kicker sans"{disp}>{html.escape(ed["kicker_label"])}</div>'
            stamp_div = f'\n                <div class="genre-stamp sans" aria-hidden="true">{stamp_text}</div>'
            h1_div = f'\n                <h1 class="{title_cls}">{html.escape(ed["title"])}</h1>' if ed["title"] else ""
            seal_div = '\n                <div class="vertical-seal serif" aria-hidden="true">文学精排</div>'
            sub_div = f'\n                <p class="book-subtitle serif">{html.escape(ed["subtitle"])}</p>' if ed["subtitle"] else ""
            title_block = (
                f'              <header class="title-page">{kicker_div}{stamp_div}'
                f"{h1_div}{seal_div}{sub_div}\n"
                '                <div class="title-rule" aria-hidden="true"></div>\n'
                f'                <div class="title-meta-whisper sans">{ed["chars"]:,} 字 · 约 {ed["mins"]} 分钟</div>\n'
                "              </header>\n"
            )

        ed_note_html = ""
        if ed["colophon_note"]:
            ed_note_html = f'\n                <div class="colophon-ed-note">{html.escape(ed["colophon_note"])}</div>'

        title_disp = f"《{html.escape(ed['title'])}》 · " if ed["title"] else ""
        panes_html_parts.append(
            f'            <section class="edition-pane{hidden_cls}" id="pane-{html.escape(ed["key"])}" '
            f'data-edition="{html.escape(ed["key"])}" data-is-draft="{"1" if ed["is_draft"] else "0"}">\n'
            f"{title_block}"
            f'              <article class="book-prose">\n'
            f'            {ed["body_html"]}\n'
            "              </article>\n"
            '              <div class="end-ornament" aria-hidden="true">◇</div>\n'
            '              <aside class="colophon-leaf sans" data-act-head="版记" data-toc-label="附 · 版记与审校记录">\n'
            '                <div class="colophon-head serif">版记</div>\n'
            f'                <div class="colophon-stat">{title_disp}全文 {ed["chars"]:,} 字 · 约 {ed["mins"]} 分钟阅读</div>'
            f"{ed_note_html}"
            f"{shared_items_html}\n"
            "              </aside>\n"
            "            </section>"
        )
        edition_meta[ed["key"]] = {
            "shortLabel": ed["short_label"],
            "title": ed["title"] or kicker,
        }

    edition_dock_html = ""
    if len(norm_editions) > 1:
        menu_items: list[str] = []
        for idx, ed in enumerate(norm_editions):
            act_cls = " active" if idx == 0 else ""
            tag_span = f'<span class="ed-item-tag">{html.escape(ed["tag"])}</span>' if ed["tag"] else ""
            menu_items.append(
                f'                <button type="button" class="ed-item{act_cls}" data-target="{html.escape(ed["key"])}" '
                f'onclick="setEdition(\'{html.escape(ed["key"])}\')">'
                f'<span class="ed-item-top"><span>{html.escape(ed["label"])}</span>'
                f'<span class="ed-item-cnt">{ed["chars"]:,} 字</span></span>'
                f"{tag_span}</button>"
            )
        draft_count = sum(1 for ed in norm_editions if ed["is_draft"])
        if draft_count >= 2:
            edition_meta["all_drafts"] = {
                "shortLabel": f"{draft_count}份初稿连读",
                "title": "初稿合辑连读",
            }
            menu_items.append(
                '                <button type="button" class="ed-item" data-target="all_drafts" '
                'onclick="setEdition(\'all_drafts\')">'
                f'<span class="ed-item-top"><span>{draft_count} 份初稿同页连读</span>'
                '<span class="ed-item-cnt">对照</span></span>'
                '<span class="ed-item-tag">顺序展开全部原始初稿，翻页模式下各初稿自动另起新页</span></button>'
            )
        items_joined = "\n".join(menu_items)
        edition_dock_html = (
            '          <div class="dock-item-wrap" id="ed-dock-wrap">\n'
            '            <button type="button" class="dock-btn pop-trig" onclick="togglePop(\'ed-pop\', event)" title="切换终审定稿与三份初稿">版本</button>\n'
            '            <div class="popover ed-popover hidden" id="ed-pop" role="menu">\n'
            '              <div class="pop-title"><span>文稿版本切换</span></div>\n'
            f"{items_joined}\n"
            "            </div>\n"
            "          </div>"
        )

    first_ed = norm_editions[0]
    page_title = html.escape(page_title_override or first_ed["title"] or "LitBar 阅读页")
    initial_running_title = html.escape(first_ed["title"] or kicker)

    return (
        _PUBLICATION_HTML_TEMPLATE.replace("__PAGE_TITLE__", page_title)
        .replace("__DEFAULT_PRESET__", canon_preset)
        .replace("__DEFAULT_MODE__", resolved_mode)
        .replace("__INITIAL_ROOT_CLASS__", init_root_cls)
        .replace("__INITIAL_BODY_CLASS__", init_body_cls)
        .replace("__STUDIO_HIDDEN_CLS__", studio_hidden_cls)
        .replace("__INITIAL_SPREAD_COLS__", init_spread_cols)
        .replace("__INITIAL_FS__", p_cfg["fs"])
        .replace("__INITIAL_LH__", p_cfg["lh"])
        .replace("__INITIAL_TIER__", p_cfg["tier"])
        .replace("__INITIAL_FONT_CLASS__", p_cfg["font"])
        .replace("__INITIAL_SPACING__", p_cfg["spacing"])
        .replace("__PREFER_TWO_COLS__", prefer_two_cols)
        .replace("__INITIAL_TITLE__", initial_running_title)
        .replace("__EDITION_DOCK_HTML__", edition_dock_html)
        .replace("__PANES_HTML__", "\n".join(panes_html_parts))
        .replace("__EDITION_META_JSON__", json.dumps(edition_meta, ensure_ascii=False))
        .replace("__INITIAL_EDITION__", html.escape(first_ed["key"]))
    )


def cmd_render_html(args: argparse.Namespace) -> int:
    notes_lines = None
    if args.notes_file:
        notes_lines = [ln.strip() for ln in Path(args.notes_file).read_text(encoding="utf-8").splitlines() if ln.strip()]

    editions_payload = None
    raw_text = ""
    if getattr(args, "editions_json", None):
        editions_payload = json.loads(Path(args.editions_json).read_text(encoding="utf-8"))
        for ed in editions_payload:
            if "file" in ed and "text" not in ed:
                ed["text"] = Path(ed["file"]).read_text(encoding="utf-8").strip()
    else:
        if not args.text:
            raise ValueError("Provide --text or --editions-json")
        raw_text = Path(args.text).read_text(encoding="utf-8").strip()

    chosen_preset = getattr(args, "preset", "weread") or "weread"
    canon_preset = "weread" if chosen_preset == "spread" else chosen_preset
    chosen_mode = getattr(args, "mode", "auto") or "auto"
    out_html = build_eyecare_html(
        raw_text,
        subtitle=args.subtitle or "",
        kicker=args.kicker,
        notes_lines=notes_lines,
        untitled=bool(args.untitled),
        auto_split_walls=not bool(args.no_split_walls),
        default_mode=chosen_mode,
        default_preset=canon_preset,
        showcase=bool(getattr(args, "showcase", False)),
        editions=editions_payload,
    )
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(out_html, encoding="utf-8")
    char_cnt = sum(count_non_ws(e.get("text", "")) for e in editions_payload) if editions_payload else count_non_ws(raw_text)
    print(
        json.dumps(
            {
                "status": "html-rendered",
                "out": str(out_path),
                "char_count": char_cnt,
                "preset": canon_preset,
                "mode": chosen_mode,
                "showcase": bool(getattr(args, "showcase", False)),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    p_lc = sub.add_parser("list-corpus", help="List full-text original masterpieces in LitBar corpus")
    p_lc.add_argument("--corpus-dir", default=str(DEFAULT_CORPUS_DIR))
    p_lc.add_argument("--genre")
    p_lc.add_argument("--verbose", action="store_true")
    p_lc.add_argument("--check-minimums", action="store_true")
    p_lc.set_defaults(func=cmd_list_corpus)

    p_ae = sub.add_parser("add-exemplar", help="Add a new full-text original masterpiece into LitBar corpus")
    p_ae.add_argument("--corpus-dir", default=str(DEFAULT_CORPUS_DIR))
    p_ae.add_argument("--genre", required=True)
    p_ae.add_argument("--id", required=True)
    p_ae.add_argument("--title", required=True)
    p_ae.add_argument("--author", required=True)
    p_ae.add_argument("--file", required=True)
    p_ae.add_argument("--lang", default="zh")
    p_ae.add_argument("--tags", default="")
    p_ae.add_argument("--source-url", default="")
    p_ae.set_defaults(func=cmd_add_exemplar)

    p_init = sub.add_parser("init", help="Initialize task (race requires live >=5 original reading before cuts)")
    p_init.add_argument("work_dir")
    p_init.add_argument("--track", choices=("auto",) + TRACKS, default="auto")
    p_init.add_argument("--genre", default="auto")
    p_init.add_argument("--corpus-dir", default=str(DEFAULT_CORPUS_DIR))
    p_init.add_argument("--prompt-file", required=True)
    p_init.add_argument("--source-file")
    p_init.add_argument("--max-chars", type=int)
    p_init.add_argument("--max-revisions", type=int, default=3, help="Max iterative callback revision rounds (default: 3)")
    p_init.add_argument("--human-pick", action="store_true")
    p_init.set_defaults(func=cmd_init)

    p_rs = sub.add_parser("record-study", help="Verify >=5 originals were genuinely read (verbatim substring check) and unlock cuts")
    p_rs.add_argument("work_dir")
    p_rs.add_argument("--study-file", required=True)
    p_rs.set_defaults(func=cmd_record_study)

    p_scan = sub.add_parser("scan", help="Run deterministic AI-smell & biography scaffold scan")
    p_scan.add_argument("--file", required=True)
    p_scan.set_defaults(func=cmd_scan)

    p_cuts = sub.add_parser("prepare-cuts", help="Regenerate 3 divergent cut prompts (only after record-study)")
    p_cuts.add_argument("work_dir")
    p_cuts.add_argument("--human-pick", action="store_true")
    p_cuts.set_defaults(func=cmd_prepare_cuts)

    p_reg = sub.add_parser("register-cut", help="Register one completed cut draft")
    p_reg.add_argument("work_dir")
    p_reg.add_argument("--cut", required=True)
    p_reg.add_argument("--file", required=True)
    p_reg.set_defaults(func=cmd_register_cut)

    p_pvote = sub.add_parser("prepare-vote", help="Generate 3 cyclic Latin-square voter prompts anchored to read originals")
    p_pvote.add_argument("work_dir")
    p_pvote.set_defaults(func=cmd_prepare_vote)

    p_tvote = sub.add_parser("tally-vote", help="Tally 3 cyclic votes or human choice to select v1")
    p_tvote.add_argument("work_dir")
    p_tvote.add_argument("--votes")
    p_tvote.add_argument("--human-choice")
    p_tvote.set_defaults(func=cmd_tally_vote)

    p_trim = sub.add_parser("prepare-trim", help="Scan v1 and generate subtractive review + blind reader prompts")
    p_trim.add_argument("work_dir")
    p_trim.add_argument("--source-file")
    p_trim.set_defaults(func=cmd_prepare_trim)

    p_rrev = sub.add_parser("register-revision", help="Register revision round k (capped at max_revisions=3) and build original-reviewer callback prompts")
    p_rrev.add_argument("work_dir")
    p_rrev.add_argument("--file", required=True)
    p_rrev.add_argument("--allow-expansion", action="store_true")
    p_rrev.set_defaults(func=cmd_register_revision)

    p_rcb = sub.add_parser("record-callback", help="Record original editor & reader callback verdict; trigger next round (<=3) or advance to guard")
    p_rcb.add_argument("work_dir")
    p_rcb.add_argument("--verdict-file", required=True)
    p_rcb.set_defaults(func=cmd_record_callback)

    p_guard = sub.add_parser("prepare-guard", help="Validate latest revision and build 4-vote dual-panel double-blind guard prompts")
    p_guard.add_argument("work_dir")
    p_guard.add_argument("--v2-file")
    p_guard.add_argument("--allow-expansion", action="store_true")
    p_guard.set_defaults(func=cmd_prepare_guard)

    p_fin = sub.add_parser("finalize", help="Resolve double-blind guard or early exit and write deliverable")
    p_fin.add_argument("work_dir")
    p_fin.add_argument("--guard-votes")
    p_fin.add_argument("--keep-v1", action="store_true")
    p_fin.add_argument("--diag-file")
    p_fin.add_argument("--out", required=True)
    p_fin.set_defaults(func=cmd_finalize)

    p_html = sub.add_parser("render-html", help="Render publication-grade HTML reading page (5 presets + showcase)")
    p_html.add_argument("--text", help="Path to single manuscript .txt file")
    p_html.add_argument("--editions-json", help="Optional JSON manifest for multi-edition reading drawer")
    p_html.add_argument("--preset", choices=PRESET_KEYS, default="weread", help="Publication typesetting preset (default: weread)")
    p_html.add_argument("--showcase", action="store_true", help="Show top 5-preset interactive proofing studio switcher")
    p_html.add_argument("--mode", choices=("auto", "scroll", "paged"), default="auto", help="Default reading mode (auto, scroll, or paged)")
    p_html.add_argument("--out", required=True)
    p_html.add_argument("--subtitle", default="")
    p_html.add_argument("--kicker", default="LITBAR")
    p_html.add_argument("--notes-file")
    p_html.add_argument("--untitled", action="store_true")
    p_html.add_argument("--no-split-walls", action="store_true")
    p_html.set_defaults(func=cmd_render_html)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
