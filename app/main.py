"""FastAPI web application for the SkyBlock Ironman Progression Guide."""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates

from app.config import get_settings
from app.engine.catalog import load_farming_catalog
from app.engine.farming import evaluate_farming
from app.models import FarmingReport, OwnedItem
from app.providers.base import (
    ApiKeyMissingError,
    HypixelApiError,
    PlayerNotFoundError,
    ProfileProvider,
)
from app.providers.demo import DemoProfileProvider
from app.providers.hypixel import HypixelAPIProvider

SKILLS: list[tuple[str, str]] = [
    ("farming", "Farming"),
    ("mining", "Mining"),
    ("fishing", "Fishing"),
    ("combat", "Combat"),
    ("foraging", "Foraging"),
    ("enchanting", "Enchanting"),
    ("alchemy", "Alchemy"),
]

_SKILL_TITLES: dict[str, str] = dict(SKILLS)
_PROVIDER_ERRORS = (PlayerNotFoundError, ApiKeyMissingError, HypixelApiError)
_BASE_DIR = Path(__file__).resolve().parent

_CONTAINER_SECTIONS: list[tuple[str, str]] = [
    ("inv_armor", "Equipped Armor"),
    ("equipment_contents", "Equipment"),
    ("inv_contents", "Inventory"),
    ("wardrobe_contents", "Wardrobe"),
    ("ender_chest_contents", "Ender Chest"),
    ("personal_vault_contents", "Personal Vault"),
]


def _group_items_by_container(items: list[OwnedItem]) -> list[dict]:
    """Group owned items into SkyCrypt-style container sections.

    The six standard containers plus Backpacks are always present (even when
    empty, so an empty container is distinguishable from an unscanned one);
    "Other" is only included when it holds items.
    """
    sections: dict[str, dict] = {
        section_id: {"id": section_id, "title": title, "items": []}
        for section_id, title in _CONTAINER_SECTIONS
    }
    backpacks = {"id": "backpack", "title": "Backpacks", "items": []}
    other = {"id": "other", "title": "Other", "items": []}

    for item in items:
        source = item.source or ""
        if source in sections:
            sections[source]["items"].append(item)
        elif source.startswith("backpack_"):
            backpacks["items"].append(item)
        else:
            other["items"].append(item)

    result = [*sections.values(), backpacks]
    if other["items"]:
        result.append(other)
    return result


def _format_pet_name(pet_type: str) -> str:
    """Format a pet type key for display ('MOOSHROOM_COW' -> 'Mooshroom Cow')."""
    return " ".join(word.capitalize() for word in pet_type.replace("_", " ").split())


ITEM_ICONS: dict[str, str] = {
    "farmhand_armor": "farmhand_armor.png",
    "haymaker_armor": "haymaker_armor.png",
    "sprout_armor": "sprout_armor.png",
    "tater_armor": "tater_armor.png",
    "cropie_armor": "cropie_armor.png",
    "squash_armor": "squash_armor.png",
    "fermento_armor": "fermento_armor.png",
    "helianthus_armor": "helianthus_armor.png",
    "lotus_equipment": "lotus_equipment.png",
    "pest_vest": "pest_vest.png",
    "advanced_gardening_tool": "gardening_hoe.png",
    "replenish_enchant": "enchanted_book.png",
    "ranchers_boots": "ranchers_boots.png",
    "first_crop_tool": "crop_tool.png",
    "rabbit_pet": "rabbit_pet.png",
    "elephant_pet": "elephant_pet.png",
    "mooshroom_cow_pet": "mooshroom_pet.png",
    "unlock_garden": "garden_icon.png",
    "garden_plots_composter": "composter.png",
}

TRACK_ICONS: dict[str, str] = {
    "armor": "sprout_armor.png",
    "equipment": "lotus_equipment.png",
    "tools": "crop_tool.png",
    "pets": "rabbit_pet.png",
    "milestones": "composter.png",
}

SKILL_ICONS: dict[str, str] = {
    "farming": "golden_hoe.png",
    "stats": "nether_star.png",
    "mining": "diamond_pickaxe.png",
    "fishing": "fishing_rod.png",
    "combat": "diamond_sword.png",
    "foraging": "diamond_axe.png",
    "enchanting": "enchanted_book.png",
    "alchemy": "brewing_stand.png",
}


def _item_icon_for(item_id: str) -> str:
    """Resolve a recipe/item icon filename for any catalog or synthetic item id."""
    if item_id in ITEM_ICONS:
        return ITEM_ICONS[item_id]
    if item_id.startswith("level_farming_"):
        return "golden_hoe.png"
    return "wheat.png"


def _build_guides_payload(report: FarmingReport) -> dict[str, dict]:
    """JSON-serializable guide lookup keyed by item/recommendation id.

    Covers every evaluated catalog node plus any recommendation whose id is
    not already present (e.g. the synthetic level-gate fallback card), so the
    interactive guide drawer can resolve every id a page may surface.
    """
    payload: dict[str, dict] = {}
    for track in report.tracks:
        for node in track.nodes:
            payload[node.item.id] = {
                "id": node.item.id,
                "name": node.item.name,
                "rarity": node.item.rarity,
                "icon": _item_icon_for(node.item.id),
                "status": node.status,
                "is_essential": node.item.is_essential,
                "delta_fortune": node.delta_fortune,
                "remaining_hours": node.remaining_hours,
                "efficiency_ff_per_hr": node.efficiency_ff_per_hr,
                "lock_reason": node.lock_reason,
                "stats_summary": node.item.stats_summary,
                "ironman_how_to": node.item.ironman_how_to,
                "guide": node.item.guide.model_dump() if node.item.guide else None,
            }
    for rec in report.recommendations:
        if rec.id in payload:
            continue
        payload[rec.id] = {
            "id": rec.id,
            "name": rec.name,
            "rarity": rec.rarity,
            "icon": _item_icon_for(rec.id),
            "status": "NEXT_UP",
            "is_essential": rec.is_essential,
            "delta_fortune": rec.delta_fortune,
            "remaining_hours": rec.remaining_hours,
            "efficiency_ff_per_hr": rec.efficiency_ff_per_hr,
            "lock_reason": None,
            "stats_summary": rec.stats_summary,
            "ironman_how_to": rec.ironman_how_to,
            "guide": rec.guide.model_dump() if rec.guide else None,
        }
    return payload


def create_app(
    provider: ProfileProvider | None = None,
    api_key_configured: bool | None = None,
) -> FastAPI:
    """Build the app; ``provider`` may be injected for testing."""
    application = FastAPI(title="SkyBlock Ironman Guide")

    if provider is None:
        settings = get_settings()
        provider = HypixelAPIProvider(
            api_key=settings.hypixel_api_key,
            cache_ttl_seconds=settings.cache_ttl_seconds,
        )
        if api_key_configured is None:
            api_key_configured = bool(settings.hypixel_api_key)
    elif api_key_configured is None:
        api_key_configured = True

    catalog = load_farming_catalog()
    demo_provider = DemoProfileProvider()

    application.mount(
        "/static", StaticFiles(directory=str(_BASE_DIR / "static")), name="static"
    )
    templates = Jinja2Templates(directory=str(_BASE_DIR / "templates"))

    def _demo_report() -> FarmingReport:
        return evaluate_farming(demo_provider.get_profile("DemoFarmer"), catalog)

    def _lookup_report(
        username: str, profile_id: str | None, force_refresh: bool
    ) -> tuple[FarmingReport | None, str | None]:
        """Fetch and evaluate a profile, converting provider errors to messages."""
        try:
            profile = provider.get_profile(
                username, profile_id=profile_id or None, force_refresh=force_refresh
            )
        except _PROVIDER_ERRORS as exc:
            return None, str(exc)
        return evaluate_farming(profile, catalog), None

    def _page_context(
        *,
        report: FarmingReport | None,
        is_demo: bool = False,
        error_message: str | None = None,
        active_tab: str = "farming",
        current_username: str | None = None,
    ) -> dict:
        return {
            "skills": SKILLS,
            "active_tab": active_tab,
            "is_demo": is_demo,
            "report": report,
            "error_message": error_message,
            "show_api_key_notice": not api_key_configured,
            "current_username": current_username,
            "item_containers": (
                _group_items_by_container(report.profile.items) if report else []
            ),
            "format_pet_name": _format_pet_name,
            "item_icon_for": _item_icon_for,
            "track_icons": TRACK_ICONS,
            "skill_icons": SKILL_ICONS,
            "guides_payload": _build_guides_payload(report) if report else {},
            "overall_owned": sum(t.owned_count for t in report.tracks) if report else 0,
            "overall_total": sum(t.total_count for t in report.tracks) if report else 0,
        }

    @application.get("/", response_class=HTMLResponse)
    async def home(
        request: Request,
        demo: int = 0,
        username: str | None = None,
        profile_id: str | None = None,
        refresh: int = 0,
        tab: str = "farming",
    ) -> HTMLResponse:
        if demo == 1:
            return templates.TemplateResponse(
                request,
                "index.html",
                _page_context(report=_demo_report(), is_demo=True, active_tab=tab),
            )
        if username:
            report, error_message = _lookup_report(username, profile_id, bool(refresh))
            return templates.TemplateResponse(
                request,
                "index.html",
                _page_context(
                    report=report,
                    error_message=error_message,
                    active_tab=tab,
                    current_username=username,
                ),
            )
        return templates.TemplateResponse(
            request, "index.html", _page_context(report=None, active_tab=tab)
        )

    @application.get("/demo", response_class=HTMLResponse)
    async def demo_route(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request, "index.html", _page_context(report=_demo_report(), is_demo=True)
        )

    @application.get("/lookup", response_class=HTMLResponse)
    async def lookup(
        request: Request,
        username: str = "",
        profile_id: str | None = None,
        refresh: int = 0,
        tab: str = "farming",
    ) -> HTMLResponse:
        report, error_message = _lookup_report(username, profile_id, bool(refresh))
        return templates.TemplateResponse(
            request,
            "index.html",
            _page_context(
                report=report,
                error_message=error_message,
                active_tab=tab,
                current_username=username or None,
            ),
        )

    @application.get("/tabs/{skill}", response_class=HTMLResponse)
    async def skill_tab(
        request: Request,
        skill: str,
        demo: int = 0,
        username: str | None = None,
        profile_id: str | None = None,
    ) -> HTMLResponse:
        skill_id = skill.lower()
        if skill_id in ("farming", "stats"):
            report: FarmingReport | None = None
            error_message: str | None = None
            is_demo = demo == 1
            if is_demo:
                report = _demo_report()
            elif username:
                report, error_message = _lookup_report(
                    username, profile_id, force_refresh=False
                )
            template = (
                "partials/farming_tab.html"
                if skill_id == "farming"
                else "partials/stats_tab.html"
            )
            return templates.TemplateResponse(
                request,
                template,
                _page_context(
                    report=report,
                    is_demo=is_demo,
                    error_message=error_message,
                    current_username=username,
                ),
            )
        if skill_id not in _SKILL_TITLES:
            raise HTTPException(status_code=404, detail="Unknown skill")
        return templates.TemplateResponse(
            request,
            "partials/placeholder_tab.html",
            {"skill_title": _SKILL_TITLES[skill_id]},
        )

    @application.get("/api/demo")
    async def api_demo() -> FarmingReport:
        return _demo_report()

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
