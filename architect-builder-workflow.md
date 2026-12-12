# Architect & Builder Workflow

This document captures the working arrangement for this project so the rules are never lost across sessions.

## Roles

- **Architect (Antigravity / Gemini):** Owns planning, system design, breaking work into small incremental tasks, reviewing every change (`git diff`, reading files, running tests), steering the builder, **and all image / icon / visual asset creation** (Qwen4 35B is great at code, not image quality). Does **not** write the bulk implementation code directly unless explicitly requested.
- **Builder / Coder (Local Qwen4 35B via OpenCode):** Implements code incrementally from small, concrete, well-scoped instructions sent through the active OpenCode session.

## Rules for Working with the Builder

1. **Send well-scoped, medium incremental tasks — never dump the whole plan:** Qwen4 35B can handle cohesive feature slices (e.g., a complete module with its tests, an API client + parser, or a UI component + route), so don't micro-manage single-line edits, but **do not** send huge multi-subsystem prompts. Keep each prompt focused on one clear slice with exact file paths, interfaces, and acceptance criteria.
2. **Wait for the session ID before building:** The user will provide the active OpenCode `<session-id>` once the initial plan is laid out and approved.
3. **Follow the OpenCode loop:** Use [opencode-review-loop.md](./opencode-review-loop.md) for all communication with the builder:
   - Run `opencode` commands from this repo directory (`c:\Users\Rasmus\Desktop\code\homeProjects\hyp`).
   - Always close stdin (pipe `Write-Output ""`, a file, or a here-string into `opencode run --session <session-id>`).
   - Run `opencode` commands with `BypassSandbox: true` and generous `NotificationTimeoutSeconds` (`60`–`180`).
4. **Tight generate → review → fix → commit & push loop:**
   - Send one medium task with clear requirements and how to verify it.
   - Inspect the resulting diff/files and run tests/checks.
   - If anything is wrong, send a concise, numbered, actionable fix list back to the same session.
   - Once verified clean, commit the changes and push to `origin/main` before moving to the next task.

## Project Context (v1 Scope)

- **Goal:** An interactive Python web app that acts as an Ironman progression guide for Hypixel SkyBlock, importing a player's character data and recommending the next optimal step based on what they currently own/have unlocked.
- **Structure:** Tabbed by skill (Farming, Mining, Fishing, etc.).
- **v1 Scope:** Implement **Farming** only; other skill tabs appear as "Not implemented" placeholders. Keep v1 simple, with a clean modern UI inspired by Hypixel SkyBlock's aesthetic.
- **Game Data Accuracy Rule (CRITICAL for all future skills):** Hypixel SkyBlock receives major progression overhauls (e.g., Update 0.26.1 unified Farming armor: Farmhand → Haymaker → Sprout → Tater → Cropie → Squash → Fermento → Helianthus, and legacy `ExtraAttributes.id` mappings like `PUMPKIN_*` for Sprout Armor and `MELON_*` for Tater Armor). Always verify current patch notes, item stats, requirements, and actual internal `ExtraAttributes.id` values before authoring or updating any skill catalog (Mining, Fishing, Foraging, Combat, Enchanting, Alchemy).
