#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Verify repository links/anchors and rebuild LitBar v3 WeRead HTML showcases from Markdown sources."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import litbar_cli as cli  # noqa: E402

RAW_PREFIX = "https://raw.githubusercontent.com/BobbyYue/litbar/main/"


def extract_story_from_md(md_path: Path) -> tuple[str, list[str]]:
    """Extract clean manuscript text (title + body with * * * separators) and colophon bullets from an example .md page."""
    raw = md_path.read_text(encoding="utf-8").strip()
    lines = raw.splitlines()
    title = ""
    idx = 0
    if lines and lines[0].startswith("# "):
        title = lines[0][2:].strip()
        idx = 1

    body_lines: list[str] = []
    notes_lines: list[str] = []
    in_notes = False

    while idx < len(lines):
        ln = lines[idx]
        stripped = ln.strip()
        if stripped.startswith("## ") and any(k in stripped for k in ("出处", "审校记录", "素材来源")):
            in_notes = True
            idx += 1
            continue
        if not in_notes:
            # Skip top navigation blockquotes (`> ...`) right under `# Title`
            if not body_lines and (not stripped or stripped.startswith(">")):
                idx += 1
                continue
            if stripped == "---":
                body_lines.append("* * *")
            elif stripped.startswith("### "):
                body_lines.append(stripped[4:].strip())
            else:
                cleaned = re.sub(r"<br\s*/?>\s*$", "", ln)
                body_lines.append(cleaned)
        else:
            if stripped.startswith("- "):
                item = re.sub(r"\*\*([^*]+)\*\*", r"\1", stripped[2:].strip())
                item = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", item)
                notes_lines.append(item)
        idx += 1

    manuscript = (title + "\n\n" + "\n".join(body_lines).strip()).strip()
    return manuscript, notes_lines


def verify_repo_links(repo_root: Path = REPO_ROOT) -> list[str]:
    errors: list[str] = []
    md_files = [repo_root / "README.md"] + sorted((repo_root / "examples").rglob("*.md"))

    def gh_slug(h: str) -> str:
        s = h.strip().lower()
        s = re.sub(r"[^\w\u4e00-\u9fff\- ]+", "", s)
        return s.replace(" ", "-")

    for mf in md_files:
        txt = mf.read_text(encoding="utf-8")
        anchors = set(re.findall(r'<a id="([^"]+)"', txt))
        for hm in re.finditer(r"^#{1,6}\s+(.+)$", txt, flags=re.M):
            anchors.add(gh_slug(hm.group(1)))

        for m in re.finditer(r"\]\(([^)]+)\)", txt):
            target = m.group(1).strip()
            if target.startswith("#"):
                if target[1:] not in anchors:
                    errors.append(f"{mf.relative_to(repo_root)}: broken anchor {target}")
            elif target.startswith(RAW_PREFIX):
                rel = target[len(RAW_PREFIX) :]
                if not (repo_root / rel).exists():
                    errors.append(f"{mf.relative_to(repo_root)}: missing raw target {rel}")
            elif target.startswith(("http://", "https://")):
                continue
            else:
                rel_part = target.split("#")[0]
                if rel_part and not (mf.parent / rel_part).exists():
                    errors.append(f"{mf.relative_to(repo_root)}: missing relative file {rel_part}")
    return errors


def rebuild_v3_showcases(repo_root: Path = REPO_ROOT) -> list[str]:
    ex = repo_root / "examples"
    specs = [
        # 1. Dual-perspective short stories
        {
            "type": "single",
            "md": ex / "guo-qi-yi-tian/README.md",
            "out": ex / "guo-qi-yi-tian/guo-qi-yi-tian.html",
            "kicker": "LITBAR · 双视角短篇集",
            "subtitle": "男方留守视角（第一人称）：两箱酸橘子、过期一天的牛里脊与五分钟置顶",
        },
        {
            "type": "single",
            "md": ex / "guo-qi-yi-tian/mo-ren-di-zhi.md",
            "out": ex / "guo-qi-yi-tian/mo-ren-di-zhi.html",
            "kicker": "LITBAR · 双视角短篇集",
            "subtitle": "女方出走视角（第三人称限知）：夹层冷场与忘改默认地址的那碗香菜米线",
        },
        {
            "type": "dual",
            "out": ex / "guo-qi-yi-tian/dual-stories.html",
            "kicker": "双视角短篇合辑",
            "items": [
                {
                    "key": "guo_qi_yi_tian",
                    "md": ex / "guo-qi-yi-tian/README.md",
                    "label": "《过期一天》 · 男方留守视角",
                    "short_label": "《过期一天》",
                    "tag": "第一人称灾后起居线 · 双席盲选胜出 · 4:0双盲定稿",
                    "subtitle": "男方留守视角：两箱酸橘子、过期一天的牛里脊与五分钟置顶",
                },
                {
                    "key": "mo_ren_di_zhi",
                    "md": ex / "guo-qi-yi-tian/mo-ren-di-zhi.md",
                    "label": "《默认地址》 · 女方出走视角",
                    "short_label": "《默认地址》",
                    "tag": "第三人称贴身限知线 · 双席盲选胜出 · 4:0双盲定稿",
                    "subtitle": "女方出走视角：夹层冷场与忘改默认地址的那碗香菜米线",
                },
            ],
        },
        # 2. Deng Yu v3 nonfiction profiles
        {
            "type": "single",
            "md": ex / "deng-yu/ba-hang-yu-liang-bai-ye.md",
            "out": ex / "deng-yu/ba-hang-yu-liang-bai-ye.html",
            "kicker": "LITBAR · 纪实人物特写",
            "subtitle": "从《锦瑟》八行、巴黎一周无笔记到“人类可读版本”",
        },
        {
            "type": "single",
            "md": ex / "deng-yu/zhui-yi-lie-huo-che.md",
            "out": ex / "deng-yu/zhui-yi-lie-huo-che.html",
            "kicker": "LITBAR · 纪实人物特写",
            "subtitle": "师友与同行群像线：从黑板前沉默一刻钟到 2026 年的分岔路口",
        },
        {
            "type": "dual",
            "out": ex / "deng-yu/deng-yu-dual.html",
            "kicker": "邓煜真正独立双新篇合辑",
            "items": [
                {
                    "key": "eight_lines_v2",
                    "md": ex / "deng-yu/ba-hang-yu-liang-bai-ye.md",
                    "label": "《八行与两百页》 · 格律与可读边界线",
                    "short_label": "八行与两百页",
                    "tag": "切口一 · 格律、纸面与脑内秩序 · 4:0双盲定稿",
                    "subtitle": "从《锦瑟》八行、巴黎一周无笔记到“人类可读版本”",
                },
                {
                    "key": "chasing_train_v2",
                    "md": ex / "deng-yu/zhui-yi-lie-huo-che.md",
                    "label": "《追一列火车》 · 师友与同行群像线",
                    "short_label": "追一列火车",
                    "tag": "切口二 · 他者目光与同行分岔 · 4:0双盲定稿",
                    "subtitle": "师友与同行群像线：从黑板前沉默一刻钟到 2026 年的分岔路口",
                },
            ],
        },
        # 3. Journey to the West 5-cut-1 creative works
        {
            "type": "single",
            "md": ex / "journey-team/yi-zhan-ye-shuan.md",
            "out": ex / "journey-team/yi-zhan-ye-shuan.html",
            "kicker": "LITBAR · 取经五裁一创意专题",
            "subtitle": "荒山驿站闭门落闩：师徒五人五张不可替代的组织底牌",
        },
        {
            "type": "single",
            "md": ex / "journey-team/yi-zhan-you-deng-wu-dao-shuan.md",
            "out": ex / "journey-team/yi-zhan-you-deng-wu-dao-shuan.html",
            "kicker": "LITBAR · 取经五裁一创意专题",
            "subtitle": "4 行重鼓短引 + 五人五种中文说唱 Flow 闭门单轨 Cypher",
        },
        {
            "type": "dual",
            "out": ex / "journey-team/journey-team-dual.html",
            "kicker": "取经团队五裁一双新篇合辑",
            "items": [
                {
                    "key": "yi_zhan_ye_shuan",
                    "md": ex / "journey-team/yi-zhan-ye-shuan.md",
                    "label": "《驿站夜闩》 · 闭门散文独白版",
                    "short_label": "《驿站夜闩》",
                    "tag": "闭门散文独白 · 一人一腔组织暗账 · 6/6全票首选 · 4:0双盲定稿",
                    "subtitle": "荒山驿站闭门落闩：师徒五人五张不可替代的组织底牌",
                },
                {
                    "key": "yi_zhan_you_deng_wu_dao_shuan",
                    "md": ex / "journey-team/yi-zhan-you-deng-wu-dao-shuan.md",
                    "label": "《一盏油灯五道闩》 · 中文说唱 Cypher 版",
                    "short_label": "《一盏油灯五道闩》",
                    "tag": "4行重鼓短引 + 五人五种说唱Flow · 原班回访 · 4:0双盲定稿",
                    "subtitle": "4 行重鼓短引 + 五人五种中文说唱 Flow 闭门单轨 Cypher",
                },
            ],
        },
    ]

    rebuilt: list[str] = []
    for sp in specs:
        if sp["type"] == "single":
            ms, notes = extract_story_from_md(sp["md"])
            html_str = cli.build_eyecare_html(
                ms,
                subtitle=sp["subtitle"],
                kicker=sp["kicker"],
                notes_lines=notes,
                default_preset="weread",
            )
            sp["out"].write_text(html_str, encoding="utf-8")
            rebuilt.append(str(sp["out"].relative_to(repo_root)))
        else:
            editions = []
            merged_notes: list[str] = []
            for it in sp["items"]:
                ms, notes = extract_story_from_md(it["md"])
                for n in notes:
                    if n not in merged_notes:
                        merged_notes.append(n)
                editions.append(
                    {
                        "key": it["key"],
                        "label": it["label"],
                        "short_label": it["short_label"],
                        "tag": it["tag"],
                        "subtitle": it["subtitle"],
                        "text": ms,
                        "is_draft": False,
                    }
                )
            html_str = cli.build_eyecare_html(
                kicker=sp["kicker"],
                notes_lines=merged_notes,
                default_preset="weread",
                editions=editions,
            )
            sp["out"].write_text(html_str, encoding="utf-8")
            rebuilt.append(str(sp["out"].relative_to(repo_root)))
    return rebuilt


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check-only", action="store_true", help="Only verify Markdown links/anchors and corpus health without rewriting HTML")
    args = ap.parse_args(argv)

    if cli.main(["list-corpus", "--check-minimums"]) != 0:
        return 2
    errs = verify_repo_links(REPO_ROOT)
    if errs:
        for e in errs:
            print(f"LINK ERROR: {e}", file=sys.stderr)
        return 1
    if not args.check_only:
        rebuilt = rebuild_v3_showcases(REPO_ROOT)
        print(f"Rebuilt {len(rebuilt)} showcase HTML files cleanly: {rebuilt}")
    else:
        print("Repository links, anchors, and 105-work / 15-style corpus verified OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
