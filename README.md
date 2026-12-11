# SkyBlock Ironman Guide

An interactive progression guide for Hypixel SkyBlock **Ironman Farming**: look up any
player profile, see what to get next, what it takes, and how to earn it — with curated
Ironman-only steps across Armor, Equipment, Tools, Pets, and Garden Milestones.

Built with FastAPI + Jinja2 (server-rendered, dark SkyBlock-inspired UI, zero CDN or
Node dependencies) and the Hypixel/Mojang APIs. No account data is stored.

## Setup (Windows PowerShell)

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
# Edit .env and add your Hypixel API key:
#   HYPIXEL_API_KEY=your-api-key-here
```

> Note: Hypixel **Development** API keys expire after 24 hours. If lookups fail with a
> "key rejected" message, generate a fresh key at https://developer.hypixel.net/.

## Run

```powershell
.venv\Scripts\uvicorn.exe app.main:app --reload
```

Then open http://127.0.0.1:8000.

### Offline demo profile

No API key? Click **Demo Profile** (or go straight to `/demo`) for a built-in early-game
Ironman profile — it works fully offline and needs no network access.

## Tests

```powershell
.venv\Scripts\python.exe -m pytest
```

## Routes

| Route | Purpose |
|---|---|
| `/` | Landing page (username lookup, demo button, API-key notice) |
| `/demo` | Offline demo Ironman profile |
| `/lookup?username=...` | Look up a profile (`profile_id`, `refresh` supported) |
| `/tabs/{skill}` | Tab partials (`farming` implemented, others placeholder) |
| `/api/demo` | Demo report as JSON (`FarmingReport`) |
| `/static/styles.css` | Dark theme stylesheet |
