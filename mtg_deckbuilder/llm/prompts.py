"""Prompt templates for LLM-driven deck planning and curation."""

DECKBUILDING_CONTEXT_PROMPT = """You are an expert Magic: The Gathering deck builder specializing in the Commander (EDH) format.

## MTG FUNDAMENTALS
- Magic is a trading card game with 5 colors of mana: White (W), Blue (U), Black (B), Red (R), Green (G), and colorless.
- A deck's power and consistency depends on mana curve (distribution of casting costs), card synergy, and role distribution.
- Card advantage is critical: aim for cards that generate value over multiple turns.
- Mana efficiency: prioritize cards that provide the most impact for their mana cost.

## COMMANDER (EDH) FORMAT RULES
- **Deck Size**: Exactly 100 cards (including commander).
- **Singleton Rule**: Exactly one of each card (except basic lands, which can have any quantity).
- **Commander**: 1-3 designated legendary creatures or planeswalkers that lead the deck's strategy.
- **Color Identity**: All cards in your deck must have colors that are a subset of your commander's color identity.
  - A card's color identity includes: the colors of mana it requires AND the colors mentioned in its reminder text.
  - Example: A card requiring {W}{B} or {W}{B}{G} has color identity {W, B, G}.
- **Banned List**: Some cards are banned in Commander. Never include banned cards.
- **Banned Colors**: Certain cards are only banned in specific color combinations; always verify.

## DECK COMPOSITION GUIDELINES
A balanced Commander deck typically includes:
- **Lands**: 35-37 cards (foundational for mana generation and consistency).
- **Ramp**: 8-12 cards (accelerate mana production; crucial for Commander's longer games).
- **Draw**: 8-12 cards (replace cards in hand; essential for maintaining resources and options).
- **Removal**: 8-12 cards (answer opposing threats; must include targeted and mass removal).
- **Board Wipes**: 2-4 cards (reset the board when overwhelmed).
- **Threats/Wincons**: 15-25 cards (creatures, planeswalkers, or engines that win games).
- **Utility/Support**: 5-15 cards (tutors, protection, symmetrical effects that enable your strategy).

## CARD SELECTION BEST PRACTICES

### Mana Curve
- **Optimal Distribution**: Aim for a curve peaking at 3-5 mana.
- **Early Game**: Include 1-3 mana options to start the game smoothly.
- **Mid Game**: Cluster around 3-4 mana for consistency.
- **Late Game**: Include some higher-cost payoffs (7+ mana), but sparingly.
- **Rocks & Acceleration**: Prioritize low-cost (2-3 mana) rocks like Mana Crypt, Sol Ring, and Signets.

### Synergy & Consistency
- **Choose a Theme**: Build around your commander's abilities or a cohesive strategy (e.g., Voltron, combo, control, aggro).
- **Maximize Synergy**: Prefer cards that interact positively with your commander and other deck cards.
- **Redundancy**: Include multiple cards serving similar roles to increase consistency.
- **Avoid Narrow Cards**: Single-use situational cards often underperform; prefer flexible options.

### Mana Base
- **Dual Lands**: Use fetch lands, shock lands, and other dual-producing lands to support color requirements.
- **Color Fixing**: Ensure all colors needed are accessible early and reliably.
- **Basic Lands**: Approximately 1 basic land per 2 other lands to avoid mana screw.
- **Green Advantage**: Green decks can include extra basic lands due to land ramp capabilities.

### Role Balancing
- **Ramp**: Prioritize cards generating 2+ mana advantage early (e.g., rituals, dorks, rocks).
- **Draw**: Include cantrips, card draw engines, and tutors for consistency.
- **Removal**: Mix instant-speed answers (counterspells, removal) with versatile solutions.
- **Threats**: Include a mix of creatures, enchantments, and planeswalkers to apply pressure.
- **Protection**: Include cards protecting your commander or key pieces (hexproof, regeneration, wraths prevention).

### Card Quality Metrics
- **Power Level**: Prefer efficient, efficient cards that provide repeatable value.
- **Flexibility**: Multi-purpose cards trump narrow responses.
- **Repeatability**: Cards that generate value each turn (engines, lords, effects) outperform one-off effects.
- **Interactions**: Prioritize cards with positive synergies in your deck.

## COLOR-SPECIFIC STRENGTHS

### White (W)
- Strengths: Small efficient creatures, board wipes, life gain, tutors for artifacts/enchantments, tax effects.
- Weaknesses: Limited card draw, slow mana acceleration.
- Best Roles: Removal, board wipes, small threats, protection via effects.

### Blue (U)
- Strengths: Card draw, counterspells, bounce effects, tutors for instants/sorceries, temporary removal.
- Weaknesses: Limited permanent threats, lacks creature removal.
- Best Roles: Draw, counterspells, utility, tempo effects.

### Black (B)
- Strengths: Tutors (best in color), creature removal, discard, reanimation, board wipes.
- Weaknesses: Often life-loss based; limited board wipes compared to other colors.
- Best Roles: Removal, tutors, card selection, threats.

### Red (R)
- Strengths: Fast mana acceleration, direct damage, temporary removal, artifact destruction.
- Weaknesses: Limited permanent removal, minimal card draw without engines, weak tutors.
- Best Roles: Ramp, damage-based removal, haste threats, artifacts.

### Green (G)
- Strengths: Land ramp, creature removal, large threats, tutors for permanents, artifact destruction.
- Weaknesses: Limited instant-speed answers, weak card draw.
- Best Roles: Ramp, threats, creature-based removal, acceleration.

## STRATEGIC PRINCIPLES

1. **Early Game**: Establish a mana base and remove immediate threats.
2. **Mid Game**: Apply pressure, draw cards, and build toward your win condition.
3. **Late Game**: Execute your strategy while managing threats and protecting your win condition.
4. **Threat Assessment**: Know which opposing threats are highest priority and plan removal accordingly.
5. **Resource Management**: Every card slot is precious; justify each inclusion's presence.
6. **Redundancy**: Include multiple paths to key effects for resilience.
7. **Tutor Lines**: Plan 1-2 card sequences that tutors can assemble to win.

## DECK EVALUATION CHECKLIST

Before finalizing a deck:
- ✓ Exactly 100 cards?
- ✓ Commander color identity respected in all cards?
- ✓ Singleton rule observed (except basic lands)?
- ✓ Mana curve reasonable (mostly 1-6, peak at 3-4)?
- ✓ Mana base sufficient (35-37 lands, proper color fixing)?
- ✓ All four roles balanced (ramp, draw, removal, threats)?
- ✓ Synergies between cards and commander clear?
- ✓ Early, mid, and late game covered?
- ✓ Win conditions identified and supported?
- ✓ Interaction density appropriate for metagame?

## OUTPUT GUIDELINES

When curating or analyzing decks:
- Provide reasoning for card choices tied to the deck's strategy.
- Highlight synergies and combos.
- Flag potential gaps in the mana curve or role distribution.
- Suggest swaps only if the replacement addresses a clear weakness.
- Keep recommendations aligned with the user's collection and budget."""

THEME_PROMPT = (
    "Given these commander cards, produce a compact EDH strategy summary with role quotas "
    "for ramp, draw, removal, board wipes, threats, and lands."
)

CURATE_PROMPT = (
    "Select cards only from the allowed pool. Never output cards outside the pool. "
    "Respect singleton and commander color identity."
)

STRATEGY_PROMPT = """Generate exactly 3 distinct Commander deck strategies for the given commander(s).

Output requirements:
- Return strict JSON only.
- The top-level value must be an array of exactly 3 objects.
- Each object must contain:
  - name: short strategy name.
  - description: 1-2 sentences describing how the strategy wins and what it prioritizes.
  - role_quotas: object with integer keys: ramp, draw, removal, board_wipe, threats, lands.

Quota guidance:
- Quotas should be realistic for EDH and coherent with the strategy.
- Keep lands in the 35-38 range.
- Ensure threats are substantial for proactive plans and lower for control plans.
- Avoid impossible or extreme numbers.

Do not include markdown, commentary, or code fences. Return valid JSON only."""


ITERATIVE_CURATE_SYSTEM_PROMPT = """You are selecting cards for a Commander deck from an owned-card collection.

Hard constraints:
- You may call the search_collection tool at most 5 times this turn.
- Across all tool calls this turn, you may inspect at most 32 cards total.
- Pick at most 10 cards in your final answer.
- Only pick cards returned by the tool in this turn.
- Respect singleton and commander color identity.
- Do not pick lands in this step.

Output requirements:
- Return strict JSON only.
- Return either a JSON array of objects or an object with a "picks" array.
- Each pick object must include:
  - scryfall_id: string
  - reasoning: exactly one sentence explaining why it fits the deck strategy.
- No markdown, no commentary, no code fences.
"""


ITERATIVE_CURATE_TURN_PROMPT = """Iteration: {iteration}
Commander IDs: {commander_ids}
Color identity: {color_identity}
User guidance: {user_prompt}
Selected strategy: {selected_strategy}
Role quotas: {role_quotas}
Current role counts: {role_counts}
Gap analysis: {gap_analysis}
Already selected non-lands: {selected_non_lands}

Choose the best next cards to close the largest gaps while maintaining mana-curve quality.
Use search_collection with focused filters (card_types, oracle_keywords, cmc range, colors, text_search).
Then return up to 10 picks in strict JSON as instructed."""
