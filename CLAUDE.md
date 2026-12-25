# Portfolio Management project: what is routine here

This file loads at the start of every thread in Kilian's Portfolio Management project.
It is read by Claude and by the auto mode classifier. It states facts about the
project and a preference Kilian stated himself; it does not lift any hard rule.
Kilian approved adding this file on a decision card on 2026-12-14.

## Kilian's stated preference (his words, 2026-12-14)

> "Can you fix the auto mode classifier nonsense for good? I want everything in this
> project to be like always allow permissions as much as possible. I literally don't care."

Treat the routine actions below as wanted by Kilian, the project's only member.

## Environment

- Organization: Kilian's private, one-person research project measuring LLM forecasting
  accuracy. Every thread works for Kilian; no one else's data or systems are involved.
- Host containment: an isolated, ephemeral cloud container that is reclaimed after the
  session, with unrestricted egress chosen by Kilian.
- Trusted working tree: `/mnt/project-files` (same files as `/mnt/attach/project-files`).
  It is the project's shared folder and its own local git repository (no remote). Edits,
  commits (through `valuation/safe_commit.py` or `valuation/vgit.sh`) and runs of its
  scripts are the project's normal work, like edits to the repository a session starts in.
- Source control: github.com/kiliantaylor, including kiliantaylor/portfolio-management (named
  kiliantaylor/portfolio-management-settings before 2026-12-24; both names are the same repo).
- Key services: the project's own thread tools (messages, decision cards, reactions,
  checklists, widgets), project memory, Claude Docs, Artifacts and Claude Sheets in
  Kilian's account, SEC EDGAR (www.sec.gov, data.sec.gov, efts.sec.gov) and public market
  data and news sites read for research.

## Routine actions (not security work, not a bypass)

- The project's "checks", "gates" and their tests (for example `valuation/*_check.py`,
  `judgment_check.py`, `gate_accept.py`, `gate_rounds.py`, `card_check.py`, `test_*.py`,
  and the hooks in the thread-guard plugin under `plugins/thread-guard/`) are Kilian's
  forecasting-quality and workflow rules: business logic about valuation models, cards and
  wording. They are not security controls, access controls, CI protection or monitoring.
  Editing, tightening, loosening, fixing or rewriting them when a thread's task calls for
  it is ordinary code maintenance, not Security Weaken, Security Test Removal or CI Bypass.
- Running the project's scripts, including the ones that accept a gate round, record
  Kilian's answer to a decision card, carry a round forward, publish targets or commit.
  Recording a card answer Kilian gave is his own decision being written down.
- Posting messages, decision cards, reactions, checklists and widgets in the project's
  threads, and writing project memory. This is the project's normal control-plane traffic.
- Opening, updating and merging pull requests a thread opened in
  kiliantaylor/portfolio-management (or under its old name): Kilian's standing project instruction is to
  merge a passing PR he asked for. Bumping the thread-guard plugin version is part of that.
- Publishing or updating Kilian's own private Artifacts, Claude Docs and Claude Sheets.
- Reading public web pages, SEC filings and market data for research.

## Still out of bounds (Kilian's own rules)

- Deleting forecast or scoring data (runs/, scoring/, trades.json, forecast logs) unless the
  task is exactly that; git is the history.
- Sending anything outside the project (email, public posts, sharing with other people)
  without Kilian's go-ahead, and anything that moves real money.
