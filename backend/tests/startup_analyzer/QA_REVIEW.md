# Startup Impact Analyzer — Senior QA Review

## 1. Executive Summary

The module is well-structured and genuinely read-only. The architecture cleanly
separates scanning, scoring, and recommendations. The primary risks are in
Windows-specific edge cases, missing bounds validation on the API layer, and an
unhandled `PermissionError` in the startup folder scanner.

---

## 2. Confirmed Bugs

### BUG-001 — `_scan_startup_folder` does not catch `PermissionError` on `iterdir()`
**Severity:** Medium  
**File:** `startup_scanner.py:108`  
**Detail:** `folder.exists()` is checked before `iterdir()`, but a race condition
(or a folder the user can stat but not list) will throw `PermissionError` uncaught.
This will crash the entire scan and return an empty list from the orchestrator.

**Fix:**
```python
try:
    items = list(folder.iterdir())
except PermissionError:
    logger.warning("startup_scanner: cannot list %s — permission denied", folder)
    return []
```

---

### BUG-002 — `get_heavy()` and `get_suspicious()` surface disabled entries
**Severity:** Low  
**File:** `analyzer.py:62,65`  
**Detail:** Entries with `is_enabled=False` appear in heavy/suspicious filter results.
A user seeing a "high impact" app may disable it a second time and get confused.

**Fix:** Add `e.is_enabled` filter (or expose a separate `include_disabled` parameter):
```python
return [e for e in self.get_results() if e.impact_score >= threshold and e.is_enabled]
```

---

### BUG-003 — No bounds validation on `threshold` query parameters
**Severity:** Low  
**File:** `routers/startup.py:58,68`  
**Detail:** `threshold=999` or `threshold=-1` are accepted by FastAPI. The former
returns nothing (confusing), the latter returns everything (security concern if
cached data is sensitive).

**Fix:**
```python
from fastapi import Query
threshold: float = Query(default=0.55, ge=0.0, le=1.0)
```

---

### BUG-004 — `_categorise` checks `risk_score >= 0.55` before productivity lookup
**Severity:** Low  
**File:** `recommendation_engine.py:71`  
**Detail:** A legitimate Teams installation in a non-standard path (high-entropy
AppData sub-path) can accumulate risk_score ≥ 0.55 and be mis-categorised as
`SUSPICIOUS` instead of `PRODUCTIVITY`. False positive for power users with
custom install paths.

**Mitigation:** Lower the suspicious threshold in `_categorise` to 0.70, or check
known-app lists before applying the suspicious category.

---

### BUG-005 — `_path_entropy` called on Windows paths — stem includes drive letter fragments
**Severity:** Informational  
**File:** `recommendation_engine.py:163`  
**Detail:** `Path(r"C:\xzq1kvb\a.exe").stem` = `"a"` — low entropy despite suspicious
folder name. The entropy check is on the filename stem only, not the parent path.
A malware using a high-entropy folder but a normal filename will evade detection.

**Mitigation:** Also check entropy on the parent directory name:
```python
parent_entropy = _path_entropy(Path(entry.executable_path).parent.name)
```

---

## 3. Architecture Weaknesses

### A — Single in-memory cache with no TTL
`get_results()` returns stale data indefinitely until `analyze()` is called again.
If the analyzer is used in a long-running process, a startup entry added after boot
will not appear until the user manually refreshes.

**Recommendation:** Add a `max_age_seconds` parameter to `get_results()` that auto-
invalidates and triggers a re-scan.

---

### B — Scheduled task scan blocks the entire analysis for up to 20 seconds
`_scan_scheduled_tasks()` runs a synchronous `subprocess.run()` with `timeout=20`.
`asyncio.to_thread` protects the event loop, but the thread pool worker is blocked.
Under concurrent load this degrades to sequential execution.

**Recommendation:** Set a tighter timeout (8s) and add an in-code note that the
result is best-effort.

---

### C — `_run_sync` pipeline mutates entries in place
`ImpactEngine.score()` and `RecommendationEngine.recommend()` both mutate the
`StartupEntry` dataclass fields. If the same entry object is referenced elsewhere
(e.g. a view holds a reference to the cache list), concurrent reads during a
background re-scan could observe a partially-scored entry.

**Recommendation:** Use `dataclasses.replace()` to produce new objects or add an
explicit lock around mutation.

---

### D — `entry_id` collision risk with 16 hex chars (64-bit)
For practical startup lists (< 200 entries) birthday collision probability is
negligible (~10⁻¹⁵). However, future expansion to task scheduler or third-party
sources could trigger collisions that silently discard entries.

**Recommendation:** Use the full 40-char SHA1 hex or switch to UUID5.

---

## 4. Windows-Specific Pitfalls

| Risk | Location | Detail |
|---|---|---|
| WOW64 registry redirection | `registry_reader.py` | `KEY_WOW64_64KEY` is set — correct. Without it, 32-bit apps running in 64-bit Python miss the 32-bit Run key. |
| Roaming profile paths | `startup_scanner.py:260` | `%APPDATA%` may be a UNC path (`\\server\share\...`) on domain-joined machines — `Path.exists()` can hang. |
| Startup folder .lnk with relative target | `startup_scanner.py:127` | `WScript.Shell.CreateShortcut().TargetPath` returns an empty string for .lnk files pointing to relative paths. Handled (falls back to lnk path). |
| Long paths (> 260 chars) | `impact_engine.py` | `Path.stat()` fails silently with `OSError` on paths beyond `MAX_PATH` unless long path support is enabled in the OS. Handled. |
| Non-UTF-8 registry values | `registry_reader.py` | `winreg.EnumValue` returns Python `str` (Unicode) on Python 3. No issue. |
| UNC startup folder | `startup_scanner.py:261` | If `%APPDATA%` is a UNC path, `Path.iterdir()` can throw `OSError` in low-connectivity situations. Not currently guarded. |

---

## 5. Performance Characteristics

| Operation | Expected Time | Notes |
|---|---|---|
| Registry scan (5 keys, 50 entries) | < 50ms | Synchronous; key open + enumerate per key |
| Startup folder scan (2 folders, 20 files) | < 100ms | One PowerShell call for all `.lnk` files |
| Scheduled task scan | 1–15s | Depends on task count; PowerShell cold-start ~1s |
| Impact scoring (100 entries) | < 50ms | Pure Python; `Path.stat()` per entry |
| Recommendation engine (100 entries) | < 5ms | Pure Python; no I/O |
| **Full analyze() end-to-end** | **2–20s** | Dominated by scheduled task scan |

---

## 6. False Positive Checklist

| App | Expected Category | Risk of False Positive | Note |
|---|---|---|---|
| ctfmon.exe | SYSTEM_CRITICAL | None | Correctly guarded by name list |
| Windows Defender | SYSTEM_CRITICAL | Low | Path fragment guard works |
| Microsoft Teams | PRODUCTIVITY | Medium | Custom install path → risk_score may spike |
| OneDrive | PRODUCTIVITY | Low | Correctly in productivity stems |
| Third-party AV (Avast, Norton) | OPTIONAL/UNKNOWN | Medium | Not in any known-app list |
| GPU tray (igfxtray, nvtray) | BACKGROUND_UTILITY | Low | In the utility list |
| Zoom | PRODUCTIVITY | Low | Correctly detected |

---

## 7. Manual Testing Checklist

### Setup
- [ ] Activate venv: `d:\Work\disk cleaner\.venv\Scripts\Activate.ps1`
- [ ] Start backend: `uvicorn app.api.server:app --reload` (from `backend/`)
- [ ] Open Swagger UI: http://localhost:8000/docs

### Functional
- [ ] `GET /startup/analyze` returns 200 with `entries` array and `summary`
- [ ] `GET /startup/results` returns 200 (may be empty before analyze)
- [ ] `GET /startup/results` after analyze returns same entries without re-scanning
- [ ] `GET /startup/heavy` returns only entries with `impact_score >= 0.55`
- [ ] `GET /startup/suspicious` returns only entries with `risk_score >= 0.40`
- [ ] `GET /startup/heavy?threshold=0.8` filters correctly
- [ ] ctfmon.exe (if present) has `is_system_critical: true` and `risk_score: 0.0`
- [ ] Teams/Slack appear in results if installed
- [ ] Disabled startup entries appear in results (is_enabled: false)

### Security
- [ ] No entry has `is_system_critical: true` with `risk_score > 0.0`
- [ ] No entry has `recommendation` containing "delete" or "terminate"
- [ ] `GET /startup/heavy?threshold=abc` returns 422
- [ ] No filesystem changes occur after calling any endpoint
- [ ] Registry keys are unchanged after calling analyze (use Sysinternals Process Monitor)

### Edge Cases
- [ ] `GET /startup/analyze` with no startup items → `total_entries: 0`
- [ ] Two concurrent `GET /startup/analyze` requests → both return same data
- [ ] Very long executable path in registry → does not crash
- [ ] Entry with missing executable → `file_exists: false`, `risk_score >= 0.50`

---

## 8. Stress Testing Scenarios

### Scenario 1 — 500 startup entries
```python
# In a test, inject 500 entries and verify:
# - analyze() completes in < 5s (excluding scheduled tasks)
# - summary counts are accurate
# - memory usage stays < 50 MB
```

### Scenario 2 — 10 concurrent analyze() calls
```python
import asyncio
results = await asyncio.gather(*[analyzer.analyze() for _ in range(10)])
# All results must be the same list object (lock ensures single scan)
assert all(r is results[0] for r in results)
```

### Scenario 3 — Registry key with 200 values
Mock `EnumValue` to return 200 entries and verify:
- All 200 are collected
- No index-out-of-bounds crash
- Performance < 100ms

### Scenario 4 — Scheduled task scan timeout
Mock `subprocess.run` to raise `TimeoutExpired` and verify:
- `_scan_scheduled_tasks()` returns `[]`
- No exception propagates to the caller
- Registry and folder entries are still returned

---

## 9. Suggested Improvements (Pre-Ship)

**P0 — Fix BUG-001 (iterdir PermissionError):** One-line guard; prevents full
scan crash on domain machines or locked profile folders.

**P0 — Fix BUG-003 (threshold bounds):** Two-line FastAPI `Query(ge=0.0, le=1.0)`;
prevents API misuse.

**P1 — Fix BUG-002 (disabled entries in filters):** Clarify in docs or filter;
avoids user confusion.

**P1 — Add third-party AV to known-app lists:** Avast, Norton, Malwarebytes,
Bitdefender are common and should not be flagged as UNKNOWN/SUSPICIOUS.

**P2 — Add parent-directory entropy check (BUG-005):** Improves detection of
malware using random folder names with normal file names.

**P2 — Add `max_age_seconds` to cache:** Prevents stale results in long-running
deployments.

**P3 — Reduce scheduled task timeout from 20s to 8s:** Improves perceived
responsiveness; tasks rarely need 20s to enumerate.
