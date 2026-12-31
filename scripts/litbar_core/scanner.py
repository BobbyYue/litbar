# -*- coding: utf-8 -*-
"""Deterministic text scanning, anti-collision checks, diff summaries, and tolerant JSON parsing."""
from __future__ import annotations

import argparse
import difflib
import functools
import hashlib
import json
import math
from pathlib import Path
import re
import unicodedata
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CORPUS_DIR = SKILL_ROOT / "corpus"
SIGNALS_CONFIG_PATH = SKILL_ROOT / "config" / "scan_signals.json"

TRACKS = ("race", "trim", "diagnose")
MIN_CORPUS_PER_GENRE = 20
MIN_EXEMPLARS_PER_RUN = 5
MIN_DISTINCT_AUTHORS_PER_RUN = 3

_FALLBACK_SIGNALS = {
    "psych_signals": [
        "怕自己显得", "怕显得", "其实心里", "其实我心里", "其实他心里", "其实她心里",
        "现在回头看", "回头想想", "之所以", "大概是觉得", "大概是因为", "也许是因为",
        "像是在证明", "像是在提醒", "像是在宣告", "仿佛在提醒", "仿佛在诉说", "仿佛在宣告",
        "某种意义上", "从某种意义上", "说白了就是", "说到底就是", "那是一种说不清的",
        "像某种无声的", "像一道无声的", "就像我们之间",
    ],
    "performative_signals": ["怎么说呢", "说真的吧", "害，", "算了吧，其实"],
    "press_cliche_signals": [
        "历史性突破", "零的突破", "站上世界之巅", "摘得桂冠",
        "打破了刻板印象", "书写了属于自己的传奇", "向世界证明了", "奏响了时代最强音",
    ],
    "ending_simile_nouns": ["岁月", "青春", "时光", "命运", "人生", "告别", "防线", "牵挂", "距离", "答案", "雨季"],
    "rule_echo_nouns": ["野狗", "口头禅", "表演松弛", "演松弛", "伪松弛"],
    "qna_roles": ["记者", "主持人", "媒体人", "访谈者", "主播", "撰稿人"],
    "known_interviewer_names": ["张小珺", "董倩"],
}


@functools.lru_cache(maxsize=1)
def load_signal_patterns() -> dict[str, Any]:
    cfg = dict(_FALLBACK_SIGNALS)
    if SIGNALS_CONFIG_PATH.exists():
        loaded = json.loads(SIGNALS_CONFIG_PATH.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            cfg.update(loaded)

    psych = tuple(cfg["psych_signals"])
    perf = tuple(cfg["performative_signals"])
    cliches = tuple(cfg["press_cliche_signals"])
    end_nouns = "|".join(re.escape(x) for x in cfg["ending_simile_nouns"])
    rule_nouns = "|".join(re.escape(x) for x in cfg["rule_echo_nouns"])
    roles_all = list(cfg.get("qna_roles", [])) + list(cfg.get("known_interviewer_names", []))
    roles_pat = "|".join(re.escape(x) for x in roles_all if x)
    pure_roles_pat = "|".join(re.escape(x) for x in cfg.get("qna_roles", ["记者", "主持人", "媒体"]))

    return {
        "PSYCH_SIGNALS": psych,
        "PERFORMATIVE_SIGNALS": perf,
        "PRESS_CLICHE_SIGNALS": cliches,
        "PSYCH_RE": re.compile("|".join(re.escape(s) for s in sorted(psych, key=len, reverse=True))),
        "PERF_RE": re.compile("|".join(re.escape(s) for s in sorted(perf, key=len, reverse=True))),
        "PRESS_CLICHE_RE": re.compile("|".join(re.escape(s) for s in sorted(cliches, key=len, reverse=True))),
        "ENDING_SIMILE_RE": re.compile(rf"(?:就像|仿佛|如同|好似)[^。！？!?\n]{{0,28}}(?:{end_nouns})"),
        "RULE_ECHO_RE": re.compile(rf"(?:不要|严禁|切忌|禁止)[^。！？!?\n]{{0,30}}(?:{rule_nouns})"),
        "QNA_SCAFFOLD_RE": re.compile(
            rf"(?:{roles_pat})[^。！？!?\n]{{0,20}}(?:问他|问她|问道|追问|提问|问起|问过|问[：:，“\"])"
            r"|(?:在接受|接受)[^。！？!?\n]{0,22}(?:专访|采访)时"
            rf"|(?:对|向)(?:{pure_roles_pat})[^。！？!?\n]{{0,12}}(?:回忆|坦言|表示|透露)"
            r"|^记者[：:]",
            re.MULTILINE,
        ),
    }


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


def parse_tolerant_json(raw: str) -> Any:
    """Parse JSON cleanly even when wrapped in Markdown fences, commentary, or trailing commas."""
    s = (raw or "").strip()
    if not s:
        raise ValueError("Empty JSON input")
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass

    fence_m = re.search(r"```(?:json)?\s*([\s\S]*?)```", s, flags=re.IGNORECASE)
    candidate = fence_m.group(1).strip() if fence_m else s

    for open_ch, close_ch in (("{", "}"), ("[", "]")):
        start = candidate.find(open_ch)
        end = candidate.rfind(close_ch)
        if start != -1 and end > start:
            sliced = candidate[start : end + 1]
            cleaned = re.sub(r",\s*([}\]])", r"\1", sliced)
            try:
                return json.loads(cleaned)
            except json.JSONDecodeError:
                continue
    raise ValueError(f"Could not parse JSON payload from text: {s[:160]!r}")


def load_tolerant_json_file(path: Path | str) -> Any:
    return parse_tolerant_json(Path(path).read_text(encoding="utf-8"))


def build_revision_diff_summary(prev_text: str, new_text: str, max_hunks: int = 12) -> str:
    """Build a compact paragraph-level diff block so callback editors pinpoint localized edits immediately."""
    old_p = split_paragraphs(prev_text)
    new_p = split_paragraphs(new_text)
    if old_p == new_p:
        return "（本轮正文与上一版逐段完全一致，无文字改动）"

    sm = difflib.SequenceMatcher(None, old_p, new_p)
    unchanged = 0
    hunks: list[str] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            unchanged += i2 - i1
            continue
        if len(hunks) >= max_hunks:
            hunks.append("- ……（其余改动请直接对照下方完整新稿）")
            break
        if tag == "replace":
            old_snip = " / ".join(old_p[i1:i2])
            new_snip = " / ".join(new_p[j1:j2])
            hunks.append(
                f"- [修改 · 原第 {i1 + 1}–{i2} 段 → 新第 {j1 + 1}–{j2} 段]\n"
                f"  原稿：{old_snip[:240]}{'…' if len(old_snip) > 240 else ''}\n"
                f"  新稿：{new_snip[:240]}{'…' if len(new_snip) > 240 else ''}"
            )
        elif tag == "delete":
            old_snip = " / ".join(old_p[i1:i2])
            hunks.append(
                f"- [删减 · 原第 {i1 + 1}–{i2} 段]\n"
                f"  已删：{old_snip[:220]}{'…' if len(old_snip) > 220 else ''}"
            )
        elif tag == "insert":
            new_snip = " / ".join(new_p[j1:j2])
            hunks.append(
                f"- [新增 · 新第 {j1 + 1}–{j2} 段]\n"
                f"  新增：{new_snip[:220]}{'…' if len(new_snip) > 220 else ''}"
            )

    header = f"共保留 {unchanged} 段未动，定位到 {len(hunks)} 处段落级变更："
    return header + "\n" + "\n".join(hunks)


def detect_track_and_genre(
    prompt_text: str,
    has_source_draft: bool = False,
    requested_track: str = "auto",
    requested_genre: str = "auto",
) -> tuple[str, str, str]:
    p = (prompt_text or "").strip()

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


def scan_text(text: str) -> dict[str, Any]:
    pats = load_signal_patterns()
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
        m = pats["PSYCH_RE"].search(sent)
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

    perf_hits = [m.group() for m in pats["PERF_RE"].finditer(text)]
    ending_echo = []
    if body_paras:
        last_p = body_paras[-1]
        for m in pats["ENDING_SIMILE_RE"].finditer(last_p):
            ending_echo.append(m.group())

    rule_echo = [m.group() for m in pats["RULE_ECHO_RE"].finditer(text)]
    qna_hits = [m.group().strip() for m in pats["QNA_SCAFFOLD_RE"].finditer(text)]
    press_cliches = [m.group() for m in pats["PRESS_CLICHE_RE"].finditer(text)]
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


def cmd_scan(args: argparse.Namespace) -> int:
    text = Path(args.file).read_text(encoding="utf-8")
    print(json.dumps(scan_text(text), ensure_ascii=False, indent=2))
    return 0
