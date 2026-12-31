# CLAUDE.md — ECL310_HA

## Project overview

Custom Home Assistant integration for the Danfoss ECL 310 district heating controller. Communicates via Modbus TCP (default port 502, slave ID 1). The Modbus register map is fixed per the ECL 310 datasheet — do not change register addresses without verifying against the device documentation.

- GitHub: https://github.com/alexhaller/ECL310_HA
- Project forked from: -

Key files:
- `custom_components/ecl310/ecl310.py` — device communication layer; all Modbus reads/writes; `async_update_slow()` and `async_update_fast()` read separate register subsets
- `custom_components/ecl310/__init__.py` — two coordinators (`slow_coordinator` 30 s fixed, `adaptive_coordinator` 30 s idle / configurable active), `BaseEntity`, `async_setup_entry`, `async_unload_entry`
- `custom_components/ecl310/config_flow.py` — required user inputs: host, port (default 502), slave_id (default 1); options: active_interval (default 5 s)
- `custom_components/ecl310/const.py` — DOMAIN, register address constants (the start of every block read and every register written), OPERATING_MODES mapping
- Platforms: `sensor.py` (17 sensors: 11 controller, 6 Sonometer), `number.py` (4 setpoints), `select.py` (2 operating modes)

## Development rules

This file is self-contained: everything that applies to this repository is stated here.

**Scope.** Change only what was asked for, and do not add comments to code you leave unchanged. Report anything else you notice instead of changing it.

**Checks.** Run them after every change and fix every finding before the change counts as done. Fix the cause; `# noqa`, `# type: ignore` and warning filters are the last resort.

```bash
ruff check .
ruff format --check .        # `ruff format .` fixes it
mypy custom_components/
pip-audit -r <file with the requirements from manifest.json>
pytest tests -q -p no:respx -o asyncio_mode=auto -o asyncio_default_fixture_loop_scope=function
```

- **Secret scan.** Before every push, run `betterleaks git . --redact` on the committed state (version as in `validate.yml`); push only if it finds nothing. A real secret must be revoked: deleting it from the code is not enough. For a made-up value in a test, put `betterleaks:allow` in a comment on that line.
- `.github/workflows/validate.yml` is the reference for these commands and for the pinned `ruff` and `mypy` versions; bump those deliberately. Install `pymodbus` and `homeassistant` next to the tools, so that mypy sees the real types.
- pytest needs `requirements.test.txt` and does not run on Windows (`fcntl`); there, CI is the place where tests are verified. `hassfest` and the HACS check run in CI only.
- **Requirements** in `manifest.json`: before a release, check for newer versions and read their changelog. A major bump and the code migration it needs belong in the same commit. See the note on `pymodbus` below.

**Commits and releases.** Commit messages follow Conventional Commits. Release Please prepares a release PR with the changelog and manifest version. Merge it after the required checks pass to publish its `v` tag and GitHub release. Versioning follows Conventional Commits: `feat` → minor, `fix` / `perf` / `revert` → patch, a breaking change → major; `docs`, `chore`, `refactor`, `style`, `test`, `build` and `ci` release nothing. Never edit `version` in `manifest.json` or `CHANGELOG.md` by hand.

**Home Assistant conventions.**

- Python 3.14+, minimum HA Core 2026.11.0 (`hacs.json`). Build schemas with `probatio`, never `voluptuous`: HA replaced it in 2026.9.
- No blocking I/O in async methods or at module top level; keep `"import_executor": true` in `manifest.json`.
- Per-entry state lives in `entry.runtime_data`, not in `hass.data[DOMAIN]`. Change a config entry only through `hass.config_entries.async_update_entry()`.
- Platform entities read from the coordinator, and all device or API access goes through the client class. Declare `PARALLEL_UPDATES` in every platform module: `0` if it only reads, `1` if it writes.
- Entity unique IDs are stored in every user's registry: never change their format without a migration.
- Entity names live in the translation files, not in the code: `entity.<platform>.<translation_key>.name`. Do not set `_attr_name`.
- `strings.json` and `translations/en.json` must be identical; `translations/de.json` has the same keys.
- Services that change credentials or network settings, reset the device, send raw commands or write files are registered with `async_register_admin_service`. Never log tokens, PINs, passwords or raw config entry data.

## Coordinator architecture

Two coordinators share a single `ECL310Device` instance (same TCP connection, shared properties):

| Coordinator | Poll interval | Registers | Entities |
|---|---|---|---|
| `slow_coordinator` | 30 s fixed | outside temp (10200), outside min/max, status (4210–4211), sonometer volume+energy (6011–6014) | `slow=True` sensors |
| `adaptive_coordinator` | 30 s idle → active when `sonometer_flow > 0` | circuit temps (10202–10205), op modes (4200–4201), setpoints (11179, 12189), sonometer live (6005–6010) | all other entities |

**Default is adaptive** — any new sensor/number/select entity uses `adaptive_coordinator` unless `slow=True` is set on its `ECL310SensorDescription`.

Active interval is user-configurable (2–30 s, default 5 s) via Settings → Devices → ECL 310 → Configure. Idle and slow intervals are hardcoded at 30 s.

## Danfoss documentation references

- **ECL 310 Modbus communication description**: https://assets.danfoss.com/documents/206108/AQ074886472234en-010602.pdf
- **Sonometer 40 datasheet / M-Bus setup guide**: https://assets.danfoss.com/documents/191069/AQ390129194620en-010101.pdf

### Modbus address mapping

The Danfoss documentation uses **PNU** (Parameter Number) to identify registers. The Modbus register address used in code is always **PNU − 1**:

```
Modbus address = Danfoss PNU − 1
```

Example: Danfoss PNU 10201 → Modbus register 10200 (`REG_OUTSIDE_TEMP`).

### 32-bit registers ("low part")

When the Danfoss docs describe a value as having a "low part", the value spans two consecutive 16-bit Modbus registers and must be combined into a 32-bit integer. This applies to sonometer flow, power, volume, and energy — handled by `_u32(high, low)` in `ecl310.py`.

### Sonometer 40 M-Bus integration

The Sonometer 40 is connected to the ECL 310 via M-Bus (not directly via Modbus/TCP). To activate it: ECL menu → Configuration → M-Bus → Scan. After scanning, the Sonometer registers (6005–6014) become readable via Modbus TCP on the ECL 310.

## Project-specific notes

- **Domain**: `ecl310`; `requirements: ["pymodbus>=3.10.0"]` — HA core does not install pymodbus by itself (only its Modbus integration declares it, pinned `==3.13.1` in HA 2026.11), so it must be declared. Keep it a lower bound, never an exact pin: an exact pin other than core Modbus's would break that integration. 3.10 is the first release with the `device_id=` keyword
- **Minimum HA Core is 2026.11.0** (`hacs.json`), higher than the 2026.9.0 that `probatio` alone would need: setup registers the controller with `async_get_or_create_from_info`, which HA only has from 2026.11 on
- **Brand**: `custom_components/ecl310/brand/icon.png` (256×256) + `brand/icon@2x.png` (512×512)
- **`.releaserc.json`** `prepareCmd` path: `custom_components/ecl310/manifest.json`
- **Sonometer 40**: exposed as a separate HA sub-device (`via_device_id` = registry id of the controller device); its sensors live in `sensor.py` as `SonometerSensorEntity`
- **Status registers** 4210/4211: raw integer sensors — value mapping unknown, update if Danfoss documentation clarifies
- **Saving temp bounds**: heating 5–26 °C, warmwater 40–80 °C (the A237/A337 operating guide gives no range for the warmwater setpoint itself; the controller lowers it when setpoint + charge difference exceeds `Max. charge T`, parameter ID 12152, factory setting 80 °C)
