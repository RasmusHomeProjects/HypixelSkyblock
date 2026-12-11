# Hypixel SkyBlock Ironman Progression Guide (v1 — Farming) — Design Document

**Date:** 2026-12-11  
**Status:** Ready for Approval (builder check completed)  
**Workflow:** Architect (Antigravity) + Incremental Builder (Local Qwen4 35B via OpenCode — see [architect-builder-workflow.md](../../../architect-builder-workflow.md))

---

## 1. Intent & Why

Early-game **Hypixel SkyBlock Ironman** players cannot use the Bazaar or Auction House, so every upgrade must be farmed, crafted, or unlocked manually. Community knowledge for optimal progression exists across forums, wikis, and videos, but figuring out *what to do right now* given the exact gear in your inventory/wardrobe/pets is tedious and confusing—especially when one upgrade takes 10 hours while another nearby upgrade gives far more Farming Fortune per hour of effort.

This project builds a simple, modern Python web app that imports a player's SkyBlock profile, inspects their items, pets, skills, and Garden progress, and recommends the highest-efficiency next steps split by skill tab. **v1 focuses exclusively on Farming**, with other skill tabs present as clean "Not implemented" placeholders.

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
- **Profile-aware recommendations:** Enter any Minecraft username, select a SkyBlock profile (highlighting Ironman profiles), and scan owned items across inventory, equipped armor, wardrobe, equipment, ender chest, personal vault, backpacks, pets, Farming skill, and Garden progress.
- **Effort-to-value ranking:** Rank Farming recommendations using surface-level efficiency (`Δ Farming Fortune / Estimated Ironman Effort in hours`), plus a clear **Essential Unlock** tier for critical non-Fortune bottlenecks (Garden unlock, Replenish I, Rabbit Pet, Rancher's Boots).
- **Scannable, low-noise cards:** State the stats gained, estimated effort/efficiency, and concise Ironman acquisition steps—no bloated prose arguing why an option beat alternatives.
- **Multi-user abstraction, local v1:** Run locally for a single user in v1 using a `.env` Hypixel API key, while keeping profile lookup and data providers abstracted so any player's username works and the app can be hosted publicly later.
- **Built-in Demo Profile:** Provide a realistic early-game Ironman demo profile so development, automated tests, and UI previews work offline without an API key.
- **Modern SkyBlock-inspired UI:** Clean dark interface with authentic Hypixel rarity accents and skill-tab navigation.

### Non-Goals (v1)
- Implementing Mining, Fishing, Combat, Foraging, Enchanting, or Alchemy progression logic (these tabs render a "Not implemented yet" state).
- Deep Fortune optimization (exact gemstone tiers, every reforge stone math, Jacob's contest medal calculators, crop-per-hour coin math, or pest drop-rate simulators).
- User accounts, database persistence, OAuth login, or public cloud deployment.
- Real-time background polling or scraping SkyCrypt's frontend.

### Anti-Goals
- Recommending a 10-hour grind ahead of a 1-hour upgrade that delivers higher Fortune per hour.
- Recommending gear the player cannot use yet (e.g., Squash Armor at Farming 22) as a top "Do This Next" action.
- Cluttering cards with long explanations or walls of wiki text.
- Introducing a heavy JS/Node frontend build pipeline that adds friction for the local Qwen4 35B builder.

---

## 3. Constraints

- **Language:** Python (3.11+).
- **Data Source Constraint:** SkyCrypt discontinued its open unauthenticated `/api/v2` endpoint in SkyCrypt V2. Live character imports must use the **official Hypixel API v2** (`api.hypixel.net/v2/skyblock/profiles` and `/v2/skyblock/garden`) paired with Mojang's username-to-UUID API (`api.mojang.com/users/profiles/minecraft/{username}`), authenticated via `HYPIXEL_API_KEY` in `.env`.
- **In-Game Privacy Handling:** Hypixel omits inventory NBT blobs if a player has **API: Inventory** disabled in-game. The app detects missing inventory fields (`inventory_api_enabled == False`) and displays a prominent warning banner at the top of the Farming tab explaining that stored items could not be read and recommendations may include items already owned—while still rendering the guide using any available data (skills, pets, Garden) rather than blanking the page *(Architect call)*.
- **Builder Constraint:** Code will be implemented incrementally by a local **Qwen4 35B** model via OpenCode in cohesive, medium-sized feature slices (never one giant prompt). Architecture must stay clean, modular, typed, and unit-testable with `pytest`.

---

## 4. Approaches Considered

| Approach | Summary | Trade-offs |
|---|---|---|
| **Option 1: FastAPI + Jinja2 + Custom CSS (+ light HTMX/JS)** *(Selected)* | Single Python app. FastAPI serves HTML via Jinja2 templates and optional JSON endpoints; one custom CSS file delivers the dark SkyBlock theme; light HTMX/JS handles smooth tab switching and profile loading. Pure-Python domain modules handle API/NBT/recommendations. | Zero Node/npm build toolchain; full visual control for the SkyBlock theme; ideal modularity for Qwen4 35B. Less suited only for heavy client-side canvas/SPA features (not needed here). |
| **Option 2: FastAPI JSON API + Separate React/Vite Frontend** | Python backend exposes JSON API; separate TypeScript/React SPA renders the UI. | Two languages and toolchains, extra API contract overhead, slower review loop with Qwen4 35B for a simple v1. |
| **Option 3: Pure-Python UI (NiceGUI / Streamlit)** | Write backend and UI widgets entirely in Python. | Fastest rough prototype, but fights custom SkyBlock styling (rarity borders, compact progression tracks, polished cards). |

**Decision:** The user selected **Option 1 (FastAPI + Jinja2 + Custom CSS)**.

---

## 5. System Architecture

### Module Boundaries

```text
hyp/
├── app/
│   ├── main.py                  # FastAPI app, routes, lifespan/DI wiring
│   ├── config.py                # Settings loaded from .env (HYPIXEL_API_KEY, cache TTL)
│   ├── models.py                # Pydantic / dataclass models (Profile, OwnedItem, Upgrade, Recommendation)
│   ├── providers/
│   │   ├── base.py              # ProfileProvider protocol (abstracts live API vs demo vs future cache/DB)
│   │   ├── hypixel.py           # Mojang UUID + Hypixel v2 profiles & garden client (with in-memory TTL cache)
│   │   ├── nbt_parser.py        # Base64 -> Gzip -> NBT item decoder (nbtlib)
│   │   └── demo.py              # Built-in early-game Ironman demo profile(s)
│   ├── engine/
│   │   ├── skills.py            # Skill XP -> Level tables (Farming 0-60, Garden 0-15)
│   │   ├── catalog.py           # Loader & schema validator for data/farming.json
│   │   └── farming.py           # Efficiency-ranked Farming recommender & track evaluator
│   ├── data/
│   │   └── farming.json         # Curated Ironman Farming progression catalog
│   ├── templates/
│   │   ├── base.py / base.html  # App shell, header bar, username/profile selector, skill tabs
│   │   ├── index.html           # Landing / active skill view
│   │   └── partials/
│   │       ├── farming_tab.html # Player summary, Top Next Steps, Progression Tracks
│   │       └── placeholder_tab.html # Clean "Not implemented yet" view for non-Farming skills
│   └── static/
│       └── styles.css           # Modern dark SkyBlock-inspired theme + rarity color tokens
├── tests/
│   ├── test_nbt_parser.py
│   ├── test_hypixel_provider.py
│   ├── test_farming_engine.py
│   └── test_routes.py
├── .env.example                 # HYPIXEL_API_KEY=your_key_here
├── pyproject.toml               # Dependencies (fastapi, uvicorn, jinja2, httpx, nbtlib, pydantic-settings, pytest)
└── README.md
```

### Architect Calls (Documented Defaults)
*These choices were made to keep v1 clean and buildable without over-engineering; the user can override any of them:*
1. **HTTP Client & Cache:** Use `httpx` (async or sync) with a simple in-memory TTL cache (default 120 seconds, bypassed by clicking Refresh) to stay polite to Mojang and Hypixel rate limits.
2. **NBT Parsing:** Use `nbtlib` to decode Base64 + Gzip NBT containers. Support both Hypixel v2 nested `member["inventory"][container]` paths and legacy top-level `member[container]` paths so responses never break on schema quirks.
3. **Interactive Tabs:** Use lightweight vanilla JS or HTMX (`hx-get`) so switching skill tabs and loading a profile feels instant without needing a JS build step.
4. **Demo Profiles:** Include **one** primary demo profile (`DemoFarmer` — early-game Ironman, SkyBlock Level 35, Farming 22, Garden 4, 3 plots unlocked, Composter started, Farm Armor 4/4 + Advanced Gardening Hoe without Replenish, no Lotus Equipment, no Rabbit Pet) plus a mid-game fixture in tests so both early- and mid-game recommendations are verified.
5. **Skill Tabs List:** Show 7 tabs in order: **Farming** (implemented), **Mining**, **Fishing**, **Combat**, **Foraging**, **Enchanting**, **Alchemy** (all non-Farming tabs show "Not implemented yet").

---

## 6. Data Import & Player Normalization

### Containers Scanned
For the selected profile member (`profiles[].members[uuid_no_dashes]`):
- `inv_contents` (main inventory + hotbar)
- `inv_armor` (currently worn armor)
- `equipment_contents` (equipped Necklace/Cloak/Belt/Bracelet)
- `wardrobe_contents` (stored armor sets)
- `ender_chest_contents` (ender chest pages)
- `personal_vault_contents` (personal vault)
- `backpack_contents` (map of backpack index → NBT blob)

Each decoded item extracts:
- `item_id`: `tag.ExtraAttributes.id` (e.g., `MELON_HELMET`, `LOTUS_BELT`, `ADVANCED_GARDENING_HOE`)
- `display_name`: stripped of Minecraft `§` color codes
- `enchantments`: dict from `tag.ExtraAttributes.enchantments` (e.g., `{"replenish": 1}`)
- `reforge`: `tag.ExtraAttributes.modifier` (optional metadata)
- `source`: container name (useful for debugging)

Non-NBT fields extracted:
- **SkyBlock Level:** `int(member.leveling.experience // 100)` (defaults to `0` if missing).
- **Farming XP → Farming Level:** `member.player_data.experience.SKILL_FARMING` (fallback `member.experience_skill_farming`) converted via standard Hypixel Farming XP table (levels 0–60).
- **Pets:** `member.pets_data.pets` → list of `(pet_type, tier, level)` (e.g., `RABBIT`, `MOOSHROOM_COW`, `ELEPHANT`).
- **Garden Data:** From `/v2/skyblock/garden?profile={profile_id}`:
  - `garden_experience` → Garden Level (0–15). If endpoint returns no garden / 404 / empty, mark `garden_unlocked = False`.
  - `unlocked_plots_ids` count (`unlocked_plots: int`)
  - `composter_started: bool` — `True` if any `composter_data.upgrades` value `> 0`, or any of `organic_matter`, `fuel_units`, `compost_units` `> 0` *(Architect call)*.
- **Profile Metadata:** `profile_id`, `cute_name` (e.g., "Peach"), `game_mode` (`"ironman"`, `"stranded"`, or `"normal"`), `selected` boolean.
- **API Privacy Flag:** `inventory_api_enabled: bool` — `False` if `inv_contents` is missing/null, triggering a visible warning banner in the UI telling the user to enable **API: Inventory** in-game (the engine still runs on available data so the guide stays browsable rather than blank) *(Architect call)*.

---

## 7. Farming Progression Catalog & Efficiency Engine

### Catalog Schema (`app/data/farming.json`)
Each progression entry is data-driven so tuning numbers or adding items never requires changing engine code. **`track`** (UI display section) is strictly decoupled from **`slot_group`** (optional mutually-exclusive comparison/upgrade chain) *(Architect call)*:

```json
{
  "id": "melon_armor",
  "name": "Melon / Tater Armor (4/4)",
  "track": "armor",
  "slot_group": "farming_armor",
  "tier_order": 2,
  "rarity": "uncommon",
  "kind": "piece_set",
  "allow_ranchers_boots": true,
  "pieces": [
    { "slot": "helmet", "item_ids": ["MELON_HELMET", "TATER_HELMET"] },
    { "slot": "chestplate", "item_ids": ["MELON_CHESTPLATE", "TATER_CHESTPLATE"] },
    { "slot": "leggings", "item_ids": ["MELON_LEGGINGS", "TATER_LEGGINGS"] },
    { "slot": "boots", "item_ids": ["MELON_BOOTS", "TATER_BOOTS"] }
  ],
  "stats_fortune": 60,
  "stats_summary": ["+60 Farming Fortune (full set)", "Cropie drop chance on Wheat/Potato/Carrot"],
  "est_effort_hours": 2.5,
  "is_essential": false,
  "prerequisites": {
    "min_farming_level": 25,
    "garden_unlocked": true
  },
  "ironman_how_to": "Farm melons in the Garden to craft 4 pieces from Enchanted Melon Blocks."
}
```

Supported matcher kinds (`kind`):
1. `piece_set`: Multi-piece gear (armor sets, 4-piece Lotus Equipment). Each piece has a `slot` name and `item_ids` alias list (e.g., `MELON_*` / `TATER_*` after Hypixel's rename), plus optional `substitute_item_ids` (e.g., `PEST_VEST` can satisfy Lotus's `cloak` slot).
2. `single_item`: Single item detected by any matching `item_id` in `item_ids` (e.g., `RANCHERS_BOOTS`, `["ADVANCED_GARDENING_HOE", "ADVANCED_GARDENING_AXE"]`, `PEST_VEST`, or a list of dedicated crop tools).
3. `enchant_on_tool`: Detected if any owned item has the target enchantment in `enchantments` (e.g., `replenish >= 1`).
4. `pet`: Detected if player owns a pet of `pet_type` at or above `min_tier` (e.g., `RABBIT` at `UNCOMMON`+, `ELEPHANT` at `LEGENDARY`, `MOOSHROOM_COW` at `LEGENDARY`).
5. `milestone`: Detected from profile/garden state via explicit predicates (`require_garden_unlocked`, `min_unlocked_plots`, `require_composter_started`).

### Curated v1 Ironman Farming Tracks
*(Exact baseline Fortune & hour estimates live in `farming.json` and can be refined easily.)*

1. **Armor Track (`track: "armor"`, `slot_group: "farming_armor"` linear upgrade chain):**
   - **Farm Armor** (`tier_order: 1`, Farming 10, `+40 FF`, `~0.5h`) — 24 Enchanted Hay Bales from Hub wheat.
   - **Melon / Tater Armor** (`tier_order: 2`, Farming 25, `+60 FF` full set + Cropie drops, `~2.5h`, `allow_ranchers_boots: true`) — Enchanted Melon Blocks.
   - **Cropie Armor** (`tier_order: 3`, Farming 30, `+90 FF` full set + Squash drops, `~6.0h`, `allow_ranchers_boots: true`) — Upgrade Melon Armor with Cropies.
   - **Squash Armor** (`tier_order: 4`, Farming 35, `+110 FF` full set + Fermento drops, `~10.0h`, `allow_ranchers_boots: true`) — Upgrade Cropie Armor with Squash.
   - **Fermento Armor** (`tier_order: 5`, Farming 40, `+130 FF` full set + Helianthus/all drops, `~18.0h`, `allow_ranchers_boots: true`) — Upgrade Squash Armor with Condensed Fermento.
2. **Equipment Track (`track: "equipment"`):**
   - **Lotus Equipment (4/4)** (`slot_group: null`, `piece_set`, Garden unlocked, `+20 FF` (`+5 FF` per piece) + visitor scaling, `~1.5h` via Garden Copper; `cloak` slot accepts `PEST_VEST` as a substitute) — Necklace, Cloak, Belt, Bracelet from SkyMart.
   - **Pest Vest** (`slot_group: "farming_cloak"`, `single_item`, Garden 5+, `+25 FF` / Pest Bonus, `~4.0h`; replaces Lotus Cloak's `+5 FF` if owned, yielding `+20 FF` delta) — Cloak upgrade from Pest drops/Garden.
3. **Tools & Enchants Track (`track: "tools"`, independent items — `slot_group: null`):**
   - **Advanced Gardening Hoe or Axe** (`single_item` matching `ADVANCED_GARDENING_HOE` or `ADVANCED_GARDENING_AXE`, Garden unlocked, `+10 FF`, `~0.5h`) — Buy from SkyMart with Copper *(Architect call: owning either satisfies this step)*.
   - **Replenish I Enchant** (*Essential Unlock*, `enchant_on_tool`, Garden unlocked, `~1.0h`) — Cocoa Beans VII collection (16 Enchanted Cookies + Paper).
   - **Rancher's Boots** (*Essential Unlock*, `single_item`, Farming 20, `~1.5h`) — Pumpkin XI collection / Enchanted Pumpkin blocks; lets you set exact farming speed.
   - **First Dedicated Crop Tool** (`single_item` matching any crop-specific tool: Fungi Cutter, Melon Dicer, Pumpkin Dicer, Cocoa Chopper, Cactus Knife, or Mathematical Hoes, Garden 3+, `+30 FF` effective, `~2.0h`) — Jacob's Tickets + Bronze/Silver medals at Anita.
4. **Pets Track (`track: "pets"`):**
   - **Rabbit Pet (Uncommon+)** (`slot_group: null`, *Essential Unlock*, Farming 5+, `+20–30% Farming XP`, `~0.75h`) — Raw Rabbit collection craft; speeds up hitting Farming 25/30/35/40 gates.
   - **Elephant Pet (Legendary)** (`slot_group: "fortune_pet"`, `+150 FF` at high level, `~10.0h`) — Oringo Traveling Zoo (coins + Enchanted Dark Oak).
   - **Mooshroom Cow Pet (Legendary)** (`slot_group: "fortune_pet"`, `+110 FF` + Mushroom drops + Strength scaling, `~8.0h`) — Crimson Isle / Mycelium crafting.
5. **Garden Milestones Track (`track: "milestones"`, `slot_group: null`):**
   - **Unlock the Garden** (*Essential Unlock*, `min_skyblock_level: 5`, `~0.25h`) — Talk to Sam on your private island.
   - **Unlock 3+ Garden Plots & Start Composter** (*Essential Unlock*, Garden 1+, `~1.0h`, checks `unlocked_plots >= 3` and `composter_started == True`) — Feed Visitors for Copper & organic matter for Compost.

### Efficiency Scoring & Ranking Rules *(Architect calls for edge cases)*

1. **Chain-Aware Piece Ownership (solves in-place armor upgrades):**
   - For `piece_set` items in a linear `slot_group` (e.g., `farming_armor` where crafting Cropie consumes Melon), a piece slot (e.g., `helmet`) counts as **satisfied** for tier `T` if the player owns that slot's item at tier `T` **or any higher `tier_order` in the same `slot_group`**. Thus, 2/4 Melon + 2/4 Cropie marks Melon as `OWNED` (4/4 satisfied) and Cropie as `PARTIAL 2/4`—never recommending re-crafting consumed Melon pieces.
2. **Rancher's Boots Handling (`allow_ranchers_boots: true`):**
   - Owning `RANCHERS_BOOTS` satisfies the `boots` slot for **completion and remaining effort** (e.g., 3/4 Melon + Rancher's Boots is `OWNED`, and an uncrafted set only needs 3 pieces = `75%` of full-set hours).
   - However, if the player owns **0 actual pieces** of tier `T` (only Rancher's Boots), tier `T` displays as `NOT_OWNED` / `NEXT_UP` / `LOCKED` rather than falsely showing `PARTIAL 1/4`.
3. **Prerequisites & Superseding:**
   - If prerequisites are **not met** (e.g., `Farming Level < 25` for Melon Armor), mark status as `LOCKED` (with reason, e.g., `"Requires Farming 25 (currently 22)"`) — excluded from "Top Next Steps", shown as locked in Progression Tracks.
   - For non-`piece_set` items sharing a `slot_group` (e.g., `fortune_pet`), if the player already owns an item in that `slot_group` with equal or higher `stats_fortune`, mark the lower-fortune alternative as `SUPERSEDED` (excluded from Top Next Steps so we never recommend a `0`-delta downgrade).
4. **Per-Slot Delta Fortune & Remaining Effort:**
   - **`piece_set` in a `slot_group` (e.g., `farming_armor`):** Each of the `n` slots has a per-slot owned baseline fortune (`highest owned tier in that slot's stats_fortune / n`, or `0` if none; Rancher's Boots satisfies the boots slot so boots contributes `0` missing delta). For each still-missing slot `s`, add `max(0, candidate.stats_fortune / n - baseline_fortune[s])` to `delta_fortune`. `remaining_hours = round(candidate.est_effort_hours * (missing_slots / n), 2)`.
   - **Standalone `piece_set` (`slot_group: null`, e.g., Lotus Equipment):** Each missing piece adds `candidate.stats_fortune / n` to `delta_fortune` and `candidate.est_effort_hours / n` to `remaining_hours`.
   - **`single_item` / `pet` / `enchant_on_tool` / `milestone`:** Subtract `current_slot_fortune` (highest owned `stats_fortune` in the same `slot_group`, or explicit `replaces_item_fortune` when an item upgrades a specific piece like `Pest Vest` replacing `Lotus Cloak`'s `5 FF`, else `0`). `delta_fortune = max(0, candidate.stats_fortune - baseline)`, `remaining_hours = candidate.est_effort_hours`.
5. **Compute Rank & Display Metric:**
   - `efficiency_ff_per_hr = round(delta_fortune / remaining_hours, 1)` when `remaining_hours > 0` and `delta_fortune > 0`, else `None`.
   - **Sort Order for Top Next Steps (top 4 shown):**
     1. Eligible `is_essential == True` upgrades first, ordered by shortest `remaining_hours` ascending (so quick game-changers like Unlock Garden and Replenish I always surface first).
     2. Eligible Fortune upgrades next (requiring `delta_fortune > 0`), ordered by `efficiency_ff_per_hr` **descending** (tie-breaker: shorter `remaining_hours` first).
   - **Fallback when all gear is level-gated:** If the player owns all eligible gear for their current Farming level and the next upgrades are locked behind Farming 25/30/35/40, emit a synthetic card: **"Level Farming to {next_gate}"** showing `+4 Farming Fortune per level` + unlocks `{next_item_name}`, with a brief tip (farm Mushrooms/Pumpkins with Rabbit Pet).

---

## 8. UI Design & User Flow

### Layout & Visual Style
- **Theme:** Modern dark Hypixel SkyBlock palette:
  - Background: `#0d1117`, Card surface: `#161b22`, Elevated border: `#2a3241`.
  - Accent gold (`#f5b041`) and Farming emerald (`#52c41a`), with authentic Hypixel rarity border/badge colors:
    - Common `#d1d5db`, Uncommon `#55ff55`, Rare `#5555ff`, Epic `#c060ff`, Legendary `#ffaa00`, Mythic `#ff55ff`.
  - Clean sans-serif body (`Inter` / system UI stack) + monospace for stats & efficiency numbers (`+40 FF · ~1.5h · 26.7 FF/hr`).
- **Header Bar:**
  - App title (`SkyBlock Ironman Guide`)
  - Username input + `Lookup` button
  - Profile selector dropdown (shows profile cute name + `Ironman` pill when `game_mode == "ironman"`)
  - `Demo Profile` quick-load button & `Refresh` button
- **Skill Tab Bar:**
  - `Farming` (active) | `Mining` | `Fishing` | `Combat` | `Foraging` | `Enchanting` | `Alchemy`
  - Non-Farming tabs display a clean, centered "Not implemented yet — v1 covers Farming progression" card.
- **Farming Tab Content:**
  1. **Warning Banner (conditional):** Shown if `inventory_api_enabled == False` or if `HYPIXEL_API_KEY` is missing (with one-click link to load Demo Profile).
  2. **Player Summary Strip:** Username, Profile + Ironman badge, Farming Level, Garden Level (or "Not Unlocked"), Detected Farming Gear Fortune estimate.
  3. **Top Next Steps (3–4 cards):** Each card shows:
     - Priority badge (`ESSENTIAL` or `~XX.X FF/hr`) + Estimated effort (`~1.5h`)
     - Item / Upgrade title (colored by rarity)
     - **Stats gained** (bulleted list, e.g., `+60 Farming Fortune`, `Cropie drops`)
     - **How to get (Ironman):** 1–2 concise sentences
  4. **Progression Tracks:** Grouped by category (**Armor, Equipment, Tools & Enchants, Pets, Garden Milestones**). Each node shows name, rarity border, status badge (`Owned`, `Partial 2/4`, `Next Up`, `Locked — Farming 25`), stat summary, and effort hours.

---

## 9. Error Handling & Edge Cases

- **Missing `HYPIXEL_API_KEY`:** App still boots cleanly! Homepage defaults cleanly to a prompt offering to load the Demo Profile or add `HYPIXEL_API_KEY` to `.env`.
- **Invalid Minecraft username (Mojang 404):** Inline error banner ("Minecraft player `<name>` not found").
- **Hypixel API error / rate limit (403 invalid key, 429 rate limit, timeout):** Friendly inline error message explaining what happened (e.g., "Hypixel API key rejected — Development keys expire after 24h").
- **Player has no SkyBlock profiles:** Clear empty-state message.
- **Non-Ironman profile selected:** Still works seamlessly, with a subtle info note ("Showing Ironman progression recommendations for a Standard profile").
- **Corrupted or empty NBT slot:** Skip malformed slots gracefully without crashing the whole import.

---

## 10. Verification & Testing Strategy

- **`tests/test_nbt_parser.py`:** Build synthetic Gzipped Base64 NBT payloads in Python (`nbtlib`) and verify extraction of `item_id`, `enchantments` (including `replenish`), empty slots, and malformed blob resilience.
- **`tests/test_hypixel_provider.py`:** Mock Mojang + Hypixel v2 responses (`httpx.MockTransport` or monkeypatch) covering Ironman profile selection, v2 nested `inventory` fields, missing inventory API flag, Garden unlocked vs. locked, and 403/404 error handling.
- **`tests/test_farming_engine.py`:** Test early-game demo profile (Replenish + Lotus + Rabbit surface first; Melon locked at Farming 22), mid-game profile (3/4 Melon + Rancher's Boots counts Melon complete, surfaces Cropie/Tools/Pets by `FF/hr`), partial set scaling (2/4 Lotus halves remaining effort), and level-gated fallback card.
- **`tests/test_routes.py`:** FastAPI `TestClient` tests verifying homepage render, Demo Profile Farming tab render, non-Farming tabs returning "Not implemented", and graceful error display for missing API key / invalid user.

---

## 11. Left to the Builder

The builder (Qwen4 35B, guided slice by slice) may decide:
- Exact internal helper function signatures within each module (as long as module boundaries and Pydantic models stay clean).
- Exact HTML class names, spacing, icons/SVG glyphs, and CSS layout details matching the visual spec.
- Exact Farming XP / Garden XP lookup table representation (module constant list).
- Whether tab switching uses HTMX or small vanilla JS `fetch`.
