---
name: token-audit
description: >
  Rank recent AgentD3 conversations by tool-use payload hotspots and repeated
  operations, then ship one verified higher-level or general tool improvement.
  Use for "reduce token usage", "find cheaper recipes", tool-cost analysis,
  the matching scheduled task, or live-skim release verification. Reasoning-heavy conversations are eligible.
---

# Token audit

The objective is better tools, not finding whole conversations that can run on
cheaper models. There is a largest observed tool cost even when the surrounding
work requires research, design, debugging or coding.

## Reading and searching during a token audit

Do not use `sed -n`, `cat` or `grep` for source or text reads. Use
`file-skim FILE:START-END`, `file-skim --grep REGEX -C N FILE...` or `file-skim --tail N FILE...` (last N numbered lines; replaces raw `tail -n N FILE`) or `file-skim --head N FILE...` (first N numbered lines; replaces raw `head -n N FILE`, same budget and drill-down as `FILE:1-N`)
for reads, and `~/bin/rg-skim PATTERN PATH...` for tree searches. In bash, never substitute raw `grep`/`rg` for a search: `rg-skim` provides complete counts, bounded match previews and exact paging, and accepts repeated `-e` patterns in one invocation. When context around a match is the point, use `rg-skim -C N PATTERN PATH...` instead of raw `grep -C` followed by a read around the match: context lines print with a `-` separator (matches `:`), overlapping blocks merge, and the whole block stays inside the same 4,000-char budget with the usual exact `--offset` paging. For searching known files, `file-skim --grep ... --hits` lists all matching lines with budgeted, exact drill-down; do not pipe raw search output through `head`, which may hide later matches. If the helper is unavailable or fails, report that explicitly rather than silently falling back to unbounded output. When several targets are known, pass them together to one `file-skim` invocation (it accepts multiple files and apportions a shared budget via `--max-total-chars`); use `file-skim --grep REGEX -C N FILE...` to get matches with context across several files in one call instead of a search followed by reads. Do not re-read an unchanged file/range: retain its numbered excerpt and drill only into exact omitted ranges. This cuts repeated helper round trips while preserving numbered evidence and explicit truncation.

For declaration search with an optional exact body in one bounded result, use
`~/.agents/skills/token-audit/scripts/source-skim [--read NAME] REGEX FILE` (see below).

To find which files contain a pattern before reading them, the native `grep` tool with `output: "files"`
(daz-agentic PR #997, released v488) returns each matching file with its exact match
count and no line text in one call. Measured on the audited pattern (internal/api):
content mode 47,640 chars, files mode 1,870 chars. Use
For GitHub Actions and release checks use `~/bin/gh-ci-skim -R OWNER/REPO pr N|run ID|runs|releases` (one VERDICT with failed-step evidence and a saved cleaned log) instead of repeated `gh run view`, `gh run list`, `gh pr view` or `gh release list` calls. The audit counts those raw calls as `shell:gh run view` etc. against `shell:gh-ci-skim` adoption.
`~/bin/remote-probe HOST --cmd 'CMD' --cmd 'CMD' ...` (bare commands, labelled c1, c2, ...; or `-p 'LABEL::CMD'` for named probes) for read-only checks on a remote host,
not one ssh call per probe. Each route returns bounded output with exact drill-down.
For one remote command whose output may be large, use `~/bin/shell-skim -- ssh HOST 'CMD'`.
For a single HTTP(S) URL, use `~/bin/web-skim URL` instead of `curl URL`: it reports
HTTP status, content type and byte count, keeps the complete response body in a local
log, and returns a bounded view with exact drill-down. Use `--grep REGEX`, `--range
START-END` or `--header` to retrieve only useful evidence; non-2xx responses retain
the bounded error body and return failure. Use `~/bin/gh-skim OWNER/REPO tree|files|search`
for GitHub source, rather than fetching repository pages with curl.
Since daz-agentic PR #1330 (v807) and #1331, an oversized bash call that runs `ssh`, including
when wrapped by `timeout`, `env` or `nice`, gets an `[agentd3 read guidance]` note naming both helpers.
Since daz-agentic PR #2698 (ready PR on 31 Dec 2026), the first raw `gh run view/list`,
`gh pr view/list/checks/status` or `gh release list/view` in a turn gets an
`[agentd3 read guidance]` note naming `gh-ci-skim` and `live-skim` once, only when they resolve
on the inherited PATH, and the sentence is seeded from replayed history like the other notes.
It neither replaces nor truncates the raw output, and writes (`gh pr create/edit/close`), `gh api`
and already-bounded `gh-ci-skim`/`live-skim` calls stay silent. Measure adoption as the share of
raw gh query calls (99 calls, 165,065 chars, ~41k chars/4 proxy across 7 of 10 audited
conversations on 31 Dec 2026) that switch to `gh-ci-skim`/`live-skim` in conversations started
after the release publishes.
The audit labels a remote call by its ssh program (`shell:ssh`), not by a quoted `head` or `tail`
inside it. Before the in-place fix of 2026-11-11 (`split_outside_quotes` in audit_analysis.py), the
224 ssh calls of conv-c96ef9f012f9a03c were ranked as `shell:head`; this is an unpublished skill-directory edit, not a commit.

Since daz-agentic PR #1025 (merged 2026-11-03, generation 516), a raw `cat`, `sed`,
`head`, `tail`, `grep` or `rg` in the native bash tool whose output exceeds 4,000 characters
returns the full output followed by a `[agentd3 read guidance]` line naming `file-skim` or
`rg-skim`. Before that change the audit found 0 of 552 raw reads using a bounded helper.
The guidance line is advice only: the output is never truncated or replaced. Measured
on bash.go lines 1-400: raw `sed -n 1,400p` = 8,094 chars; `file-skim bash.go:1-400` = 4,058 chars
with an exact OMITTED drill-down. Adoption after the change is measured by the next audit's
`Helper adoption:` line, not assumed.

## Praxis worker brief: 12 newest documents, open command stated once (daz-agentic PR #2099)

Every Praxis worker/verifier/nudge prompt carried a `## RESOURCES` list of up to 40 documents, each line
repeating a ~190-char `doc show N` command: 19,699 of a 40,209-char brief on task 1019
(conv-e6cee83cc8cd42d7:6; the audit's "praxis worker brief" injected-message row). Now `ResourcesSection`
(components/praxis/internal/ai/resources.go) states `doc show ID` once, lists the newest 12
(`MaxListedResources`), and points to `praxis context ID --find 'WORDS'` for the rest; saved files/images keep
their own command. Replaying the real task-1019 resource list: 19,699 -> 4,738 chars (chars, not billed tokens).
In a Praxis run, do not open old reports speculatively: search with `context ID --find` first. Next audit:
check the "praxis worker brief" row in `Injected messages`; expected per brief about 25 KB, not 40 KB.

## Bash search results state each path once (daz-agentic PR #2224, praxis 1104)

A bash command with a `grep`, `rg`, `git grep` or `rg-skim` stage returns consecutive result lines
of one file as a `path:` heading followed by `  LINE:text` (match) or `  LINE-text` (context). No
new invocation is needed. The `Full output:` log keeps the raw form, and the native `grep` tool keeps
its pinned format. When a later command needs a location, join the heading with the line number.
Replay of 1,755 bash results from 30 conversations started after 2026-12-12: 253 changed, 110,028
characters saved (3% of bash output, chars not billed tokens), 0 lines lost or reordered. Next audit:
compare `shell:rg` and `shell:grep` output chars per call (baseline 2,462 and 1,916). Do not add a
second grouping wrapper.

## Search with context: `rg-skim -C N` (~/bin, 18 Dec 2026, praxis 1159)

The 10-conversation audit ranked `shell:grep` first (230 calls, est 78,975, 9 conversations;
chars/4 proxy, not billed), ahead of `shell:tail` (156, est 62,704) and `shell:sed` (94,
est 60,563). Helper adoption was bounded 110 against raw 1,001 (share 0.099). `rg-skim`
had no context option, so a search that needed surrounding lines still went to raw
`grep -C` (unbounded, or capped to a head/tail view that drops the middle) and often a
follow-up read around the match. `rg-skim -C N` now prints N numbered context lines per
previewed match inside the existing budget: complete counts are unchanged, overlapping
blocks do not repeat context lines, truncation names the exact next `--offset`, and
search errors still fail with their status (bad pattern exit 2, no match exit 1).
Measured on the audited conv-6cc29c72824b45b1 workflow (`startLocalUI` in
components/agentd3/tests/bdd): raw `grep -rn -C 3` returned 8,175 chars; one
`rg-skim -C 3` call returned 4,657 chars with all 14 matches counted across 11 files and
the first 7 with full context; paging at the named offsets recovered all 14 match lines
(0 lost). Remaining limitation: context is per match block, so a match already shown as
context prints again with `:` when its own block is emitted — that line is what marks it.
Next audit: compare `shell:grep` calls and output chars per call against this run, and
count `shell:rg-skim` calls carrying `-C` indirectly via falling raw `grep` volume.

## Watched sleep: `rearm` (daz-agentic PRs #2366, #2367, #2370, praxis 1198, 20 Dec 2026)

Each wake of a watched sleep was followed by a call that rewrote the same reason
and shell command. Recorded sleeps of 19-20 Dec 2026: 770 same-command re-arms in
22 conversations. `sleep {minutes, rearm: true}` repeats the previous arm's reason
and watch (either can be replaced). Replay (chars of JSON arguments, not billed
tokens): 510,510 -> 141,415, a ceiling that applies only when the model passes
`rearm`. Every watched arm still shows what it read: #2370 removed a one-line
result for unchanged output, because context compaction could then lose both the
command and its output. Do not re-propose it. Next audit: for `sleep` calls in
conversations started after the install, count `rearm` calls against calls that
resend the previous `watch` string unchanged. The ranked report does not separate
them; read the `sleep` arguments from the events. Do not add another sleep wrapper.

## Detached-job waits: `job-status LOG` (~/bin, 1 Jan 2027, praxis 1392)

A 10-conversation audit ranked `shell:head` (455 calls, est 189,239), `shell:sed` (202, 178,981) and
`shell:grep` (476, 178,130) first, but the avoidable raw-read dump proxies are now tiny (sed 5,805,
head 4,943, git 2,199) because the 4,000-character read view already caps oversized reads. The
remaining measured cost is repeated **poll round trips**: hand-composed blocks like
`date; df -g /; tail -8 JOB.log; pgrep -fl JOB; ls -la JOB.log` and
`if [ -f JOB.done ]; then ...; else tail -4 JOB.log; fi; grep -c REMOVED JOB.log`. In the same
sample, 211 calls matching that shape returned 200,149 characters (chars/4 proxy, not billed);
conv-72b50547a7f7ceed had 163 of them (171,160 chars) around `rmwt.log`, `archsrc.log` and
`archkitt.log`, and conv-79eadf5782210853 had 36 (15,194 chars) polling the Pig gate log.

`~/bin/job-status LOG [--exit PATH] [--done PATH] [--name PATTERN] [--disk [PATH]] [--tail N]
[--count REGEX] [--pattern REGEX] [--full] [--reset] [--no-pgrep]` replaces the whole block in one
bounded call (600-character preview budget plus metadata): it reports `RUNNING`, `EXITED`, or
`UNKNOWN`, `--count` totals, disk free space, and a preview of changed lines. A per-log cursor
under `~/.cache/job-status` tracks acknowledged snapshots; every omitted or partial line has exact
numbered ranges and a snapshot-verified `job-status --drill` command that recovers raw bytes. The
drill verifies device, inode and a hash of the snapshot prefix: appends are allowed, but replacement
or rewriting fails closed. The helper does not archive the log. Missing or malformed
markers and probe failures are reported; a process-name match is not proof of job identity.
Exit 0 means a process matched, 1 a valid completion marker was found, and 2 means unknown state or
an error. This is a snapshot, not a waiter: use `sleep` with a *stable* completion-marker `watch`
and use `job-status` only in `peek`; do not put its changing log output or cursor-mutating flags in
`watch`. Tests: `~/bin/tests/test_job_status.py` (real temp logs and real processes). No remote: the
installed path is `~/bin/job-status`; the audit counts `shell:job-status` as bounded adoption.

## Start with one bounded audit

```bash
~/.agents/skills/token-audit/scripts/audit-conversations.sh --skip "$AGENTD3_CONVERSATION_ID" --count 10
```

Use the ranked report and its conversation/event references to inspect the
largest operations. Do not paginate and print raw transcripts manually. For
large multi-file inspections, do not default to a single `read {paths}` batch:
its per-file allowance can produce several near-limit excerpts in one response.
For broad Markdown surveys across 2-4 known files, use one `read {paths}`
call with `max_chars` around 2000 per file; this keeps a four-file batch near
8000 chars while retaining exact per-file omission drill-downs. Widen only
relevant files afterward. For unknown file sets, use native grep `output:
"files"` to find candidates first. Preserve omission and failure evidence.
Repeated
`board_tasks` discovery calls should similarly use a single read/targeted lookup
when task state is not changing.
`~/.claude/skills/token-audit` aliases the same installed skill directory.

The report includes tool and operation rankings, expensive three-call windows,
large outputs, a `Raw shell reads with a bounded helper` section (raw `cat`/`sed`/`head`/`tail`
where `file-skim` applies, raw `grep`/`rg` where `rg-skim` applies, raw `ssh` where
`shell-skim` or `remote-probe` applies, each with calls, oversized count and an
`avoidable_proxy` = output chars above the 4,000-char helper budget divided by four; a proxy,
not billed tokens) and coverage gaps. A `Helper adoption:` line gives `bounded_total` (file-skim,
rg-skim, shell-skim, remote-probe, md-context, memory-digest, gh-skim) against `raw_total` (cat, sed,
head, tail, grep, rg, ssh, agentd3-cli memory) with per-program counts and `bounded_share`; use it
directly instead of tallying operations. Shell and read labels decode the daemon's JSON-string
arguments; before this fix every bash/read call was mislabelled `shell:other`/`read:other`, which
hid the real ranking and emptied the helper section. The helper section is the adoption measure: a rising
count there means agents still bypass bounded helpers. Windows are start-order hints, not causal
traces; nested wrapper calls can overlap. Follow the referenced calls before
choosing a replacement. Safe targeted inspection returns sizes and references,
not raw user data or command payloads:

```bash
~/.agents/skills/token-audit/scripts/audit-conversations.sh --conversation CONVERSATION_ID --top 3
~/.agents/skills/token-audit/scripts/audit-conversations.sh --inspect CONVERSATION_ID:EVENT_SEQ
```

Use `--json` for programmatic comparison, `--count 1..50` to change the sample,
`--top 1..10` to bound rankings, and `--api URL` for an explicit daemon endpoint.
Repeat `--skip ID` to exclude several conversations. Use
`--exclude-origin sched:task-a80f27b6d6500f60` to omit this audit's scheduled runs. Use `--started-after 2026-11-10T03:11:00+00:00` (timezone offset required) to restrict the sample to completed conversations created at or after a cutoff, e.g. the post-release cohort for adoption measurement; the window is fail-closed: if no completed conversation falls in it the audit exits 1 with `No completed conversations found` rather than a zero result, and a row without a timezone-aware `created_at` raises an error.
Recent selection includes archived conversations. API/schema failures exit 1;
tool-evidence gaps produce a provisional report and exit 2, not a clean audit.
Keep the evidence, resolve gaps or inspect another stable sample; never treat
either as a successful zero-opportunity result. Missing historical model usage
is a separate `usage_coverage` warning, not a tool-payload audit failure. JSON
output is for local processing, not a reason to dump more data into the
conversation.

Tool input/output size is an estimate of context cost, not exact per-tool
billing. Recorded model usage and cost belong in separate columns. Repeated
context processing, caching, reasoning, delegated agents and system prompts
prevent attributing a conversation's entire bill to a particular tool. Label
estimates; never report projected savings as measured savings.

## Image reads and JS outlines (measured 2026-11-14)

- Image reads: `read` results with `type: "image"` blocks carry base64 pixel data. The audit
  now counts each image block as the 7-char placeholder `[image]` (also inside truncated recorded
  outputs), not as text. Before this fix, conv-07bd89be8005c032:9625->9628 estimated 16,414 tokens;
  after it, 48 (chars/4 proxy, not billed). Real text reads are unchanged.
- JS/TS outlines: `file-skim --outline` lists functions, classes, interfaces, types, column-0
  `const`/`let`/`var` bindings and all-caps `// TITLE` banners. Use it before whole-file `cat` on
  CAD/config models. Shipped in daz-agentic PR #1402 (pending the Apple notary gate) and local ~/bin
  commit 194e600; the installed agent-PATH binary changes only after #1402 publishes.

## Markdown reads: `md-context` note on native `read` (daz-agentic PR #2120, 11 Dec 2026, praxis 1036)

Audit of 10 conversations: `read:md` ranked 4th (25 calls, est 48,336 tokens, chars/4 proxy), each
result 11.7-11.9k chars. conv-dc61b1efb4287118 read one 65,650-char skill file 12 times with
overlapping offset/limit windows (84,620 chars in the completed events) hunting a section.
For Markdown run `~/bin/md-context --index '*' FILE` (headings with line numbers, 1,654 chars for that file),
then `~/bin/md-context QUERY FILE` for matching sections only. Since PR #2120 a native `read` of a
`.md`/`.markdown`/`.mdx` file appends one `[agentd3 read guidance]` note per file per turn (first read of
6,000+ chars, or any second read of the file) naming both forms, only when `md-context` resolves on the
daemon PATH. Adoption is NOT yet measured: next audit, compare `shell:md-context` against `read:md` calls
in conversations started after the PR publishes (check `agentd3-cli version`).

## Read-family commands: 4,000-character view (daz-agentic PR #1399, published v901)

When the last stage of a bash command is a raw read (`cat`, `sed`, `head`, `tail`, `grep`, `rg`) or
`git log`, `git diff`, `git show` or `git status`, the bash result is capped at 4,000 characters instead of 16 KB.
The head-and-tail view, the omitted-range notice and the `Full output:` path are unchanged, so the drill-down
still works. Measured (chars, real command in the agentd3 repo): `git log -p -n 12 | head -n 400` printed 20,367
raw characters and now returns a 4,958-character view. This is a chars/4 proxy, not billed usage. Before this
change, an oversized read-family result could enter context at about 16 KB. Adoption is measured by the audit's
`Helper adoption:` line and the `avoidable_proxy` values, not assumed. PR #1399 merged as 06f0632d7 and published as v901 (installed build f2a9f4a on the audited Mac); a raw `cat` of a 30,456-char file returned a 3.9 KB head-and-tail view with an OMITTED drill-down. Conversations started before v901 still show the old 16 KB behaviour in the audit, so adoption after v901 is not yet measured. Check `agentd3-cli version` (v901 or later) before relying on this; older builds still return the 16 KB view.

## Sleep arms: bounded repeat confirmation (daz-agentic PR #1099, installed v587)

The audited `sleep` operation was the largest post-v582 avoidable payload: 267 calls,
est 37,455 tokens, with ~394 static boilerplate characters repeated on every arm
(evidence conv-e5b19f9f54e306cc:4848->4849). Since PR #1099 (merged 2026-11-05,
installed generation 587) only a conversation's first arm returns the full early-wake
guidance; every repeat arm returns a 141-char `Sleep re-armed until …` confirmation.
Measured on the installed route (this audit's conversation, event stream): pre-publish
arm seq 1717 = 394 chars; post-publish repeat arm seq 1829 = 141 chars (chars/4 proxy:
~63 est tokens saved per repeat arm, not billed usage). The full guidance still reaches
the model every turn through the sleep tool description, and a count-query failure falls
back to the full wording, so adoption is automatic — no new invocation to learn. Rank
`sleep` arms against this wording split when judging the next audit's sleep totals.

## Native grep: bounded pages with an exact next offset (daz-agentic PR #1129, installed v615)

The audited native `grep` tool was the largest unbounded listing path: est 102,791
across 55 calls in 10 conversations, 7 oversized. Worst single call
conv-4ac7dd1db566630d:2287→2288 (`Command|command|state|Start`, context=5, limit=100)
returned 51,255 chars (est 12,841 tokens) in one call, and the old limit notice suggested
raising the limit (doubling the next payload). Since PR #1129 (merged 2026-11-06,
installed generation 615) one content result is capped at 12,000 chars of formatted
matches cut on whole matches, and every result that omits matches names the exact
`Re-call with offset=N for the next page` — the old "Use limit=2N for more" advice is
gone. A new `offset` argument (default 1) resumes the match list without repeating or
skipping; scan collection is capped at the display bound so a wide survey cannot
accumulate unshowable matches. `output: "files"` and no-match outputs are unchanged.
Measured on the exact audited shape (60 files x 40 long matching lines):
51,255 -> 11,236 chars with notice `offset=8`, page 2 resuming at the first omitted
match (verified live on the installed g615 route, conv-3f14295840f86166 seq 10; chars/4
proxy, not billed usage). Adoption for the next audit: count native grep calls that
pass `offset=` (paged re-calls) and results carrying the offset notice, against calls
that raise `limit=` instead; also re-rank the grep operation total.

## HTTP fetches: `web-skim` replaces raw `curl`

The audited `shell:curl` operation was the second-largest payload (about 129k estimated
tokens across 46 calls, 65k-char bodies). Use `~/bin/web-skim URL [--grep REGEX [--window N] |
--range A-B] [--max-chars N]` instead. Grep shows each match with context characters around
the match itself, so a match deep inside a minified line is never hidden. Replay on the audited
call (conv-bb255b2550853a96:19457, a `curl | grep -o | head` pipeline on a daily-digest page):
raw pipeline stdout 318,986 chars over 3 lines; `web-skim --grep` 955 chars with both matches
visible and an exact count. An earlier line-prefix grep hid the match entirely; fixed and tested. It keeps the full body in a log file and returns the
HTTP status, content type, bytes and a bounded view. Measured on a local 3,000-line body:
raw curl 180,000 chars; web-skim 6,279 chars, grep match returned exactly. Its adoption is
counted as `shell:web-skim` in the next audit.

## Git history and diffs: `git-skim` (~/bin, commits cec858f and a0ef16c35)

Raw `git show`, `git log` and full `git diff` were the largest audited helper gap (296 raw git calls,
74.7k avoidable proxy in the 40-conversation audit). Use `~/bin/git-skim` instead:
`git-skim` (verdict: status, whitespace check, stat, capped patch), `git-skim diff [--cached] [PATH]`,
`git-skim log [-n N] [PATH]` (one-line commits plus the total commit count), and
`git-skim show [REV] [PATH]` (header, stat and a capped patch). Each omitted part names its exact
drill-down, such as `git-skim show REV --max-diff-chars 0`. Measured on a real 344,820-char commit
patch: raw `git show` + `git log -20 -- PATH` = 394,170 chars over 3 calls; `git-skim show` + `log` =
8,771 chars over 2 calls (chars/4 proxy, not billed usage). Adoption is counted as `shell:git-skim` in
the next audit; the audit's `git` helper label now names git-skim.

Raw `git status` on a dirty tree was the unguided gap: the git note only covered diff, show and log, so
a 16,965-char status printed with no guidance (conv-1b2a60521b57d0d9:946). Since daz-agentic PR #1352 (merged
2026-11-11, installed v831), an oversized `git status` gets a note naming `git status --short | head -n 40` and
`git status --short | wc -l`, plus `git-skim` when it resolves. Live replay on v831: 300 untracked files gave an 18,492-char
raw status against a 2,474-char `head -n 40` window (chars/4 proxy, not billed usage). Use the window first and
the count for the total; use `git-skim` for a verdict with a capped patch.

Adoption cohort for the git status note: `--started-after 2026-11-11T21:39:00+00:00` (v831 publish time). The cohort is empty until conversations are created after that time AND complete; the audit exits 1 with `No completed conversations found` until then. An empty cohort is a time gate, not an audit defect.

## A successful `sleep` ends the turn (agentd3, PR #2047, merged 9 Dec 2026)

`sleep` asked the model to stop and often it did not: over 92 conversations, 1,011 successful sleeps
were followed in the same turn by 2,034 model requests and 1,341 tool calls
(evidence conv-b4b0d69d7316e5f3:301). The in-process engine now ends the turn after the round that
armed the sleep; a refused sleep, a later `task_fully_completed` or a waiting live follow-up keeps it
open. There is nothing new to invoke. To check the next audit: for conversations created after the
release, count assistant `message.completed` events that follow a successful sleep `tool.completed`
within one `turn_id` (expected near zero except those three cases and delegated CLI or code-mode routes).
The audit's payload totals cannot see this cost, because it is spent in model requests, not tool output:
read the conversation events. First live check (v1483): 9 of 11 successful sleeps ended the turn at
once; the other 2 had a follow-up that arrived during the same reply (memory digest, peer broadcast).
Open follow-ups: praxis 989 (boringstack updater stopped at v1434) and 990 (Claude resume shows a
synthetic `No response requested.`).

## Choose and deliver the improvement

1. Compare the top three tool operations or multi-call workflows using their
   observed payload size, call counts and concrete evidence. Estimate avoidable
   context and round trips, likely reuse, correctness risk and implementation
   effort. Choose the largest actionable saving, not the easiest cosmetic edit.
   For broad Markdown reading, use `~/bin/md-context QUERY FILE...` to extract
   matching heading sections from multiple files in one call. If the right
   section is unknown, first use `~/bin/md-context --index '*' FILE...` to
   get heading titles and line numbers without bodies, then request only the
   relevant section; this avoids dumping whole documents just to discover their
   structure. It caps each
   matched section at 12,000 body characters by default and marks the exact
   omitted line range plus section start for `read` drill-down; use
   `--max-chars 0` only when the full matched section is needed. It reports
   `NO_MATCH` and exits
   nonzero rather than silently treating an unmatched document as empty.
   For reading an AgentD3 conversation's durable memory (continuation context),
   use `agentd3-cli memory digest CONV_ID` instead of `agentd3-cli memory show`, which
   returned 346 KB for a 1,244-entry conversation. On the installed v667 binary the
   digest measured 3,057 chars against 6,794 for show (31 entries) and 3,786 against
   21,958 (78 entries). It reports `OMITTED` counts, and `--seq A-B [--kind K] --max-chars 0`
   drills in. The audit counts `memory digest` as bounded; `memory show` stays raw.
   To inspect other conversations' events or structured memory (error mining, reviews,
   learning loops), use `~/bin/conv-skim summary|events|memory CONV_ID...` instead of
   curl/python pagination loops over `/v1/conversations/{id}/events` or
   `agentd3-cli memory show | python3 -c` filters. It accepts several conversations per
   call, filters (`--type`, `--tool`, `--errors`, `--grep`, `--seq A-B`, `--tail N`,
   `--kind`, `--last N`), and prints bounded preview lines with an exact drill-down
   (`--line-chars 0 --max-chars 0`); failures exit 1 and incomplete pagination fails closed.
   Measured on the audited 2027-01-02 sample (10 conversations, 1,179 tool calls): 90
   event/memory-mining calls worth ~80k output-chars/4 proxy tokens, 66.6k of them in
   conv-c40783d9acea3cd7's 70 calls. Same-set replays with conv-skim (chars/4 proxy, not
   billed): three-conversation memory `--last 4` 8,031 -> 2,238 chars; four-conversation
   filtered memory 4,656 -> 1,942; `--errors` over three conversations 10,548 -> 2,429
   (that original matched 48 rows by output text, while `--errors` selects 15 is_error
   rows, so the drop includes fewer rows, not only formatting); `--max-chars 400` caps
   any view including the drill notice. `--max-chars` is a total stdout budget across
   all conversations (0 unlimited); drills preserve active filters. Limitations:
   non-`--seq`/`--tail` queries fetch and filter the full event stream client-side, so
   very large histories are slow (~18s for 1,841 events; the audit sample included
   65k-317k-event conversations that must use `--seq`/`--tail` or memory); `~/bin` is
   local-only with no remote; adoption in new conversations is not yet measured. The
   audit counts `shell:conv-skim` as bounded.
   To find every match in a file without dropping later ones, use
   `file-skim --grep REGEX --hits FILE...` (or `gh-skim OWNER/REPO files --grep REGEX --hits PATH`).
   It lists every matching line number and text with no context, and any rows that
   exceed the budget are reported as an exact OMITTED hit range with a drill command.
   Measured on the audited Pi-Bolt grep (5 files, `grep -C 5`, 35,872 chars with
   `head -240` per file silently hiding matches): `--hits` listed all 98 original match
   lines in 9,582 chars, with the 218-hit file budgeted and drillable.
   For upstream or other GitHub repositories, use `~/bin/gh-skim OWNER/REPO[@REF]
   tree|files|search ...` instead of `curl raw.githubusercontent.com` loops or
   GitHub API tree pipelines. The audited curl workflow fetched four full files in one
   call (68,492 raw chars, 4 calls plus a tree pipeline); `gh-skim files` returned the
   same four files as bounded numbered ranges (16,606 chars in one call, exact
   OMITTED drill-downs), and `gh-skim tree --grep` returned 792 chars. The first use of
   a commit fetches one depth-1 snapshot; later calls for that commit are local.
   For multiple local files, prefer the installed native `read` tool's
   `paths[]` array (up to 16 entries with independent offset/limit), rather than
   issuing one broad `read` per file. Its default 6,000-char per-file excerpt
   retains both ends with explicit OMITTED counts; `max_chars:0` returns the
   full file when required and per-file errors remain visible. Since daz-agentic
   PR #1058 (merged as d1ea7f22c, installed generation 548) introduced a 60,000-char
   batch cap; PR #1092 (installed v582) tightened it to 24,000. Each file's
   `max_chars` is divided by batch size, with explicit omissions and drill-downs
   preserved. On the repeated 16-file large-read fixture, output fell from 60,862
   to 24,798 chars (about 59% fewer; one call in both cases). The earlier 10-file
   fixture (conv-4f7ee1c6ce483fa2:72) also
   showed 84,378 reconstructed chars before batch bounding and 58,221 after the
   60,000-char cap; the tighter cap now targets the residual batch cost.
   Call count is unchanged (one batch call). If a truncated file needs more
   detail, drill with `read {path, max_chars:0}` on that one path, not by re-reading the batch. For single-file reads, keep the 6,000-char default unless more detail is needed; positive budgets and the default single-path read are capped at 12,000 chars (daz-agentic PR #1108, merged e5af35c06: a default no-argument read previously returned up to the 50 KiB byte limit — the audited conv-8e03d47225d6846a:17 AGENTS.md read fell from 24,310 to 12,084 chars live, with the [OMITTED] offset/limit + file-skim drill-down retained). Use `offset`/`limit` for source ranges and `paths[]` for independent files. Prefer outline/search to discover structure; do not request full text merely for discovery. Never repeat a broad read when the exact omitted span can be targeted. Shipped in
   daz-agentic PR #976, installed v469. On the audited two-document workflow
   (conv-5f58ef4919ccdc3f:80 and :83), two reads / 88,561 chars became one
   native batch / 12,073 chars; a byte-equivalent full-text drill was verified.
   For source or text files outside that native route, prefer `file-skim FILE[:START-END] ...`
   over native broad reads (several ranges across files in one call) or
   `file-skim --grep REGEX -C N FILE...` (matches with context). Output is
   numbered, capped per file (4,000 chars by default; `--max-chars 0` for full).
   When surveying many files, add `--max-total-chars N` to apportion a shared
   content budget evenly across the inputs; errors remain visible and each
   truncation retains its exact per-file drill-down. For example,
   `file-skim --outline --max-total-chars 12000 src/a.go src/b.go` bounds aggregate
   structure output instead of multiplying the per-file budget by file count.
   The budget applies to content; report metadata and errors are additional.
   Every unshown span is an exact
   `OMITTED ... drill: file-skim FILE:A-B` line. To survey structure across many
   source files, use `file-skim --outline FILE ...` instead of reading whole
   files: one numbered line per declaration (Go func/type, Python def/class incl.
   methods, JS/TS functions/classes/interfaces, generic fallback; extensionless
   scripts fall back to their shebang), per-file budget with exact
   `[OMITTED N declaration(s) ... drill: file-skim --outline --max-chars 0 FILE]`
   omissions, and `NO_MATCH` as exit 1. Shipped 2026-11-03 after the audit ranked
   read:other as the largest payload hotspot (est 290,535 across 61 calls, 4
   conversations): native read batch calls loading whole files (50k+ chars per
   call) to survey structure. Measured on audited conv-435587e909e8689b:222
   (nine-file batch read, 51,122 recorded output chars): one `--outline` call
   returned 14,289 chars with every declaration and exact drill-down; the
   conv-bf965cbfb2fd9cad:61 set is 16,096 vs 51,430 recorded. Adoption is
   measured by the next audit's read:other ranking, not assumed. Measured on app.js: `applyRoute`
   lookup was 2 calls and 2,402 chars by grep+sed, 1 call and 903 chars with
   file-skim. On the audited call `sed -n 1,360p degraded_banner_test.go` (recorded
   41,686-char envelope, 18,160 text chars; the live file has since changed, so this
   is a recorded baseline, not a byte-identical replay), `file-skim FILE:1-360` returned
   11,638 numbered chars with no omission. Do not `cat` or `sed -n` a whole large file when a range or grep
   answers the question.
   For remote or any unbounded shell output (ssh log reads, builds, long git
   history), use `~/bin/shell-skim` (see the `shell-skim` skill): it keeps the full
   output in a log and returns the exit status, bounded head/tail and drill-down ranges.
   For several read-only checks on one remote host (the audited disk-growth diagnosis
   made 314 separate ssh calls, 110 with identical argument shapes), use
   `~/bin/remote-probe HOST --cmd 'CMD' --cmd 'CMD' ...` (or `-p 'LABEL::CMD'`, or a LABEL::CMD file): one ssh round
   trip, each probe reported with exit status, bounded head and exact drill-down via
   `--show LOG LABEL`. See the `remote` skill.
   Measured on a real spark ssh log read: 157,389 raw chars fell to a 6,684-char
   verdict, with the full log kept and drill-down ranges exact.
   Shipped git guidance (daz-agentic PR #1161, corrected by PR #1162; installed build 203b331
   verified live on an oversized `git log`): when a bash `git diff`, `git show` or `git log`
   prints more than 4,000 characters, the tool result carries a `[agentd3 read guidance]` note
   naming bounded forms that every shell has: `git log --oneline -n N` for history,
   `git diff --shortstat A B` for totals, `git diff --name-only A B | head -n 40` plus
   `| wc -l` for files, and `git diff A B -- PATH | head -c 4000` for one file's patch.
   Measured on daz-agentic (replay, not the audited call): `git diff --stat` over a 374-file
   range is 23,134 chars and `git log --stat -n 30` is 99,686, so stat forms are not bounded
   for wide ranges; `git log --oneline -n 30` is 2,383 chars; a path-scoped 30-commit patch
   for one file is 214,714 chars (`head -c 4000` bounds it). The audit labels these forms
   `shell:git diff --stat` and `shell:git diff -- PATH`, counts them as bounded adoption, and
   ranks only full `git diff`/`show`/`log` output as avoidable raw git. Audit sample
   2026-11-07: `Helper adoption: bounded=13 raw=593`, with git 13 bounded vs 70 raw.
   Bash output cap (daz-agentic PR #1163, head/tail view PR #1165): the native bash tool's
   model-facing result is now at most 16 KB. Output that fits is returned whole. Larger output
   shows its first 4 KB and last 12 KB with the exact omitted line range, and names the full-output
   file. Before #1163 the bash result shared the 50 KB read budget, so one audited result of
   47.9k-51.8k chars entered context almost whole. Measured on a 1,200-line command: 51,317 -> 16,502
   chars (tail-only view, #1163). The audited command conv-5e030219d1a428f4:115 (`cd && git log -5;
   echo; grep -rn ... | head -20`, raw output 100,207 chars, 2 minified 49 KB data lines) showed one of
   its thirteen useful match lines under the tail-only view; the head/tail view keeps all thirteen in
   1,928 chars. Do not run `read` on the full-output file to recover omitted middle lines when a
   narrower `grep` or `head -c` on that file answers the question.
   Attribution (fixed 2026-11-08): a compound bash command is split at `&&`, `||`, `;`, `|` and newlines.
   `cd` and other shell builtins never label it, `agentd3-cli memory init|add` are labelled
   `shell:agentd3-cli memory write` (mandated bookkeeping, excluded from raw adoption), and the label goes
   to the payload-producing segment (cat/sed/head/tail/grep/rg/ssh/curl/git/helpers first). Before this fix
   the top operation `shell:agentd3-cli memory` (118 calls, est 82k) was mostly `memory add` chained with
   `df`, `cat`, `grep`; only 3 of its calls were `memory show`. Start events omit some request keys
   (`timeout`, `offset`, `max_chars`, `minutes`); that is a daemon view, so pairing now accepts dropped keys
   and still flags any changed or added key as `request_start_mismatch`. Before this fix that check flagged
   119 of 119 calls on conv-f82de547aa185b6c, so `status` was `partial` and the live CLI exited 2.
   Native read view (daz-agentic PR #1205 merged e4d341a20, PR #1206 merged 2d5fceb72 for the `cd DIR &&`
   form, published v692; refined by PR #1224, published v710): a single oversized plain raw read, `cat FILE`,
   `sed -n A,Bp FILE` or `head -N FILE`, optionally after `cd DIR &&`, returns a native read view instead of
   the full bash dump. The same requested range is retained, both ends are shown, and content over 4,000 chars
   is bounded with an exact `read {...}` drill-down. No agent action is needed; the view is automatic. Pipelines,
   chains, flags, globs, out-of-range reads and native read failures keep the full bash output and raw-read note.
   Verified on installed v710: a real source-file `sed -n 1,283p raw_read_guidance.go` replay returned 11,878
   raw chars versus 4,198 view chars (chars/4 proxy: 2,970 -> 1,050); endpoints and explicit omitted-content
   drill-down were retained. This is a representative replay, not the exact historical call, and adoption change
   in audited conversations is not yet measured. Earlier v692 replays (before the tighter cap): 13,450 -> 12,248
   chars for sed, 13,810 -> 12,355 for cat, and 10,506 -> 10,350 for head. Note: helper adoption counts do not
   classify this automatic native-read route as `file-skim`.
   `file-skim` IS on the daemon bash PATH since daz-agentic PR #1276 (merged 3e6f23608; CI publish run 42747020182, release v756): the daemon's per-process alias directory exposes it, and it runs the same binary as `agentd3-cli`. Verified on the installed route: `command -v file-skim` resolves, `--outline`, `--max-total-chars`, `--max-chars 0`, `--grep -C` and `--tail` all run, and a missing file exits 2 with an ERROR line. Bounded-helper adoption in the 40-conversation completed sample (2026-11-10, before v756 conversations completed): `bounded=65 raw=3011` (share 0.021); `file-skim` 16 calls against raw `head` 895, `tail` 624, `sed` 297, `cat` 274. Post-release adoption is not yet measured because no completed conversation has run since v756 at audit time.
   For repeated pre-commit review, use `~/bin/git-skim [PATH...]` instead of
   `git status --short --branch; git diff --check; git diff --stat; git diff`.
   It keeps status, whitespace diagnostics and stats, but caps the patch at 4,000
   characters with an exact `git-skim diff --max-diff-chars 0` drill. Use
   `git-skim --cached` for staged changes. Daemon bash agents DO get this helper:
   it lives in `~/bin`, which is on the daemon bash PATH, and since daz-agentic PR #1267
   (merged 2026-11-10, running build b1b1350/generation 791) the oversized `git diff`/`git log`/
   `git show` note names the git-skim forms whenever git-skim resolves on that PATH — verified
   live on conv-239aaeaefe6a4cc3:67 (post-merge, 2026-11-10T16:18+11:00): the note carried the full
   git-skim sentence. In the measured sample that was the only oversized raw git call after the
   merge; the other 16 predate PR #1267 and could not have named it. Adoption is therefore not yet
   judgeable: the next audit should count oversized raw git calls on the post-791 route and whether
   a bounded git form or git-skim follows within three calls (measured on the mixed sample:
   1 of 17 followed, but 16 saw no git-skim sentence). In the 2026-11-07 sample, raw
   status/diff appeared 123 times (88 status, 35 diff), about 96k estimated
   tokens; two full-diff calls
   around 13k estimated tokens apiece. A representative 10.8k-character diff
   produced a 4.4k-character verdict (59% fewer) preserving diagnostics and
   drill-down; estimates are payload proxies, not billed tokens.
2. Consider a domain tool that performs the whole workflow and a general tool
   that processes data near its source. Examples include batched inspection,
   structured search/query results, bounded summaries with explicit drill-down,
   and a reusable programmatic or persistent Python workspace where appropriate.
   For broad source-tree text searches that risk dumping many long lines, use
   `~/bin/rg-skim PATTERN PATH...` for total match counts, bounded per-file
   counts/previews, and explicit truncation; narrow with paths/patterns or raise
   `--max-matches`/`--max-files` to drill down. Previews stop at a total budget
   (`--max-chars`, default 4000); when omitted, the notice prints the exact
   `--offset N` for the next page (commit e321940; counts always cover every match,
   paging the whole result set returns each match once). For several related searches over
   the same tree, batch them in one invocation with repeated `--also REGEX`, e.g.
   `rg-skim 'needleA' src --also 'needleB' --also 'needleC'`. Each query keeps
   separate counts/previews and visible errors; this reduces agent round trips
   without conflating search results. It reports `NO_MATCH` explicitly. Do not reduce every idea to
   suppressing output from one existing command.
3. Inspect existing capabilities first. An existing helper is a starting point:
   improve its interface, batch work, fix adoption or address the remaining cost.
   If already solved, prove that and continue to the next ranked target.
   Batch native reads (the `paths[]` array the read guidance teaches) are labelled
   `read:batch`, not `read:other` (fixed 2026-11-11 after the 10-conversation audit
   ranked read:other est 61,998 across 27 calls with 7 oversized while hiding the
   cause). On that sample, 14 batch calls carried est 51,194 with all 7 oversized
   read outputs (17-26k chars each, conv-178ce29ab3ef579f:67/70/73/149/257 among
   them): a wide survey of long documents at `max_chars` 10-12k legitimately fills
   the batch cap; judge those calls against the section relevance of what was
   surveyed, not as raw dumps. For surveys of more than four Markdown files, use
   `~/bin/md-context --index QUERY FILE...`, then query only relevant sections;
   this returns heading/line references before section bodies and avoids sending
   whole-document excerpts into context. `read:batch` also counts as bounded
   adoption in `Helper adoption:` (that sample: 14 batch reads, bounded_share
   0.032 -> 0.047). Measure the fix's adoption by the next audit's `read:other`
   ranking: true read:other is now only single-file reads of non-listed extensions.
4. Implement ONE durable improvement, test against a representative real
   operation, and connect it to the skills, tool descriptions or consuming
   prompts that make future agents use it. Follow the affected project's normal
   build, review, publication and installation requirements.
5. Compare original versus replacement call counts and returned payload/token
   estimates. Verify equivalent correctness, visible failures and retained
   evidence. Report measured results separately from expected future savings.

Exploratory, debugging, research, coding, UI and design work is not exempt. The
reasoning may remain agentic while its surrounding retrieval, transformation,
comparison and verification become cheaper. "No mechanical recipe", "already
scripted", "not repeated enough" and "no cheaper model" are not completion
criteria. Never downgrade coding work or `agentic-auto` to `agentic-low` as a
substitute for improving tools.

Every successful scheduled run must ship one useful, verified improvement and
its adoption change. Do not manufacture work or hide risk to satisfy this rule.
A genuine blocker must name the evidence and next concrete action and be reported
as incomplete, not as success or "nothing to do". If there is no useful tool
activity in the sample, widen it and exclude this audit's own runs. If evidence
is missing, fix the audit rather than conclude there is no opportunity.

Retain the chosen hotspot, rejected alternatives, invocation and before/after
results in conversation memory. Check the previous run's result to avoid
repeating the same change. Keep the final report short: winner and evidence,
what shipped, invocation, measured before/after, adoption change and limitations.

## Verify changes to this helper

```bash
~/.agents/skills/token-audit/scripts/run check
```

This runs the pinned local Ruff lint/format checks and six read-only live API
integration tests from the correct project directory. No model calls are made.

## Ranking models by time-token efficiency

For a specific model-efficiency question, this existing separate command avoids
manual API pagination:

```bash
~/.agents/skills/token-audit/scripts/rank-models.sh [--days N] [--min-convs N] [--json]
```

It groups completed conversations by model and prints counts, recorded tokens
and cost, median tokens per conversation, median wall hours and tokens per hour.
Prefer median cost/tokens per conversation to wall time, which includes parked
or sleeping time. `--min-convs` defaults to 2; `--json` emits machine rows.

Recorded usage coverage is limited to what the daemon stores. In particular,
`last_usage` is not proof of whole-conversation or delegated-agent cost. Never
mistake low top-level usage for a cheap delegated workflow.

## Native read views and repeat stubs (agent-side read tools, daz-agentic)

- Oversized plain-file raw reads are answered by a native read view of the same lines (4,000 chars, exact drill-down). Covered shapes: solo `cat F`, `sed -n A,Bp F`, `head [-n] N F`, optionally after `cd DIR &&`, and since PR #1257 (v744, installed 2026-11-09) `cat F | head [-n] N`. Multi-stage pipelines and byte counts keep full output.
- Since daz-agentic PR #1919 (merged 5 Dec 2026 as 945fa3b7f) a raw read stage also takes the 4,000-character read-family view when every stage after it in its pipeline is a text filter (`head tail grep egrep fgrep rg ag sed awk gawk cut sort uniq tr wc nl cat tac rev paste comm join fold expand unexpand column iconv jq`). Covered: `rg -n NEEDLE a.go | cut -c1-230 | head -85`, `sed -n 1,120p f | head -148`, and a multi-stage line that ends in a non-read stage (`… | cut -c1-160; date -u`). A downstream non-filter producer (`| python3 -`, `| xargs rm`, a `>` redirect) or a read whose own output is redirected still keeps the 16 KB view.
- Measured by replaying every bash call of the 10-conversation audit of 5 Dec 2026 through `readFamilyCommand`: 84 oversized calls carrying 591,982 chars before, 44 calls carrying 276,538 chars after (chars/4 proxy: 147,995 -> 69,134 est tokens, not billed usage). Replayed on one representative audited shape against a 213,752-char file: `sed -n 1,900p big.yml | cut -c1-900` returned 17,451 chars before and 5,001 chars after, with the 70,945-char full output still named for drill-down.
- Measured on a 400-line fixture: `cat data.txt | head -n 300` 21,300 chars -> 4,606 chars (chars/4 proxy, not billed usage). Measured on the solo sed form: 8,591 -> 4,602 chars.
- A same-turn identical `read` (same path, offset, limit, max_chars, and byte-identical content) returns a stub starting `Unchanged: this exact read` (PR #1255, v742). Measured saving on the 10-conversation sample: 0 exact same-turn repeats. The stub is unmeasured in practice, not proven useful.

## Audit fingerprints and repeat counts (corrected)

`argument_fingerprint` hashes the full arguments. Start events carry only some keys (for example `path`); `offset`, `limit` and `max_chars` are on the paired `tool.requested` event. Earlier audits grouped reads by path only, so different ranges of one file were counted as repeats. The corrected audit uses the paired request's arguments when `same_call` confirms they agree. Before the fix: `read` identical-argument repeats 35; after: 1 (same 10 conversations). Earlier published figures of 19 same-turn repeats, 25.8k proxy tokens and 32k tokens are withdrawn.

## Same-turn duplicate lines in raw read-family bash output are elided (daz-agentic PR #2712)

Read-family bash output (raw `sed`/`cat`/`head`/`tail`) is already capped at 4,000 characters per
call, so the remaining observed waste is content the model already has above in the same turn.
Measured on the 10-conversation audit of 1 Jan 2027 (excluding the audit's own runs): plain
file-content bash calls printed 3,793,566 chars, and 213,506 net chars (5.6%, ~53k chars/4 proxy
tokens) over 299 calls were contiguous runs of >=3 verbatim long lines already printed earlier in
the same turn, up to 34.5k chars in one conversation. Overlapping `sed` ranges, a second `cat` of a
document already read and `head` of a file whose middle was read all repeated content;
`repeatBashStub` only caught an identical command with identical output.

With daz-agentic PR #2712, after a successful read-family command, `bash_shown.go` (`elideShownBash`)
replaces each qualifying contiguous run of already-shown lines (>=12 chars each, >=150 chars in the
run) with one marker naming the run (`[... N lines (C chars) already shown earlier in this turn;
first line: ... ...]`). New lines stay in full; failures keep their full output and error status;
short lines, `grep`/`rg` filters and non-read commands are untouched; memory is per turn (Set) like
`repeatBash.go`. This does not teach a helper: agents still pay the first raw read. Adoption measure
for the next audit: compare plain raw-read output chars per call in conversations created after the
release publishes with the 1 Jan 2027 baseline, and keep tracking `bounded_share` as before.

## Adoption measurement

Count bounded helper use (file-skim, rg-skim, shell-skim, remote-probe, md-context, memory-digest, gh-skim, web-skim, conv-skim) against raw `cat`, `sed`, `head`, `tail`, `grep`, `rg` and `ssh`, grouped by conversations started after the change. Post-v728 sample (7 conversations, measured 2026-11-09): bounded 14 (file-skim 9, rg-skim 5) against about 1,323 raw stages. Adoption is still negligible, so a larger change to agent-facing guidance is still the open problem.

## Single-file read batching nudge (daz-agentic PR #1364, merged eda7bd5, release v842)

The agent-side `read` tool appends one `[agentd3 read guidance]` note on the third
successful single-path read in a turn, naming `read {paths:[...]}`. It is stated once while the
model can still see it (see "Guidance contracts are stated once" below) and
batched calls never count. The note recommends batches of up to four files (PR #1367, release v844): a larger batch shares one 24000-char result, so each file's excerpt shrinks below the single-read size. Each file in a batch shows up to 6000 chars, against 12000 for a single read (measured on a real turn: four-file batches cut 7 of 21 files; 6 calls instead of 21). Live check on v846 (7b9cf3af) showed the "up to 4 files" and 6000-char text on the third single read. Verified live on v842: the note appeared on read 3, not on read 4,
and not on a batched read. The audit measured 164 single-file reads over 21 multi-read turns
(132 batchable) before the change. Measure adoption by comparing single-path `read` calls per
turn in conversations started after 2026-11-12T14:13Z (v842) with the earlier cohort. Pre-change baseline
(119 completed conversations, 2026-11-09T01:04Z to 2026-11-12T14:13Z): 1,553 single-path reads, 306 batch reads;
123 turns had three or more single-path reads, and 53 of those turns (43%) also made a batch read. No conversation
had started after 2026-11-12T14:13Z when this baseline was taken, so the post-change figure is still unmeasured. This is a
measured mechanism, not a measured token saving, until the next audit shows the drop.

## Database reads: `db-skim` replaces raw `psql -c` (~/bin, tests in ~/bin/tests/test_db_skim.py)

Raw `psql` output was unbounded and the audit classified it `shell:other`; the audited conversation conv-e93d357a8bccd38f ran 115 psql-like calls returning 282k chars. Use `~/bin/db-skim 'SQL' ...` (read-only, per-result cap, exact drill logs, errors kept, exit 1 on any ERROR). `psql` is now labelled `shell:psql` (raw) and `db-skim` counts as bounded adoption.

## `list_agents` roster is capped (agentd3, PR #1948, merged 5 Dec 2026 as `ed1a8644`)

`list_agents` was the worst tokens-per-call native tool in the 12-conversation audit of
5 Dec 2026: 42 calls carrying 700,439 chars of output, 35 oversized, average 16,677 chars
per call and a worst case of 33,336 chars for a no-argument poll of 59 children. 29% of that
worst payload was the same summary printed twice — a child that finishes with a completion
summary stores identical text in `outcome_summary` and `completion_summary`, and the roster
emitted both — and another 61% was summary tail.

Since `ed1a8644` each roster entry carries **one** summary, `completion_summary`, capped at
200 runes (`agentListSummaryMaxRunes`); an `outcome_summary`-only child has it moved into
that field. Replaying the three worst live payloads: 94,626 -> 63,611 chars, a 32.8% cut.
`wait_for_agent` still returns one child's full 600-rune summary, so use it to wait rather
than polling this roster: the tool description now says so.

When auditing, `list_agents` calls before 2026-12-05 are a genuine hotspot; after it, treat
a remaining large total as *polling* cost (calls × roster) rather than payload cost, and
check whether the agent used `wait_for_agent`. Do not re-propose trimming the roster summary
further — capping it removed the redundancy and the 200-rune cap is what keeps the roster
identifying each child.

## Identical failing-call loops are stopped (agentd3, PR #1987, released v1429)

The audit of 7 Dec 2026 showed `task_fully_completed` as a top repeated-input tool. The
cause was one rejected summary re-sent unchanged: in 60 conversations, seven runs of
identical failed calls lasted 9 to 297 attempts, while 15 others ended at two or three.
`internal/pig/repeatguard.go` now ends the turn at the eighth consecutive identical
failure. It deliberately leaves tool results unedited: appending a warning to them broke
Nanny's native stall-detection tests in `internal/engine`, which `internal/pig` tests
alone do not catch.

When auditing, treat longer runs after v1429 as either a daemon restart resetting the
count or non-consecutive repeats, and inspect the events before proposing a change.

## Guidance contracts are stated once (agentd3, PR #2015, merge 2235bafd8, release v1453)

Every `[agentd3 read guidance]` / `[agentd3 shell guidance]` contract is now sent once while the
model can still see it, not once per turn. `nativetools.Set.SeedGuidance`
(`internal/pig/nativetools/guidance_memory.go`) marks the complete contracts found in the history a
turn sends; a replay boundary or empty history states them again. Repeat raw-read, git, ssh and curl
calls get no note; a repeat ambiguous shell failure keeps only its stage attribution; `git status`
and `git diff/show/log` are separate contracts. Nothing needs invoking, and the bounded helpers and
drill-downs are unchanged.

Measured by replaying real bash calls through old and new code, honouring replay boundaries
(characters, not billed usage): 10 audited conversations 158,671 -> 54,885; 59 conversations
426,281 -> 180,638 (931 -> 429 notes).

Verified 8 Dec 2026 on the published binary: a second turn carried only the 147-char shell attribution,
against 1,260 chars of re-sent contracts on the previous build. The main Mac had not installed v1453
(updater stuck on a v1451 journal; Praxis 972, then 973), so check `/healthz` before expecting it.

To exercise a published binary without installing it: run it as `agentd3 serve-validation CONFIG.json`
inside `tools/ci/agentd3-test-fixture.py`, with a database named `agentd3_check_a_<16 hex>` created in
that private server, a spare loopback port, the real HOME, the provider from
`~/.config/daz-secrets/provider.toml`, then POST `/v1/shutdown/undrain`. Conversation creation needs
`source`. The script is attached to Praxis 969.

When auditing after v1453:
- "No new information" or "already stated earlier in this turn" in a bash result from a newer build is
  a regression (read-miss and search-path-miss notes are separate and still say it).
- Helper adoption must not be attributed to note repetition: before the change, the next five read-type
  calls after a full note used a bounded tool 24.9% of the time, after a repeat note 21.7%.
- Python/Bash code mode does not seed from history.

Next candidates seen in the 8 Dec 2026 sample, not addressed: the `improve` skill read 56 times
(271K chars, 19 of 59 conversations); re-reads after replay boundaries (conv-6ee91fdf233cec74
re-sent about 1.1M chars already seen before a boundary; whether avoidable is unproven).
`daz file-skim --search` (Praxis 958) had no organic use in its first 22 conversations: only its
verifier called it (2 calls) against 15 raw `rg -l`/`-c` calls.

A 40-conversation audit that reports `partial` can be honest: on 8 Dec 2026 the only gaps were two
interrupted bash calls with no terminal event (conv-7597f09932ae5279:82, conv-ce965918932d37e1:1572).

## Gotcha: running the agentd3 full check from an agent shell

The agent bash tool passes sockets on fds 7 and up. `./run component agentd3 check` needs fd 8 free,
prints `observer control descriptor is already occupied`, and later reports TIMED OUT having proved
nothing. Launch it detached as `./run component agentd3 check 7>&- 8>&- 9>&- > LOG 2>&1` and write
the exit status to a file. A fresh worktree also needs `components/agentd3/local/config.toml` and
`config-test.toml` symlinked from `~/.config/agentd3-ci`.

Targeted store-backed tests in `internal/pig` and `internal/mcpbridge` also need the private fixture:
from `components/agentd3`, `python3 ../../tools/ci/agentd3-test-fixture.py -- go test -p 1 -count=1 ./internal/pig`.
A bare `go test` fails them all with `descriptor must name fixture.json inside its owned a3-ci root`.

If the fixture says `native Auto must be clean ... at pinned revision REV`, the installed `auto` has moved on. Build the
pin into scratch and put it first on `PATH`: `git -C ~/src/auto worktree add --detach DIR/src REV`, then
`cd DIR/src/src && go build -o DIR/bin/auto ./cmd/auto`, and remove the worktree afterwards.

## Injected messages are context cost too (9 Dec 2026, praxis 994)

The report now has an `Injected messages` section: size by kind (`praxis worker brief`,
`praxis verifier brief`, `other message`) with `conversation:event=chars`. Tool rankings never show
these. A 9 Dec sample of 34 conversations held 9 Praxis worker briefs totalling 6.2M characters
(about 1.55M estimated tokens), more than all `bash` and `read` traffic in the same sample, because
each carried project 283's whole record (one brief: 694,372 characters). Earlier runs set this aside
as not tool payload; compare this section with the tool rankings before choosing a target.

Praxis now sends a project section over 30,000 bytes bounded (praxis `ai.ProjectContextBudget`), and
agents read the rest with `praxis context ID --find 'WORDS' | --task ID | --goal ID [--limit N]`
instead of `context ID` (1.6M characters), `task show ID` (424k; it repeats every project resource)
or `goal show ID` (151k). Released as PR #2057 / v1493. Replayed on the real record: brief 694,372 ->
40,364 characters; installed `--task` 3,134 and `--goal` 3,017 characters.

Adoption check for the next run: worker briefs started after the release should be about 40k in this
section, and verifier conversations should call `context N --task N`, not `task show N`.


When counting what ran after a `sleep` in the same turn, skip the sleep call itself: its
`tool.requested` event is recorded after `sleep.requested`, so a naive count shows nearly every sleep
as "followed by a call". Also dedupe by conversation id when samples overlap.

## Completion repair messages repeated the whole request list (9 Dec 2026, praxis 1002)

In the `Injected messages` section, `other message` was the largest line (865 messages, 2.2M chars) and
most of it was `Completion repair attempt n of 10` messages from the agentd3 completion auditor. Each
carried every user request so far, and attempts 2..10 for one request carried the same list as attempt 1
byte for byte (conv-ce965918932d37e1: four identical 44,818-char copies; conv-b0958d4c08b0fd9b: 19
repairs, 650k chars). Replay on the recorded texts of 8 sampled conversations: 39 rejection repairs,
1,548,793 -> 728,076 chars (est. 387k -> 182k tokens; a proxy, not billing).

Shipped in daz-agentic PR #2065 (merge a0306237b, installed as v1500; live host binary contains the new text): attempts >= 2 carry a one-sentence pointer (`completionAuditRequestsRepeat`
in `components/agentd3/internal/engine/completion_audit.go`); attempt 1 and the judge input are unchanged.
To find which kinds hide in `other message`, group `user.message` texts by their first 70 characters with
digits masked (`audit_api.events`), not by conversation.
Adoption check for the next run: repair messages for attempt >= 2 should be ~1.5k chars (grep the first
line `Completion repair attempt N of 10`), and an `other message` total that no longer grows with attempts.
Remaining: attempt 1 still re-lists every request (74k chars at 75 requests); the sleep-wake text
(`You called the sleep tool (reason: ...)`, 74+38+21+20 messages in conv-b0958d4c08b0fd9b, ~100k chars) is next.

## Attempt-1 repairs re-posted the whole cumulative request list (10 Dec 2026, praxis 1008)

The 9 Dec pointer fix (PR #2065) removed attempts >= 2, and adoption held: no attempt >= 2 repair in
the next 10-conversation sample repeated the list. The remaining cost was attempt 1 itself, because the
repair budget renews on every new user-authored request, so each new request re-posted the entire
cumulative list. In the 10 sampled conversations 17 repairs carried 699,262 chars, 336,395 of them in
9 attempt-1 messages; conv-ce965918932d37e1 posted eight attempt-1 lists (14,320 -> 47,107 chars) and
four of them were byte-identical 48,633-char copies. A 60-conversation sweep found 26 attempt-1 lists
totalling 2,378,998 chars (median 36,746, max 678,695).

Shipped in daz-agentic PR #2075 (merge 9f15a38fb, release v1511) and PR #2078 (oversized single
request): `components/agentd3/internal/engine/completion_audit_requests.go` adds `auditRequests`
(`Combined` for the judge, `Entries` for presentation). `completionAuditRepairRequestList` keeps the
newest requests verbatim within 8 KiB, names every earlier request by a 70-rune one-line opening within
an 8 KiB index, and states the count and characters not repeated; `completionAuditClippedEntry` carries
the head of a single request larger than the whole budget with `[… N characters omitted …]`. The
decision agent still receives the unbounded combined text. Replay of the 26 recorded attempt-1 lists:
2,378,998 -> 237,650 chars (90%); the three worst cases (442,633 / 466,435 / 678,695) land at ~8.2k.

Adoption check for the next run: attempt-1 repairs should be ~1.5-20k chars regardless of how many
requests accumulated, and should contain `earlier user request(s), N characters in total, are not
repeated in full here`. Next largest injected kind: the sleep-wake text
(`You called the sleep tool (reason: ...)`, 46 messages / 39,457 chars in this sample).

## `source-skim`: locate declarations and optionally read one exact body (Praxis 1398)

Use the installed helper when you need declaration locations, not arbitrary text matches:

```sh
~/.agents/skills/token-audit/scripts/source-skim 'removeNamedProvider|logoutSecretStore|confirmProviderRemoval|runProviderMutation' components/agentd3/ui/app.js
~/.agents/skills/token-audit/scripts/source-skim --read refreshSessionListFromUser 'refreshSession' components/agentd3/ui/app.js
```

The regex matches `file-skim --outline`'s **lexical declaration rows**, with complete
match counts, source line numbers, a bounded page and an exact quoted continuation.
`--read NAME` additionally requests one exact Go or JavaScript function in the same
call, using the installed `~/daz-agentic/current/daz/bin/daz file-skim --function`
(same language/grammar limits). The helper requires that native installation; it
does not use or downgrade to the older PATH `file-skim`.
Use `Type.Method` for Go methods. Any body omissions retain the original drill-down;
missing/excluded declarations return 1 and invalid input, unavailable exact bodies
or failed reads return 2. For call sites or arbitrary text, use `rg-skim` or
`file-skim --grep`: an outline is not an exhaustive parser or text search. If a
very long path, regex and body cannot fit a single page, shorten the selector
or request the exact body separately; the helper will not return a partial count.

In a replay on the retained audited worktree, event `conv-a9834aef2c72bf32:389`
found all four provider declarations in 466 characters of stdout (original
recorded grep-plus-range output: 4,098 characters, including bodies). Event
`:645` returned three matching declarations and the exact ten-line refresh body
in 817 characters (original: 3,497 including extra JS and HTML context). One
call each; these are narrower payloads, not equivalent-workflow savings.

The audit's largest operation was shell:sed (298 calls, 259,904 estimated payload
tokens); 62 calls in `conv-a9834aef2c72bf32` combined or performed `sed -n` on
`app.js`. Audit adoption check: compare `shell:source-skim` to raw `grep -n "function`
plus `sed -n A,Bp` on `.js`/`.go` files. This route uses the already installed
`file-skim`; it does not need an AgentD3 release or change that tool's syntax.

## Source navigation: `file-skim --function` / `--outline` named in the read guidance (daz-agentic PR #2090, 10 Dec 2026)

Audit of 10 conversations (Praxis 1015): `shell:grep` 325 calls est 110k, `sed` 89, `cat` 114; helper adoption
bounded=59 raw=936 (6%). `file-skim --function/--outline` (shipped for Go/JS earlier) had 0 uses while 124 raw
`grep -n`/`sed -n A,Bp` calls hit one 24,131-line `ui/app.js` in conv-c5aa31ae1e19ecf4 and conv-b15c196e6cb185cd
(grep for a name, then a guessed sed range). The helper sentence in the oversized-read note and the native read view
now names both forms. Real operation (conv-b15c196e seq 93, `showTaskLimitsView`): grep+sed pair 1,418 chars over
2 calls (and the guessed range 5381-5420 was not the function; it lives at 11090-11110); `file-skim --function
showTaskLimitsView app.js` 969 chars, 1 call, exact lines. Adoption check next run: count `--function` and `--outline`
in `shell:file-skim` calls (was 0 of 41 file-skim calls); raw grep/sed on `.go`/`.js` files should fall.

## The wake checkpoint's "Current goal" was the harness quoting itself (11 Dec 2026, praxis 1030)

A wake prompt carries a `Progress checkpoint (evidence, not claims):` section whose first line is
`Current goal:`. It was rendered from the plain newest rows of the conversation, and the newest rows
around a wake are almost always the daemon's own text: the previous wake prompt, a completion-repair
instruction, a guidance contract. Measured in the production store over the 911 wakes of 10-11 Dec 2026,
861 (94%) put harness text in `Current goal` — 857 echoing the previous wake prompt and 4 echoing a repair
instruction — and only 50 named a request a person wrote, because the real request sat a median of 1,701
rows (p90 9,297) back, far outside the 24-row tail. Zero of 912 wakes had a non-harness user message inside
that window. The cost is not only bytes: the woken model was told its obligation was its own previous prompt.

Shipped in daz-agentic (worktree conv-6094af14884edc49):
`internal/store/progress_checkpoint.go` `ProgressCheckpointTail` keeps the same bounded newest-24 rows and
`UNION`s in the newest `user.message` whose `data->>'origin'` is not `harness` (LIMIT 1, still one indexed
read), and `internal/engine/wake_progress.go` `progressCheckpointText` skips harness rows via the new
`isHarnessMessage`, so the goal is the newest thing a person asked for while the tool receipt is unchanged.
An absent `origin` (rows written before the field existed) is user-authored and still counts.

Adoption check for the next run: take wakes after the release and confirm each wake prompt's `Current goal:`
is not a `You called the sleep tool` or `Completion repair attempt` string. Replay query — expect 0 harness
goal lines and a non-null pin for essentially every wake:

```sql
WITH wake AS (SELECT conversation_id, seq FROM events
  WHERE type='user.message' AND data->>'text' LIKE 'You called the sleep tool%' AND ts >= '<release>')
SELECT count(*) wakes,
       count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM events u
         WHERE u.conversation_id=w.conversation_id AND u.type='user.message' AND u.seq<w.seq
           AND coalesce(u.data->>'origin','') <> 'harness')) no_real_goal
FROM wake w;
```

Do not re-propose bounding the `Last verified receipt` line: it is already one clipped 160-rune field.

## Praxis worker brief: "Other project goals" bounded (daz-agentic PR #2131, praxis 1047, 12 Dec 2026)

Audit of 10 conversations: every praxis worker's first user message was ~25,000 chars (3 briefs, 75,169 chars
total, est 18,793 tokens, chars/4 proxy). The `Other project goals (75 of 75 shown)` section was 6,407-6,566
chars and identical for every task, though almost none bears on the assignment. Since PR #2131 a bounded brief lists
only goals whose statement shares a word with the task title (heading `Other project goals sharing words with
your title`, 2,000-byte budget) plus `N other goals are not listed; open one with --goal ID or find it with --find`.
Measured on the real 75-goal section: 6,566 -> 79 chars (3 titles) / 258 chars (1 title with a match). Published as release v1562 (build 27ecbf6; the installed `daz` store binary 217808…/bin/daz contains the new text; the running praxis host picks it up on its normal swap). Check in a
later audit (workers created after that swap): `Other project goals (` should no longer appear in
`praxis worker brief` messages and the brief should be ~19k chars. Remaining brief cost: completed/remaining task lists
(~7k) and RESOURCES (~4.6k). Not chosen this run: the 260-line `file-skim --max-chars 0` source reads (deliberate, ~3k
tokens each, no avoidable step), `AGENTS.md` reads (9-12k chars, once per conversation), `brain_search` (5.6k chars x9).
Adoption (10 convs, started 2026-12-11/12): bounded=67 (file-skim 55, git-skim 5, md-context 3, rg-skim 3, read:batch 1) vs
raw=382 (grep 125, head 61, tail 71, cat 37, git 26, sed 23, rg 23).

## Memory-review evidence pasted whole into a scheduled prompt (daz-agentic PR #2151, 12 Dec 2026, praxis 1062)

The audit's `Injected messages` → `other message` line can be one giant message, and no tool ranking
shows it: `conv-a0207267d70a9a0b:286` was 232,813 characters, the whole evidence JSON that
`{{agentd3.memory_review_evidence.v1}}` expanded to (121k-252k in six recorded nine-hourly runs).
The claim now freezes a one-line-per-event overview; complete events come from
`agentd3-cli memory review-evidence --conversation ID --until WATERMARK --seq 7,40-48`
(`--overview` shows what a review sees). Measured live on one snapshot: 331,628 -> 38,813 characters
before any drill-down.

Adoption check for the next run: in the next `Improve Mnemos memory usefulness` conversation, the first
message should be ~40k characters starting its evidence with `MEMORY REVIEW EVIDENCE OVERVIEW`. Sum the
drill-down output too: if a run reads most of the evidence back, or cites fewer events than the earlier
reviews did, the overview is clipping what matters.

Method: open any `other message` over ~50k characters before ranking tools. `audit_api.events` returns the
full `user.message` text; group by its first line.

Previous-run adoption measured 12 Dec 2026: `file-skim --items` (PR #2141) had 11 calls in 37
conversations, 10 by its own audit run and 1 by its verifier, so no organic use yet. Candidate cause, not
yet proven: two different `file-skim` programs resolve here. The harness alias first on PATH has
`--items` and `--function`; `~/bin/file-skim`, the path this skill and many prompts name, has neither.
Call bare `file-skim` for those two flags, and check this before shipping another file-skim feature.

Follow-up (PR #2152, v1584): the drill-down prints one compact JSON line. It had been indented by the CLI,
so 20 events cost 41,299 characters instead of 32,911 and one call passed the 16 KiB bash view. Measure a
new tool by the CLI stdout the agent receives, not by the server's JSON.

## Native read view header states helpers once per turn (daz-agentic PR #2252, praxis 1120)

Audit of 10 conversations (2026-12-16) again ranked raw `shell:sed` (199 calls, 148,837
chars/4 proxy) and `shell:grep` (272 calls, 116,453) first. Most raw read-family calls
were already capped at 4,000 chars by the bash read view, so the remaining measured
leak was the header: in conv-897f97f9989ebf4e all 10 native read views carried the same
805-character bounded-helper sentence (8,051 header chars; 8 later views in one turn
restated 5,144 characters). `nativeReadView` now includes `boundedHelperText()` only
on the first native view of a turn (new per-Set `nativeViewHelperStated`, seeded from
replayed history by `SeedGuidance`); later views keep the measured size, line content
and exact drill-down without the repeated sentence. Measured replay proxy: 5,144
chars (~1,286 tokens, not billed) avoided on that conversation. Check adoption next run
by counting native-view headers longer than 120 chars per turn (expect at most one).
This does not change helper adoption: bounded share was 69 of 1,112 (0.062) this run.

## PR-to-live verification with `live-skim` (one command, three verdicts)

`live-skim --pr N --component NAME` follows a daz-agentic change from open PR to the serving release in one
bounded report (about 8 lines), replacing separate `gh pr view`, `gh run list`, `gh run view`, `gh release
view`, `readlink ~/daz-agentic/current`, manifest and `curl .../healthz` calls. It lists the PR's latest
workflow checks (failed ones carry `gh-ci-skim run ID` drill-downs), proves the merge commit is on main **and
in the installed release**, then compares the requested running component's health/version/build with the
installation. Omit `--pr` for an install-and-serving snapshot; omit `--component` to check agentd3, praxis,
and nanny. Use `--sha FULL_SHA` for a merged commit without a PR.

| Exit | Verdict | Meaning |
| --- | --- | --- |
| 0 | `LIVE:` / `INSTALLED:` | merged, in main, in the installed release, serving |
| 2 | `PENDING:` | still moving: checks running, PR open with passing checks, merged but publish or install not finished |
| 1 | `NOT VERIFIED:` | a check failed, PR closed unmerged, or evidence contradicts; the cause is listed |

Do not poll it in a loop. Wait with the `sleep` tool's `watch` so a turn is only spent when the state changes:

```sh
~/bin/live-skim --pr N --component agentd3 --no-probe   # one snapshot
# sleep {minutes: 3, reason: "PR N to live", watch: "~/bin/live-skim --pr N --component agentd3 --verdict",
#        peek: "~/bin/live-skim --pr N --component agentd3 --deadline 16"}
~/.agents/skills/token-audit/scripts/live-skim --pr N --component agentd3  # direct installed route
```

`--verdict` prints only `LIVE`, `INSTALLED`, `PENDING` or `NOT VERIFIED`, with the same exit code, so the watch
wakes when the verdict changes and not on each check or step. It names no cause: always pair it with the peek
above and read the causes before acting on `NOT VERIFIED`. The daemon kills a watch or peek after 20 s, so
`--verdict` stops at 16 s (a larger `--deadline` is refused with it) and the peek needs `--deadline 16`. Stopping
kills the check's process group, which covers blocked file reads and ordinary child processes. It does **not** kill a
child that moved itself to another process group (`setsid`); none was seen doing so when the `gh` and `daz` commands
it runs were reviewed. Evidence still missing at the deadline is `NOT VERIFIED` and named (`no answer within`,
`not run`, `evidence incomplete`): rerun without a deadline before calling it a failure.

`NOT VERIFIED` with `root manifest and current generation manifest disagree` can be an install in progress: dazup
moves `current` before it writes the root `manifest.json`. It can also be an interrupted install or a real
mismatch, and `state/journal.json` cannot tell them apart (it does not prove the updater is alive), so it stays
`NOT VERIFIED`. Check again after a few minutes; if it persists, inspect. In an audit of 8 PR jobs (29 Dec 2026),
13 of 14 such outputs fell inside a recorded install window: a correlation, not proof of the cause.

The report names the generation and bounded evidence; `--json` is structured, `--no-probe` only proves
installation, and a missing or contradictory requested check exits nonzero. For a failing check run the
named `gh-ci-skim run ID`; for the full host health use `dazup health --json` as named in the report. `LIVE`
covers only the requested host/components. It does not prove the PR belongs to a particular component
artifact, cover feature behavior or other hosts. Measured 16 Dec 2026 (praxis 1115): in the 40 most recent
conversations 525 raw PR/CI/release/health bash calls (`gh run view` 212, `gh pr view` 53, `gh run list` 49,
`gh release` 35; est. 226k tokens by chars/4, with health curls over-counted) in 32 conversations against 12
`live-skim` and 3 `gh-ci-skim` uses; the PR-lifecycle states (open, checks running, merged, publishing) were
not covered by `live-skim` before this change, so agents fell back to raw `gh`. The next token audit tracks
`shell:live-skim` adoption; compare actual raw-chain call and payload totals, not billed tokens.

## Verifier PR evidence: brief the existing report, and check it is right first (18 Dec 2026, praxis 1148)

52 praxis verifier conversations: 182 calls (498k chars, mixed with diffs) gathered PR, check, merge, release
and health evidence; `gh-ci-skim` had 0 uses there and `live-skim` 17. Two causes, two fixes:

- `gh-ci-skim pr` reported **failure** for merged PRs whose final head was rebased and pushed by CI (runs with
  zero jobs: 3 of the last 30 merged PRs), and `live-skim` showed no checks for them. Both now judge the runs
  that ran jobs and name the tested sha; `gh-ci-skim pr N --json` is the single owner of that rule.
- The praxis verifier brief now names `live-skim --pr N` (it also lists changed files) when the host has it.

Replay proxy (chars, not billed): re-running only the 79 `gh pr view`/`checks` calls of 41 verifiers gave
96,878 chars (each capped at 4,000) against 51,201 for one report each. A strict whole-call replay (only calls
made entirely of report-covered stages) found just 8 calls: 20,928 to 8,462 chars. So the saving is small until
verifiers stop mixing PR reads with diffs and tests. Next audit: count verifier conversations that start with
`live-skim` and their raw `gh pr|run` calls.

Rejected here: capping for-loop read output at 4,000 chars (about 7k tokens in 10 conversations, and 44% of
truncated reads were re-touched within 3 calls).

## Waits cost model turns, not tool payload: `sleep` takes a `watch` (daz-agentic PR #2185, 13 Dec 2026, praxis 1080)

Rank waits by recorded `turn.completed` usage, not by tool payload. In 40 conversations (one sync incident
excluded) 52 turns matched "CI wake, at most 3 bash calls, no edit, slept again": 162 calls, est. 42k tokens of
tool payload, but 5,771,225 recorded prompt tokens (3,828,185 cached). The match is loose: only 31 of them
(3,601,698 prompt tokens) ran no command that changes anything, and some others did real work such as opening a
PR. Exclude acting commands when recounting. `sleep` now takes `watch`, a shell command the daemon re-runs 30 s
after each sweep; the conversation wakes when its output or exit status changes. The owner's 3-minute cap still
applies, so an unchanged wait wakes every 3 minutes: a replay of those waits predicts at least 24 of the 52 turns
remain. Live on v1618: a `watch` wake 3.9 s after the awaited file appeared, a timer wake saying unchanged, and
one unrelated conversation using it unprompted within minutes.

Adoption check for the next run: in `sleep.requested` events count `data->'watch' IS NOT NULL` against CI/deploy
waits, and wake causes (`conversation.updated`, `routing=wake`: `watch` vs `timer`). Then recount idle re-check
turns (a CI wake with at most 3 bash calls, no edit/write, that sleeps again). A timer wake that says the watch
is unchanged should sleep again with no tool call; bash calls there mean the instruction is being ignored (since
PR #2485 give the check to `peek`, last section). Watch
output that changes on every run (clocks, durations) wakes every 30 s: look for repeated `watch` wakes.

Measured lead not yet taken: the `git-skim` note appeared in 38 tool results in 28 of 40 conversations, no
`git-skim` call followed any, and 37 of the 38 ran more raw `git diff`/`log`/`show`. The note does not change
behaviour; do not add another note for git.

`live-skim` compares the running build with the manifest's per-platform `build_sha`, not the component's
`source_sha`: a release carries an unchanged component forward, and the old comparison then reported a false
`NOT VERIFIED` (seen on v1619, 13 Dec 2026).

## task_fully_completed length-rejection loop (daz-agentic PR #2235, praxis 1108)

Audit of 10 conversations (2026-12-15): 933 of 1,160 `task_fully_completed` calls
were word/character-cap rejections. The rejection already offers the longest fitting
prefix, but agents copied it back only 28 times; conv-c50aa42e08dfca49 resubmitted
the same 32-word summary 654 times (events 77748-120371, ~92 min) and
conv-b0958d4c08b0fd9b had a 101-rejection run. Proxy for the 857 calls that follow a
first rejection: 593,247 chars of arguments plus results (est. 148K tokens, not billed).
From PR #2235 the second over-length call in a session stores the fitting prefix
and the result states exactly what was kept (`store.CutOverlongCompletionSummary`).
Write the summary at 30 words or fewer the first time; the first over-length call
still rejects. Check adoption by counting `Invalid completion summary` results per
conversation in the next audit (expect runs of at most 1).

## Measure a classifier change by replay before quoting it (daz-agentic #2266/#2267, 17 Dec 2026)

A saving estimated from a hand scan (5 calls / 8,221 chars) went into a merged code
comment and replay did not reproduce it (4 views / 6,987 chars, 0.5% of bash result
chars), which cost a second PR. Before writing a figure anywhere: pull the sample's
recorded bash commands and results from `/v1/conversations/ID/events`, then run them
through the real Go functions from a temporary `_test.go` via `go test -overlay`
(old source swapped in for the "before" run). Take the total from the recorded results,
not from the replayed old-code output.

## Unchanged timer wake omits the already-shown watch output (daz-agentic PR #2288, praxis 1140)

Audit of 10 conversations (2026-12-18): 944 sleep-wake prompts (829,529 of 2,092,146 `other message`
chars) and 1.74M estimated tool tokens; raw `shell:grep` 631 calls / 215,862 proxy, `shell:sed` 207 /
189,323, `shell:tail` 684 / 173,111, `sleep` tool 966 calls / 112,295 (345 of 916 watched sleeps in
conv-b0958d4c08b0fd9b). The watched-sleep timer wake echoed the watch command and its full output
("Your watch output is unchanged since you armed it.\nWatch `cmd` exit N:\n<out>") even though the
arm's own tool result showed the same reading in the previous turn. In the sample 280 unchanged timer
wakes matched their arm output 280/280: 121,170 watch-section chars; a one-line stub (exit code and
output chars) is 30,680 chars, saving 90,490 chars (~22,622 est tokens chars/4 proxy, not billed
usage). Changed observations, early change wakes and failed watches keep the full section.
Check adoption next run: timer wakes whose watch digest equals the arm digest should carry no `Watch \``
command line or output; count them in `user.message` texts (digest comparison via the arm result).

## Cache re-writes are invisible to payload rankings (daz-agentic PR #2343, praxis 1179)

The ranked tables count tool payload. They cannot see a turn that pays to write the whole conversation
to the prompt cache again. For Claude conversations read `turn.completed` events: in
`data.usage.iterations[0]`, `cache_creation_input_tokens` far above `cache_read_input_tokens` on a turn
that followed the previous one within the cache lifetime (1h) is a re-write. Check this before ranking
payload hotspots. In conversations updated 18 to 20 Dec 2026, 303 such turns (over 30k written, over half
of the context) carried 110.4M cache-write tokens in 13 conversations; 107.5M of those were one
conversation that woke from `sleep` 277 times. Recorded usage, not a bill.

Cause: each turn rebuilds the Claude session, and Claude Code's message marker sat after an environment
block the next rebuild does not replay. PR #2343 marks the last replayed block
(`components/agentd3/runtime/claude-agent-sdk/bridge.mjs`); nothing needs invoking. Live haiku test:
next turn read 0 / wrote 61,442 before, read 61,021 / wrote 420 after. Still unfixed: the API looks back
about 20 blocks from a marker, so the turn after one with roughly ten or more tool calls re-writes
(measured at 30 calls). Adoption check: after the release, sleep wakes of small turns should show cache
read near the context size; a re-write there is a regression.

## Repeat sleep wakes state the progress checkpoint once (daz-agentic PR #2354, praxis 1189)

Injected prompts are context with no tool call, so the ranked tool tables miss them: read the audit's
`Injected messages` section and split `other message` by first line before ranking. In the 30 newest
conversations (19-20 Dec 2026) 1,170 sleep wakes carried 1.15M characters and 487,987 of them were the
progress checkpoint, although 1,137 wakes repeated the previous goal. A repeat wake now carries one line,
`Progress checkpoint: goal unchanged since an earlier wake; do not redo verified work.`; nothing needs
invoking. Replaying the recorded wakes: 857 become that line, checkpoint text 487,987 -> 204,842
characters (chars, not billed). Adoption check: after the release, count wakes by goal and expect a full
`Current goal:` roughly once per 24 rows, not once per wake.

The audit reads each sampled conversation's whole history, so long-lived conversations surface costs that
are already fixed (old completion-repair prompts, fixed by PRs #2065 and #2075). Check event timestamps
before picking a target.

The `brain_capture` echo named here earlier is fixed; see the next section.

## `brain_capture` returns the id, not the note (daz-agentic PR #2516, praxis 1288)

Every capture returned the whole stored node: the note just written, plus its metadata. The result is now
`{"degraded":false,"id":N,"status":"captured"}`, with `stored_content` or `stored_event_type` only when the
store holds something different. Nothing needs invoking. Replaying the 567 captures of 10 conversations
through the new function: 560,447 -> 30,351 characters (not billed tokens), 7 error results unchanged, 0
differing content. Live in agentd3 v1935. Adoption check: a successful `brain_capture` result has no `node`.

Next candidate, filed as praxis 1289: `brain_recent` returns notes the caller already received (one
conversation: 515 calls, 294,013 of 840,606 note characters repeated).

## Tool definitions are sent on every request: native `find` and `ls` removed (daz-agentic PR #2381, praxis 1204)

The ranked tables count call payload and cannot see the tool catalogue, which every model request carries.
Rank it too: 10-day call counts per tool name (`tool.requested`) against each definition's size. `find`
(32 calls) and `ls` (73) duplicated bash (63,229) and cost 1,154 characters on every request: built-in
definitions 8,221 -> 7,140, system prompt tool list 1,654 -> 1,581 (characters, not billed tokens; about
290 estimated tokens a request, mostly cache reads). Nothing needs invoking: use `ls` and `find` in bash.
A `Set` still executes both, so code mode keeps its functions. Adoption check: after the release, no
direct-mode conversation created since should record a `find` or `ls` `tool.requested`; code-mode calls are
brokered and do not count.

Known audit defect met in the same run: `shell:cat operation` includes `cat > file <<EOF` writes. Of 297
such calls in 10 conversations, 149 were file writes carrying 591,598 argument characters, so do not read
that row as unbounded reading; split heredoc writes out before ranking it.

## Praxis 1215: `disk-wake` replaces the hand-written disk-guard wake probe

The sleeping disk-guard run (conv-b0958d4c08b0fd9b, 3,754 calls, 137,198 events) re-issued a
hand-composed `df; tmutil destinationinfo; tmutil status; sysctl kern.boottime` block about 400 times
(157 + 106 + 73 + 48 variants), each returning 900-1,400 chars of unfiltered tmutil text. `~/bin/disk-wake`
(tests: `~/bin/tests/test_disk_wake.py`) prints the same facts in ~250 chars and shows a failed probe as
`UNAVAILABLE`. The disk-guard SKILL.md now tells the run to call it. Ceiling, not measurement: 400 calls x
~650 chars saved is ~260k chars (~65k estimated tokens) in a run of that length. Adoption check: in the next
disk-guard run, count `disk-wake` calls against `tmutil destinationinfo` calls.
Note: the audit's `shell:tail operation` row counts any pipeline ending in `| tail`, so those 628 calls are
mostly diagnostic blocks like this one, not raw file tails.

## Praxis 1220: large skills the scheduled prompt says to "read in full" get split

Audit of 120 conversations (reads of `skills/*/…md` in `read`/`bash` events): `disk-guard/SKILL.md` was read in 54
calls = 264,740 output chars over 5 conversations (conv-b0958d4c08b0fd9b alone: 18 reads, 95,360 chars,
events 31-83, 117181-117192, 124883). The scheduled prompt says "Read SKILL.md in full" and the file was 72,314 chars
(64 KB of dated gotchas/lessons), so every wake paged through all of it. `~/.agents/skills/disk-guard/SKILL.md` is now a
9,256-char core (one whole `read`) plus `references/gotchas.md`, `references/lessons.md` (byte-identical to the
removed text) and `references/INDEX.md` (`file:line title`, one line per entry). Wake cost is SKILL.md + INDEX
(~18.8k chars) plus only the matching sections, from ~72k+ chars. Integrity: `python3 -I
~/.agents/skills/disk-guard/scripts/check-references.py` (fails if an entry lacks an index line or SKILL.md grows past 12k).
When another skill that a prompt reads "in full" exceeds ~12k chars, apply the same split (core + references + INDEX +
check) rather than adding another reader. The disk-guard directory is not a git repo: its installed path is the only
publication. The prompt text itself lives in the owner-credentialed scheduler (`agentd3-cli nanny get` returns 401),
so it was not edited; it needs no edit because its target file is now the small core.

## Praxis 1221: headingless Markdown lists are searchable by entry text (md-context)

The 10-conversation audit ranked `read:md` first (84,735 est tokens, 38 calls). One file,
`components/agentd3/docs/UI_GOTCHAS.md` (133KB, 653 lines, one heading, every gotcha a bullet),
was paged in 14 offset/limit reads (159,544 chars across conv-c8814afc039b71e2 and
conv-6130951ac5f5eeab) because `md-context` matched heading titles only.
`md-context QUERY FILE` now falls back to entries (list items and paragraphs) when no heading
matches or the file has none: ranked best first, 6 per page, 1500 chars per entry with exact
`file-skim FILE:A-B` drill-down, `--skip N` to page, `--entries` to force it, `--index --entries`
for a one-line-per-entry map. Measured on UI_GOTCHAS.md: `scroll chat` 3,035 chars,
`composer height` 1,522, `clipboard copy` 2,014, `session list` 5,331, against 132,753 for the
whole file. The read tool's Markdown note (daz-agentic PR #2417) names it. The saving per future
UI-task start is predicted, not yet measured in a live run. `~/bin` has no remote, so md-context is
committed locally only (126a6a7).

## Agents run a bare `praxis` (daz-agentic PR #2430, merge 1f598d0d, release v1852, praxis 1234)

Call Praxis as `praxis doc show ID`, `praxis context ID --find 'WORDS'`, `praxis progress RUN ...`. agentd3 puts `praxis`
on every agent shell's PATH (beside `agentd3-cli` and `file-skim`) and, without `--config`, its client verbs read the
operator config. Never paste the `store/<hex>/bin/daz ... --config` path into a command or a `D=` variable.

This cost is not an audit operation row: it sits inside briefs, outputs and inputs. When ranking, also measure repeated
literal strings across events. Over 72 conversations since 2026-12-18 the long command appeared 466 times in briefs
(83,414 chars) and 100 times verbatim in bash inputs. Live: `context 1234 --find` fell from 10,433 to 6,800 bytes.
Check adoption by counting `store/[0-9a-f]{64}/bin/daz' praxis` in conversations started after 2026-12-22T02:33Z
(expected: none).

A listed conversation that resumes before the audit reads it is now skipped, named (`resumed_after_selection`) and
backfilled, instead of aborting the whole audit.

## Conversation-memory entries: 500-character target, 1,000-character / 2,000-byte accept bound (daz-agentic PRs #2449/#2450, praxis 1241)

In 40 conversations since 2026-12-20, 30 `agentd3-cli memory add` calls in 10 conversations were refused only because an
entry was over 500 characters (32 entries, median 537, longest 700). 29 of them were followed by a retry, and 20 of those
retries did nothing except write memory again. Since v1871 the server stores an entry of up to 1,000 characters; since
v1872 it also refuses one over 2,000 bytes, because the Mnemos index `claim_mosaic_value_idx` cannot hold a value over
2,704 bytes. 500 characters is still the stated target, so keep writing to it and do not re-type a slightly long entry.

Check it by counting `conversation memory text is N characters` in tool output of conversations started after
2026-12-22T11:30Z; expect only entries over 1,000 characters. Do not raise the character bound without the byte bound.

## Repeat sleep wakes send neither the reason nor the checkpoint again (daz-agentic PR #2460, praxis 1246)

In 30 conversations (21-23 Dec) 760 sleep wakes carried 559k characters, and 364 repeated the sleep reason of the wake
before word for word. Since PR #2460 a reason already printed in the current engine session (and within the 24-row tail)
reads `(reason: unchanged since an earlier wake)`, a repeat wake has no `Progress checkpoint` section, and the fixed
`Next bounded action` line is gone. A session rebuild or daemon restart restates the reason. Replay of the 760 wakes:
550,516 -> 448,033 bytes (bytes, not billed; assumes no rebuild between wakes). Nothing needs invoking.

Check adoption: in `user.message` texts of conversations started after the release, count wakes whose `(reason:` equals the
previous wake's (expect only the first after a restart or rebuild) and any `goal unchanged since` line (expect none).
Next measured candidate: `board_read`/`board_tasks` results (fixed note, sender fields, bodies already seen; about 25k
estimated tokens in 30 conversations).

## `board_read` and `list_agents` name rows the model already holds (daz-agentic PR #2472, praxis 1253)

Both tools returned every standing broadcast and finished child on every call. In 90 conversations of 22-24 Dec 2026
that was 169,653 characters of broadcast bodies and 132,381 of child rows already shown in the same conversation. A row
whose exact encoding is in an earlier result of the turn or of the replayed history is now listed by id under
`unchanged`. Nothing needs invoking; for the text again use `board_read` with `sender_id` or `query`, or
`wait_for_agent` for a child. Replay of 255 recorded calls in 44 conversations: 612,939 -> 523,769 characters
(returned characters, not billed tokens).

Check adoption: in conversations started after the release, `board_read`/`list_agents` results should carry
`unchanged`, and no broadcast body or finished-child row should appear twice between two history boundaries.

Method: the ranked tables do not show a result resending what the transcript already holds. Pull `tool.completed`
results per conversation and count rows, by their ids, that an earlier result already carried. The 40-conversation
window of recently created runs misses it: these repeats sit in long-lived conversations, so sample by `updated_at`
and largest `last_seq` as well.

## `sleep` takes `peek`: the wake carries its own check (daz-agentic PR #2485, praxis 1265)

In 80 conversations started after 22 Dec 2026 12:00 UTC, 555 timer wakes said the watch was unchanged and 341 of
them still ran exactly one check command before sleeping again (338 printed at most 2,000 bytes). The request after
each check re-read about 242k context tokens (recorded last-request usage, mostly cache reads). A watched `sleep`
may now carry `peek`, a read-only command (log tail, `pgrep`, `uptime`) that the daemon runs only at a watched wake
and puts in the wake prompt; `rearm: true` repeats it. Keep `watch` narrow (the result), put changing progress in
`peek`. The 341 is a ceiling, not a measured saving; 148 of them were one conversation.

```
sleep {minutes: 3, reason: "...", watch: "cat /tmp/job.status 2>/dev/null", peek: "tail -n 3 /tmp/job.log; uptime"}
```

Check adoption: among `sleep.requested` events with `data.watch`, count those with `data.watch.peek`; among wake
prompts saying the watch is unchanged, count those with `Peek at this wake` whose turn's only call is `sleep`, and
those still running a check first. Count wakes per conversation too: one long waiter can be most of the sample.

## Rank tool definitions by who can use them: `send_turn_blocker` offered only when supervised (daz-agentic PR #2496, praxis 1271)

The ranked tables count payload of calls, not definitions, which every request carries. `send_turn_blocker`
(1,273 bytes of serialized specs) had 164 calls in the 30 days to 2026-12-25, all refused, 148 from conversations
owning no Nanny task. agentd3 now offers it only to a conversation with exactly one open, scheduled Nanny task
(a fork child follows its parent's frozen list). Nothing needs invoking. Method: for each conditional tool,
compare `tool.completed` `is_error` results per `tool.requested` over 30 days; a tool that is almost always refused
is offered too widely. Adoption check: `send_turn_blocker` calls only in supervised conversations.
On 2026-12-25 all 31 Nanny tasks had no `next_check_at`, so nobody qualified (follow-up praxis 1273).

## Board digests push only related tasks' lifecycle notices (daz-agentic PR #2503, praxis 1276)

Every start, rename and finish notice of every task opened every other task's next turn. In 127 conversations
updated 23-25 December 2026: 2,383 notices pushed, 2,223 of them (444,020 characters, 968 whole
`<agentd3-board>` blocks) about tasks the reader never exchanged a direct with and was not family of
(characters, not billed tokens). Now a notice is pushed only for a direct peer, parent, child or sibling.
To see another task's outcome, ask for it: `board_read` with `kind: "system"` (last 24h, newest first up to
`limit`; `query` searches the newest 1000, daz-agentic PR #2506), or `board_tasks` for live tasks.

Check adoption after the release: take `board.delivered` events with `channel: "prompt"`, join their ids to
`board_messages` and count `kind='system'` rows whose subject is not related to the reader (expected: 0).

Method: these digests are not in the ranked operation tables; the report folds them into `Injected messages:
other message`. Count `board.delivered` ids by `board_messages.kind` to see them. The audit's 10-conversation
sample is dominated by any long-lived conversation in it (one had 303,105 events back to November), so rank
events by timestamp (here: since 23 December, 127 conversations, 14,502 calls) before choosing.

Running the daz-agentic tests for this: `internal/store` and `internal/engine` exceed Go's 10-minute default
on a loaded laptop; use `python3 ../../tools/ci/agentd3-test-fixture.py -- go test -p 1 ... -run FILTER`
(several packages without `-p 1` deadlock on the fixture migration).

## A cut bash result states its truncation once (daz-agentic PR #2525, praxis 1295)

A cut result carried two notices, a marker where lines were omitted and a footer, both with the saved file's
path. Now there is one, where the lines were: `[... lines A-B of N omitted (3.9KB limit); full output: PATH ...]`.
Only a cut inside the last line keeps a `[Showing lines ...` footer. Nothing needs invoking. Replay of 2,460 cut
results (25-26 Dec 2026): 290,565 characters saved (chars, not billed tokens), command output identical. Live in v1944.
Adoption check: no bash result carries both an `omitted` marker and a `[Showing lines` footer.

Method: the ranked tables do not show boilerplate the daemon adds to results. Replay saved full-output files
(`Full output:` in old results, `$TMPDIR/pi-bash-*.log`) through the old and new function and compare.
Measured there and not worth doing: raising the 4,000-character read cap. It saved 9.2M characters against
2.7M of follow-up output spent fetching omitted lines again.

## Tool definitions state each rule once (daz-agentic PR #2545, praxis 1301)

`read` repeated its routing and budget rules in the description, `paths` and `max_chars`, and the board tools listed
alias names beside the real argument. The standard catalogue (20 tools: name, description and compact schema) went
from 16,638 to 14,084 characters, 2,554 fewer on every request (characters, not billed tokens; mostly cache reads).
`read` alone went from 3,254 to 1,604. Nothing needs invoking, and the board tools still accept every alias.
Live in v1965: the whole prompt of a one-line haiku turn fell from 13,859 and 13,723 recorded tokens to 13,006 (two
turns each side), about 700 to 850 fewer; no other prompt change in the release.

Method: rank definitions by size (marshal `nativetools` `Specs()` plus `mcpbridge.ToolDefinitions(true)` from a
throwaway test in `internal/pig/tools`), then count each parameter's use in `tool.requested` arguments. Look for a rule
stated twice and for a listed parameter nobody sends. Largest left: `sleep` 1,799, `read` 1,604, `grep` 1,490,
`spawn_agent` 1,230 (`fork_at_seq` and `reuse_policy`, 478 characters, had 0 uses in 86 calls, 24 to 27 Dec 2026).
Adoption check: `read` calls using `paths` were 138 of 903 in that window; a clear fall means the shorter text lost
a cue.

## Testing agentd3 `internal/pig/nativetools` locally (praxis 1295)

`TestReadDefaultSinglePathIsBoundedLikeABatchEntry` and `TestNonFinalRawReadIsViewedAtReadBudget` fail when the
bounded helpers are on `PATH` (their names are added to the output), with or without your change. Run with
`env PATH=<go bin dir>:/usr/bin:/bin:/usr/sbin:/sbin go test ./internal/pig/nativetools`.
`TestRunTurnDoesNotRepeatGuidanceVisibleInHistory` (`internal/pig`) also failed on the untouched base on 26 Dec 2026.

## A single-path native `read` returns up to 20,000 characters whole (daz-agentic PR #2595, praxis 1321)

A read modestly over 12,000 characters came back as head and tail around a hole, and the next call usually re-read
the file to fill it. A single-path `read` without `max_chars` now returns up to 20,000 characters whole; longer is
cut to 12,000 as before. Batched and `max_chars` reads are unchanged. Nothing needs invoking: ask for the range in
one call. Replay of 473 recorded reads: cut results 66 to 13. History replay on later turns still folds a result
over 16 KiB (`pig/history.go`). Adoption check: share of single-path `read` results containing `[OMITTED` followed
by a next read of the same path inside the omitted lines (baseline 26-28 Dec 2026, 150 conversations: 74 of 762
reads cut, 66 refetched immediately).

Method: call counts and payload tables do not show this. Match the omission marker's offset and limit against the
next `read` of the same path.

## A completion repair only reminds of older requests (daz-agentic PRs #2605 and #2607, praxis 1329)

The first `Completion repair attempt 1 of 10` message for a request re-posted up to 8 KiB of user requests that are
already user messages in the same conversation. Older requests are now verbatim only while all verbatim text fits 2 KiB (`completionAuditRepairListBytes`),
then become one-line openings. The newest request is still verbatim up to 8 KiB (`completionAuditRepairNewestBytes`):
#2605 first cut that too, and review found ordinary ~6 KiB job briefs clipped to their head (12 of 44 replays),
which matters after a compaction. The judge still reads the full text. Nothing needs invoking. Replay of 44 recorded
repairs (rebuilt from their requests, 43 exact at the old value): request-list bytes 325,205 to 209,072, nearly all of
it in long multi-request conversations; a single-request conversation saves nothing.
Adoption check: in `Injected messages`, group `user.message` texts by prefix and compare attempt-1 repairs of
multi-request conversations started after the release with the baseline (44 messages, 325k bytes of request lists,
28-29 Dec 2026 sample of 42 conversations), and check repaired conversations still finish within the same number of
attempts, which these changes did not measure.

Method: the audit's `Injected messages` line says only `other message`. Group harness `user.message` texts by
prefix before picking a target; on this sample sleep wakes (691 messages, 737k characters) were larger than
completion repairs (73 messages, 456k).

## A completion summary a few words over 30 is kept (daz-agentic PR #2633, praxis 1347)

`task_fully_completed` refused a 31-word summary, so the model spent another whole request resending it: 32 of 220
calls in 65 conversations (27-29 Dec 2026), median recorded request payload at those retries 943 KB. 30 words is still
what is asked for; the agent's own summary is now refused only past 40 words. Nothing needs invoking. Adoption check:
`tool.completed` outputs starting `Invalid completion summary` per `task_fully_completed` request, in conversations
started after the release (baseline 32 of 220; replay of those calls through the new rule refuses 1).

Method: the payload tables rank this near zero (23k characters). Also count tool results that only ask the model to
repeat a call, since each costs a whole request. Rejected on the same sample: a larger or shared batched-`read`
budget (every replayed policy added more characters than it removed).

`live-skim --verdict` adoption (praxis 1337): 20 of 20 `live-skim` watches armed after daz-agentic PR #2620 merged.

## Wake child rosters survive a restart (daz-agentic PR #2645)

The sleep wake prompt's "delivered" child set was in memory only, so every release re-sent each waiting
parent its whole settled/stopped roster: 547 of 634 repeated roster lines over 28-30 Dec 2026 followed a
daemon restart. It is now rebuilt from the exact lines in recent wake prompts (`store.ShownWakeLines`),
reset by a fresh engine session or a model change. Replay at 616 wakes of 12 parents: 178,607 -> 88,473
roster chars. Do not re-propose trimming the roster. The audit's `injected_messages` groups wake prompts
under "other message", so measure this from `user.message` events whose `idempotency_key` starts `wake:`:
a repeated `- conv-… "title": state` line across a daemon generation change is a regression.
Not yet built (measured the same window): completion-repair attempts after the first restate ~1.2k
characters of fixed guidance (289,500 chars, 235 of 250 in one conversation).
Follow-up PR #2646: a claim refuses a wake prompt built before a model change.
Finish the independent review of the final commit BEFORE opening a ready daz-agentic PR (or keep it
draft): the workflow merges on green, and #2645 shipped a race that a review reported after the merge.

## The daemon writes a turn's `response` memory entry (daz-agentic PR #2668, praxis 1365)

Agents must not `memory add ... response` for a final answer: the daemon records it (origin `turn-result`)
once the conversation has an entry of the agent's own. Events 29 Dec 17:00 to about 30 Dec 17:00 2026 (AEDT):
367 of 11,935 tool-calling requests only added memory; 171 of them came right before the final answer
and included a `response`: 89 added nothing else, 82 also added other kinds (median recorded prompt at
those turns' last request 450k tokens, n=87, mostly cache reads). Top-level conversations only.
Adoption check, conversations created after 30 Dec 20:20: memory-only requests that include a `response`,
just before a final answer (baseline 89 alone plus 82 mixed; both should fall), and
`conversation.memory` rows with origin `turn-result`. Live check conv-0391474cccc177d6: 2 requests, daemon row at seq 27.

Method, for the next run:
- The 10-conversation audit sums each sampled conversation's WHOLE history, so weeks-old loops in long
  conversations lead the ranking (that day's `task_fully_completed` refusals were already fixed). Rank only
  recent events (praxis 1282 will add the window).
- Count requests whose only calls are bookkeeping (memory add, board_broadcast, brain_capture): each one
  replays the whole context and the payload tables rank it near zero.
- `/v1/conversations` omits subagent conversations (`kind: native-subagent`), so both this skill's
  audit and ad-hoc list walks miss them (praxis 1369). For counts that include them, query the
  store read-only: `db-skim --host 127.0.0.1 --port 5432 --db agentd3 "select ... from events ..."`.
- `/v1/conversations/{id}/events` answers 503 "agentd3 is starting" during releases. A fetch that skips
  errors silently ranked 3 of 132 conversations; retry on 503 and count the skips.
- Open: 481 wakes in that day only slept again, under the owner's 3-minute sleep cap (praxis 1368, owner
  decision). Do not lengthen sleeps without it.
