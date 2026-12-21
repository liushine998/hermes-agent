# Fork Push Log & Local Modifications

Fork: `https://github.com/liushine998/hermes-agent.git` (`main`)  
Upstream base: `NousResearch/hermes-agent@6f23a2c761` (`v1.0.7+`)

---

## Push Log

| Date (UTC+8) | Commit | Range | Summary |
| :--- | :--- | :--- | :--- |
| 2026-12-20 | `6f23a2c761` | upstream sync | Synced fork `main` with `NousResearch/hermes-agent:main` (`v1.0.7+`) and updated local `origin` to `liushine998/hermes-agent`. |
| 2026-12-21 | `578316ebcf` | `6f23a2c761..578316ebcf` | `fix(windows): disambiguate ERROR_ACCESS_DENIED dead handles in win32_pid_exists` (2 files, +104/-5). |
| 2026-12-21 | `49b9449837` | `578316ebcf..49b9449837` | `feat: add session favorites/pin, launch drafts, timestamp aliases, and artifact mirror priority` (20 files, +646/-26). |

---

## Local Modifications (vs. Upstream `6f23a2c761`)

### 1. Windows Dead-Handle PID Liveness Fix (`578316ebcf`)
- **Files**:
  - `hermes_cli/_subprocess_compat.py`
  - `tests/hermes_cli/test_win32_pid_exists.py`
- **Problem**: On Windows, a terminated gateway process whose kernel `EPROCESS` still has an open handle returns `ERROR_ACCESS_DENIED (5)` from `OpenProcess`, causing `win32_pid_exists()` to falsely report the dead PID as alive and blocking `hermes` startup (`A gateway is already running`).
- **Change**: Switched `win32_pid_exists()` to `ctypes.WinDLL("kernel32", use_last_error=True)` + `ctypes.get_last_error()`, and added `_win32_pid_in_enum_processes()` (`psapi.EnumProcesses`) to verify whether an `ERROR_ACCESS_DENIED` PID is actually present in the live process table (conservative `True` fallback if `EnumProcesses` fails).
- **Verification**: `tests/hermes_cli/test_win32_pid_exists.py` + `tests/gateway/test_gateway_liveness_home_guard.py` (8/8 passed).

### 2. Session Favorites / Pin (`49b9449837`)
- **Files**:
  - `hermes_cli/commands.py`
  - `hermes_cli/cli_commands_mixin.py`
  - `hermes_cli/cli_session_mixin.py`
  - `hermes_cli/session_listing.py`
  - `hermes_cli/sessions_cmd_browse.py`
  - `locales/en.yaml`, `locales/zh.yaml`
  - `tests/hermes_cli/test_cli_session_favorites.py`
- **Change**: Added `/pin`, `/unpin`, `/favorites` slash commands and pinned-first session listing/filtering (with on-disk SQLite fallback when the gateway store refuses direct pin writes).
- **Verification**: `test_cli_session_favorites.py` & `test_session_listing.py` passed.

### 3. Launch Draft Sessions (`49b9449837`)
- **Files**:
  - `tui_gateway/contracts/canonical_sessions.py`
  - `gateway/session_policy.py`
  - `gateway/session_controls.py`
  - `gateway/session_authority.py`
  - `hermes_cli/gateway_session_store.py`
  - `persistence/sqlite/authority/_mutation.py`
  - `persistence/sqlite/conversation/_store/local.py`
  - `tests/gateway/test_session_launch_draft.py`
- **Change**: Marks newly launched untitled CLI sessions as hidden local drafts (`draft=True`, gated via `_advertised_create_parameters()` / `_session_create_contract()`) until their first admitted turn or rename, preventing unused launches from polluting session lists.
- **Verification**: `test_session_launch_draft.py`, `test_gateway_session_store.py`, and `test_session_authority.py` passed.

### 4. Resumable Timestamp Session Aliases (`49b9449837`)
- **Files**:
  - `hermes_cli/session_alias.py`
  - `hermes_cli/cli_session_mixin.py`
  - `hermes_cli/main.py`
  - `hermes_cli/sessions_cmd_browse.py`
  - `tests/hermes_cli/test_cli_resume_command.py`
- **Change**: Generates pure display aliases (`YYYYmmdd_HHMMSS_<6hex>`) for opaque `local-<sha256>` session IDs and resolves them in `_resolve_session_by_name_or_id` for `/resume`, `/sessions`, `--resume`, and `-c` with zero storage schema migration.
- **Verification**: `test_cli_resume_command.py` passed.

### 5. Artifact Mirror Priority (`49b9449837`)
- **Files**:
  - `pm/artifact_mirror.py`
- **Change**: Keeps `hermes-assets.nousresearch.com` archive URL as primary in `pinned_source()` with the npm registry URL as fallback.
- **Compatibility note**: Intentionally diverges from upstream `#123132`/`#150032` (which prioritizes `~/.npmrc` / `NPM_CONFIG_REGISTRY` over `hermes-assets.nousresearch.com`), so 3 tests in `tests/pm/test_artifact_mirror.py` fail by design.
