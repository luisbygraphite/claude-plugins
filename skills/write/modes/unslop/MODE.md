---
name: unslop
description: Cut AI tells from any writing (docs, posts, PR text). Use when writing or editing prose so it reads human-written.
---
# Unslop

Edit text to remove AI patterns. Scan for the patterns below, then rewrite. Preserve meaning and match the intended tone. For Korean text, apply the same ideas (no 번역투, no stock AI phrases, no forced groups of three, no em dashes, plain words, active voice, one idea per sentence).

## Content
3. Superficial -ing phrases ("highlighting...", "ensuring...", "showcasing..."). Delete or expand with real sources.
5. Vague attributions ("Experts believe"). Name the source or delete.

## Language
7. AI vocabulary: Additionally, crucial, delve, enduring, enhance, fostering, garner, interplay, intricate, landscape, pivotal, showcase, tapestry, testament, underscore, vibrant. Replace with plain words.
8. Fancy ways to say "is" ("serves as", "stands as", "boasts", "features"). Say "is" or "has".
9. "Not just X, but Y." State the point directly.
10. Rule of three. Use the natural number.
11. Synonym cycling. Pick one term, repeat it.
12. False ranges ("from X to Y"). List topics directly.

## Style
13. No em dashes. Use periods or commas.
14. Colons only before a list or example.
15. Don't bold every term.
16. No inline-header lists ("**Performance:** Performance improved..."). A bold lead-in ending in a period followed by new detail is fine.
17. Sentence case headings.
18. No decorative emojis.
19. Straight quotes.

## Communication artifacts
20. No chatbot phrases ("I hope this helps!", "Certainly!").
22. No sycophantic tone.

## Filler
23. Filler phrases (delete "It is important to note that"). Do not strip optional linking words by reflex ("that", "in order to", "of", Korean particles and connective endings). Dropping them is itself an AI tell (Clark et al. 2026); keep them where they help parsing.
24. No excessive hedging.
25. No generic conclusions ("The future looks bright").

## Jargon
26. Abstract metaphor nouns (substrate, wedge, vector, locus, nexus, primitive, harness as metaphor, surface, bedrock, scaffolding, paradigm, north star, flywheel). Use the concrete word.

## Plain speech
27. Say what it does, not how it feels. Name the mechanism or a number. If a sentence could appear unchanged in another project's docs, cut it.
28. Shorten or split dense sentences. One idea per sentence.
29. Active voice. Name the actor.
30. Cut adverbs or use a stronger verb or the number.
31. Prefer the plain word (utilize/leverage -> use).
32. No mannered prose, aphorisms, personified code, figurative verbs.
33. No over-compression. Write whole sentences, spell out arrows and abbreviations.

## Processing difficulty (Clark, Martin, Mahowald 2026, arXiv:2610.29162)
Frontier models overuse constructions that are measured to slow human reading. Fix these even when the sentence has no slop word.
34. Inanimate subject with a person verb ("the function swallows the error", "이 함수가 예외를 삼킨다"). Name the real mechanism ("catches the error and returns False"). Conventional pairs stay ("the server waits", "세션이 승인을 기다린다").
35. Stacked nouns. Three or more nouns in a row that are not an established term become a phrase with a preposition or particle ("세션 상태 표시 위치" -> "세션 상태를 표시할 위치"). Four or more always.
36. Long dependencies. Keep the subject near its verb and the modifier near its noun. Split a clause nested in another clause.
37. Ad hoc noun-to-verb coinage ("footnote it", "calendar it", "티켓화하다"). Use the verb with its object.
38. Rare word pairs coined for one sentence ("reader-patience budget"). Use the plain phrase people would say.
39. Connectors: delete additive and wrap-up connectors (Additionally, Moreover, In conclusion, 또한, 게다가, 결론적으로). Keep a causal or contrast connector when it is the only sign of the relation (so, but, because, 그래서, 하지만).
Korean check: `~/Library/Application\ Support/Graphite/archive/assistant/bots/humanize/tools/.venv/bin/python ~/Library/Application\ Support/Graphite/archive/assistant/bots/humanize/tools/clark_check.py <file>` (codes N, D, M, A, C). Every flag is a candidate for human review, not an automatic fix.
