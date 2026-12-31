# -*- coding: utf-8 -*-
"""Publication-grade HTML typesetting renderer (externalized template, single-pass substitution, verse & auto-TOC)."""
from __future__ import annotations

import argparse
import functools
import html
import json
from pathlib import Path
import re

from .scanner import (
    SKILL_ROOT,
    count_non_ws,
    load_tolerant_json_file,
    split_paragraphs,
)

TEMPLATE_PATH = SKILL_ROOT / "assets" / "reader_template.html"

PRESET_KEYS = ("weread", "classic", "duku", "modern", "vertical", "spread")
CN_ACT_NUMS = ("一", "二", "三", "四", "五", "六", "七", "八", "九", "十")

_PRESET_DEFAULTS = {
    "weread":   {"mode": "paged",    "two_cols": True,  "font": "serif", "tier": "std", "fs": "16.5px", "lh": "31px", "spacing": "grid"},
    "classic":  {"mode": "scroll",   "two_cols": False, "font": "serif", "tier": "med", "fs": "18px",   "lh": "34px", "spacing": "airy"},
    "duku":     {"mode": "scroll",   "two_cols": False, "font": "serif", "tier": "med", "fs": "18px",   "lh": "34px", "spacing": "airy"},
    "modern":   {"mode": "scroll",   "two_cols": False, "font": "sans",  "tier": "std", "fs": "16.5px", "lh": "31px", "spacing": "airy"},
    "vertical": {"mode": "vertical", "two_cols": False, "font": "serif", "tier": "med", "fs": "18px",   "lh": "34px", "spacing": "airy"},
}

_SEP_RE = re.compile(r"^(\*\s*){3,}$|^(-+\s*)$")
_SPEAKER_OPEN_RE = re.compile(r"^([\u4e00-\u9fffA-Za-z0-9]{1,8})：")
_MD_HEAD_RE = re.compile(r"^#{1,4}\s+(.+)$")


@functools.lru_cache(maxsize=1)
def get_reader_template() -> str:
    return TEMPLATE_PATH.read_text(encoding="utf-8")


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


def _infer_auto_act_notes(body_blocks: list[str], is_verse_work: bool) -> dict[int, tuple[str, str]]:
    """Automatically infer TOC/act headings from verse track headers, Markdown headings, or uniform speaker prefixes."""
    act_starts: list[tuple[int, int]] = []  # (marker_block_idx, first_content_block_idx)
    if not body_blocks:
        return {}

    # Find each act's marker block index (0 for act 1, separator block index for subsequent acts)
    first_content_idx = next((i for i, b in enumerate(body_blocks) if not _SEP_RE.match(b)), None)
    if first_content_idx is not None:
        act_starts.append((0, first_content_idx))
    for i, blk in enumerate(body_blocks):
        if _SEP_RE.match(blk):
            nxt = next((j for j in range(i + 1, len(body_blocks)) if not _SEP_RE.match(body_blocks[j])), None)
            if nxt is not None:
                act_starts.append((i, nxt))

    if len(act_starts) < 2:
        return {}

    inferred: dict[int, tuple[str, str]] = {}

    # Check if every act starts with a uniform `<Speaker>：` prefix (e.g. 唐僧：... * * * 孙悟空：...)
    speaker_matches = [_SPEAKER_OPEN_RE.match(body_blocks[c_idx]) for _, c_idx in act_starts]
    all_speakers = all(m is not None for m in speaker_matches)

    for seq_num, (marker_idx, content_idx) in enumerate(act_starts, start=1):
        first_blk = body_blocks[content_idx].strip()
        lines = [ln.strip() for ln in first_blk.splitlines() if ln.strip()]
        if len(lines) == 1:
            md_m = _MD_HEAD_RE.match(lines[0])
            if md_m:
                raw_h = md_m.group(1).strip()
                if "·" in raw_h:
                    left, right = [x.strip() for x in raw_h.split("·", 1)]
                    inferred[marker_idx] = (left, right)
                else:
                    inferred[marker_idx] = (raw_h, "")
                continue
            if is_verse_work and count_non_ws(lines[0]) <= 24:
                raw_h = lines[0]
                if "·" in raw_h:
                    left, right = [x.strip() for x in raw_h.split("·", 1)]
                    inferred[marker_idx] = (left, right)
                else:
                    inferred[marker_idx] = (raw_h, "")
                continue
        if all_speakers:
            sp_name = _SPEAKER_OPEN_RE.match(first_blk).group(1)  # type: ignore[union-attr]
            cn = CN_ACT_NUMS[seq_num - 1] if seq_num <= len(CN_ACT_NUMS) else str(seq_num)
            inferred[marker_idx] = (f"第{cn}席 · {sp_name}", "")

    return inferred


def _render_manuscript_blocks(
    body_blocks: list[str],
    auto_split_walls: bool = True,
    scene_breaks: set[int] | None = None,
    act_notes: dict[int, tuple[str, str]] | None = None,
) -> str:
    rendered_blocks: list[str] = []
    sb_set = scene_breaks or set()

    non_sep_blocks = [b for b in body_blocks if not _SEP_RE.match(b)]
    multi_line_cnt = sum(
        1 for b in non_sep_blocks if len([ln for ln in b.splitlines() if ln.strip()]) >= 2
    )
    is_verse_work = multi_line_cnt >= 5 and multi_line_cnt >= len(non_sep_blocks) * 0.5

    notes_map = dict(_infer_auto_act_notes(body_blocks, is_verse_work))
    if act_notes:
        notes_map.update(act_notes)

    has_multi_acts = bool(sb_set) or bool(notes_map) or any(_SEP_RE.match(b) for b in body_blocks)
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

    for idx, blk in enumerate(body_blocks):
        if idx > 0 and idx in sb_set and not need_act_open:
            act_seq += 1
            emit_act_marker(act_seq, idx, is_first=False)
            need_act_open = True

        if _SEP_RE.match(blk):
            if rendered_blocks and not need_act_open:
                act_seq += 1
                emit_act_marker(act_seq, idx, is_first=False)
                need_act_open = True
            continue

        if idx == 0 and need_act_open:
            emit_act_marker(1, 0, is_first=True)

        # Strip optional leading Markdown `#` on standalone section headers
        clean_blk = blk
        single_lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if need_act_open and len(single_lines) == 1:
            md_m = _MD_HEAD_RE.match(single_lines[0])
            if md_m and not is_verse_work:
                # Section title already captured in act-marker; skip printing raw '## ...' line
                continue
            elif md_m and is_verse_work:
                clean_blk = md_m.group(1).strip()

        has_explicit_lines = len([ln for ln in clean_blk.splitlines() if ln.strip()]) >= 2
        sub_paras = (
            [clean_blk]
            if (is_verse_work or has_explicit_lines or not auto_split_walls)
            else split_long_paragraph_if_needed(clean_blk)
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


def _single_pass_replace(template: str, replacements: dict[str, str]) -> str:
    """Replace all template tokens in a single regex scan so manuscript text containing token names is never re-expanded."""
    pattern = re.compile("|".join(re.escape(k) for k in sorted(replacements, key=len, reverse=True)))
    return pattern.sub(lambda m: replacements[m.group(0)], template)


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
    primary_shared_html = ""
    secondary_shared_slot = ""
    if notes_lines:
        li_joined = "".join(f"<li>{html.escape(n)}</li>" for n in notes_lines if n.strip())
        if li_joined:
            primary_shared_html = f'\n                <ul class="colophon-list" id="litbar-primary-colophon">{li_joined}</ul>'
            secondary_shared_slot = '\n                <div class="shared-colophon-slot"></div>'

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

        shared_colophon_part = primary_shared_html if idx == 0 else secondary_shared_slot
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
            f"{shared_colophon_part}\n"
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

    replacements = {
        "__PAGE_TITLE__": page_title,
        "__DEFAULT_PRESET__": canon_preset,
        "__DEFAULT_MODE__": resolved_mode,
        "__INITIAL_ROOT_CLASS__": init_root_cls,
        "__INITIAL_BODY_CLASS__": init_body_cls,
        "__STUDIO_HIDDEN_CLS__": studio_hidden_cls,
        "__INITIAL_SPREAD_COLS__": init_spread_cols,
        "__INITIAL_FS__": p_cfg["fs"],
        "__INITIAL_LH__": p_cfg["lh"],
        "__INITIAL_TIER__": p_cfg["tier"],
        "__INITIAL_FONT_CLASS__": p_cfg["font"],
        "__INITIAL_SPACING__": p_cfg["spacing"],
        "__PREFER_TWO_COLS__": prefer_two_cols,
        "__INITIAL_TITLE__": initial_running_title,
        "__EDITION_DOCK_HTML__": edition_dock_html,
        "__PANES_HTML__": "\n".join(panes_html_parts),
        "__EDITION_META_JSON__": json.dumps(edition_meta, ensure_ascii=False),
        "__INITIAL_EDITION__": html.escape(first_ed["key"]),
    }
    return _single_pass_replace(get_reader_template(), replacements)


def cmd_render_html(args: argparse.Namespace) -> int:
    notes_lines = None
    if args.notes_file:
        notes_lines = [ln.strip() for ln in Path(args.notes_file).read_text(encoding="utf-8").splitlines() if ln.strip()]

    editions_payload = None
    raw_text = ""
    if getattr(args, "editions_json", None):
        editions_payload = load_tolerant_json_file(args.editions_json)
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
