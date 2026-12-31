#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LitBar CLI v3: Mandatory >=5 full-text exemplar reading per run, 3-cut Latin-square race, subtractive double-blind guard, publication HTML."""
from __future__ import annotations

import argparse
import json
import sys

from litbar_core.corpus import (
    STYLE_TAXONOMY_PATH,
    cmd_add_exemplar,
    cmd_list_corpus,
    detect_preferred_styles,
    get_all_style_map,
    get_genre_styles,
    infer_style_for_record,
    length_tier_of,
    load_manifest,
    load_style_taxonomy,
    recommend_from_corpus,
    save_manifest,
    validate_exemplar_quality,
)
from litbar_core.pipeline import (
    build_cut_prompts,
    build_diagnose_prompt,
    build_live_study_prompt,
    build_trim_and_reader_prompts,
    cmd_finalize,
    cmd_init,
    cmd_prepare_cuts,
    cmd_prepare_guard,
    cmd_prepare_trim,
    cmd_prepare_vote,
    cmd_record_callback,
    cmd_record_study,
    cmd_register_cut,
    cmd_register_revision,
    cmd_tally_vote,
    default_reviewer_personas,
    format_tuning_forks,
    get_latin_orders,
    load_state,
    resolve_guard_winner,
    save_state,
    tally_latin_votes,
    write_prompt,
)
from litbar_core.renderer import (
    CN_ACT_NUMS,
    PRESET_KEYS,
    TEMPLATE_PATH,
    _render_manuscript_blocks,
    build_eyecare_html,
    cmd_render_html,
    get_reader_template,
    split_long_paragraph_if_needed,
)
from litbar_core.scanner import (
    DEFAULT_CORPUS_DIR,
    GENRE_KEYWORDS,
    MIN_CORPUS_PER_GENRE,
    MIN_DISTINCT_AUTHORS_PER_RUN,
    MIN_EXEMPLARS_PER_RUN,
    SIGNALS_CONFIG_PATH,
    SKILL_ROOT,
    TRACKS,
    build_revision_diff_summary,
    check_cut_brief_independence,
    cmd_scan,
    count_non_ws,
    detect_cross_cut_collisions,
    detect_track_and_genre,
    load_signal_patterns,
    load_tolerant_json_file,
    normalize_for_substring,
    parse_tolerant_json,
    scan_text,
    sha256_text,
    split_paragraphs,
)

__all__ = [
    "CN_ACT_NUMS",
    "DEFAULT_CORPUS_DIR",
    "GENRE_KEYWORDS",
    "MIN_CORPUS_PER_GENRE",
    "MIN_DISTINCT_AUTHORS_PER_RUN",
    "MIN_EXEMPLARS_PER_RUN",
    "PRESET_KEYS",
    "SIGNALS_CONFIG_PATH",
    "SKILL_ROOT",
    "STYLE_TAXONOMY_PATH",
    "TEMPLATE_PATH",
    "TRACKS",
    "_render_manuscript_blocks",
    "build_cut_prompts",
    "build_diagnose_prompt",
    "build_eyecare_html",
    "build_live_study_prompt",
    "build_parser",
    "build_revision_diff_summary",
    "build_trim_and_reader_prompts",
    "check_cut_brief_independence",
    "cmd_add_exemplar",
    "cmd_finalize",
    "cmd_init",
    "cmd_list_corpus",
    "cmd_prepare_cuts",
    "cmd_prepare_guard",
    "cmd_prepare_trim",
    "cmd_prepare_vote",
    "cmd_record_callback",
    "cmd_record_study",
    "cmd_register_cut",
    "cmd_register_revision",
    "cmd_render_html",
    "cmd_scan",
    "cmd_tally_vote",
    "count_non_ws",
    "default_reviewer_personas",
    "detect_cross_cut_collisions",
    "detect_preferred_styles",
    "detect_track_and_genre",
    "format_tuning_forks",
    "get_all_style_map",
    "get_genre_styles",
    "get_latin_orders",
    "get_reader_template",
    "infer_style_for_record",
    "length_tier_of",
    "load_manifest",
    "load_signal_patterns",
    "load_state",
    "load_style_taxonomy",
    "load_tolerant_json_file",
    "main",
    "normalize_for_substring",
    "parse_tolerant_json",
    "recommend_from_corpus",
    "resolve_guard_winner",
    "save_manifest",
    "save_state",
    "scan_text",
    "sha256_text",
    "split_long_paragraph_if_needed",
    "split_paragraphs",
    "tally_latin_votes",
    "validate_exemplar_quality",
    "write_prompt",
]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    p_lc = sub.add_parser("list-corpus", help="List full-text original masterpieces in LitBar corpus")
    p_lc.add_argument("--corpus-dir", default=str(DEFAULT_CORPUS_DIR))
    p_lc.add_argument("--genre")
    p_lc.add_argument("--style", help="Filter by 15-category style ID (e.g. rhythm_lyric_rap, iceberg_minimal)")
    p_lc.add_argument("--group-by-style", action="store_true", help="Group output by genre/style category")
    p_lc.add_argument("--verbose", action="store_true")
    p_lc.add_argument("--check-minimums", action="store_true")
    p_lc.set_defaults(func=cmd_list_corpus)

    p_ae = sub.add_parser("add-exemplar", help="Add a full-text original masterpiece into corpus")
    p_ae.add_argument("--corpus-dir", default=str(DEFAULT_CORPUS_DIR))
    p_ae.add_argument("--genre", required=True)
    p_ae.add_argument("--style", default="auto", help="Style category ID within genre (default: auto-inferred)")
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
    p_init.add_argument("--style", default="auto", help="Preferred style category ID (or 'auto' to detect from prompt)")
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

    p_pvote = sub.add_parser("prepare-vote", help="Generate 6-seat dual-panel cyclic Latin-square voter prompts")
    p_pvote.add_argument("work_dir")
    p_pvote.set_defaults(func=cmd_prepare_vote)

    p_tvote = sub.add_parser("tally-vote", help="Tally cyclic votes or human choice to select v1")
    p_tvote.add_argument("work_dir")
    p_tvote.add_argument("--votes")
    p_tvote.add_argument("--votes-dir", help="Optional directory containing individual reader_1..3 / editor_1..3 reply files")
    p_tvote.add_argument("--human-choice")
    p_tvote.set_defaults(func=cmd_tally_vote)

    p_trim = sub.add_parser("prepare-trim", help="Scan v1 and generate subtractive review + blind reader prompts")
    p_trim.add_argument("work_dir")
    p_trim.add_argument("--source-file")
    p_trim.set_defaults(func=cmd_prepare_trim)

    p_rrev = sub.add_parser("register-revision", help="Register revision round k (capped at max_revisions=3) and build diff-assisted callback prompts")
    p_rrev.add_argument("work_dir")
    p_rrev.add_argument("--file", required=True)
    p_rrev.add_argument("--allow-expansion", action="store_true")
    p_rrev.set_defaults(func=cmd_register_revision)

    p_rcb = sub.add_parser("record-callback", help="Record original editor & reader callback verdict; trigger next round (<=3) or advance to guard")
    p_rcb.add_argument("work_dir")
    p_rcb.add_argument("--verdict-file")
    p_rcb.add_argument("--editor-file", help="Optional separate file containing raw editor callback JSON reply")
    p_rcb.add_argument("--reader-file", help="Optional separate file containing raw reader callback JSON reply")
    p_rcb.set_defaults(func=cmd_record_callback)

    p_guard = sub.add_parser("prepare-guard", help="Validate latest revision and build 4-vote dual-panel double-blind guard prompts")
    p_guard.add_argument("work_dir")
    p_guard.add_argument("--v2-file")
    p_guard.add_argument("--allow-expansion", action="store_true")
    p_guard.set_defaults(func=cmd_prepare_guard)

    p_fin = sub.add_parser("finalize", help="Resolve double-blind guard or early exit and write deliverable")
    p_fin.add_argument("work_dir")
    p_fin.add_argument("--guard-votes")
    p_fin.add_argument("--guard-dir", help="Optional directory containing editor_fwd/rev & reader_fwd/rev reply files")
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
