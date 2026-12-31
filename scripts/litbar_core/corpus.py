# -*- coding: utf-8 -*-
"""Corpus manifest management, 15-style taxonomy routing, quality hygiene validation, and balanced recommendation."""
from __future__ import annotations

import argparse
import functools
import json
from pathlib import Path
import re
from typing import Any

from .scanner import (
    DEFAULT_CORPUS_DIR,
    MIN_CORPUS_PER_GENRE,
    MIN_EXEMPLARS_PER_RUN,
    SKILL_ROOT,
    count_non_ws,
    sha256_text,
)

STYLE_TAXONOMY_PATH = SKILL_ROOT / "config" / "style_taxonomy.json"

_INTERWIKI_LINE_RE = re.compile(r"^[a-z]{2,3}(?:-[a-z]{2,4})?:[^\s].+$")
_DISAMBIG_MARKERS = ("{{disambig", "{{versions", "may refer to:", "消歧义页", "重定向页")
_LICENSE_LEAK_MARKERS = ("Public domainPublic domain", "维基媒体基金会的有限例外")


@functools.lru_cache(maxsize=1)
def load_style_taxonomy() -> dict[str, Any]:
    if STYLE_TAXONOMY_PATH.exists():
        return json.loads(STYLE_TAXONOMY_PATH.read_text(encoding="utf-8"))
    return {"version": 1, "genres": {}}


def get_genre_styles(genre_id: str) -> list[dict[str, Any]]:
    tax = load_style_taxonomy()
    return list(tax.get("genres", {}).get(genre_id, {}).get("styles", []))


def get_all_style_map() -> dict[str, dict[str, Any]]:
    tax = load_style_taxonomy()
    out: dict[str, dict[str, Any]] = {}
    for gid, ginfo in tax.get("genres", {}).items():
        for st in ginfo.get("styles", []):
            out[st["id"]] = {**st, "genre": gid}
    return out


def detect_preferred_styles(
    genre_id: str,
    prompt_text: str,
    requested_style: str = "auto",
) -> list[dict[str, Any]]:
    """Detect 1-2 best-matching style categories within genre_id from user prompt or explicit --style."""
    all_map = get_all_style_map()
    g_styles = get_genre_styles(genre_id)
    if requested_style and requested_style != "auto":
        if requested_style not in all_map:
            valid = sorted(all_map.keys())
            raise ValueError(f"Unknown style '{requested_style}'. Valid styles: {valid}")
        st_info = all_map[requested_style]
        return [st_info]

    if not g_styles:
        return []

    p_low = (prompt_text or "").lower()
    scored: list[tuple[int, int, dict[str, Any]]] = []
    for idx, st in enumerate(g_styles):
        score = 0
        for kw in st.get("keywords", []):
            if kw.lower() in p_low:
                score += 3 if len(kw) >= 2 else 1
        for tok in re.split(r"[·、/\s]+", st.get("label", "")):
            if len(tok) >= 2 and tok.lower() in p_low:
                score += 2
        if score > 0:
            scored.append((score, -idx, {**st, "genre": genre_id}))

    scored.sort(reverse=True)
    return [item[2] for item in scored[:2]]


def infer_style_for_record(genre_id: str, title: str, tags: list[str], explicit_style: str = "") -> tuple[str, str]:
    g_styles = get_genre_styles(genre_id)
    by_id = {s["id"]: s["label"] for s in g_styles}
    if explicit_style and explicit_style != "auto":
        all_map = get_all_style_map()
        if explicit_style not in all_map:
            raise ValueError(f"Unknown style '{explicit_style}'. Valid styles: {sorted(all_map.keys())}")
        return explicit_style, all_map[explicit_style]["label"]

    probe = f"{title} {' '.join(tags)}"
    matched = detect_preferred_styles(genre_id, probe, requested_style="auto")
    if matched:
        return matched[0]["id"], matched[0]["label"]
    if g_styles:
        return g_styles[0]["id"], g_styles[0]["label"]
    return "general", "通用现代文学"


def length_tier_of(char_count: int) -> str:
    if char_count < 4000:
        return "short"
    if char_count <= 16000:
        return "medium"
    return "long"


def strip_exemplar_header(raw_txt: str) -> str:
    lines = (raw_txt or "").strip().splitlines()
    idx = 0
    while idx < len(lines) and lines[idx].startswith(("【篇名】", "【作者】", "【来源】")):
        idx += 1
    return "\n".join(lines[idx:]).strip()


def validate_exemplar_quality(raw_txt: str, path_hint: str = "") -> None:
    """Reject short snippets, wiki disambiguation/interwiki dumps, license footers, and non-ASCII filenames."""
    if path_hint:
        fname = Path(path_hint).name
        if not all(ord(c) < 128 for c in fname):
            raise ValueError(f"Corpus filename must be pure ASCII for cross-platform safety: {fname}")

    total_chars = count_non_ws(raw_txt)
    if total_chars < 140:
        raise ValueError("Exemplar text is too short (< 140 chars); must be genuine full-text original, not a snippet.")

    body = strip_exemplar_header(raw_txt)
    body_chars = count_non_ws(body)
    if body_chars < 120:
        raise ValueError("Exemplar body text (excluding metadata header) is too short (< 120 chars).")

    for leak in _LICENSE_LEAK_MARKERS:
        if leak in body:
            raise ValueError(f"Exemplar contains uncleaned wiki license boilerplate ('{leak}'); strip license footer.")

    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    interwiki_cnt = sum(1 for ln in lines if _INTERWIKI_LINE_RE.match(ln))
    if interwiki_cnt >= 4 or (interwiki_cnt >= 2 and body_chars < 2500):
        raise ValueError(
            f"Exemplar appears to be a wiki disambiguation/interwiki stub ({interwiki_cnt} interwiki links found); provide authentic full text."
        )

    low_body = body.lower()
    if body_chars < 2500 and any(m in low_body for m in _DISAMBIG_MARKERS):
        raise ValueError("Exemplar contains wiki disambiguation markers rather than full literary text.")


def load_manifest(corpus_dir: Path = DEFAULT_CORPUS_DIR) -> dict:
    mpath = Path(corpus_dir) / "manifest.json"
    if not mpath.exists():
        return {
            "version": 3,
            "min_read_per_run": MIN_EXEMPLARS_PER_RUN,
            "classical_chinese_count": 0,
            "nobel_works_count": 0,
            "nobel_laureates_count": 0,
            "nobel_by_genre": {},
            "counts_by_genre": {},
            "counts_by_style": {},
            "total_exemplars": 0,
            "exemplars": [],
        }
    return json.loads(mpath.read_text(encoding="utf-8"))


def _is_nobel_record(rec: dict) -> bool:
    if rec.get("nobel"):
        return True
    return any("诺贝尔" in t or "诺奖" in t for t in rec.get("tags", []))


def save_manifest(corpus_dir: Path, records: list[dict]) -> dict:
    corpus_dir = Path(corpus_dir)
    records.sort(key=lambda r: (r["genre"], r.get("style", ""), r["id"]))
    counts: dict[str, int] = {}
    style_counts: dict[str, int] = {}
    nobel_by_genre: dict[str, int] = {}
    nobel_works = 0
    nobel_authors: set[str] = set()

    for r in records:
        g = r["genre"]
        counts[g] = counts.get(g, 0) + 1
        if not r.get("style") or not r.get("style_name"):
            st_id, st_label = infer_style_for_record(g, r.get("title", ""), r.get("tags", []))
            r["style"] = st_id
            r["style_name"] = st_label
        st_key = r["style"]
        style_counts[st_key] = style_counts.get(st_key, 0) + 1
        if _is_nobel_record(r):
            r["nobel"] = True
            nobel_works += 1
            nobel_by_genre[g] = nobel_by_genre.get(g, 0) + 1
            nobel_authors.add(r["author"])

    manifest = {
        "version": 3,
        "min_read_per_run": MIN_EXEMPLARS_PER_RUN,
        "classical_chinese_count": 0,
        "nobel_works_count": nobel_works,
        "nobel_laureates_count": len(nobel_authors),
        "nobel_by_genre": nobel_by_genre,
        "counts_by_genre": counts,
        "counts_by_style": style_counts,
        "total_exemplars": len(records),
        "exemplars": records,
    }
    corpus_dir.mkdir(parents=True, exist_ok=True)
    (corpus_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def recommend_from_corpus(
    manifest: dict,
    genre_id: str,
    prompt_text: str,
    top_k: int = 10,
    preferred_style: str = "auto",
) -> tuple[list[dict], list[dict]]:
    pool = [r for r in manifest.get("exemplars", []) if r["genre"] == genre_id]
    if not pool:
        pool = list(manifest.get("exemplars", []))

    matched_styles = detect_preferred_styles(genre_id, prompt_text, requested_style=preferred_style)
    primary_style = matched_styles[0]["id"] if matched_styles else None
    secondary_style = matched_styles[1]["id"] if len(matched_styles) > 1 else None

    p_low = (prompt_text or "").lower()

    def score_item(rec: dict) -> tuple[int, int, int, int]:
        style_boost = 0
        rec_st = rec.get("style")
        if primary_style and rec_st == primary_style:
            style_boost = 8
        elif secondary_style and rec_st == secondary_style:
            style_boost = 4

        hits = 0
        for t in rec.get("tags", []):
            for tok in re.split(r"[、/·\s]+", t):
                if len(tok) >= 2 and tok.lower() in p_low:
                    hits += 3
        if rec["author"].lower() in p_low or rec["title"].lower() in p_low:
            hits += 5
        nobel_bonus = 1 if _is_nobel_record(rec) else 0
        return (style_boost + hits, style_boost, nobel_bonus, -abs(rec.get("char_count", 10000) - 9500))

    ranked = sorted(pool, key=score_item, reverse=True)

    # Balance distinct authors, cap >18k heavy texts in top-5 to <=2, and preserve cross-style richness in top_k
    selected: list[dict] = []
    deferred: list[dict] = []
    author_counts: dict[str, int] = {}
    style_counts: dict[str, int] = {}
    long_in_top5 = 0
    max_per_primary_style = max(4, top_k - 3) if (preferred_style == "auto") else top_k

    for rec in ranked:
        au = rec["author"]
        st = rec.get("style", "")
        is_heavy = rec.get("char_count", 0) > 18000
        if author_counts.get(au, 0) >= 2:
            deferred.append(rec)
            continue
        if primary_style and st == primary_style and style_counts.get(st, 0) >= max_per_primary_style:
            deferred.append(rec)
            continue
        if len(selected) < 5 and is_heavy and long_in_top5 >= 2:
            deferred.append(rec)
            continue
        selected.append(rec)
        author_counts[au] = author_counts.get(au, 0) + 1
        if st:
            style_counts[st] = style_counts.get(st, 0) + 1
        if len(selected) <= 5 and is_heavy:
            long_in_top5 += 1
        if len(selected) >= top_k:
            break

    if len(selected) < top_k:
        for rec in deferred:
            au = rec["author"]
            if author_counts.get(au, 0) >= 2 and len(selected) < top_k - 1:
                continue
            selected.append(rec)
            author_counts[au] = author_counts.get(au, 0) + 1
            if len(selected) >= top_k:
                break

    return selected, pool


def cmd_list_corpus(args: argparse.Namespace) -> int:
    corpus_dir = Path(args.corpus_dir).resolve()
    manifest = load_manifest(corpus_dir)
    items = manifest.get("exemplars", [])
    if args.genre:
        items = [r for r in items if r["genre"] == args.genre]
    if getattr(args, "style", None):
        all_styles = get_all_style_map()
        if args.style not in all_styles:
            raise ValueError(f"Unknown style '{args.style}'. Valid styles: {sorted(all_styles.keys())}")
        items = [r for r in items if r.get("style") == args.style]

    if args.check_minimums:
        counts = manifest.get("counts_by_genre", {})
        for req_g in ("profile", "fiction", "creative"):
            cnt = counts.get(req_g, 0)
            if cnt < MIN_CORPUS_PER_GENRE:
                raise ValueError(f"Genre '{req_g}' has only {cnt} originals (< required {MIN_CORPUS_PER_GENRE})")
        for r in manifest.get("exemplars", []):
            fp = corpus_dir / r["path"]
            if not fp.exists():
                raise ValueError(f"Missing corpus file: {fp}")
            raw_txt = fp.read_text(encoding="utf-8")
            validate_exemplar_quality(raw_txt, path_hint=r["path"])

    payload: dict[str, Any] = {
        "corpus_dir": str(corpus_dir),
        "min_read_per_run": MIN_EXEMPLARS_PER_RUN,
        "counts_by_genre": manifest.get("counts_by_genre", {}),
        "counts_by_style": manifest.get("counts_by_style", {}),
        "total_exemplars": manifest.get("total_exemplars", 0),
        "matching_count": len(items),
    }
    if getattr(args, "group_by_style", False):
        grouped: dict[str, list[dict[str, Any]]] = {}
        for r in items:
            sk = f"{r['genre']}/{r.get('style', 'general')} ({r.get('style_name', '通用')})"
            grouped.setdefault(sk, []).append(
                {
                    "id": r["id"],
                    "title": r["title"],
                    "author": r["author"],
                    "lang": r["lang"],
                    "chars": r["char_count"],
                    "nobel": bool(r.get("nobel")),
                    "tags": r.get("tags", []),
                }
            )
        payload["grouped_by_style"] = grouped
    else:
        payload["exemplars"] = items if args.verbose else [
            {
                "id": r["id"],
                "genre": r["genre"],
                "style": r.get("style", ""),
                "style_name": r.get("style_name", ""),
                "title": r["title"],
                "author": r["author"],
                "lang": r.get("lang", ""),
                "chars": r["char_count"],
                "length_tier": length_tier_of(r.get("char_count", 0)),
                "tags": r.get("tags", []),
            }
            for r in items
        ]

    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def cmd_add_exemplar(args: argparse.Namespace) -> int:
    corpus_dir = Path(args.corpus_dir).resolve()
    manifest = load_manifest(corpus_dir)
    raw_txt = Path(args.file).read_text(encoding="utf-8").strip()
    if not re.match(r"^[a-z][a-z0-9_]{1,48}$", args.id):
        raise ValueError(f"Invalid exemplar id '{args.id}'")
    rel_path = f"{args.genre}/{args.id}.txt"
    validate_exemplar_quality(raw_txt, path_hint=rel_path)

    dest = corpus_dir / rel_path
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not raw_txt.startswith("【篇名】"):
        header = f"【篇名】{args.title}\n【作者】{args.author}\n【来源】{args.source_url or 'local'}\n\n"
        full_content = header + raw_txt + "\n"
    else:
        full_content = raw_txt + "\n"
    dest.write_text(full_content, encoding="utf-8")

    tags = [t.strip() for t in (args.tags or "").split(",") if t.strip()]
    req_style = getattr(args, "style", "") or ""
    style_id, style_name = infer_style_for_record(args.genre, args.title, tags, explicit_style=req_style)

    rec = {
        "id": args.id,
        "genre": args.genre,
        "style": style_id,
        "style_name": style_name,
        "title": args.title,
        "author": args.author,
        "lang": args.lang,
        "nobel": any("诺贝尔" in t or "诺奖" in t for t in tags),
        "tags": tags,
        "char_count": count_non_ws(full_content),
        "sha256": sha256_text(full_content),
        "path": rel_path,
        "source_url": args.source_url or "local",
    }
    existing = [r for r in manifest.get("exemplars", []) if r["id"] != args.id]
    existing.append(rec)
    updated = save_manifest(corpus_dir, existing)
    print(
        json.dumps(
            {
                "status": "exemplar-added",
                "exemplar": rec,
                "counts_by_genre": updated["counts_by_genre"],
                "counts_by_style": updated["counts_by_style"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0
