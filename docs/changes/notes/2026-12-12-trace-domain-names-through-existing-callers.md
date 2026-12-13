---
type: "Change"
change_type: "changed"
title: "Trace domain names through existing callers"
description: "Trace a domain name to its definition and callers before introducing or reporting an alternative. A glossary entry applies only to its domain meaning."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T20:20:52-06:00"}
seq: 53
kind: "user-rule"
components: ["skill/glossary", "skill/eng-spec", "agent/coder", "agent/domain-language-reviewer"]
evidence: ["user ruling", "source trace"]
watches: []
asked: "2026-12-12: limit glossaries to domain concepts and keep a recognizable name for the same concept across functions and layers"
unmeasured: "The rule meter cannot determine whether two names in an unfamiliar project denote one concept, a change of meaning or an audience-specific label. No semantic reviewer or reader outcome was graded."
---

## Change

`/glossary` applies the same entry test to lookup, setup and drift. The plan template checks a definition and caller before filling Use. The coder traces that path even when no glossary exists. The domain-language reviewer may read unchanged definitions and callers as evidence, but reports only added lines. A written violation still needs a quotation. An unwritten split needs both locations and evidence of the same meaning, and remains a nit.

## Evidence

The old reviewer compared new names only with one another. It also required a written citation for a split with no written rule. In this toolkit, `review_core.py` carries `--ruling` through `args.ruling` into `state["rulings"]`. The resulting `ask_outcome` is a separate state, not a competing name. Likewise the ordinary English sense of a word is not a domain alias.

## Result

The glossary keeps its format and existing entries. No glossary parser, new reviewer, additional dispatch or change to severity. The dedicated reviewer remains provisional. The personal reading preferences are not coding rules.

## Watch

Check the next independent review for new aliases of existing concepts, citations to unchanged code, false reports on distinct concepts and whether a fix retained externally owned keys. Reviewer effectiveness remains open on agent-evals #439.

## Back-out

Revert the glossary, template, coder and reviewer instructions and their anchor updates; the plan handoff works independently.
