# Compass: Product Specification & Technical Status Report
- **Project Title**: Compass Local Desktop Search & File Recommendations
- **Repository**: [Tejas-h-blitz/Compass](https://github.com/Tejas-h-blitz/Compass)
- **Status**: Working Windows prototype — local search, a deterministic rule-based search agent, recommendations, live indexing, demo mode, and desktop shell are implemented; packaging and advanced RAG remain future work
- **Last updated**: October 25, 2026
- **Implementation reviewed through**: Tasks 1–7 on `phase3-agent-loop`
- **License**: MIT

---

## 1. Executive Summary

**Compass** is a local-first Windows desktop file search and recommendation application. It combines keyword retrieval with local semantic search and presents results in a keyboard-friendly interface. Its default search mode is a deterministic, rule-based tool-using cascade agent; it is neither LLM-based nor learned. Conversational question answering is not implemented.

The application indexes only user-selected monitored folders, extracts text from supported file types, and stores its search data locally. The agent parses supported date/type filters, estimates complexity, selects metadata, keyword, semantic, or hybrid tools, checks confidence, and conditionally reranks. The legacy router remains available for comparison. At runtime, indexing, embeddings, search data, and retrieval are local and do not require an external AI API. If model weights are not already available locally, the embedding library may need network access to obtain them. Compass also offers zero-query recommendations, automatic incremental indexing, safe file opening, and an isolated demo profile.

The current UI starts with six search results and appends the next batch as the user scrolls. Each result shows the selected search strategy and file metadata without showing document contents by default. The sidebar focuses on monitored folders and library/index controls; the first-run setup provides folder selection, skip, and demo choices.

---

## 2. Technology Stack & Architecture

```
                          ┌───────────────────────────────────────┐
                          │       Local Desktop Search UI        │
                          │   HTML5 / Vanilla CSS / ES6 / Browser │
                          └───────────────────▲───────────────────┘
                                              │ REST (Session Cookie)
                          ┌───────────────────▼───────────────────┐
                          │       FastAPI Application Server      │
                          │        (Host / Origin Shield)         │
                          └───────▲───────────────▲───────────────┘
                                  │               │
            ┌─────────────────────┴──────┐ ┌──────┴───────────────────────┐
            │ Rule-Based Search Agent + Router│ │ Proactive Recommendation Eng.│
            │ (backend/agent + router/router)│ │(backend/search/recommend.py) │
            └───────┬─────────────┬──────┘ └──────────────▲───────────────┘
                    │             │                       │
      ┌─────────────▼──────┐ ┌────▼──────────────┐        │
      │ SQLite FTS5 Engine │ │ ChromaDB Vectors  │        │
      │ (BM25 Keyword)     │ │ (Cosine Similarity│        │
      └─────────────┬──────┘ └────┬──────────────┘        │
                    │             │                       │
                    └──────┬──────┘                       │
                           ▼                              │
            ┌────────────────────────────┐                │
            │   Personalization Engine   ├────────────────┘
            │(backend/search/personalize)│
            └──────────────▲─────────────┘
                           │
            ┌──────────────┴─────────────┐
            │ Multi-Horizon Scanner &    │
            │ Security Guardrails        │
            │(backend/scanner/scanner.py)│
            └────────────────────────────┘
```

### Core Subsystems

| Subsystem | Primary Technologies | File Location | Key Responsibility |
|:---|:---|:---|:---|
| **Relational & FTS Storage** | SQLite 3 + FTS5 Full-Text Engine | `backend/models/db.py` | Schema management, file metadata, hash tracking, access logging, and BM25 full-text indexing. |
| **Vector Embedding Storage** | ChromaDB (Local Persistent) | `backend/search/semantic_search.py` | Persistent vector index; text is embedded in overlapping chunks and matching chunk scores are aggregated by file. |
| **Embedding Model** | `sentence-transformers/all-MiniLM-L6-v2` | PyTorch / HuggingFace | Lightweight ~90MB local model executing fast CPU inference (384-dimensional dense embeddings). |
| **Ingestion & Scanner** | Python `os`, `pathlib`, `pypdf`, `python-docx` | `backend/scanner/scanner.py` | Recursive traversal of monitored roots; text extraction for supported text/code files, PDF, and DOCX; metadata/hash updates and pruning. |
| **Security Guardrail** | Regex sanitizer, path filters | `backend/scanner/scanner.py` | Path blacklist plus best-effort secret redaction: exclusion of private keys, `.env` files, system folders, Office lock files (`~$*`), and in-flight secret redaction. |
| **Agent & Legacy Router** | Deterministic parser, tool cascade, confidence thresholds | `backend/agent/`, `backend/router/router.py` | Default rule-based planner with metadata/keyword/semantic/hybrid tools, confidence-driven escalation, optional reranking, trace; preserves the legacy router mode. |
| **Personalization Engine** | Exponential recency decay algorithm | `backend/search/personalize.py` | Blends base search score with historical user interactions (frequency $S_{freq}$ and recency $S_{rec}$). |
| **Proactive Recommendations**| Multi-factor affinity scorer | `backend/search/recommend.py` | Generates intelligent zero-query file suggestions based on user access patterns and disk modification recency. |
| **Platform Launcher** | Python `os.startfile`, `subprocess` | `backend/platform/launcher.py` | Isolated OS launcher with safe Explorer reveal containment for script/executable extensions. |
| **API & Session Security** | FastAPI, HMAC tokens, Cookies | `backend/security/auth.py`, `backend/main.py` | Enforces one-time launch token redemption, session cookies, Host header DNS-rebinding shields, and Origin checks. |
| **Desktop Frontend** | Vanilla HTML5, CSS3, JavaScript (ES6) | `frontend/` (`index.html`, `index.css`, `app.js`) | Dark-mode local search interface with keyboard navigation, one-column six-result batches with automatic scroll loading, file metadata and strategy badges, folder/library controls, onboarding, and an unauthorized-session overlay. |

---

## 3. Mathematical & Algorithmic Specifications

### 3.1. Legacy Dynamic Query Routing
The `router` search mode preserves the existing phrase/length classifier:
- **Keyword Route**: Selected if query has $\le 2$ words or contains an explicit file extension (`.pdf`, `.docx`, `.py`, `.txt`, etc.).
- **Semantic Route**: Selected if query contains conceptual or natural language marker patterns (e.g., *"how to..."*, *"something about..."*, *"notes on..."*, *"overview of..."*).
- **Hybrid Route**: Selected for multi-token ambiguous queries, executing the existing FTS5 and ChromaDB retrieval paths.

This legacy route is available as `mode=router`; it is not the default agent planner.

### 3.5. Rule-Based Agent Cascade

The default agent performs a deterministic perceive → plan → act → observe → decide
loop. It begins with metadata-only browse, keyword search, or semantic search based on
the parsed query and complexity heuristic. It evaluates exact-name hits, normalized
top-score/margin, and keyword/semantic agreement before escalating to fusion or optional
cross-encoder reranking. It caps tool steps and rerank work with configuration, relaxes
empty filters in a visible fixed order, applies the existing personalization blend last,
and exposes its plan, trace, and evidence-based `why` strings. The implementation is
rule-based, not LLM-based or learned; thresholds are manually configured and any tuning
uses only the development split.

### 3.2. Hybrid Score Fusion
Hybrid search normalizes keyword score $S_{kw} \in [0, 1]$ and semantic cosine similarity $S_{sem} \in [0, 1]$, computing a weighted linear blend:
$$S_{hybrid} = w \cdot S_{kw} + (1 - w) \cdot S_{sem} \quad (\text{default } w = 0.5)$$

### 3.3. Frequency-Recency Personalization (Exponential Recency Decay)
User access events are tracked in `access_log`. For each document $f$:
$$S_{freq} = \frac{\text{AccessCount}(f)}{\max_{f'} \text{AccessCount}(f')}$$
$$S_{rec} = e^{-\lambda \cdot \Delta t}$$
Where $\Delta t$ is elapsed time in days since last user open, and:
$$\lambda = \frac{\ln(2)}{14.0} \approx 0.04951$$
This represents an exact 14.0-day half-life ($e^{-\lambda \cdot 14} = 0.5$).
The combined personalized score is:
$$S_{pers} = 0.5 \cdot S_{freq} + 0.5 \cdot S_{rec}$$
The final blended score returned to the user is:
$$S_{final} = 0.85 \cdot S_{base} + 0.15 \cdot S_{pers}$$
*(Under cold-start conditions with zero prior access logs, files receive $0.85 \cdot S_{base}$ to preserve discoverability).*

### 3.4. Proactive Zero-Query Recommendation Affinity
When search input is empty and the user activates "Suggestions", Compass ranks files using the actual scoring implementation in `backend/search/recommend.py`:

1. **For files with historical access logs**:
   $$\text{Score}(f) = 0.6 \cdot S_{rec} + 0.4 \cdot S_{freq}$$
   Where $S_{rec} = e^{-\lambda \cdot \Delta t}$ with $\lambda = \frac{\ln(2)}{14.0} \approx 0.04951$ (14.0-day half-life).
2. **For cold-start candidates (recently modified on disk, not yet accessed)**:
   $$\text{Score}(f) = 0.5 \cdot e^{-\lambda \cdot \Delta t_{disk}}$$
   Where $\Delta t_{disk}$ is elapsed time in days since last file modification on disk, using the exact same $\lambda \approx 0.04951$ (14.0-day half-life).

Files are tagged dynamically with status badges:
- `FAVORITE`: AccessCount $> 2$ and $S_{rec} > 0.6$
- `FREQUENT`: AccessCount $> 1$
- `RECENT`: Accessed recently (AccessCount $= 1$)
- `ACTIVE`: Modified recently on disk (cold-start)

---

## 4. Current Feature Implementation Status

### 4.1. Completed Features (Phase 1 & Phase 1.5)

| Feature | Implementation Details | Status |
|:---|:---|:---:|
| **Low-Millisecond Keyword Search** | SQLite FTS5 table with BM25 ranking, snippet generation, and exact token matching (mean 3.22 ms, p95 4.61 ms from eval). | **Implemented** |
| **Local Dense Vector Retrieval** | `all-MiniLM-L6-v2` generating 384-dim embeddings stored persistently in local ChromaDB. | **Implemented** |
| **Rule-Based Agent Search** | Deterministic query parsing and complexity estimate; metadata, keyword, semantic, hybrid, confidence, and rerank tools with trace and evidence-based reasons. | **Implemented** |
| **Legacy Router Mode** | Original query classifier and retrieval behavior remains available as `mode=router`. | **Implemented** |
| **Personalization Engine** | Interaction logger, frequency normalization, exponential recency decay, and cold-start fallback. | **Implemented** |
| **Monitored Folder Scoping** | Users add and remove approved directory roots through the UI or API; the index is scoped to these roots. | **Implemented** |
| **Security Guardrails** | Path blacklist plus best-effort secret redaction: blacklist for sensitive directories (`.ssh`, `.aws`, `.git`, `AppData`, etc.), credentials, and private keys. | **Implemented** |
| **Secret Sanitizer** | In-flight regex redaction for AWS keys, GitHub tokens, OpenAI keys, and passwords before storage. | **Implemented** |
| **Office Lock File Immunity** | Automatic detection and exclusion of temporary Microsoft Office lock files (`~$*.docx`). | **Implemented** |
| **Proactive Zero-Query Engine** | Proactive recommendation endpoint ranking files by affinity without requiring any search query. | **Implemented** |
| **Search Results UI** | Single-column file cards; six results per request, with subsequent batches appended automatically near the scroll end. Cards show file name, path, type, size, modified date when available, and the selected keyword/semantic/hybrid strategy. Result previews are not shown by default. | **Implemented** |
| **Sidebar & Folder Manager** | Compact monitored-folder rows with file counts and watcher status, accessible removal controls, add-folder action, index state, file count, rescan, and full re-index controls. Redundant privacy/footer elements were removed. | **Implemented** |
| **First-Run Setup UI** | Minimal welcome screen with a local-first privacy message and clear folder setup, skip, and demo choices; continues to known-folder/custom-folder selection and indexing progress. | **Implemented** |
| **Keyboard Ergonomics** | Arrow-key result navigation, active focus highlights, `Enter` to open, and `Esc` to clear. | **Implemented** |
| **Native OS File Launching & Safe Reveal** | Strict allowlist: validates normalized path, disk existence, index membership, and monitored path containment. Dangerous executable/script extensions (.exe, .py, .bat, etc.) are blocked from execution and revealed in Explorer instead. | **Implemented** |
| **API Session Authentication & Host Shield** | Single-use launch code exchange, `HttpOnly` session cookie, DNS-rebinding `Host` header checks, and cross-origin `Origin` checks. | **Implemented** |
| **Automated Test Suite** | Core pipeline, API, indexing, demo-mode, recommendation, validation, and security test modules are present under `tests/`. Test results depend on the environment; consult the current test run rather than treating an old count as a release guarantee. | **Implemented** |
| **Legacy Evaluation Framework** | Existing 30-query `eval/run_eval.py` measures precision, recall, MRR, and latency for the unchanged legacy router/retrieval paths. | **Implemented** |
| **Agent Evaluation Framework** | Synthetic 300-file corpus, stratified 150-query dev/test sets, multi-system metrics, bootstrap comparisons, and dev-only threshold tuning. | **Implemented** |

---

## 5. Security Model & Threat Boundaries

Compass implements local-first security hardening designed to treat the local API as untrusted by external processes and untrusted web pages:

1. **Session Authentication & Launch Code Lifecycle**:
   - At startup, `app.py` generates a single-use launch token via `secrets.token_urlsafe(32)`.
   - The launcher opens the runtime-selected loopback port: `http://127.0.0.1:<port>/?launch=<code>`.
   - The backend validates the code using constant-time comparison (`hmac.compare_digest`), immediately consumes it so it cannot be reused, sets an `HttpOnly`, `SameSite=Strict` session cookie (`compass_session`), and redirects with HTTP 303 to clean `/`.
   - All `/api/*` endpoints require a valid session cookie. Unauthenticated requests return HTTP 401 Unauthorized.
   - If the frontend is loaded without an active session, an unauthorized overlay is presented ("Open Compass from the app window").
   - Dev/test bypass: `COMPASS_DISABLE_AUTH=1` (defaults to off; prints a prominent warning if enabled).
2. **Host Header Validation (DNS-Rebinding Defense)**:
   - HTTP middleware validates that the request `Host` header strictly matches `127.0.0.1:<port>` or `localhost:<port>`.
   - Requests with external host headers (e.g., attacker-controlled domains resolving to 127.0.0.1) are rejected with HTTP 400 Bad Request.
3. **Origin & Cross-Origin Request Defense**:
   - For state-changing operations (POST, PUT, DELETE), middleware verifies that any supplied `Origin` header matches the local host. Cross-origin requests initiated by malicious websites in user browsers are rejected with HTTP 403 Forbidden.
4. **File Launch Allowlist & Containment**:
   - `/api/log-access` normalizes client paths using `os.path.realpath` and `os.path.normcase`.
   - The path must physically exist on disk and must match an existing row in the `files` database index.
   - The path must be strictly contained within an active registered directory in `monitored_paths`. Requests outside monitored paths return HTTP 403 Forbidden and are not logged.
5. **Executable & Script Blocklist**:
   - The following file extensions are blocked from direct OS execution:  
     `.exe`, `.com`, `.bat`, `.cmd`, `.ps1`, `.psm1`, `.vbs`, `.vbe`, `.js`, `.jse`, `.wsf`, `.wsh`, `.hta`, `.msi`, `.msp`, `.scr`, `.pif`, `.lnk`, `.url`, `.reg`, `.jar`, `.cpl`, `.dll`, `.py`
   - When an indexed file matches a blocklisted extension, Compass executes `reveal_in_folder` (running `explorer.exe /select,<path>` via an argument list with `shell=False`) instead of launching it, and notifies the frontend via a toast.
6. **Known Limits & Threat Boundaries**:
   - **Best-Effort Secret Redaction**: In-flight regex sanitization redacts known API key patterns (AWS, OpenAI, Google, GitHub, RSA private keys, and standard password assignments). Bespoke secret formats or non-standard variable names may not be caught.
   - **Local Threat Model**: Hardening protects against malicious web pages (CSRF, DNS-rebinding, drive-by local API abuse) and external network callers. It does not defend against a local attacker who already possesses arbitrary code execution under the user's OS user account.

---

## 6. Empirical Benchmark & Performance Metrics

### 6.1 Legacy Evaluation (October 24, 2026)

`eval/run_eval.py` evaluates 30 queries against the legacy test corpus. The table below
compares the pre-Task-1 baseline (`3b8d890`) and the current legacy paths (`44ebeb5`).
Precision/recall/MRR metrics are identical; observed latency varies between runs and
machines. This small, synthetic benchmark is a regression check, not evidence of
general-purpose ranking quality.

| Retrieval Configuration | Baseline P@1 / P@3 / R@3 / MRR | Current P@1 / P@3 / R@3 / MRR | Baseline mean / p95 ms | Current mean / p95 ms |
|:---|:---:|:---:|:---:|:---:|
| Keyword-only | .467 / .156 / .467 / .467 | .467 / .156 / .467 / .467 | 5.33 / 7.33 | 5.36 / 7.16 |
| Semantic-only | .900 / .333 / 1.000 / .944 | .900 / .333 / 1.000 / .944 | 32.49 / 45.50 | 36.01 / 54.56 |
| Hybrid-only | .933 / .333 / 1.000 / .967 | .933 / .333 / 1.000 / .967 | 53.55 / 63.56 | 54.77 / 62.48 |
| Legacy dynamic router | .933 / .333 / 1.000 / .967 | .933 / .333 / 1.000 / .967 | 39.30 / 60.16 | 40.12 / 66.34 |

The evaluation also reported 100% router agreement with the best per-query MRR among
the three forced legacy strategies on this 30-query set. This is a small sample and
must not be generalized. The personalization-on ranking metrics were also unchanged
between these two runs.

### 6.2 Agent Evaluation

The new evaluation methodology and measured development/held-out results are recorded
in Section 10.7 and the generated `eval/reports/` outputs. It compares keyword,
semantic, always-hybrid, legacy router, hybrid plus reranking, agent without reranking,
and full agent. The synthetic AI-assisted test split is reserved from threshold tuning;
its results and failures are reported without omitting comparisons where the agent loses.

---

## 7. REST API Contract Reference

The backend exposes the following REST API endpoints at `http://127.0.0.1:8000`:

> **Authentication Notice**: All `/api/*` endpoints require an active session cookie (`compass_session`). Requests without a valid session return **401 Unauthorized**. Invalid monitored-folder paths return **400**; cross-origin state-changing requests and other forbidden actions can return **403**. The application binds to loopback and uses a runtime-selected port, so `127.0.0.1:8000` is the default rather than a guaranteed port.

| Endpoint | Method | Parameters / Body | Description |
|:---|:---:|:---|:---|
| `/` | `GET` | `launch: Optional[str]` | Serves frontend index HTML; validates one-time launch token, sets session cookie, and redirects with 303. |
| `/api/search` | `GET` | `query: str`, `limit: int = 10`, `personalize: bool = True`, `mode`, `ignore_filters` | Defaults to the deterministic agent cascade; also supports legacy router, always-hybrid, keyword, and semantic modes. Agent results include parsed plan, trace, explanations, and stable cached scroll batches. |
| `/api/recommendations` | `GET` | `limit: int = 6` | Returns zero-query recommendations ranked using access history and file recency. |
| `/api/monitored` | `GET` | None | Lists monitored roots, file counts, and watcher status. |
| `/api/monitored` | `POST` | `{"path": "...", "label": "optional"}` | Validates and adds a monitored root; queues indexing/reconciliation. |
| `/api/monitored` | `DELETE` | `path: str` (query) or `{"path": "..."}` | Removes a monitored root and prunes its indexed records. |
| `/api/monitored/estimate` | `POST` | `{"path": "..."}` | Returns a bounded estimate of supported files in a folder. |
| `/api/horizons` | `GET`, `POST`, `DELETE` | Legacy aliases | Backwards-compatible aliases for monitored-folder management. |
| `/api/index/status` | `GET` | None | Returns live index state, counters, and per-root watcher information. |
| `/api/index/pause` | `POST` | None | Pauses the indexing worker; incoming filesystem events remain queued/debounced. |
| `/api/index/resume` | `POST` | None | Resumes the indexing worker. |
| `/api/index/rescan` | `POST` | `{"force": bool}` (optional) | Queues reconciliation of monitored roots, optionally forcing re-indexing. |
| `/api/scan` | `POST` | `{"directory_path": "...", "force": bool}` | Legacy direct scan endpoint for a directory. |
| `/api/scan-all` | `POST` | `force: bool = False` (query) | Legacy scan-all endpoint. |
| `/api/log-access` | `POST` | `{"filepath": "..."}` | Validates an indexed path under a monitored root, logs access, and launches safe files or reveals blocked executable/script types in Explorer. |
| `/api/stats` | `GET` | None | Returns indexed-file count, query count, and average recorded latency. |
| `/api/system/known-folders` | `GET` | None | Returns existing Windows known folders available for onboarding. |
| `/api/system/pick-folder` | `POST` | None | Opens the native Windows folder picker and returns the selected path. |
| `/api/system/info` | `GET` | None | Returns current mode, data directory, and application version. |
| `/api/system/mode` | `POST` | `{"mode": "demo" \| "normal"}` | Switches between normal and isolated demo mode by restarting the process. |
| `/api/demo/simulate-history` | `POST` | None | Seeds sample access history; rejected outside demo mode. |
| `/api/demo/suggested-queries` | `GET` | None | Returns the demo corpus's suggested queries. |

---

## 8. Application Shell Architecture (Phase 2B)

Compass features an installed background application shell designed for seamless Windows desktop integration:

| Component | Status | Implementation Details |
|:---|:---:|:---|
| **System Tray Resident** | **Implemented** | Managed via `pystray` with dynamically drawn 64x64 RGBA Pillow compass icon (accent blue `#3b82f6` ring and directional needle). Main thread owns the tray event loop while Uvicorn, hotkey, and event listener run on daemon threads. Closing the UI window does not terminate the process. Menu provides: *Open Compass* (default), *Rescan folders*, *Start with Windows* (checkable), *Open logs folder*, and *Quit Compass* (clean graceful shutdown with 5s watchdog). |
| **Single Instance Enforcement** | **Implemented** | Win32 per-session named mutex `Local\CompassSingleInstance` via `CreateMutexW`. Secondary launches detect `ERROR_ALREADY_EXISTS (183)`, signal named event `Local\CompassShowWindow`, and exit cleanly with code 0. Primary instance listens via `WaitForSingleObject` and restores/focuses its existing window. |
| **Window Management & Dedicated Profile** | **Implemented** | Finds existing windows via `EnumWindows` and `GetWindowTextW`. Restores minimized windows (`ShowWindow(SW_RESTORE)`) and brings them to foreground (`SetForegroundWindow`). Launches Edge in app mode with an isolated dedicated profile: `--app=<fresh_url> --user-data-dir=%LOCALAPPDATA%\Compass\edge-profile --no-first-run --no-default-browser-check`, preventing cookie crosstalk and browser process handoffs. Falls back to Chrome or default system browser. |
| **Per-User Windows Autostart** | **Implemented** | Pure `winreg` implementation managing `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\Compass`. Automatically builds quoted command (`pythonw.exe app.py --background` in source mode, `<sys.executable> --background` when frozen). Single source of truth in registry; wired to tray checkbox. |
| **Configurable Global Hotkey** | **Implemented** | Dedicated thread running Win32 message loop (`RegisterHotKey` with `MOD_NOREPEAT` and `GetMessageW`). Default combo `ctrl+alt+space`. Pure string parser validates combinations (ctrl, alt, shift, win + letters, digits, F1-F12, space) and rejects bare keys. Conflict-resilient: if hotkey is already registered by another app, logs warning and raises tray notification without crashing. |
| **Paths, Settings & Logging Foundations** | **Implemented** | Single source of truth in `backend/paths.py`. Persistent home under `%LOCALAPPDATA%\Compass` containing `logs/compass.log` (`RotatingFileHandler` 1MB x 3 backups with `pythonw` stdout/stderr redirection and `log_config=None` for Uvicorn), `edge-profile/`, and `settings.json` (atomic file replacement and `.bak` corruption recovery). Dynamic runtime port selection (`choose_port(8000)`) with synchronized Host/Origin middleware validation. |

### Known Limitations
1. **Windows Platform Only**: Desktop shell components (`backend/platform/*`) interface directly with Win32 `ctypes` and `winreg`. macOS / Linux ports require platform-specific stubs (`NotImplementedError` raised).
2. **Foreground Focus Restrictions**: Under Windows foreground activation locks (e.g. `LockSetForegroundWindow`), `SetForegroundWindow` may be restricted by the OS if invoked from a background hotkey or secondary process. Compass gracefully falls back to `FlashWindowEx` to flash the window and taskbar item.
3. **Hotkey Conflicts**: Global hotkeys require exclusive OS registration. If another running program owns `ctrl+alt+space`, registration fails gracefully; Compass logs the conflict and notifies the user to adjust `settings.json`.

---

## 9. Current Technical Boundaries & What is NOT Yet Implemented

1. **Platform Support**: The desktop shell and native folder picker are Windows-specific. macOS and Linux desktop support is not implemented.
2. **Document Types**: The index accepts `.txt`, `.md`, `.pdf`, `.docx`, `.py`, `.js`, `.ts`, `.html`, `.css`, `.java`, `.c`, `.cpp`, `.h`, `.json`, `.yaml`, `.yml`, and `.csv`. OCR for images and text extraction from `.pptx` and `.xlsx` are not implemented.
3. **Interactive Chat / Answer Generation**: Search retrieves and ranks files; it does not answer questions by synthesizing document contents or provide conversational RAG.
4. **Multimodal Search**: Image understanding and image/vector search are not implemented.
5. **Packaging & Distribution**: A signed installer and managed update mechanism are not implemented.
6. **Agent Reasoning Scope**: The agent is rule-based, deterministic, and manually thresholded; it is not an LLM, does not learn from user feedback, and does not generate natural-language answers.
7. **Query Grammar**: Date/type extraction supports a defined hand-written grammar, not general natural-language date parsing. Semantic negation is unsupported (for example, “not before October” is interpreted as a positive date filter with a warning); unsupported formats such as slides/spreadsheets are warnings rather than retrievable file types.
8. **Evaluation Corpus**: The 300-file agent corpus and benchmark queries are synthetic and AI-assisted. Of 150 queries, 76 carry a `handwritten` source label; this is a dataset label, not independent human validation. The test split is held out from threshold tuning; results do not establish performance on users' personal files.
9. **Search Result Paging**: The UI retrieves an initial six results and appends additional six-result batches on scroll. It does not expose numbered pages or a separate “load more” button.

---

## 10. Implemented Product Capabilities

### 10.1  Live Incremental Indexing

**Behavior**: Indexes supported file changes under monitored roots using Windows filesystem observers, debounced work queues, and periodic reconciliation.

| Component | File | Description |
|:---|:---|:---|
| `IndexingService` | `backend/indexing/service.py` | Orchestrator: starts per-root `watchdog` observers, owns worker + scheduler threads. |
| `CompassWatchdogHandler` | `backend/indexing/service.py` | Converts `watchdog` FS events into debounced queue entries per root. |
| `Debouncer` | `backend/indexing/debounce.py` | Coalesces rapid event bursts; emits stable UPSERT/DELETE/MOVE jobs after `quiet_period` (default 1.5 s). Absorbs storms (> 500 events) into a single RECONCILE job. |
| `IndexingStatus` | `backend/indexing/status.py` | Thread-safe counters (`indexed`, `updated`, `pruned`, `skipped_cloud`, `errors`) and state machine (`idle` → `indexing` / `reconciling` → `idle`). |
| Ignore & Validation | `backend/indexing/rules.py`, `backend/indexing/validate.py` | `should_ignore()` filters system dirs, `.git`, `node_modules`, temp files, unsupported extensions. `validate_monitored_path()` enforces security guardrails (no drive roots, no `%APPDATA%`, no profile root, no Compass own dirs). |
| Thread Priority | `backend/platform/priority.py` | Worker runs at `THREAD_PRIORITY_BELOW_NORMAL` via Win32 `SetThreadPriority` to remain transparent during foreground use. |
| Startup Reconcile | `IndexingService._scheduler_loop` | On start, queues a full reconcile walk of all monitored roots to catch offline changes. Periodic reconcile every 6 hours thereafter. |

**Ignore rules summary** (`should_ignore`):
- Compass own dirs (`data_dir()`, `app_home()`) are always excluded.
- Dir names: `.git`, `node_modules`, `.venv`, `venv`, `__pycache__`, `env`, `.next`, `dist`, `build`, `.idea`, `.vscode`, `$recycle.bin`, `system volume information`, `.ssh`, `.aws`.
- Temp/lock file patterns: `~$*`, `.~lock.*`, `*.tmp`, `*.crdownload`, `*.part`, `*.partial`, `Thumbs.db`, `desktop.ini`.
- Unsupported extensions (only indexing `.txt`, `.md`, `.pdf`, `.docx`, `.py`, `.js`, `.ts`, `.html`, `.css`, `.java`, `.c`, `.cpp`, `.h`, `.json`, `.yaml`, `.yml`, `.csv`).
- Symlinks and junction points.
- OneDrive Files-On-Demand (`FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS` / `FILE_ATTRIBUTE_RECALL_ON_OPEN`): file is indexed with empty content rather than triggering a cloud download.

**Tray integration**: The *Pause Indexing* / *Resume Indexing* / *Rescan Now* tray items control the live indexing daemon.

### 10.2  Demo Mode

**Goal**: Let a first-time user explore Compass with realistic content before adding their own folders.

| Aspect | Detail |
|:---|:---|
| **Corpus** | 45 synthetic CS-student and personal-work files under `sample_corpus/` (`.txt`, `.md`, `.pdf`, `.docx`, `.py`, `.json`, `.csv`, `.html`). Manifest timestamps span 1–90 days. |
| **Manifest** | `sample_corpus/manifest.json` declares corpus version, per-file `days_ago` values, and suggested queries with expected results. |
| **Profile isolation** | Demo profile uses a separate SQLite + ChromaDB data directory under `app_home()/demo/`. Switching between demo and normal mode saves the selected mode and restarts Compass. |
| **Setup** | `setup_demo_corpus_if_needed()` copies source files, applies synthetic `os.utime()` timestamps, registers the corpus dir as a monitored root. Idempotent: skips rebuild if `.corpus_version` marker matches manifest. |
| **Simulated history** | `seed_simulated_history()` inserts realistic `access_log` entries (15 records across 4 representative files) so recommendations work on first launch. |
| **UI indicators** | Demo-mode banner offers a switch back to the user's files. Suggested queries are presented as clickable chips. |
| **Security** | `seed_simulated_history()` raises `PermissionError` if called outside demo mode. Demo corpus directory is safety-checked to be strictly inside `app_home()/demo/` before any file deletion. |

### 10.3 First-Run Onboarding

When the normal profile has no monitored folders and the user has not previously skipped setup, Compass opens a three-stage modal:

| Stage | Current behavior |
|:---:|:---|
| 1 | **Welcome** — concise local-first privacy message with options to choose folders, defer setup, or explore demo mode. |
| 2 | **Choose folders** — preselects available Windows known folders, shows bounded file estimates, and allows selecting a custom folder via the native picker. |
| 3 | **Indexing progress** — shows initial indexing progress and allows the user to start searching while indexing continues. |

The dialog is responsive, provides visible keyboard focus styles, and can be dismissed by skipping. Demo mode is also available from the welcome screen.

### 10.4 Search, Sidebar & Accessibility

- Search results render in one column, with six results fetched initially and the next batch appended automatically as the user scrolls near the end.
- Each result displays filename, path, available type/size/modified-date metadata, and its retrieval strategy. Document preview content is not shown in the initial result card.
- Agent mode displays parsed filter chips, warnings, visible relaxed-filter notices, an expandable trace, and evidence-derived per-result reasons. Filter chips have keyboard-accessible remove controls that re-run the query.
- A collapsed advanced selector supports agent, legacy router, always-hybrid, keyword, and semantic modes; the UI renders HTTP 400 validation errors without hiding the message.
- The monitored-folder sidebar lists folder name, indexed-file count, and watcher state; add and accessible remove controls remain available.
- The library panel provides current indexing state, indexed-file count, rescan, and full re-index actions. Pause/resume is shown only while indexing is active or paused; progress is displayed while relevant.
- Redundant sidebar storage/privacy cards and the bottom privacy footer were removed. Privacy information remains available in the onboarding experience and relevant interface labels/tooltips.
- Keyboard operation includes arrow-key result navigation, Enter to open, and Escape to clear. Focus indicators and accessible labels are provided for interactive controls.

### 10.5 Historical Performance Measurements

| Metric | Result | Methodology |
|:---|:---:|:---|
| Metric | Result | Methodology |
|:---|:---:|:---|
| Index throughput | **~120 files/s (historical)** | `tools/measure_index_throughput.py` force-scans the 45-file `sample_corpus`. The timed interval includes filesystem traversal/stat, extraction, sanitization, SQLite/FTS writes, text chunking, embedding generation, and Chroma upsert; it is not a metadata-only copy benchmark. The script does not record per-file size distribution, so this throughput is specific to that corpus and its file sizes. |

> No verified measurements are available for watchdog P50/P95, demo setup duration, or onboarding first-render. Earlier `<2.0 s`, `<4.5 s`, `<3 s`, and `<100 ms` claims have been removed rather than presented as measured facts.

### 10.6 Current Product State

Core search, recommendations, security controls, Windows desktop shell, live indexing, demo mode, and the current search/sidebar/onboarding experience are implemented. The application remains a working prototype rather than a packaged release: installer/update distribution, OCR and additional office formats, image search, and conversational RAG remain unimplemented.

### 10.7 Rule-Based Agentic Search (Tasks 1–5)

The default `agent` mode is a deterministic, rule-based perceive → plan → act → observe
cascade. It is not LLM-based or learned. It parses supported date/type filters, estimates
query complexity, begins with metadata browse, keyword, or semantic retrieval, and
escalates to fusion and optional cross-encoder reranking when confidence is insufficient.
It enforces a configurable step and latency budget, relaxes filters in the documented
type-then-date order when no candidates remain, and records each query's plan and tool
trace in the additive `agent_trace` SQLite table. Result explanations are generated from
filename, filter, retrieval, rerank, soft-hint, and personalization signals; document
contents are not exposed in explanations.

Search modes remain selectable: `agent`, the unchanged legacy `router`, `hybrid`,
`keyword`, and `semantic`. `/api/search` validates the mode and `ignore_filters` values.
Agent-mode result candidates are cached for 60 seconds using index/access generations,
so scroll batches preserve earlier ranking. Migrations use SQLite `PRAGMA user_version`;
existing unversioned databases are baselined without data loss, and migration 2 adds
`agent_trace`. Chroma chunks store filepath, filename, and chunk index as metadata;
metadata filters restrict semantic retrieval to permitted filepaths and post-filtering
provides a second guard. If the optional cross-encoder is unavailable, retrieval
continues and the trace records the skip.

### 10.8 Agent Evaluation Methodology and Results

`tools/build_eval_corpus.py` deterministically creates 300 synthetic documents across
eight supported formats and 14 topic labels. `eval/agent_queries.json` contains 150
stratified queries (90 development, 60 held-out test); more than 40% are marked
handwritten paraphrases. `eval/author_queries.json` is reserved for additional
author-written examples. The data is synthetic and AI-assisted, not representative of
personal file libraries. Of the queries, 76/150 carry a `handwritten` source label and
62 have explicit expected file-type filters; the source label does not imply independent
human validation.

`eval/run_agent_eval.py` compares keyword-only, semantic-only, always-hybrid, legacy
router, hybrid plus reranking, agent without reranking, and full agent. It reports
P@1/P@3/Recall@3/MRR/nDCG@5, warm latency mean/P50/P95, tool calls, first-step stop
rate, reranker invocation rate, parser filter precision/recall, per-category metrics,
1000-resample bootstrap intervals, paired comparisons, and a complexity-vs-cheapest-
strategy confusion table. `tools/tune_agent_thresholds.py` refuses all splits except
`dev` and writes the selected values to `backend/agent/config.json`. On 90 development
queries, the four-point grid selected `tau_kw=0.80`, `delta_kw=0.20`, `tau_sem=0.70`,
and `delta_fused=0.12` (P@1 0.567, MRR 0.629, mean agent latency 862.7 ms, within the
1,500 ms budget). Evaluation warms the retrieval models once, then measures one run
per query/system by default; the measured-run count is recorded in each report and can
be raised with `--repeats`. The
held-out test split is run once after development evaluation;
generated Markdown/JSON reports, including failure traces, are saved under
`eval/reports/`. See those reports for the measured comparisons and limitations; no
result is omitted when the agent trails a baseline.

Development evaluation on all 90 dev queries (one measured run per query/system):

| System | P@1 | MRR | Mean ms | P95 ms |
|:---|---:|---:|---:|---:|
| Keyword | 0.311 | 0.344 | 22.7 | 57.0 |
| Semantic | 0.189 | 0.251 | 134.3 | 362.8 |
| Always-hybrid | 0.267 | 0.345 | 172.3 | 467.1 |
| Legacy router | 0.289 | 0.356 | 126.2 | 438.7 |
| Hybrid + reranker | 0.400 | 0.482 | 9,770.9 | 4,548.7 |
| Agent, reranker disabled | 0.611 | 0.654 | 395.1 | 1,684.8 |
| Full agent with tuned thresholds | 0.578 | 0.639 | 814.0 | 2,296.7 |

The no-reranker agent led the full agent on this split's ranking metrics; the full
agent did not outperform every baseline. Reranking-only hybrid showed a long latency
outlier, so mean latency substantially exceeds its P95. Parser filter precision/recall
was 1.000/1.000; complexity-estimator agreement with the cheapest successful strategy
was 0.311. These are synthetic-corpus results, not a prediction for user libraries.

The held-out test split was run once after tuning, with no test-driven configuration
changes. Results on all 60 test queries:

| System | P@1 | MRR | Mean ms | P95 ms |
|:---|---:|---:|---:|---:|
| Keyword | 0.317 | 0.344 | 12.9 | 49.1 |
| Semantic | 0.250 | 0.284 | 84.0 | 324.0 |
| Always-hybrid | 0.317 | 0.369 | 126.5 | 429.0 |
| Legacy router | 0.317 | 0.369 | 109.1 | 448.0 |
| Hybrid + reranker | 0.350 | 0.454 | 1,905.1 | 5,972.1 |
| Agent, reranker disabled | 0.617 | 0.654 | 435.8 | 840.5 |
| Full agent with dev-tuned thresholds | 0.533 | 0.614 | 767.3 | 2,833.7 |

On held-out data the no-reranker agent outperformed the full agent on P@1/MRR and
latency; the full agent was not the best-performing system. Parser filter
precision/recall was 1.000/1.000 and complexity-estimator agreement was 0.317. The
full agent had MRR below 1.0 on 28/60 cases; category-level failure details and traces
are in `eval/reports/agent_failures.md`. Full JSON/Markdown reports are in
`eval/reports/agent_eval_test_a5f77f544c9b.*`.

---

## 11. Potential Future Work (Not Yet Implemented)

The following are possible next steps, not current product capabilities or committed release dates:

- Package and sign a Windows installer; define an update and migration strategy.
- Add OCR and text extraction for presentations and spreadsheets.
- Evaluate indexing and search performance against larger, representative personal libraries.
- Consider optional local question answering over retrieved passages; this would be a separate feature from the current search and recommendation workflow.
- Assess cross-platform desktop support and image-aware search.
