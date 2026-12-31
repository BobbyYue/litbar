# Changelog

## 3.1.0 - 2026-12-31

- **Expand built-in modern & Nobel full-text corpus from 75 to 105 works (`35` per genre, `0` classical Chinese)**: add 30 authentic modern vernacular Chinese and world/Nobel originals (`10` `fiction`, `10` `profile`, `10` `creative`), lifting **Nobel Laureates from 32 to 42** (`46` Nobel works) and **modern Chinese (`zh`) exemplars from 19 to 31** (adding 萧红、老舍、朱自清、胡适、郁达夫、蔡元培、闻一多、徐志摩、戴望舒、许地山、芥川龙之介白话译本 alongside J. M. Coetzee, Yasunari Kawabata, Abdulrazak Gurnah, Doris Lessing, Mario Vargas Llosa, Seamus Heaney, Saul Bellow, Joseph Brodsky, Louise Glück, Toni Morrison, Sherwood Anderson, Ambrose Bierce, H. G. Wells, Charles Darwin, Walt Whitman, Henrik Ibsen, and G. K. Chesterton).
- **Introduce 3×5 = 15-category style taxonomy & style-aware CLI routing (`config/style_taxonomy.json`)**: classify all 105 works into 15 style shelves (`>= 5` works per style across `iceberg_minimal`, `urban_intimacy`, `irony_structure`, `allegory_speculative`, `sensory_prose`, `scientist_craft`, `intimate_memoir`, `field_witness`, `iconoclast_study`, `archive_trace`, `rhythm_lyric_rap`, `stage_duel_voice`, `satire_roast`, `logic_essay`, and `manifesto_oration`); support `--style auto|<style_id>` in `init` and `add-exemplar`, `--style <style_id>` and `--group-by-style` in `list-corpus`, prompt-based style auto-detection and recommendation boosting, and style-grouped shelves in `study_exemplars.prompt.md`.
- **Progressive-disclosure `SKILL.md` slimming & wiki-license hygiene guard**: keep `SKILL.md` concise (~60 lines) by housing the 15-style catalog in `references/exemplar-learning.md`, strip residual Wikisource public-domain license footers across corpus texts, and reject license boilerplate leaks in `validate_exemplar_quality()`.

## 3.0.1 - 2026-12-31

- **Modularize CLI & externalize reader template (`scripts/litbar_core/` + `assets/reader_template.html` + `config/scan_signals.json`)**: split the 4,089-line monolithic `scripts/litbar_cli.py` into `scanner.py`, `corpus.py`, `pipeline.py`, and `renderer.py` while keeping `scripts/litbar_cli.py` 100% backward-compatible; externalize the 1,882-line HTML/CSS/JS reader template with lazy loading and single-pass regex token substitution.
- **Corpus hygiene & length-balanced recommendations**: replace the Wikisource disambiguation stub in `corpus/creative/cre_23_poe_the_raven.txt` with the complete 18-stanza 1845 text of Edgar Allan Poe's *The Raven* (5,285 chars), normalize `fic_10_luxun_guduzhe.txt` to pure ASCII, enforce wiki-stub / interwiki-dump rejection in `validate_exemplar_quality()`, and cap oversized (`> 18,000`-char) exemplars to at most 2 in top-5 recommendations.
- **Content-addressed state blobs, paragraph-level callback diffs & tolerant JSON**: deduplicate large manuscripts in `state.json` via `blobs/<sha256>.txt` (shrinking session state files by ~85–90% with transparent rehydration), inject `difflib` paragraph-level diff summaries into `callback_editor_rK.prompt.md`, and accept Markdown-fenced or directory-split subagent JSON outputs (`--votes-dir`, `--editor-file` / `--reader-file`, `--guard-dir`).
- **Auto-TOC inference, multi-edition colophon deduplication & showcase builder**: infer TOC track/speaker labels automatically from verse headers and multi-speaker monologues in `_render_manuscript_blocks()`, deduplicate shared `.colophon-list` DOM nodes across multi-edition panes, and add `scripts/rebuild_examples.py` plus expanded regression tests (`8` test suites).

## 3.0.0 - 2026-12-25

- **Major architecture upgrade — Live Exemplar Reading × Dual Reader/Editor Blind Panel**: replace static rule-card shortcuts with a built-in 75-work modern & Nobel full-text corpus (`corpus/profile`, `corpus/fiction`, `corpus/creative`, 25 works per genre, zero classical-Chinese prose) and substring-verified `record-study` (`>= 5` originals across `>= 3` authors per `race` run).
- **6-seat dual Latin-square blind voting + 3-round callback + 4-vote A/B guard**: unify all workflows into `scripts/litbar_cli.py` (`race` / `trim` / `diagnose` tracks), pairing 3 zero-theory ordinary readers with 3 specialized editors, capped 3-round original-panel callback verification, and 4-vote forward/reverse blind guard against over-trimming.
- **Anti-collision & organic-ending hard gates**: add `check_cut_brief_independence()` in `record-study` and `detect_cross_cut_collisions()` in `prepare-vote` to block shared coordinator outlines and opening/ending convergence across parallel cuts, and prohibit reusing primary-source closing quirks as boilerplate endings.
- **WeRead-style dual-page fine-press HTML typesetting**: default `--preset weread` 3D spine page-turn reader with 5 live publication presets (`weread`, `classic`, `duku`, `modern`, `vertical`) and `--editions-json` multi-edition comparison support.
- **Expand Deng Yu nonfiction profile collection (`examples/deng-yu/`)**: add two independently angled LitBar v3 profiles — *《八行与两百页》* (`ba-hang-yu-liang-bai-ye.md` + HTML) and *《追一列火车》* (`zhui-yi-lie-huo-che.md` + HTML), plus a unified dual-edition HTML reader (`deng-yu-dual.html`) linked from the root `README.md`.
- **Replace fiction showcase with dual-perspective short-story collection (`examples/guo-qi-yi-tian/`)**: retire the legacy v2 `examples/zhou-yi-jian/` sample and publish two LitBar v3 short stories built from the same web-sourced material across contrasting viewpoints — *《过期一天》* (`README.md` + `guo-qi-yi-tian.html`, male stay-behind perspective) and *《默认地址》* (`mo-ren-di-zhi.md` + `mo-ren-di-zhi.html`, female departure perspective), plus the combined dual-story WeRead reader (`dual-stories.html`).
- **Expand creative copywriting collection (`examples/journey-team/`)**: preserve the original *《经还在西边》* vignette (`README.md` + `story.html`) while adding two LitBar v3 works on the same *Journey to the West* 5-cut-1 premise — closed-door prose monologues *《驿站夜闩》* (`yi-zhan-ye-shuan.md` + `yi-zhan-ye-shuan.html`, 2,226 chars) and 5-flow Chinese rap cypher *《一盏油灯五道闩》* (`yi-zhan-you-deng-wu-dao-shuan.md` + `yi-zhan-you-deng-wu-dao-shuan.html`, 2,400 chars with 4-bar boombap intro), plus a dual-edition WeRead reader (`journey-team-dual.html`) and reusable dual-genre prompts (`writing-prompt.md`).

## 2.10.0 - 2026-12-18

- Rename the skill package and display identity to `LitBar` (`litbar` / `文学线`) across `SKILL.md`, `agents/openai.yaml`, `config/package.json`, `config/execution-policy.json`, `README.md`, HTML provenance comments and reference commands, while preserving trigger compatibility for legacy `writer-pen` / `作家那支笔` requests.
- Keep backward compatibility in `scripts/writing_execution.py`, `scripts/runtime_bundle.py`, `scripts/render_html.py` and `scripts/validate_html_output.py` for existing `writer-pen` task snapshots, `WRITER_PEN_*` CLI environment variables (alongside `LITBAR_*`) and previously rendered HTML provenance headers.

## 2.9.0 - 2026-12-02

- Decouple host review transport from Codex-only tooling: refactor `scripts/writing_host.js` into pluggable host adapters (`createCodexAdapter`, `createPortableAdapter`, and explicit `options.adapter`), add `--input` JSON file payloads and the `portable-subagent` capture envelope to `scripts/writing_host.py`, add `--backend codex|claude|custom` isolated CLI backends to `scripts/writing_execution.py`, and expose `portable_bridge` and `cli_bridge` alongside `host_bridge` in `scripts/writer.py`.
- Relax two non-critical schema checks in `scripts/review_findings.py` that previously blocked valid professional reviews: allow multiple distinct quotes for the same registered baseline ID in `revision_effects.baseline_evidence` (still rejecting verbatim `(id, quote)` duplicates and unregistered baselines), and allow non-`paragraph_rhythm` `trial.current` passages that sit inside a checked quote or between `before_quote` and `after_quote` (preserving boundary coverage for `paragraph_rhythm` and exact current-draft anchors).
- Streamline `SKILL.md` (reducing entry density while preserving all routing rules, anchors and reference links) and elevate nonfiction profiles (`references/nonfiction-profile.md`) to a standalone top-level track with its own lightweight record/delivery workflow instead of routing through `references/creative-copywriting.md`.
- Add regression tests in `tests/test_review_coverage.py`, `tests/test_writing_execution.py` and `tests/test_writing_host.js`. Historical examples and their acceptance notices remain unchanged; this release stays a prerelease and synthetic transport tests do not replace live end-to-end model verification.

## 2.8.0 - 2026-11-16

- Add the nonfiction profile guidance and synthetic cases. Compare the impression left by a résumé with source-backed decisions, test chapter titles against the actions on the page, and distinguish editorial fact checks from independent reader interpretations.
- Sync the installed reader-effects guidance, feedback handling, study tooling and tests. No additional scoring system or review round is required for profiles.
- Organize the homepage around three examples, installation and revision methods. Keep the original prompts and full texts on the example pages.

## 2.7.0 - 2026-11-03

- Integrate seven general creative-copywriting methods into the existing planning, material selection, organization, revision and final-reading workflow. They guide editorial choices rather than mandate one structure, voice or answer.
- Separate content, language and rhythm checks; compare local gains against lost context, substance, voice and overall effect. Preserve short-form, factual and user-specified format boundaries without imposing characters, allusions, debate or rhyme.
- Add synthetic maintenance cases for non-character copy, necessary context and intentional repetition. Case inclusion alone does not establish behavioral reliability or human-reader preference.
- Synchronize existing installed defensive-expression vocabulary, contextual guidance, paired synthetic cases and regression tests. Matches remain review candidates rather than deletion verdicts.
- Preserve both public works, original prompts, preview layout and existing acceptance limitations. This remains a prerelease; no new literary acceptance is claimed for the examples.

## 2.6.1 - 2026-10-28

- Add defensive-expression metrics in the existing professional/context review: candidates C, confirmed excess D, excess-character ratio R and unresolved judgments. Preserve supported character and narrator voices, necessary disclosures and source quotations.
- Require current context-review version 4 before checked completion. Retain genuine negative review results for revision rather than classifying them as malformed returns; keep the existing three-round draft path.
- Add candidate signals to unit checkpoints and whole-work measurement, with paired synthetic cases and exact-span/counting/guard regressions.
- Synchronize the latest character-address and material-selection guidance from local 2.5.5/2.5.6: distinguish what each speaker wants from this listener, preserve useful voice, and compare added material against attention cost.
- Include local 2.6.1 guidance distinguishing an audience from a decision-maker, preserving the requested contribution-focused theme and tailoring allusion detail to the audience's familiarity.
- Preserve the public example, its provenance and its incomplete-acceptance notice. This release remains a prerelease; bounded synthetic metric trials do not constitute new full-work or human-reader acceptance.

## 2.5.4 - 2026-10-26

- Synchronize the installed 2.5.4 package, including changes since the public 2.4.1 release. Intermediate local versions were not separately released here.
- Add an independent creative-copywriting route for narrative copy, character dialogue, brand or event concepts, and text, audio or video forms. Literary writing retains its existing workflow.
- Strengthen character perspective across both routes: portray distinct circumstances, priorities and limitations without imposing a single moral answer or compulsory debate structure.
- Add content-density and dialogue/rap revision guidance, including concrete material, continuous character passages, phrasing, rhyme, stress and pauses. Keep actual performance verification separate from text review.
- Add three synthetic evaluation collections for scenario routing, character perspective and creative density. Their inclusion does not establish fresh end-to-end behavioral acceptance.
- Preserve the existing public example and its incomplete-acceptance status. The known review-format limitation remains; this release stays a prerelease.

## 2.4.1 - 2026-10-25

- Separate writing instructions from literary content in the existing contextual review, including paraphrased instruction echoes rather than only matching keywords.
- Keep revision explanations outside the work while preserving intentional dialogue, quotations, metanarrative and reader-useful disclosures. No reviewer, review round or automatic word ban is added.
- Add synthetic instruction-boundary regression cases. Keep the previously published *周一见* example, prompt and incomplete-acceptance notice unchanged.
- This synchronization does not repair or retroactively accept the v2.4.0 example's review-format failures. The release remains a prerelease with the same documented limitation.

## 2.4.0 - 2026-10-23

- Unified author and professional review coverage across scene continuity, motivation, narrator knowledge, language, paragraph rhythm, title/opening/ending, and revision effects.
- Required paragraph-boundary evidence and actual comparison when a boundary needs editorial judgment.
- Bound revision evidence to supplied baselines and kept unresolved findings across draft versions.
- Registered a working title before drafting and reviewed it with the completed work.
- Added rendered paragraph, spacing, and reading-rhythm observations to HTML inspection.
- Distributed the installed skill as a self-contained public package with tests and the authorized Chinese fiction example *周一见*.
- Documented real review-format failures. The example remains a revision draft, not a claim of successful checked end-to-end delivery.

Program regression results and literary quality are reported separately. This first public package preserves the installed version number; it does not claim earlier versions were released on GitHub.
