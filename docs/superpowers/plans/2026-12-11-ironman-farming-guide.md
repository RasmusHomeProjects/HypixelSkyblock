# Hypixel SkyBlock Ironman Progression Guide (v1 — Farming) Implementation Plan

> **For agentic workers:** Execution uses the user-specified **Architect + Local Qwen4 35B Builder** loop documented in `architect-builder-workflow.md` and `opencode-review-loop.md` (sending one cohesive task at a time to the active OpenCode session, then reviewing `git diff` and running `pytest` before proceeding). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local-first, multi-user-abstracted Python web application that imports any Hypixel SkyBlock profile via Hypixel API v2 (plus an offline Demo Profile) and renders efficiency-ranked Ironman Farming progression recommendations alongside placeholder tabs for other skills.

**Architecture:** Single FastAPI application with Jinja2 templates and one SkyBlock-themed custom CSS file. Domain logic is cleanly separated into `app/providers/` (Mojang + Hypixel v2 API client, `nbtlib` NBT decoder, Demo provider behind a shared `ProfileProvider` protocol), `app/data/farming.json` (curated Ironman catalog), and `app/engine/` (XP tables, catalog loader, per-slot efficiency recommender), enabling unit testing with `pytest` at every slice.

**Tech Stack:** Python 3.14 (via `py -m venv .venv`), FastAPI, Uvicorn, Jinja2, `httpx`, `nbtlib`, `pydantic`, `pydantic-settings`, `pytest`.

**Spec:** [docs/superpowers/specs/2026-12-11-ironman-farming-guide-design.md](../specs/2026-12-11-ironman-farming-guide-design.md)

## Global Constraints

- Python 3.11+ (workspace has Python 3.14 via `py.exe`; create and use `.venv\Scripts\python.exe` — bare `python` hits the Windows Store stub).
- Option 1 stack only: FastAPI + Jinja2 + custom CSS (`app/static/styles.css`) + lightweight vanilla JS or HTMX (no Node/npm/React build pipeline).
- Live data uses Mojang (`https://api.mojang.com/users/profiles/minecraft/{username}`) and Hypixel API v2 (`https://api.hypixel.net/v2/skyblock/profiles` and `/v2/skyblock/garden`) authenticated with `API-Key` header from `HYPIXEL_API_KEY` in `.env`.
- App must boot cleanly when `HYPIXEL_API_KEY` is missing or blank, offering one-click Demo Profile loading.
- Recommendation cards state only stats gained, estimated Ironman effort, efficiency metric (`XX.X FF/hr` or `ESSENTIAL`), and concise Ironman how-to steps — never comparative prose arguing why an item beat alternatives.
- 7 skill tabs in order: `Farming` (implemented), `Mining`, `Fishing`, `Combat`, `Foraging`, `Enchanting`, `Alchemy` (non-Farming show "Not implemented yet").
- In-memory TTL cache defaults to 120 seconds and is bypassed when `force_refresh=True`.
- Preserve `opencode-review-loop.md`, `architect-builder-workflow.md`, and `docs/superpowers/` untouched.

## Review Focus

1. **Invalid or padded Minecraft usernames** (leading/trailing spaces, mixed case, illegal characters like `"bad user!"`) → strip whitespace, validate against `^[A-Za-z0-9_]{1,16}$`, and raise `PlayerNotFoundError` / show inline error without calling Mojang or returning HTTP 500. *(Pinned in Task 3 & Task 6)*
2. **Normal Hypixel profiles omitting `game_mode` and profiles missing the player's UUID key** → default omitted `game_mode` to `"normal"`, skip profiles missing the player UUID, and raise a clean error if no valid profiles exist. *(Pinned in Task 3)*
3. **Items stored only in backpacks or wardrobe, with `null`/empty backpack entries** → safely scan `backpack_contents` dicts and `wardrobe_contents`, skipping `None` or entries lacking `"data"`, without crashing. *(Pinned in Task 2)*
4. **Mixed non-adjacent armor pieces + Rancher's Boots** (e.g., 2/4 Farm + 1/4 Melon + Rancher's Boots) → compute per-slot baseline fortune from the highest-tier owned piece in *each* slot independently, and let Rancher's Boots satisfy boots for completion/effort without marking 0-piece higher sets as `PARTIAL`. *(Pinned in Task 5)*
5. **Hypixel `/v2/skyblock/garden` returning HTTP 404 or `{"success": true, "garden": null}` for a player without Garden unlocked** → treat as `garden_unlocked=False, garden_level=0, unlocked_plots=0, composter_started=False` instead of failing the profile import. *(Pinned in Task 3)*

---

## File Structure

- `pyproject.toml`, `.env.example`, `.gitignore` — project packaging, dependencies, env template, ignore `.venv`/`.env`/`__pycache__`.
- `app/config.py` — `Settings` (`pydantic-settings`) reading `HYPIXEL_API_KEY` (optional) and `CACHE_TTL_SECONDS` (default `120`).
- `app/models.py` — Pydantic models for normalized profiles, items, pets, catalog entries, evaluated nodes, recommendations, and farming reports.
- `app/engine/skills.py` — Hypixel Farming (0–60) and Garden (0–15) cumulative XP tables and conversion functions.
- `app/providers/nbt_parser.py` — Base64 + Gzip + `nbtlib` inventory decoder supporting Hypixel v2 nested `inventory` and legacy top-level containers.
- `app/providers/base.py` — `ProfileProvider` protocol and typed domain exceptions.
- `app/providers/demo.py` — `DemoProfileProvider` with built-in early-game Ironman `DemoFarmer`.
- `app/providers/hypixel.py` — `HypixelAPIProvider` with Mojang UUID resolution, Hypixel v2 profiles + garden fetching, Ironman preference, and TTL cache.
- `app/data/farming.json` — curated v1 Ironman Farming catalog (5 tracks, 15 items/milestones).
- `app/engine/catalog.py` — loader & validator for `app/data/farming.json`.
- `app/engine/farming.py` — chain-aware matcher, per-slot delta fortune calculator, efficiency ranker, and level-gate fallback generator.
- `app/main.py` — FastAPI routes (`GET /`, `GET /lookup`, `GET /demo`, `GET /tabs/{skill}`, `GET /api/demo`, `GET /api/profile/{username}`), static files, Jinja2 wiring.
- `app/templates/base.html`, `app/templates/index.html`, `app/templates/partials/farming_tab.html`, `app/templates/partials/placeholder_tab.html`, `app/static/styles.css` — dark SkyBlock-themed UI.
- `README.md` — local setup, `.env` instructions, running server & tests.
- `tests/` — `test_models_and_skills.py`, `test_nbt_parser.py`, `test_hypixel_provider.py`, `test_catalog.py`, `test_farming_engine.py`, `test_routes.py`.

---

### Task 1: Project Scaffold, Settings, Domain Models, and Skill XP Tables

**Files:**
- Create: `.gitignore`
- Create: `.env.example`
- Create: `pyproject.toml`
- Create: `app/__init__.py`
- Create: `app/config.py`
- Create: `app/models.py`
- Create: `app/engine/__init__.py`
- Create: `app/engine/skills.py`
- Test: `tests/test_models_and_skills.py`

**Interfaces:**
- Consumes: none (foundation task).
- Produces:
  - `app/config.py`: `class Settings(BaseSettings)` with `hypixel_api_key: str | None = None`, `cache_ttl_seconds: int = 120`; `get_settings() -> Settings`.
  - `app/models.py`:
    - `OwnedItem(BaseModel)`: `item_id: str`, `display_name: str`, `enchantments: dict[str, int] = Field(default_factory=dict)`, `reforge: str | None = None`, `source: str = ""`
    - `OwnedPet(BaseModel)`: `pet_type: str`, `tier: str`, `exp: float = 0.0`
    - `ProfileSummary(BaseModel)`: `profile_id: str`, `cute_name: str`, `game_mode: str = "normal"`, `selected: bool = False`
    - `PlayerProfile(BaseModel)`: `username: str`, `uuid: str`, `profile_id: str`, `cute_name: str`, `game_mode: str = "normal"`, `skyblock_level: int = 0`, `farming_xp: float = 0.0`, `farming_level: int = 0`, `garden_unlocked: bool = False`, `garden_xp: float = 0.0`, `garden_level: int = 0`, `unlocked_plots: int = 0`, `composter_started: bool = False`, `inventory_api_enabled: bool = True`, `items: list[OwnedItem] = Field(default_factory=list)`, `pets: list[OwnedPet] = Field(default_factory=list)`, `available_profiles: list[ProfileSummary] = Field(default_factory=list)`
    - `PieceSpec(BaseModel)`: `slot: str`, `item_ids: list[str]`, `substitute_item_ids: list[str] = Field(default_factory=list)`
    - `Prerequisites(BaseModel)`: `min_farming_level: int = 0`, `min_garden_level: int = 0`, `min_skyblock_level: int = 0`, `garden_unlocked: bool = False`
    - `CatalogItem(BaseModel)`: `id: str`, `name: str`, `track: Literal["armor", "equipment", "tools", "pets", "milestones"]`, `slot_group: str | None = None`, `tier_order: int = 0`, `rarity: Literal["common", "uncommon", "rare", "epic", "legendary", "mythic"]`, `kind: Literal["piece_set", "single_item", "enchant_on_tool", "pet", "milestone"]`, `pieces: list[PieceSpec] = Field(default_factory=list)`, `item_ids: list[str] = Field(default_factory=list)`, `allow_ranchers_boots: bool = False`, `enchant_name: str | None = None`, `min_enchant_level: int = 1`, `pet_type: str | None = None`, `min_pet_tier: str | None = None`, `require_garden_unlocked: bool = False`, `min_unlocked_plots: int = 0`, `require_composter_started: bool = False`, `replaces_item_id: str | None = None`, `replaces_fortune: float = 0.0`, `stats_fortune: float = 0.0`, `stats_summary: list[str]`, `est_effort_hours: float`, `is_essential: bool = False`, `prerequisites: Prerequisites = Field(default_factory=Prerequisites)`, `ironman_how_to: str`
    - `ItemStatus = Literal["OWNED", "PARTIAL", "NEXT_UP", "LOCKED", "SUPERSEDED"]`
    - `EvaluatedNode(BaseModel)`: `item: CatalogItem`, `status: ItemStatus`, `owned_pieces: int = 0`, `total_pieces: int = 0`, `delta_fortune: float = 0.0`, `remaining_hours: float = 0.0`, `efficiency_ff_per_hr: float | None = None`, `lock_reason: str | None = None`
    - `Recommendation(BaseModel)`: `id: str`, `name: str`, `rarity: str`, `is_essential: bool`, `delta_fortune: float`, `remaining_hours: float`, `efficiency_ff_per_hr: float | None`, `stats_summary: list[str]`, `ironman_how_to: str`, `progress_label: str | None = None`
    - `TrackView(BaseModel)`: `track_id: str`, `title: str`, `nodes: list[EvaluatedNode]`
    - `FarmingReport(BaseModel)`: `profile: PlayerProfile`, `estimated_gear_fortune: float`, `recommendations: list[Recommendation]`, `tracks: list[TrackView]`
  - `app/engine/skills.py`: `farming_xp_to_level(xp: float) -> int`, `garden_xp_to_level(xp: float) -> int`.

- [ ] **Step 1: Initialize git repo (if needed), packaging, and `.venv`**

Create `.gitignore` (ignoring `.venv/`, `.env`, `__pycache__/`, `.pytest_cache/`, `*.pyc`), `.env.example` (`HYPIXEL_API_KEY=your_hypixel_api_key_here` and `CACHE_TTL_SECONDS=120`), and `pyproject.toml` specifying dependencies: `fastapi`, `uvicorn[standard]`, `jinja2`, `httpx`, `nbtlib`, `pydantic`, `pydantic-settings`, and dev dependency `pytest`. Run:
```powershell
if (-not (Test-Path .git)) { git init }
py -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```
Expected: editable install completes with exit code 0 and `pytest` available in `.venv\Scripts\python.exe -m pytest`.

- [ ] **Step 2: Write the failing test in `tests/test_models_and_skills.py`**

```python
from app.config import Settings
from app.engine.skills import farming_xp_to_level, garden_xp_to_level
from app.models import PlayerProfile


def test_settings_defaults_without_api_key(monkeypatch):
    monkeypatch.delenv("HYPIXEL_API_KEY", raising=False)
    settings = Settings(_env_file=None)
    assert settings.hypixel_api_key is None
    assert settings.cache_ttl_seconds == 120


def test_farming_xp_to_level_boundaries():
    assert farming_xp_to_level(-10) == 0
    assert farming_xp_to_level(0) == 0
    assert farming_xp_to_level(49) == 0
    assert farming_xp_to_level(50) == 1
    assert farming_xp_to_level(3_022_425) == 25
    assert farming_xp_to_level(8_022_425) == 30
    assert farming_xp_to_level(15_522_425) == 35
    assert farming_xp_to_level(25_722_425) == 40
    assert farming_xp_to_level(111_672_425) == 60
    assert farming_xp_to_level(999_999_999) == 60


def test_garden_xp_to_level_boundaries():
    assert garden_xp_to_level(-5) == 0
    assert garden_xp_to_level(0) == 0
    assert garden_xp_to_level(70) == 1
    assert garden_xp_to_level(570) == 4
    assert garden_xp_to_level(1_070) == 5
    assert garden_xp_to_level(70_070) == 15
    assert garden_xp_to_level(100_000_000) == 15


def test_player_profile_defaults():
    p = PlayerProfile(username="Steve", uuid="abc", profile_id="p1", cute_name="Peach")
    assert p.game_mode == "normal"
    assert p.inventory_api_enabled is True
    assert p.items == []
```

- [ ] **Step 3: Run test to verify it fails**

Run: `.venv\Scripts\python.exe -m pytest tests/test_models_and_skills.py -v`
Expected: FAIL with `ModuleNotFoundError` for `app.config` / `app.models` / `app.engine.skills`.

- [ ] **Step 4: Implement `app/config.py`, `app/models.py`, and `app/engine/skills.py`**

Implement `Settings` (`model_config = SettingsConfigDict(env_file=".env", extra="ignore")`; treat blank `HYPIXEL_API_KEY=""` as `None`), the exact Pydantic models listed in Interfaces, and the standard Hypixel SkyBlock Farming cumulative XP thresholds (levels 0–60; key milestones: L1=50, L25=3,022,425, L30=8,022,425, L35=15,522,425, L40=25,722,425, L50=55,172,425, L60=111,672,425) and Garden cumulative XP thresholds (levels 0–15: `[0, 70, 170, 320, 570, 1070, 2070, 3570, 6070, 10070, 20070, 30070, 40070, 50070, 60070, 70070]`).

- [ ] **Step 5: Run tests to verify pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_models_and_skills.py -v`
Expected: 4 passed.

- [ ] **Step 6: Commit**

```powershell
git add .gitignore .env.example pyproject.toml app/ tests/test_models_and_skills.py
git commit -m "feat: scaffold project config, domain models, and skill XP tables"
```

---

### Task 2: NBT Inventory Parser

**Files:**
- Create: `app/providers/__init__.py`
- Create: `app/providers/nbt_parser.py`
- Test: `tests/test_nbt_parser.py`

**Interfaces:**
- Consumes: `app/models.py: OwnedItem`.
- Produces:
  - `app/providers/nbt_parser.py`:
    - `strip_mc_formatting(text: str) -> str`
    - `parse_nbt_inventory(b64_data: str, source: str = "") -> list[OwnedItem]`
    - `extract_member_items(member_data: dict) -> tuple[list[OwnedItem], bool]` (returns `(items, inventory_api_enabled)`).

- [ ] **Step 1: Write the failing tests in `tests/test_nbt_parser.py`**

Build a test helper `_encode_nbt_items(items: list[dict]) -> str` using `nbtlib.File({"i": nbtlib.List[nbtlib.Compound](...)})` saved into a gzipped `io.BytesIO` and base64-encoded. Write tests:
```python
def test_strip_mc_formatting():
    assert strip_mc_formatting("§aMelon Helmet §6★") == "Melon Helmet ★"

def test_parse_nbt_inventory_extracts_id_enchants_reforge_and_skips_empty():
    # Compound with empty slot {}, plus MELON_HELMET with modifier="bustling",
    # plus ADVANCED_GARDENING_HOE with enchantments={"replenish": 1, "harvesting": 5}
    ...
    assert {i.item_id for i in items} == {"MELON_HELMET", "ADVANCED_GARDENING_HOE"}
    hoe = next(i for i in items if i.item_id == "ADVANCED_GARDENING_HOE")
    assert hoe.enchantments["replenish"] == 1
    assert hoe.source == "inv_contents"

def test_parse_nbt_inventory_handles_corrupt_blob_gracefully():
    assert parse_nbt_inventory("not-valid-base64!!!", source="inv_contents") == []

def test_extract_member_items_scans_v2_nested_wardrobe_and_backpacks():
    # member_data["inventory"] contains inv_contents (empty list), inv_armor,
    # wardrobe_contents (with FARM_ARMOR_HELMET), backpack_contents={"0": None, "1": {"data": ...}}
    ...
    assert inventory_api_enabled is True
    assert "FARM_ARMOR_HELMET" in {i.item_id for i in items}
    assert "LOTUS_BELT" in {i.item_id for i in items}

def test_extract_member_items_detects_disabled_inventory_api():
    items, enabled = extract_member_items({"inventory": {}})
    assert items == []
    assert enabled is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv\Scripts\python.exe -m pytest tests/test_nbt_parser.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `app/providers/nbt_parser.py`**

- `strip_mc_formatting`: regex remove `§.` sequences and strip surrounding whitespace.
- `parse_nbt_inventory`: base64 decode → `gzip.decompress` → `nbtlib.File.parse(io.BytesIO(raw))`; iterate root `"i"` list; for each compound containing `tag.ExtraAttributes.id`, extract `item_id` (str), `display_name` from `tag.display.Name` stripped (fallback `item_id`), `enchantments` (lowercase keys → `int` values from `tag.ExtraAttributes.enchantments`), `reforge` from `tag.ExtraAttributes.modifier`. Catch decoding/parsing exceptions and return `[]` safely.
- `extract_member_items`: look in `member_data.get("inventory") or {}` first and fallback to top-level `member_data` for containers `("inv_contents", "inv_armor", "equipment_contents", "wardrobe_contents", "ender_chest_contents", "personal_vault_contents")` plus `backpack_contents` (dict of slot → `{"data": ...}`, safely skipping `None` or entries without `"data"`). Set `inventory_api_enabled = bool(inv_contents_container and inv_contents_container.get("data"))`.

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_nbt_parser.py -v`
Expected: 5 passed.

- [ ] **Step 5: Commit**

```powershell
git add app/providers/ tests/test_nbt_parser.py
git commit -m "feat: add Hypixel NBT inventory parser with backpack and wardrobe support"
```

---

### Task 3: Profile Providers (`ProfileProvider`, `DemoProfileProvider`, `HypixelAPIProvider`)

**Files:**
- Create: `app/providers/base.py`
- Create: `app/providers/demo.py`
- Create: `app/providers/hypixel.py`
- Test: `tests/test_hypixel_provider.py`

**Interfaces:**
- Consumes: `app/models.py`, `app/providers/nbt_parser.py: extract_member_items`, `app/engine/skills.py: farming_xp_to_level, garden_xp_to_level`.
- Produces:
  - `app/providers/base.py`:
    - `class ProfileProviderError(Exception)`
    - `class PlayerNotFoundError(ProfileProviderError)`
    - `class ApiKeyMissingError(ProfileProviderError)`
    - `class HypixelApiError(ProfileProviderError)`
    - `class ProfileProvider(Protocol)`: `def get_profile(self, username: str, profile_id: str | None = None, force_refresh: bool = False) -> PlayerProfile`
  - `app/providers/demo.py`:
    - `class DemoProfileProvider`: implements `ProfileProvider`; returns `DemoFarmer` (`skyblock_level=35`, `farming_level=22`, `garden_unlocked=True`, `garden_level=4`, `unlocked_plots=3`, `composter_started=True`, `game_mode="ironman"`, `cute_name="Peach"`, Farm Armor 4/4 (`FARM_ARMOR_HELMET`, `FARM_ARMOR_CHESTPLATE`, `FARM_ARMOR_LEGGINGS`, `FARM_ARMOR_BOOTS`) + `ADVANCED_GARDENING_HOE` without replenish, no Lotus Equipment, no Rabbit Pet).
  - `app/providers/hypixel.py`:
    - `class HypixelAPIProvider`: `__init__(self, api_key: str | None, cache_ttl_seconds: int = 120, client: httpx.Client | None = None)` and `get_profile(self, username: str, profile_id: str | None = None, force_refresh: bool = False) -> PlayerProfile`.

- [ ] **Step 1: Write the failing tests in `tests/test_hypixel_provider.py`**

Using `httpx.MockTransport` injected into `HypixelAPIProvider(..., client=httpx.Client(transport=transport))`, test:
1. `test_demo_provider_returns_early_game_ironman_profile`: verifies `DemoFarmer`, `farming_level == 22`, `garden_level == 4`, `skyblock_level == 35`, `composter_started is True`, 4 Farm Armor pieces + `ADVANCED_GARDENING_HOE`, no replenish.
2. `test_hypixel_provider_validates_username_before_network_call`: `"bad user!"` and `""` raise `PlayerNotFoundError` with 0 HTTP requests; `"  TestUser  "` strips whitespace and succeeds.
3. `test_hypixel_provider_missing_api_key_raises`: `api_key=None` raises `ApiKeyMissingError`.
4. `test_hypixel_provider_imports_ironman_profile_and_garden`: mocks Mojang 200, `/v2/skyblock/profiles` returning 1 normal profile (with `game_mode` omitted!) + 1 Ironman profile (`selected: True`, `API-Key` header verified), and `/v2/skyblock/garden` returning `{"success": true, "garden": {"garden_experience": 1070, "unlocked_plots_ids": ["p1", "p2", "p3"], "composter_data": {"upgrades": {"speed": 1}}}}`. Asserts Ironman selected, `garden_level == 5`, `unlocked_plots == 3`, `composter_started is True`, `skyblock_level`, `farming_level`, `pets`, and `available_profiles` includes `"normal"` for the omitted `game_mode`.
5. `test_hypixel_provider_handles_garden_404_and_null_garden`: tests both HTTP 404 and `{"success": true, "garden": null}` on `/v2/skyblock/garden` → `garden_unlocked is False`, `garden_level == 0`, `composter_started is False` (profile import still succeeds).
6. `test_hypixel_provider_caches_and_respects_force_refresh`: calling twice hits HTTP once; calling with `force_refresh=True` hits HTTP again.
7. `test_hypixel_provider_error_mapping`: Mojang 404 → `PlayerNotFoundError`; Hypixel 403 → `HypixelApiError` mentioning expired/invalid key; Hypixel 429 → `HypixelApiError` mentioning rate limit; empty `profiles: []` → `HypixelApiError`.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv\Scripts\python.exe -m pytest tests/test_hypixel_provider.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `app/providers/base.py`, `app/providers/demo.py`, and `app/providers/hypixel.py`**

- Username validation: `cleaned = username.strip()`; regex `^[A-Za-z0-9_]{1,16}$`, else raise `PlayerNotFoundError`.
- Profile selection order when `profile_id is None`: (1) selected Ironman profile, (2) any Ironman profile, (3) `selected == True` profile, (4) first valid profile containing the member UUID. When `profile_id` is provided, pick matching `profile_id` (raise `HypixelApiError` if not found).
- SkyBlock Level: `int(member.get("leveling", {}).get("experience", 0) // 100)`.
- Farming XP: `member.get("player_data", {}).get("experience", {}).get("SKILL_FARMING") or member.get("experience_skill_farming", 0.0)`.
- Pets: read `member.get("pets_data", {}).get("pets", [])` (fallback `member.get("pets", [])`).
- Garden: call `GET https://api.hypixel.net/v2/skyblock/garden?profile={profile_id}` with header `API-Key`; parse `payload.get("garden")`; if 404 or `garden is None`, return unlocked=False defaults. Compute `composter_started = any(v > 0 for v in upgrades.values()) or any(composter.get(k, 0) > 0 for k in ("organic_matter", "fuel_units", "compost_units"))`.
- Cache key: `(cleaned.lower(), profile_id or "")` storing `(monotonic_timestamp, PlayerProfile)`.

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_hypixel_provider.py -v`
Expected: all tests pass.

- [ ] **Step 5: Commit**

```powershell
git add app/providers/ tests/test_hypixel_provider.py
git commit -m "feat: add ProfileProvider protocol, DemoProfileProvider, and HypixelAPIProvider"
```

---

### Task 4: Curated Ironman Farming Catalog & Loader

**Files:**
- Create: `app/data/farming.json`
- Create: `app/engine/catalog.py`
- Test: `tests/test_catalog.py`

**Interfaces:**
- Consumes: `app/models.py: CatalogItem`.
- Produces:
  - `app/data/farming.json`: JSON array of 15 curated Ironman Farming `CatalogItem` entries matching Section 7 of the spec.
  - `app/engine/catalog.py`: `load_farming_catalog(path: Path | None = None) -> list[CatalogItem]`.

- [ ] **Step 1: Write the failing test in `tests/test_catalog.py`**

```python
from app.engine.catalog import load_farming_catalog


def test_load_farming_catalog_validates_all_tracks_and_entries():
    catalog = load_farming_catalog()
    ids = [c.id for c in catalog]
    assert len(ids) == len(set(ids))
    assert {c.track for c in catalog} == {"armor", "equipment", "tools", "pets", "milestones"}
    assert {"farm_armor", "melon_armor", "cropie_armor", "squash_armor", "fermento_armor"} <= set(ids)
    assert {"lotus_equipment", "pest_vest", "replenish_enchant", "ranchers_boots", "rabbit_pet"} <= set(ids)
    for item in catalog:
        assert item.est_effort_hours > 0
        assert len(item.stats_summary) >= 1
        assert item.ironman_how_to.strip() != ""

def test_melon_armor_supports_tater_alias_and_ranchers_boots():
    catalog = {c.id: c for c in load_farming_catalog()}
    melon = catalog["melon_armor"]
    assert melon.allow_ranchers_boots is True
    helmet = next(p for p in melon.pieces if p.slot == "helmet")
    assert "MELON_HELMET" in helmet.item_ids
    assert "TATER_HELMET" in helmet.item_ids
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv\Scripts\python.exe -m pytest tests/test_catalog.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Create `app/data/farming.json` and `app/engine/catalog.py`**

Populate `app/data/farming.json` with all 15 spec entries with exact item IDs, `slot_group` decoupling, `tier_order`, `stats_fortune`, `stats_summary`, `est_effort_hours`, `is_essential`, `prerequisites`, and concise Ironman acquisition instructions:
- **Armor (`slot_group: "farming_armor"`):** `farm_armor` (tier 1, F10, +40 FF, 0.5h, `FARM_ARMOR_*`), `melon_armor` (tier 2, F25, Garden, +60 FF, 2.5h, `MELON_*`/`TATER_*`, `allow_ranchers_boots: true`), `cropie_armor` (tier 3, F30, Garden, +90 FF, 6.0h, `CROPIE_*`, `allow_ranchers_boots: true`), `squash_armor` (tier 4, F35, Garden, +110 FF, 10.0h, `SQUASH_*`, `allow_ranchers_boots: true`), `fermento_armor` (tier 5, F40, Garden, +130 FF, 18.0h, `FERMENTO_*`, `allow_ranchers_boots: true`).
- **Equipment:** `lotus_equipment` (`slot_group: null`, `piece_set`, Garden, +20 FF, 1.5h, `LOTUS_NECKLACE`/`LOTUS_CLOAK` (substitute `PEST_VEST`)/`LOTUS_BELT`/`LOTUS_BRACELET`), `pest_vest` (`slot_group: "farming_cloak"`, `single_item`, Garden 5, +25 FF, 4.0h, `replaces_item_id: "LOTUS_CLOAK"`, `replaces_fortune: 5.0`, `PEST_VEST`).
- **Tools & Enchants (`slot_group: null`):** `advanced_gardening_tool` (`single_item`, Garden, +10 FF, 0.5h, `["ADVANCED_GARDENING_HOE", "ADVANCED_GARDENING_AXE"]`), `replenish_enchant` (`enchant_on_tool`, `enchant_name: "replenish"`, Garden, `is_essential: true`, 1.0h), `ranchers_boots` (`single_item`, F20, `is_essential: true`, 1.5h, `["RANCHERS_BOOTS"]`), `first_crop_tool` (`single_item`, Garden 3, +30 FF, 2.0h, `["FUNGI_CUTTER", "MELON_DICER", "MELON_DICER_2", "MELON_DICER_3", "PUMPKIN_DICER", "PUMPKIN_DICER_2", "PUMPKIN_DICER_3", "COCO_CHOPPER", "CACTUS_KNIFE", "THEORETICAL_HOE_WHEAT_1", "THEORETICAL_HOE_WHEAT_2", "THEORETICAL_HOE_WHEAT_3", "THEORETICAL_HOE_CARROT_1", "THEORETICAL_HOE_CARROT_2", "THEORETICAL_HOE_CARROT_3", "THEORETICAL_HOE_POTATO_1", "THEORETICAL_HOE_POTATO_2", "THEORETICAL_HOE_POTATO_3", "THEORETICAL_HOE_CANE_1", "THEORETICAL_HOE_CANE_2", "THEORETICAL_HOE_CANE_3", "THEORETICAL_HOE_WARTS_1", "THEORETICAL_HOE_WARTS_2", "THEORETICAL_HOE_WARTS_3"]`).
- **Pets:** `rabbit_pet` (`slot_group: null`, `pet`, `pet_type: "RABBIT"`, `min_pet_tier: "UNCOMMON"`, F5, `is_essential: true`, 0.75h), `elephant_pet` (`slot_group: "fortune_pet"`, `pet`, `pet_type: "ELEPHANT"`, `min_pet_tier: "LEGENDARY"`, +150 FF, 10.0h), `mooshroom_cow_pet` (`slot_group: "fortune_pet"`, `pet`, `pet_type: "MOOSHROOM_COW"`, `min_pet_tier: "LEGENDARY"`, +110 FF, 8.0h).
- **Milestones (`slot_group: null`):** `unlock_garden` (`milestone`, `min_skyblock_level: 5`, `require_garden_unlocked: true`, `is_essential: true`, 0.25h), `garden_plots_composter` (`milestone`, Garden 1, `min_unlocked_plots: 3`, `require_composter_started: true`, `is_essential: true`, 1.0h).

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_catalog.py -v`
Expected: 2 passed.

- [ ] **Step 5: Commit**

```powershell
git add app/data/farming.json app/engine/catalog.py tests/test_catalog.py
git commit -m "feat: add curated Ironman Farming catalog and schema loader"
```

---

### Task 5: Farming Efficiency & Progression Engine

**Files:**
- Create: `app/engine/farming.py`
- Test: `tests/test_farming_engine.py`

**Interfaces:**
- Consumes: `app/models.py` (`PlayerProfile`, `CatalogItem`, `EvaluatedNode`, `Recommendation`, `TrackView`, `FarmingReport`), `app/engine/catalog.py: load_farming_catalog`.
- Produces:
  - `app/engine/farming.py`: `evaluate_farming(profile: PlayerProfile, catalog: list[CatalogItem]) -> FarmingReport`.

- [ ] **Step 1: Write the failing tests in `tests/test_farming_engine.py`**

Test every engine rule and Review Focus edge case explicitly:
1. `test_demo_farmer_early_game_recommendations`: using `DemoProfileProvider().get_profile("DemoFarmer")` and `load_farming_catalog()`, asserts:
   - `farm_armor`, `advanced_gardening_tool`, `unlock_garden`, `garden_plots_composter` are `OWNED`.
   - `melon_armor` is `LOCKED` with `"Farming 25"` in `lock_reason`.
   - Top 4 recommendations start with essential unlocks (`rabbit_pet` 0.75h, `replenish_enchant` 1.0h, `ranchers_boots` 1.5h) followed by highest-FF/hr Fortune pick (`first_crop_tool` 15.0 FF/hr or `lotus_equipment` 13.3 FF/hr — `first_crop_tool` is 30/2.0=15.0 FF/hr, beating `lotus_equipment` 20/1.5=13.3 FF/hr and `elephant_pet` 150/10=15.0 FF/hr via shorter-effort tie-breaker!).
2. `test_in_place_armor_upgrade_2_melon_2_cropie`: Farming 32, Garden 6, owns `MELON_HELMET`, `MELON_CHESTPLATE`, `CROPIE_LEGGINGS`, `CROPIE_BOOTS`. Asserts `melon_armor` is `OWNED` (never asks to re-craft Melon!), `cropie_armor` is `PARTIAL` with `owned_pieces == 2`, `remaining_hours == 3.0`, and `delta_fortune == 15.0` (2 missing slots × `(22.5 - 15.0)`).
3. `test_ranchers_boots_and_mixed_non_adjacent_armor`: Farming 30, Garden 5, owns `FARM_ARMOR_HELMET`, `FARM_ARMOR_CHESTPLATE`, `MELON_LEGGINGS`, `RANCHERS_BOOTS`. Asserts:
   - `melon_armor` is `PARTIAL` (`owned_pieces == 1`, boots satisfied by Rancher's Boots so only 2 missing slots: helmet+chestplate → `remaining_hours == 1.25`, `delta_fortune == 10.0` = 2 × `(15.0 - 10.0)`).
   - `cropie_armor` has 0 actual Cropie pieces, so status is `NEXT_UP` (NOT `PARTIAL`!) while `remaining_hours == 4.5` (3 non-boot pieces × 6.0 / 4).
   - Also test 3/4 Melon + Rancher's Boots → `melon_armor` is `OWNED`.
4. `test_lotus_partial_and_pest_vest_delta`:
   - Owns `LOTUS_NECKLACE` + `LOTUS_BELT` → `lotus_equipment` is `PARTIAL` (`2/4`, `delta_fortune == 10.0`, `remaining_hours == 0.75`).
   - With `LOTUS_CLOAK` owned (Garden 5): `pest_vest` has `delta_fortune == 20.0` (25 - 5), `efficiency_ff_per_hr == 5.0`.
   - Without `LOTUS_CLOAK` owned (Garden 5): `pest_vest` has `delta_fortune == 25.0`.
   - With `PEST_VEST` + other 3 Lotus pieces owned: `lotus_equipment` is `OWNED` (via cloak substitute).
5. `test_elephant_supersedes_mooshroom_cow_not_rabbit`: owns Legendary `ELEPHANT` pet (Farming 30, Garden 5). Asserts `mooshroom_cow_pet` is `SUPERSEDED` (excluded from recommendations), while `rabbit_pet` remains `NEXT_UP` (not superseded because `slot_group` is `None`).
6. `test_all_eligible_owned_emits_level_farming_fallback`: Farming 22, Garden 6, owns Farm Armor, Lotus 4/4, Pest Vest, Gardening Hoe, Replenish, Rancher's Boots, Crop Tool, Rabbit + Elephant pets, 3 plots + composter. Asserts `recommendations` has 1 synthetic card with `"Level Farming to 25"` in `name` and `"+4 Farming Fortune per level"` in `stats_summary`.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv\Scripts\python.exe -m pytest tests/test_farming_engine.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `app/engine/farming.py`**

Implement `evaluate_farming(profile, catalog) -> FarmingReport` cleanly using helper functions:
- Pet tier ordering: `{"COMMON": 1, "UNCOMMON": 2, "RARE": 3, "EPIC": 4, "LEGENDARY": 5, "MYTHIC": 6}`.
- Pre-index `owned_item_ids: set[str]`, `owned_enchants: dict[str, int]` (max level per enchant), `best_pet_tier: dict[str, int]`, and `has_ranchers = "RANCHERS_BOOTS" in owned_item_ids`.
- For each linear `piece_set` `slot_group` (e.g. `farming_armor`), compute per-slot highest owned `tier_order` and per-slot owned piece fortune (`tier.stats_fortune / len(tier.pieces)`).
- Evaluate every catalog item's status (`OWNED`, `PARTIAL`, `NEXT_UP`, `LOCKED`, `SUPERSEDED`), `delta_fortune`, `remaining_hours`, `efficiency_ff_per_hr`, and `lock_reason`.
- Compute `estimated_gear_fortune` as sum of owned per-slot armor fortune + owned Lotus pieces fortune + owned Pest Vest incremental/base fortune + owned non-armor Fortune items/pets (taking max per `slot_group`).
- Sort eligible (`NEXT_UP` or `PARTIAL`) recommendations: `is_essential` descending, then for essentials `remaining_hours` ascending, and for non-essentials (requiring `delta_fortune > 0`) `efficiency_ff_per_hr` descending then `remaining_hours` ascending. Slice top 4.
- If `recommendations` is empty and any `LOCKED` item has `min_farming_level > profile.farming_level`, find the smallest `min_farming_level` gate and emit the synthetic `"Level Farming to {gate}"` recommendation card.
- Group nodes into `TrackView` objects in fixed order: `("armor", "Armor")`, `("equipment", "Equipment")`, `("tools", "Tools & Enchants")`, `("pets", "Pets")`, `("milestones", "Garden Milestones")`.

- [ ] **Step 4: Run tests to verify pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_farming_engine.py -v`
Expected: all 6 tests pass.

- [ ] **Step 5: Commit**

```powershell
git add app/engine/farming.py tests/test_farming_engine.py
git commit -m "feat: implement efficiency-ranked Ironman Farming progression engine"
```

---

### Task 6: FastAPI Web Application, SkyBlock UI Templates, CSS, and Docs

**Files:**
- Create: `app/main.py`
- Create: `app/templates/base.html`
- Create: `app/templates/index.html`
- Create: `app/templates/partials/farming_tab.html`
- Create: `app/templates/partials/placeholder_tab.html`
- Create: `app/static/styles.css`
- Create: `README.md`
- Test: `tests/test_routes.py`

**Interfaces:**
- Consumes: `app/config.py: get_settings`, `app/providers/base.py`, `app/providers/demo.py: DemoProfileProvider`, `app/providers/hypixel.py: HypixelAPIProvider`, `app/engine/catalog.py: load_farming_catalog`, `app/engine/farming.py: evaluate_farming`.
- Produces:
  - `app/main.py`: `create_app(provider: ProfileProvider | None = None) -> FastAPI` and module-level `app = create_app()`.
  - Routes:
    - `GET /` — renders homepage (if no query params, shows welcome/lookup prompt with one-click "Load Demo Profile" button + warning note if `HYPIXEL_API_KEY` is missing; if `?username=...` or `?demo=1` is passed, renders full guide).
    - `GET /demo` — redirects to `/?demo=1` or directly renders the `DemoFarmer` Farming report (`200 OK`).
    - `GET /lookup?username=...&profile_id=...&refresh=0&tab=farming` — loads profile via provider, evaluates Farming, renders `index.html` (or inline error banner on `PlayerNotFoundError` / `ApiKeyMissingError` / `HypixelApiError` with status `200` so UX stays smooth).
    - `GET /tabs/{skill}` — returns rendered partial HTML (`farming_tab.html` or `placeholder_tab.html` for `mining`, `fishing`, `combat`, `foraging`, `enchanting`, `alchemy`; unknown skill → `404`).
    - `GET /api/demo` — returns `FarmingReport` JSON for quick debugging.

- [ ] **Step 1: Write the failing tests in `tests/test_routes.py`**

Use `fastapi.testclient.TestClient` with `create_app(provider=...)`:
1. `test_homepage_boots_cleanly_without_api_key`: `GET /` returns `200`, includes `"Demo Profile"` and all 7 skill tab labels (`Farming`, `Mining`, `Fishing`, `Combat`, `Foraging`, `Enchanting`, `Alchemy`).
2. `test_demo_route_renders_farming_recommendations_and_tracks`: `GET /demo` returns `200`, includes `"DemoFarmer"`, `"Peach"`, `"Ironman"`, `"Replenish"`, `"Rabbit"`, `"Lotus"`, `"Melon"`, and all 5 track headings.
3. `test_non_farming_tabs_show_not_implemented`: `GET /tabs/mining`, `/tabs/fishing`, `/tabs/combat` return `200` and contain `"Not implemented"`; `GET /tabs/unknown` returns `404`.
4. `test_lookup_displays_warnings_and_errors_cleanly`:
   - Fake provider returning `inventory_api_enabled=False` renders Inventory API warning banner.
   - Fake provider returning `game_mode="normal"` renders subtle Standard-profile info banner.
   - Fake provider raising `PlayerNotFoundError` renders inline `"not found"` error without HTTP 500.
   - Fake provider raising `HypixelApiError("Invalid API key")` renders inline error message without HTTP 500.
5. `test_api_demo_json_endpoint`: `GET /api/demo` returns `200` JSON with `recommendations` and `tracks`.

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv\Scripts\python.exe -m pytest tests/test_routes.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `app/main.py`, Jinja2 templates, `app/static/styles.css`, and `README.md`**

- `app/main.py`: `create_app(provider=None)` mounts `/static`, sets up `Jinja2Templates`, defines `SKILLS = [("farming", "Farming"), ("mining", "Mining"), ("fishing", "Fishing"), ("combat", "Combat"), ("foraging", "Foraging"), ("enchanting", "Enchanting"), ("alchemy", "Alchemy")]`, wires routes above.
- Templates & CSS:
  - Dark SkyBlock palette (`#0d1117` background, `#161b22` cards, `#2a3241` borders, gold `#f5b041`, emerald `#52c41a`, rarity tokens: `.rarity-common`, `.rarity-uncommon`, `.rarity-rare`, `.rarity-epic`, `.rarity-legendary`, `.rarity-mythic`).
  - Header bar: title, username input, Lookup button, profile dropdown (marking Ironman profiles), Demo Profile button, Refresh button.
  - Skill tab bar: 7 tabs with instant client-side tab switching (keep the rendered Farming panel in the DOM and toggle visibility against a placeholder panel—or fetch `/tabs/{skill}` for placeholders—so switching Mining → Farming never re-queries Hypixel).
  - Farming tab: conditional banners (missing API key, Inventory API off, Standard profile note, lookup error), player summary strip (Username, Profile + Ironman pill, Farming level, Garden level, Est. Gear Fortune), Top Next Steps grid (rarity-accented cards with `ESSENTIAL` or `XX.X FF/hr` pill, `~Xh` effort, stat list, concise Ironman how-to — no comparison prose), and Progression Tracks with status pills (`Owned`, `Partial X/Y`, `Next Up`, `Locked`).
- `README.md`: short setup guide (`py -m venv .venv`, `pip install -e ".[dev]"`, copying `.env.example` to `.env`, running `.venv\Scripts\uvicorn.exe app.main:app --reload`, running `.venv\Scripts\python.exe -m pytest`).

- [ ] **Step 4: Run the full test suite and verify live server boot**

Run: `.venv\Scripts\python.exe -m pytest -v`
Expected: ALL tests across all 6 test files pass with 0 failures.

Smoke-check server boot & `/demo` response in one PowerShell command (start uvicorn in background job, probe `http://127.0.0.1:8000/demo`, stop job):
Expected: HTTP 200 containing `"DemoFarmer"` and `"Top Next Steps"`.

- [ ] **Step 5: Commit**

```powershell
git add app/main.py app/templates/ app/static/ README.md tests/test_routes.py
git commit -m "feat: add FastAPI web app, SkyBlock-themed UI templates, and route tests"
```
