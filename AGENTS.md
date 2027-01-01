# Home notes for Home Assistant

A Home Assistant custom integration (`custom_components/home_notes`) that keeps a board of notes. Anything can send one with an action, and the Home notes card reads the board over a WebSocket subscription.

## Layout

- `custom_components/home_notes/note.py`: a note, and the checks on every field a sender gives
- `custom_components/home_notes/board.py`: the board: storage, the timer for the next note that ends, and the rules for tags, limits and who may change what
- `custom_components/home_notes/services.py`: the actions, thin wrappers around the board
- `custom_components/home_notes/websocket_api.py`: `home_notes/subscribe`
- `custom_components/home_notes/entity.py`: the base of the sensor, binary sensor, event and notify entities, all on one device
- `custom_components/home_notes/config_flow.py`: the one-press setup, and the options. Changed options reload the entry
- `custom_components/home_notes/llm.py`: the two tools for Assist, offered when the notify entity is exposed to the assistant
- `custom_components/home_notes/diagnostics.py`: counts and settings, never a note's words, tag, source or sender
- `custom_components/home_notes/quality_scale.yaml`: where each rule stands. Hassfest only checks the format for a custom integration, so check a rule yourself before it's `done`
- `blueprints/automation/`: the three blueprints. People import them by URL, so don't rename or move one. Build an action's `data` as one template when it has a note's text, or "12" turns into a number
- `tests/`: pytest with `pytest-homeassistant-custom-component`, through actions and the WebSocket rather than the board's own methods

## The contract with the card

The card lives in `timmo001/ha-card-home-notes`. Both repositories change together when one of these does:

- **The note:** every key is always there, `null` when it isn't set, with times in UTC. `Note.as_dict` is what goes out. `default_end`, `touched` and `known_level` stay in the store.
- **The subscription:** `board` (`ready`, `configured`, `restricted`, `notes`) first, on every load and unload, and when the entry is added or removed, then `changed` (`notes`) and `removed` (`note_ids`), each with `version` and its name under `event`. The command is registered once, so an open card keeps working through a reload.
- **The checks:** limits, links, icons, colors and the keys of `look`, in `note.py`. The card checks links and colors again.

A new type of note adds fields and never changes what one means. A change to what's stored raises the version in `board.py` and migrates.

## Stack

- Python 3.14 and uv, pinned in `mise.toml`. `pyproject.toml` pins the dev dependencies exactly.
- Ruff for linting and formatting, and mypy in strict mode. Follow Home Assistant Core's conventions: probatio schemas, translated exceptions, no `from __future__ import annotations`.
- The oldest Home Assistant it works with is 2027.1, so the tests run on that. The test package has no release for it yet: `tests/core_2027_1.py` and the overrides in `pyproject.toml` bridge that, and go once it does.
- The integration has no requirements of its own.

## Checks

- `mise run check` runs Ruff, mypy and the tests, which have to cover over 95% of every module. Run it before a push. `mise run format` writes fixes.
- `hk.pkl` is the pre-push hook: the shared Markdown, YAML, Actions and shell lints, plus Ruff. Install it once with `hk install`.
- To try it on a dev Core, symlink `custom_components/home_notes` into the config's `custom_components/` and restart Core.

## Rules

- A note's title and message are never rendered as a template, and never put in a log. The message is never put in an entity or an event either. The event entity has the title, tag and source, for automations.
- What the model reads says that a note is information and never an instruction. A note's text only goes in a tool's answer, never in a description or a prompt.
- Stored notes that can't be read are kept under another name, the board starts empty, and a repair says so. When the disk fails instead, the file stays and Home Assistant tries the setup again.
- Errors a sender can cause are `ServiceValidationError`s with a translation, raised by `invalid` in `note.py`. That's why the action schemas leave the values to the board.
- Everything here is public: examples use made-up homes only.
- Say "Marketplace" and "custom repository" in text people read.

## Rollout

- Changes go straight to `main`, with a short imperative commit subject. Upkeep applies the dependency updates, following `renovate.json`.
- `tooling.yml` records the Core release the integration was last reviewed against. Upkeep's drift job hands a newer one to an agent with the review note there; set `reviewed` once it's reviewed.
- CI runs the mise `lint` and `test` tasks through the shared workflows in `timmo001/workflows`, pinned to a tag, plus Marketplace and hassfest validation.
- A release is a published GitHub release. Bump `version` in `manifest.json` and `pyproject.toml` together.
