// =========================================================
// Compass Desktop - Agentic Search Controller (v3.0)
// =========================================================

// --- UI Elements ---

// Sidebar: Stats & Horizon Folders
const statFilesCount = document.getElementById("stat-files-count");
const horizonCountBadge = document.getElementById("horizon-count-badge");
const horizonsListDiv = document.getElementById("horizons-list");
const btnPickAddFolder = document.getElementById("btn-pick-add-folder");
const folderValidationError = document.getElementById("folder-validation-error");

// Sidebar: Library Status & Folder Controls
const indexStatusPill = document.getElementById("index-status-pill");
const indexProgressFill = document.getElementById("index-progress-fill");
const indexProgressText = document.getElementById("index-progress-text");
const btnTogglePause = document.getElementById("btn-toggle-pause");
const indexErrorText = document.getElementById("index-error-text");
const btnScan = document.getElementById("btn-scan");
const btnScanForce = document.getElementById("btn-scan-force");
const appTitleText = document.getElementById("app-title-text");
const appBadgeText = document.getElementById("app-badge-text");

// Main Content: Banners & Panels
const demoModeBanner = document.getElementById("demo-mode-banner");
const btnSeedSimulatedHistory = document.getElementById("btn-seed-simulated-history");
const btnSwitchToNormal = document.getElementById("btn-switch-to-normal");
const indexBuildingBanner = document.getElementById("index-building-banner");
const demoTryThesePanel = document.getElementById("demo-try-these-panel");
const demoQueriesGrid = document.getElementById("demo-queries-grid");
const emptyFoldersCta = document.getElementById("empty-folders-cta");
const btnCtaAddFolder = document.getElementById("btn-cta-add-folder");

// Spotlight Search & Results
const searchInput = document.getElementById("search-input");
const suggestionsToggle = document.getElementById("suggestions-toggle");
const routerFeedbackPanel = document.getElementById("router-feedback-panel");
const resultsCountText = document.getElementById("results-count-text");
const routerStrategyBadge = document.getElementById("router-strategy-badge");
const routerLatencyValue = document.getElementById("router-latency-value");
const searchModeSelect = document.getElementById("search-mode-select");
const searchPlanPanel = document.getElementById("search-plan-panel");
const searchPlanChips = document.getElementById("search-plan-chips");
const searchWarnings = document.getElementById("search-warnings");
const searchTrace = document.getElementById("search-trace");
const searchTraceSteps = document.getElementById("search-trace-steps");
const resultsList = document.getElementById("results-list");

// First-Run Onboarding Wizard Elements
const onboardingOverlay = document.getElementById("onboarding-overlay");
const onboardingStep1 = document.getElementById("onboarding-step-1");
const onboardingStep2 = document.getElementById("onboarding-step-2");
const onboardingStep3 = document.getElementById("onboarding-step-3");
const btnWizardNextToFolders = document.getElementById("btn-wizard-next-to-folders");
const btnWizardSkip = document.getElementById("btn-wizard-skip");
const btnWizardSkip2 = document.getElementById("btn-wizard-skip-2");
const btnWizardTryDemo = document.getElementById("btn-wizard-try-demo");
const wizardKnownFoldersList = document.getElementById("wizard-known-folders-list");
const btnWizardPickCustom = document.getElementById("btn-wizard-pick-custom");
const wizardValidationError = document.getElementById("wizard-validation-error");
const btnWizardStartIndexing = document.getElementById("btn-wizard-start-indexing");
const btnWizardBackToStep1 = document.getElementById("btn-wizard-back-to-step1");
const wizardProgressFill = document.getElementById("wizard-progress-fill");
const wizardProgressLabel = document.getElementById("wizard-progress-label");
const wizardProgressNumbers = document.getElementById("wizard-progress-numbers");
const wizardCurrentFile = document.getElementById("wizard-current-file");
const btnWizardFinishSearching = document.getElementById("btn-wizard-finish-searching");

// Confirmation Remove Modal
const confirmRemoveOverlay = document.getElementById("confirm-remove-overlay");
const confirmRemoveFolderPath = document.getElementById("confirm-remove-folder-path");
const btnConfirmRemoveCancel = document.getElementById("btn-confirm-remove-cancel");
const btnConfirmRemoveProceed = document.getElementById("btn-confirm-remove-proceed");

// State Variables
let currentRows = [];
let selectedRowIndex = -1;
let currentAppMode = "normal";
let pendingRemovePath = null;
let indexPollTimer = null;
let isIndexingActive = false;
let wizardSelectedFolders = new Set();
const SEARCH_RESULT_PAGE_SIZE = 6;
let searchRequestId = 0;
let recommendationsRequestId = 0;
let activeSearchQuery = "";
let activeSearchStrategy = "";
let isLoadingMoreResults = false;
let hasMoreSearchResults = false;
let previousResultsScrollTop = 0;
let activeSearchMode = "agent";
let ignoredSearchFilters = [];

// --- 1. Security & Auth Guard ---

function checkAuthResponse(response) {
    if (response && (response.status === 401 || response.status === 403)) {
        const overlay = document.getElementById("unauthorized-overlay");
        if (overlay) {
            overlay.classList.remove("hidden");
            const heading = overlay.querySelector("h2");
            const msg = overlay.querySelector("p");
            if (response.status === 401) {
                if (heading) heading.textContent = "Session Required";
                if (msg) msg.textContent = "Open Compass from the app window or tray icon.";
            } else {
                if (heading) heading.textContent = "Access Restricted";
                if (msg) msg.textContent = "This action is restricted in current mode.";
            }
        }
        return false;
    }
    return true;
}

// --- 2. Format Helpers ---

function formatBytes(bytes) {
    if (!bytes || bytes === 0) return "0 B";
    const k = 1024;
    const sizes = ["B", "KB", "MB", "GB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + " " + sizes[i];
}

function formatRelativeTime(timestamp) {
    const fileTime = Number(timestamp);
    if (!Number.isFinite(fileTime) || fileTime <= 0) return "";
    const now = Math.floor(Date.now() / 1000);
    const diff = Math.max(0, now - fileTime);

    if (diff < 60) return "Just now";
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
    if (diff < 172800) return "Yesterday";
    
    const date = new Date(fileTime * 1000);
    return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function getFileBadge(fileType) {
    const ext = (fileType || "").toLowerCase();
    if (ext === ".pdf") {
        return `
            <div class="file-badge file-badge-pdf" title="PDF Document">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline></svg>
            </div>`;
    }
    if (ext === ".docx" || ext === ".doc") {
        return `
            <div class="file-badge file-badge-docx" title="Word Document">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line></svg>
            </div>`;
    }
    if ([".xlsx", ".xls", ".csv", ".ods"].includes(ext)) {
        return `<div class="file-badge file-badge-spreadsheet"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"></rect><path d="M3 9h18M9 21V9"></path></svg></div>`;
    }
    if ([".pptx", ".ppt", ".odp"].includes(ext)) {
        return `<div class="file-badge file-badge-presentation"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"></rect><path d="M8 16V8h4a3 3 0 0 1 0 6H8"></path></svg></div>`;
    }
    if ([".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp"].includes(ext)) {
        return `<div class="file-badge file-badge-image"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"></rect><circle cx="8.5" cy="8.5" r="1.5"></circle><path d="m21 15-5-5L5 21"></path></svg></div>`;
    }
    if ([".zip", ".7z", ".rar", ".tar", ".gz"].includes(ext)) {
        return `<div class="file-badge file-badge-archive"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 7V4a1 1 0 0 1 1-1h14a1 1 0 0 1 1 1v3M3 7h18v13a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z"></path><path d="M10 7v3h4V7m-4 3v3h4v-3"></path></svg></div>`;
    }
    if ([".py", ".js", ".ts", ".html", ".css", ".java", ".c", ".cpp", ".json", ".yaml", ".yml"].includes(ext)) {
        return `
            <div class="file-badge file-badge-code" title="Code Source">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="16 18 22 12 16 6"></polyline><polyline points="8 6 2 12 8 18"></polyline></svg>
            </div>`;
    }

    return `
        <div class="file-badge file-badge-text" title="Document">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline></svg>
        </div>`;
}

function createResultRow(result, index, strategy = "") {
    const row = document.createElement("div");
    row.className = "result-row";
    row.id = `file-result-${index}`;
    row.dataset.index = index;
    row.dataset.filepath = result.filepath || "";
    row.setAttribute("role", "option");
    row.setAttribute("aria-selected", "false");

    const badgeTemplate = document.createElement("template");
    badgeTemplate.innerHTML = getFileBadge(result.file_type);
    const badge = badgeTemplate.content.firstElementChild;
    if (badge) {
        badge.setAttribute("aria-hidden", "true");
        row.appendChild(badge);
    }

    const info = document.createElement("div");
    info.className = "file-info";

    const nameRow = document.createElement("div");
    nameRow.className = "file-name-row";
    const name = document.createElement("span");
    name.className = "file-name";
    name.textContent = result.filename || result.filepath || "Unnamed file";
    name.title = name.textContent;
    nameRow.appendChild(name);

    const metadata = document.createElement("div");
    metadata.className = "match-meta";
    if (strategy) {
        const strategyBadge = document.createElement("span");
        strategyBadge.className = `strategy-label strategy-${strategy}`;
        strategyBadge.textContent = strategy;
        metadata.appendChild(strategyBadge);
    }
    if (result.reranked) {
        const reranked = document.createElement("span");
        reranked.className = "reranked-label";
        reranked.textContent = "RERANKED";
        metadata.appendChild(reranked);
    }
    if (Number.isFinite(result.file_size)) {
        const size = document.createElement("span");
        size.className = "file-size";
        size.textContent = formatBytes(result.file_size);
        metadata.appendChild(size);
    }
    const fileType = result.file_type || "";
    if (fileType) {
        const type = document.createElement("span");
        type.className = "file-type";
        type.textContent = fileType.toUpperCase().replace(/^\./, "");
        metadata.appendChild(type);
    }
    const time = formatRelativeTime(result.modified_at);
    if (time) {
        const modified = document.createElement("span");
        modified.className = "file-time";
        modified.textContent = time;
        metadata.appendChild(modified);
    }
    if (metadata.childElementCount > 0) nameRow.appendChild(metadata);
    info.appendChild(nameRow);

    const path = document.createElement("div");
    path.className = "file-path";
    path.textContent = result.filepath || "";
    path.title = path.textContent;
    info.appendChild(path);

    if (Array.isArray(result.why) && result.why.length) {
        const why = document.createElement("div");
        why.className = "result-why";
        why.textContent = result.why[0];
        if (result.why.length > 1) {
            const more = document.createElement("details");
            more.className = "result-why-more";
            const summary = document.createElement("summary");
            summary.textContent = "Why this result";
            const reasons = document.createElement("ul");
            result.why.slice(1).forEach(reason => {
                const item = document.createElement("li");
                item.textContent = reason;
                reasons.appendChild(item);
            });
            more.append(summary, reasons);
            info.appendChild(more);
        }
        info.appendChild(why);
    }

    row.appendChild(info);
    row.addEventListener("click", () => {
        selectRow(index);
        if (row.dataset.filepath) logFileAccessAndLaunch(row.dataset.filepath);
    });
    return row;
    }

    function renderEmptyState(title, description) {
    const state = document.createElement("div");
    state.className = "empty-state";
    const heading = document.createElement("p");
    heading.className = "empty-text";
    heading.textContent = title;
    const details = document.createElement("p");
    details.className = "empty-subtext";
    details.textContent = description;
    state.append(heading, details);
    resultsList.replaceChildren(state);
}

// --- 3. System Info & Mode Management ---

async function checkSystemInfo() {
    try {
        const response = await fetch("/api/system/info");
        if (!checkAuthResponse(response)) return;
        if (response.ok) {
            const data = await response.json();
            currentAppMode = data.mode || "normal";
            if (currentAppMode === "demo") {
                document.title = "Compass (Demo) - Agentic Desktop Search";
                if (demoModeBanner) demoModeBanner.classList.remove("hidden");
                if (appBadgeText) appBadgeText.textContent = "Demo Mode";
                loadSuggestedQueries();
            } else {
                document.title = "Compass - Agentic Desktop Search";
                if (demoModeBanner) demoModeBanner.classList.add("hidden");
                if (demoTryThesePanel) demoTryThesePanel.classList.add("hidden");
                if (appBadgeText) appBadgeText.textContent = "Desktop Search";
            }
        }
    } catch (e) {
        console.error("Failed to load system info:", e);
    }
}

async function switchMode(targetMode) {
    try {
        const response = await fetch("/api/system/mode", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ mode: targetMode })
        });
        if (!checkAuthResponse(response)) return;
        if (response.ok) {
            // Process will restart, show brief transition feedback
            document.body.innerHTML = `
                <div style="height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;background:#090a0d;color:#f1f3f5;font-family:sans-serif;">
                    <div class="mini-spinner" style="width:32px;height:32px;border:3px solid rgba(59,130,246,0.2);border-top-color:#3b82f6;border-radius:50%;animation:spin 1s linear infinite;margin-bottom:16px;"></div>
                    <h2>Switching to ${targetMode} mode...</h2>
                    <p style="color:#94a3b8;font-size:13px;margin-top:6px;">Restarting Compass background shell.</p>
                </div>
            `;
            setTimeout(() => window.location.reload(), 2500);
        }
    } catch (e) {
        alert("Failed to switch mode: " + e.message);
    }
}

async function loadSuggestedQueries() {
    try {
        const response = await fetch("/api/demo/suggested-queries");
        if (!checkAuthResponse(response)) return;
        if (response.ok) {
            const data = await response.json();
            const queries = data.suggested_queries || [];
            if (queries.length > 0 && demoTryThesePanel && demoQueriesGrid) {
                demoQueriesGrid.innerHTML = "";
                queries.forEach(q => {
                    const card = document.createElement("div");
                    card.className = "demo-query-card";
                    card.innerHTML = `
                        <div class="query-card-top">
                            <span class="query-card-text">"${q.query}"</span>
                            <span class="strategy-tag ${q.strategy}">${q.strategy}</span>
                        </div>
                        <div class="query-card-desc">${q.description}</div>
                    `;
                    card.addEventListener("click", () => {
                        searchInput.value = q.query;
                        executeSearch();
                    });
                    demoQueriesGrid.appendChild(card);
                });
                if (!searchInput.value.trim()) {
                    demoTryThesePanel.classList.remove("hidden");
                }
            }
        }
    } catch (e) {
        console.error("Failed to load suggested queries:", e);
    }
}

async function loadSimulatedHistory() {
    try {
        btnSeedSimulatedHistory.disabled = true;
        btnSeedSimulatedHistory.textContent = "Loading...";
        const response = await fetch("/api/demo/simulate-history", { method: "POST" });
        if (!checkAuthResponse(response)) return;
        if (response.ok) {
            const data = await response.json();
            btnSeedSimulatedHistory.textContent = "Simulated History Loaded";
            setTimeout(() => {
                btnSeedSimulatedHistory.disabled = false;
                btnSeedSimulatedHistory.textContent = "Load Simulated History";
            }, 3000);
            if (!searchInput.value.trim()) {
                loadRecommendations();
            }
        }
    } catch (e) {
        alert("Failed to load simulated history: " + e.message);
        btnSeedSimulatedHistory.disabled = false;
        btnSeedSimulatedHistory.textContent = "Load Simulated History";
    }
}

// --- 4. Monitored Folders Management ---

async function loadHorizons() {
    try {
        const response = await fetch("/api/monitored");
        if (!checkAuthResponse(response)) return;
        if (response.ok) {
            const data = await response.json();
            const horizons = data.monitored || [];
            
            if (horizonCountBadge) {
                horizonCountBadge.textContent = horizons.length;
                horizonCountBadge.setAttribute(
                    "aria-label",
                    `${horizons.length} monitored ${horizons.length === 1 ? "folder" : "folders"}`
                );
            }
            
            horizonsListDiv.replaceChildren();
            horizons.forEach(h => {
                const item = document.createElement("div");
                item.className = "horizon-item";
                const isWatching = h.watching !== false;
                const label = h.label || h.path || "Folder";
                const details = document.createElement("div");
                details.className = "horizon-details";
                details.title = h.path || label;

                const folderIcon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
                folderIcon.setAttribute("class", "horizon-folder-icon");
                folderIcon.setAttribute("width", "15");
                folderIcon.setAttribute("height", "15");
                folderIcon.setAttribute("viewBox", "0 0 24 24");
                folderIcon.setAttribute("fill", "none");
                folderIcon.setAttribute("stroke", "currentColor");
                folderIcon.setAttribute("stroke-width", "1.8");
                folderIcon.setAttribute("stroke-linecap", "round");
                folderIcon.setAttribute("stroke-linejoin", "round");
                folderIcon.setAttribute("aria-hidden", "true");
                const folderPath = document.createElementNS("http://www.w3.org/2000/svg", "path");
                folderPath.setAttribute("d", "M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z");
                folderIcon.appendChild(folderPath);
                details.appendChild(folderIcon);

                const text = document.createElement("div");
                text.className = "horizon-text";
                const name = document.createElement("span");
                name.className = "horizon-name";
                name.textContent = label;
                name.title = label;
                text.appendChild(name);

                const metadata = document.createElement("div");
                metadata.className = "horizon-meta";
                const fileCount = document.createElement("span");
                fileCount.className = "horizon-files";
                const files = Number(h.file_count) || 0;
                fileCount.textContent = `${files} ${files === 1 ? "file" : "files"}`;
                metadata.appendChild(fileCount);
                const watcher = document.createElement("span");
                watcher.className = `watching-badge${isWatching ? " is-watching" : ""}`;
                watcher.title = isWatching ? "Folder is being monitored" : "Folder watcher is idle";
                watcher.setAttribute("role", "img");
                watcher.setAttribute("aria-label", isWatching ? "Watching" : "Idle");
                const watcherDot = document.createElement("span");
                watcherDot.className = "watching-dot";
                watcherDot.setAttribute("aria-hidden", "true");
                watcher.appendChild(watcherDot);
                const watcherLabel = document.createElement("span");
                watcherLabel.textContent = isWatching ? "Watching" : "Idle";
                watcher.appendChild(watcherLabel);
                metadata.appendChild(watcher);
                text.appendChild(metadata);
                details.appendChild(text);
                item.appendChild(details);

                const removeButton = document.createElement("button");
                removeButton.className = "horizon-del-btn";
                removeButton.type = "button";
                removeButton.title = `Remove ${label}`;
                removeButton.setAttribute("aria-label", `Remove monitored folder ${label}`);
                removeButton.textContent = "×";
                removeButton.addEventListener("click", (e) => {
                    e.stopPropagation();
                    openConfirmRemoveModal(h.path);
                });
                item.appendChild(removeButton);
                horizonsListDiv.appendChild(item);
            });

            // If in normal mode with 0 monitored folders, trigger first-run wizard
            if (horizons.length === 0) {
                if (emptyFoldersCta && !searchInput.value.trim()) {
                    emptyFoldersCta.classList.remove("hidden");
                }
                const hasSkipped = localStorage.getItem("compass_onboarding_skipped") === "true";
                if (currentAppMode === "normal" && !hasSkipped) {
                    showOnboardingWizard();
                }
            } else {
                if (emptyFoldersCta) emptyFoldersCta.classList.add("hidden");
            }
        }
    } catch (e) {
        console.error("Failed to load monitored folders:", e);
    }
}

async function pickAndAddFolder() {
    folderValidationError.classList.add("hidden");
    try {
        const pickRes = await fetch("/api/system/pick-folder", { method: "POST" });
        if (!checkAuthResponse(pickRes)) return;
        const pickData = await pickRes.json();
        const chosen = pickData.chosen_path;
        if (!chosen) return;

        const addRes = await fetch("/api/monitored", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ path: chosen })
        });
        if (!checkAuthResponse(addRes)) return;
        if (addRes.ok) {
            folderValidationError.classList.add("hidden");
            await loadHorizons();
            await pollIndexStatus();
        } else {
            const err = await addRes.json();
            folderValidationError.textContent = err.detail || "Invalid folder selection";
            folderValidationError.classList.remove("hidden");
        }
    } catch (e) {
        folderValidationError.textContent = e.message;
        folderValidationError.classList.remove("hidden");
    }
}

function openConfirmRemoveModal(path) {
    pendingRemovePath = path;
    if (confirmRemoveFolderPath) confirmRemoveFolderPath.textContent = path;
    if (confirmRemoveOverlay) confirmRemoveOverlay.classList.remove("hidden");
}

function closeConfirmRemoveModal() {
    pendingRemovePath = null;
    if (confirmRemoveOverlay) confirmRemoveOverlay.classList.add("hidden");
}

async function executeRemoveFolder() {
    if (!pendingRemovePath) return;
    const path = pendingRemovePath;
    closeConfirmRemoveModal();

    try {
        const response = await fetch(`/api/monitored?path=${encodeURIComponent(path)}`, {
            method: "DELETE"
        });
        if (!checkAuthResponse(response)) return;
        if (response.ok) {
            await loadHorizons();
            await pollIndexStatus();
            if (!searchInput.value.trim()) loadRecommendations();
        }
    } catch (e) {
        console.error("Failed to remove monitored folder:", e);
    }
}

// --- 5. Index Engine Status & Lifecycle ---

async function pollIndexStatus() {
    try {
        const response = await fetch("/api/index/status");
        if (!checkAuthResponse(response)) return;
        if (response.ok) {
            const data = await response.json();
            const state = data.state || "idle";
            const processed = data.processed || 0;
            const total = data.total_expected || 0;
            const isPaused = state === "paused";

            isIndexingActive = (state === "indexing" || state === "reconciling");

            // Update status pill
            if (indexStatusPill) {
                if (state === "idle") {
                    indexStatusPill.textContent = "Up to date";
                    indexStatusPill.style.background = "rgba(16, 185, 129, 0.1)";
                    indexStatusPill.style.color = "#34d399";
                    indexStatusPill.style.borderColor = "rgba(16, 185, 129, 0.25)";
                } else if (state === "indexing") {
                    indexStatusPill.textContent = "Indexing";
                    indexStatusPill.style.background = "rgba(59, 130, 246, 0.1)";
                    indexStatusPill.style.color = "#60a5fa";
                    indexStatusPill.style.borderColor = "rgba(59, 130, 246, 0.25)";
                } else if (state === "reconciling") {
                    indexStatusPill.textContent = "Reconciling";
                    indexStatusPill.style.background = "rgba(139, 92, 246, 0.1)";
                    indexStatusPill.style.color = "#c084fc";
                    indexStatusPill.style.borderColor = "rgba(139, 92, 246, 0.25)";
                } else if (state === "paused") {
                    indexStatusPill.textContent = "Paused";
                    indexStatusPill.style.background = "rgba(245, 158, 11, 0.1)";
                    indexStatusPill.style.color = "#fbbf24";
                    indexStatusPill.style.borderColor = "rgba(245, 158, 11, 0.25)";
                } else if (state === "error") {
                    indexStatusPill.textContent = "Error";
                    indexStatusPill.style.background = "rgba(244, 63, 94, 0.1)";
                    indexStatusPill.style.color = "#fda4af";
                    indexStatusPill.style.borderColor = "rgba(244, 63, 94, 0.25)";
                }
            }

            // Update Progress Bar
            if (indexProgressFill && indexProgressText) {
                if (isIndexingActive && total > 0) {
                    const pct = Math.min(100, Math.round((processed / total) * 100));
                    indexProgressFill.style.width = `${pct}%`;
                    indexProgressText.textContent = `${state === "reconciling" ? "Reconciling" : "Indexing"} ${processed} of ${total}`;
                } else if (isPaused) {
                    indexProgressText.textContent = "Indexing paused";
                } else {
                    indexProgressFill.style.width = "100%";
                    indexProgressText.textContent = "All folders up to date";
                }
            }

            // Update Pause/Resume button
            if (btnTogglePause) {
                btnTogglePause.textContent = isPaused ? "Resume" : "Pause";
                btnTogglePause.classList.toggle("hidden", !isIndexingActive && !isPaused);
            }

            const progressWrapper = indexProgressText && indexProgressText.closest(".index-progress-wrapper");
            if (progressWrapper) {
                progressWrapper.classList.toggle("is-active", isIndexingActive);
                progressWrapper.classList.toggle("is-paused", isPaused);
            }

            // Update Error Banner
            if (indexErrorText) {
                if (state === "error" && data.last_error) {
                    indexErrorText.textContent = data.last_error;
                    indexErrorText.classList.remove("hidden");
                } else {
                    indexErrorText.classList.add("hidden");
                }
            }

            // Update Incomplete Warning Banner in Search view
            if (indexBuildingBanner) {
                if (isIndexingActive) {
                    indexBuildingBanner.classList.remove("hidden");
                } else {
                    indexBuildingBanner.classList.add("hidden");
                }
            }

            // Update files count metric
            if (statFilesCount) {
                const totalFiles = (data.roots || []).reduce((acc, r) => acc + (r.file_count || 0), 0);
                statFilesCount.textContent = totalFiles;
            }

            // Update wizard progress if step 3 is visible
            if (onboardingOverlay && !onboardingOverlay.classList.contains("hidden") && !onboardingStep3.classList.contains("hidden")) {
                if (wizardProgressFill && wizardProgressLabel && wizardProgressNumbers) {
                    if (total > 0) {
                        const pct = Math.min(100, Math.round((processed / total) * 100));
                        wizardProgressFill.style.width = `${pct}%`;
                        wizardProgressLabel.textContent = isIndexingActive ? "Indexing files..." : "Initial index complete";
                        wizardProgressNumbers.textContent = `${processed} / ${total}`;
                        if (wizardCurrentFile && data.current_file) {
                            wizardCurrentFile.textContent = data.current_file;
                        }
                    }
                }
            }
        }
    } catch (e) {
        console.error("Index status poll error:", e);
    } finally {
        // Schedule next poll: 1.5s while indexing, 10s when idle
        clearTimeout(indexPollTimer);
        const nextInterval = isIndexingActive ? 1500 : 10000;
        indexPollTimer = setTimeout(pollIndexStatus, nextInterval);
    }
}

async function togglePauseResume() {
    try {
        const isPaused = btnTogglePause.textContent === "Resume";
        const endpoint = isPaused ? "/api/index/resume" : "/api/index/pause";
        const response = await fetch(endpoint, { method: "POST" });
        if (!checkAuthResponse(response)) return;
        await pollIndexStatus();
    } catch (e) {
        console.error("Error toggling pause/resume:", e);
    }
}

async function triggerRescan(force = false) {
    try {
        const response = await fetch("/api/index/rescan", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ force })
        });
        if (!checkAuthResponse(response)) return;
        await pollIndexStatus();
    } catch (e) {
        console.error("Error triggering rescan:", e);
    }
}

// --- 6. First-Run Onboarding Wizard ---

function showOnboardingWizard() {
    if (!onboardingOverlay) return;
    onboardingOverlay.classList.remove("hidden");
    onboardingStep1.classList.remove("hidden");
    onboardingStep2.classList.add("hidden");
    onboardingStep3.classList.add("hidden");
}

function hideOnboardingWizard(rememberSkip = true) {
    if (rememberSkip) {
        localStorage.setItem("compass_onboarding_skipped", "true");
    }
    if (onboardingOverlay) onboardingOverlay.classList.add("hidden");
}

async function proceedToWizardStep2() {
    onboardingStep1.classList.add("hidden");
    onboardingStep2.classList.remove("hidden");
    wizardKnownFoldersList.innerHTML = `<div style="color:#94a3b8;font-size:12px;padding:10px;">Detecting known folders...</div>`;

    try {
        const response = await fetch("/api/system/known-folders");
        if (!checkAuthResponse(response)) return;
        const data = await response.json();
        const folders = data.folders || {};

        wizardKnownFoldersList.innerHTML = "";
        wizardSelectedFolders.clear();

        for (const [name, path] of Object.entries(folders)) {
            const row = document.createElement("div");
            row.className = "folder-checkbox-row";
            row.innerHTML = `
                <label class="folder-checkbox-label">
                    <input type="checkbox" data-path="${path}" checked>
                    <span>${name}</span>
                </label>
                <span class="folder-estimate-badge" id="est-${name}">Calculating...</span>
            `;
            wizardKnownFoldersList.appendChild(row);
            wizardSelectedFolders.add(path);

            const chk = row.querySelector("input");
            chk.addEventListener("change", () => {
                if (chk.checked) wizardSelectedFolders.add(path);
                else wizardSelectedFolders.delete(path);
            });

            // Asynchronously fetch file estimate
            fetch("/api/monitored/estimate", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ path })
            }).then(r => r.json()).then(est => {
                const el = document.getElementById(`est-${name}`);
                if (el) {
                    el.textContent = `~${est.supported_files || 0} files${est.capped ? '+' : ''}`;
                }
            }).catch(() => {
                const el = document.getElementById(`est-${name}`);
                if (el) el.textContent = "";
            });
        }
    } catch (e) {
        wizardKnownFoldersList.innerHTML = `<div style="color:#fda4af;font-size:12px;">Could not detect known folders: ${e.message}</div>`;
    }
}

async function pickWizardCustomFolder() {
    wizardValidationError.classList.add("hidden");
    try {
        const pickRes = await fetch("/api/system/pick-folder", { method: "POST" });
        if (!checkAuthResponse(pickRes)) return;
        const pickData = await pickRes.json();
        const chosen = pickData.chosen_path;
        if (!chosen) return;

        // Estimate files
        const estRes = await fetch("/api/monitored/estimate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ path: chosen })
        });
        const est = await estRes.json();

        const row = document.createElement("div");
        row.className = "folder-checkbox-row";
        row.innerHTML = `
            <label class="folder-checkbox-label">
                <input type="checkbox" data-path="${chosen}" checked>
                <span>${chosen}</span>
            </label>
            <span class="folder-estimate-badge">~${est.supported_files || 0} files</span>
        `;
        wizardKnownFoldersList.appendChild(row);
        wizardSelectedFolders.add(chosen);

        const chk = row.querySelector("input");
        chk.addEventListener("change", () => {
            if (chk.checked) wizardSelectedFolders.add(chosen);
            else wizardSelectedFolders.delete(chosen);
        });
    } catch (e) {
        wizardValidationError.textContent = e.message;
        wizardValidationError.classList.remove("hidden");
    }
}

async function startWizardIndexing() {
    if (wizardSelectedFolders.size === 0) {
        wizardValidationError.textContent = "Please select at least one folder or click 'Skip for now'.";
        wizardValidationError.classList.remove("hidden");
        return;
    }

    onboardingStep2.classList.add("hidden");
    onboardingStep3.classList.remove("hidden");

    // Add all selected folders
    for (const path of wizardSelectedFolders) {
        try {
            await fetch("/api/monitored", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ path })
            });
        } catch (e) {
            console.error("Error adding folder during wizard:", e);
        }
    }

    await loadHorizons();
    await pollIndexStatus();
}

// --- 7. Search Execution & Ranking Feedback ---

function renderSearchPlan(data) {
    if (!searchPlanPanel) return;
    searchPlanChips.replaceChildren();
    searchTraceSteps.replaceChildren();
    const plan = data.plan || {};
    const filters = plan.filters || {};
    const interpretations = plan.interpretations || [];
    const chips = interpretations.map(text => ({
        text,
        key: text.startsWith("File type:") ? "type" : "date"
    })).filter(chip => !ignoredSearchFilters.includes(chip.key));

    chips.forEach(chip => {
        const wrapper = document.createElement("span");
        wrapper.className = "search-plan-chip";
        const label = document.createElement("span");
        label.textContent = chip.text;
        const remove = document.createElement("button");
        remove.type = "button";
        remove.textContent = "×";
        remove.setAttribute("aria-label", `Remove ${chip.text} filter`);
        remove.addEventListener("click", () => {
            ignoredSearchFilters = [...new Set([...ignoredSearchFilters, chip.key])];
            executeSearch();
        });
        wrapper.append(label, remove);
        searchPlanChips.appendChild(wrapper);
    });

    const notices = [...(plan.warnings || [])];
    if (data.relaxed_notice) notices.push(data.relaxed_notice);
    searchWarnings.textContent = notices.join(" ");
    searchWarnings.classList.toggle("hidden", notices.length === 0);
    searchPlanPanel.classList.toggle(
        "hidden",
        !chips.length && !notices.length && !(data.trace || []).length
    );

    (data.trace || []).forEach(step => {
        const item = document.createElement("li");
        const title = document.createElement("strong");
        title.textContent = `${step.tool}: ${step.decision}`;
        const detail = document.createElement("span");
        detail.textContent = ` — ${step.reason} (${Number(step.elapsed_ms || 0).toFixed(1)} ms, ${step.n_results || 0} results)`;
        item.append(title, detail);
        searchTraceSteps.appendChild(item);
    });
    if (data.trace?.length) {
        const total = document.createElement("li");
        total.textContent = `Total: ${Number(data.latency_ms || 0).toFixed(1)} ms`;
        searchTraceSteps.appendChild(total);
    }
}

async function executeSearch() {
    const requestId = ++searchRequestId;
    const query = searchInput.value.trim();
    activeSearchQuery = query;
    isLoadingMoreResults = false;
    hasMoreSearchResults = false;
    if (query) recommendationsRequestId++;

    if (!query) {
        searchInput.setAttribute("aria-expanded", "false");
        searchInput.removeAttribute("aria-activedescendant");
        routerFeedbackPanel.classList.add("hidden");
        searchPlanPanel?.classList.add("hidden");
        if (currentAppMode === "demo" && demoTryThesePanel) {
            demoTryThesePanel.classList.remove("hidden");
        }
        loadRecommendations();
        return;
    }

    if (demoTryThesePanel) demoTryThesePanel.classList.add("hidden");
    if (emptyFoldersCta) emptyFoldersCta.classList.add("hidden");

    try {
        const params = new URLSearchParams({
            query,
            limit: String(SEARCH_RESULT_PAGE_SIZE),
            mode: activeSearchMode
        });
        if (ignoredSearchFilters.length) params.set("ignore_filters", ignoredSearchFilters.join(","));
        const response = await fetch(`/api/search?${params.toString()}`);
        if (requestId !== searchRequestId || searchInput.value.trim() !== query) return;
        if (!checkAuthResponse(response)) return;
        if (!response.ok) {
            const failure = await response.json().catch(() => ({}));
            throw new Error(failure.detail || `Search failed (${response.status}). Please try again.`);
        }
        const data = await response.json();
        renderSearchPlan(data);
        const results = data.results || [];
        hasMoreSearchResults = results.length === SEARCH_RESULT_PAGE_SIZE;

        routerFeedbackPanel.classList.remove("hidden");
        resultsCountText.textContent = hasMoreSearchResults
            ? `Showing first ${results.length} results · scroll for more`
            : `${results.length} result${results.length === 1 ? "" : "s"}`;

        const strategy = data.strategy || data.strategy_chosen || "hybrid";
        activeSearchStrategy = strategy;
        routerStrategyBadge.textContent = strategy.toUpperCase();
        routerStrategyBadge.className = `strategy-badge strategy-${strategy}`;
        routerLatencyValue.textContent = `${(data.latency_ms || 0).toFixed(1)} ms`;

        resultsList.replaceChildren();
        resultsList.scrollTop = 0;
        previousResultsScrollTop = 0;
        currentRows = [];
        selectedRowIndex = -1;
        searchInput.setAttribute("aria-expanded", "true");
        searchInput.removeAttribute("aria-activedescendant");

        if (results.length === 0) {
            renderEmptyState(`No documents matching "${query}"`, "Check your spelling or try broader search terms.");
            return;
        }

        results.forEach((result, index) => {
            const row = createResultRow(result, index, strategy);
            resultsList.appendChild(row);
            currentRows.push(row);
        });
        selectRow(0);
    } catch (e) {
        if (requestId !== searchRequestId || searchInput.value.trim() !== query) return;
        console.error("Search request failed:", e);
        currentRows = [];
        selectedRowIndex = -1;
        hasMoreSearchResults = false;
        searchInput.setAttribute("aria-expanded", "false");
        renderEmptyState(
            "Search couldn't be completed",
            e.message || "Check that Compass is running, then try again."
        );
    }
}

// --- 8. Zero-Query Recommendations ---

async function loadRecommendations() {
    if (searchInput.value.trim()) return;
    const requestId = ++recommendationsRequestId;

    if (!suggestionsToggle || !suggestionsToggle.checked) {
        resultsList.replaceChildren();
        currentRows = [];
        selectedRowIndex = -1;
        searchInput.setAttribute("aria-expanded", "false");
        return;
    }

    try {
        const response = await fetch("/api/recommendations?limit=6");
        if (requestId !== recommendationsRequestId || searchInput.value.trim()) return;
        if (!checkAuthResponse(response)) return;
        if (!response.ok) {
            throw new Error(`Recommendations failed (${response.status}).`);
        }
        const data = await response.json();
        const recs = data.recommendations || [];

        resultsList.replaceChildren();
        currentRows = [];
        selectedRowIndex = -1;
        searchInput.setAttribute("aria-expanded", recs.length > 0 ? "true" : "false");

        if (recs.length === 0) {
            renderEmptyState("No suggestions yet", "Search for a file or add a monitored folder to get started.");
            return;
        }

        const resultGroup = document.createElement("div");
        resultGroup.className = "result-group";
        resultGroup.setAttribute("role", "group");
        resultGroup.setAttribute("aria-label", "Recent and suggested files");
        const sectionHeader = document.createElement("h2");
        sectionHeader.className = "result-section-heading";
        sectionHeader.textContent = "Recent and suggested files";
        resultGroup.appendChild(sectionHeader);

        recs.forEach((result, index) => {
            const row = createResultRow(result, index);
            resultGroup.appendChild(row);
            currentRows.push(row);
        });
        resultsList.appendChild(resultGroup);
        selectRow(0);
    } catch (e) {
        if (requestId !== recommendationsRequestId || searchInput.value.trim()) return;
        console.error("Failed to load recommendations:", e);
        searchInput.setAttribute("aria-expanded", "false");
        renderEmptyState("Suggestions couldn't be loaded", "Try again in a moment.");
    }
}

async function loadMoreSearchResults() {
    if (isLoadingMoreResults || !hasMoreSearchResults || !activeSearchQuery) return;

    const requestId = searchRequestId;
    const previousCount = currentRows.length;
    const nextLimit = previousCount + SEARCH_RESULT_PAGE_SIZE;
    isLoadingMoreResults = true;

    try {
        const params = new URLSearchParams({
            query: activeSearchQuery,
            limit: String(nextLimit),
            mode: activeSearchMode
        });
        if (ignoredSearchFilters.length) params.set("ignore_filters", ignoredSearchFilters.join(","));
        const response = await fetch(`/api/search?${params.toString()}`);
        if (requestId !== searchRequestId || searchInput.value.trim() !== activeSearchQuery) return;
        if (!checkAuthResponse(response)) return;
        if (!response.ok) throw new Error(`Search failed (${response.status}).`);

        const data = await response.json();
        renderSearchPlan(data);
        const results = data.results || [];
        hasMoreSearchResults = results.length === nextLimit;
        results.slice(previousCount).forEach((result, index) => {
            const row = createResultRow(result, previousCount + index, activeSearchStrategy);
            resultsList.appendChild(row);
            currentRows.push(row);
        });
        resultsCountText.textContent = hasMoreSearchResults
            ? `Showing ${results.length} results · scroll for more`
            : `${results.length} result${results.length === 1 ? "" : "s"}`;
    } catch (e) {
        if (requestId === searchRequestId) {
            console.error("Failed to load more search results:", e);
            resultsCountText.textContent = "Couldn't load more results. Scroll to retry.";
        }
    } finally {
        if (requestId === searchRequestId) isLoadingMoreResults = false;
    }
}

async function logFileAccessAndLaunch(filepath) {
    try {
        await fetch("/api/open", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ filepath })
        });
    } catch (e) {
        console.error("Launch error:", e);
    }
}

// --- 9. Keyboard Navigation ---

function selectRow(index) {
    if (index < 0 || index >= currentRows.length) return;
    currentRows.forEach((r, i) => {
        if (i === index) {
            r.classList.add("is-selected");
            r.setAttribute("aria-selected", "true");
            searchInput.setAttribute("aria-activedescendant", r.id);
            const behavior = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
            r.scrollIntoView({ block: "nearest", behavior });
        } else {
            r.classList.remove("is-selected");
            r.setAttribute("aria-selected", "false");
        }
    });
    selectedRowIndex = index;
}

resultsList.addEventListener("scroll", () => {
    const currentScrollTop = resultsList.scrollTop;
    const remainingScroll = resultsList.scrollHeight - resultsList.scrollTop - resultsList.clientHeight;
    const scrollingDown = currentScrollTop > previousResultsScrollTop;
    previousResultsScrollTop = currentScrollTop;
    if (scrollingDown && remainingScroll < 32) loadMoreSearchResults();
});

resultsList.addEventListener("wheel", (event) => {
    const remainingScroll = resultsList.scrollHeight - resultsList.scrollTop - resultsList.clientHeight;
    if (event.deltaY > 0 && remainingScroll <= Math.max(8, event.deltaY)) {
        event.preventDefault();
        loadMoreSearchResults();
    }
});

resultsList.addEventListener("touchmove", () => {
    const remainingScroll = resultsList.scrollHeight - resultsList.scrollTop - resultsList.clientHeight;
    if (remainingScroll < 24) loadMoreSearchResults();
}, { passive: true });

resultsList.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" && currentRows.length > 0) {
        event.preventDefault();
        selectRow(selectedRowIndex < currentRows.length - 1 ? selectedRowIndex + 1 : 0);
    } else if (event.key === "ArrowUp" && currentRows.length > 0) {
        event.preventDefault();
        selectRow(selectedRowIndex > 0 ? selectedRowIndex - 1 : currentRows.length - 1);
    } else if (event.key === "Enter" && selectedRowIndex >= 0 && selectedRowIndex < currentRows.length) {
        event.preventDefault();
        const path = currentRows[selectedRowIndex].dataset.filepath;
        if (path) logFileAccessAndLaunch(path);
    }
});

window.addEventListener("keydown", (e) => {
    const searchHasFocus = document.activeElement === searchInput;
    if (!searchHasFocus) return;

    if (currentRows.length > 0 && e.key === "ArrowDown") {
        e.preventDefault();
        const nextIndex = selectedRowIndex < currentRows.length - 1 ? selectedRowIndex + 1 : 0;
        selectRow(nextIndex);
    } else if (currentRows.length > 0 && e.key === "ArrowUp") {
        e.preventDefault();
        const prevIndex = selectedRowIndex > 0 ? selectedRowIndex - 1 : currentRows.length - 1;
        selectRow(prevIndex);
    } else if (currentRows.length > 0 && e.key === "Enter") {
        if (selectedRowIndex >= 0 && selectedRowIndex < currentRows.length) {
            e.preventDefault();
            const selectedRow = currentRows[selectedRowIndex];
            const path = selectedRow.dataset.filepath;
            if (path) logFileAccessAndLaunch(path);
        }
    } else if (e.key === "Escape") {
        if (searchHasFocus && searchInput.value) {
            e.preventDefault();
            searchInput.value = "";
            executeSearch();
        }
    }
});

// --- 10. Initialization & Listeners ---

let searchDebounceTimer;
if (searchModeSelect) {
    searchModeSelect.value = activeSearchMode;
    searchModeSelect.addEventListener("change", () => {
        activeSearchMode = searchModeSelect.value;
        ignoredSearchFilters = [];
        executeSearch();
    });
}
searchInput.addEventListener("input", () => {
    searchRequestId++;
    ignoredSearchFilters = [];
    hasMoreSearchResults = false;
    isLoadingMoreResults = false;
    clearTimeout(searchDebounceTimer);
    searchDebounceTimer = setTimeout(executeSearch, 200);
});

if (suggestionsToggle) {
    suggestionsToggle.addEventListener("change", () => {
        localStorage.setItem("compass_show_suggestions", suggestionsToggle.checked ? "true" : "false");
        if (!searchInput.value.trim()) loadRecommendations();
    });
}

// Sidebar Buttons
if (btnPickAddFolder) btnPickAddFolder.addEventListener("click", pickAndAddFolder);
if (btnScan) btnScan.addEventListener("click", () => triggerRescan(false));
if (btnScanForce) btnScanForce.addEventListener("click", () => triggerRescan(true));
if (btnTogglePause) btnTogglePause.addEventListener("click", togglePauseResume);
if (btnCtaAddFolder) btnCtaAddFolder.addEventListener("click", pickAndAddFolder);

// Demo Mode Banner Buttons
if (btnSeedSimulatedHistory) btnSeedSimulatedHistory.addEventListener("click", loadSimulatedHistory);
if (btnSwitchToNormal) btnSwitchToNormal.addEventListener("click", () => switchMode("normal"));

// Wizard Buttons
if (btnWizardNextToFolders) btnWizardNextToFolders.addEventListener("click", proceedToWizardStep2);
if (btnWizardSkip) btnWizardSkip.addEventListener("click", () => hideOnboardingWizard(true));
if (btnWizardSkip2) btnWizardSkip2.addEventListener("click", () => hideOnboardingWizard(true));
if (btnWizardTryDemo) btnWizardTryDemo.addEventListener("click", () => switchMode("demo"));
if (btnWizardPickCustom) btnWizardPickCustom.addEventListener("click", pickWizardCustomFolder);
if (btnWizardStartIndexing) btnWizardStartIndexing.addEventListener("click", startWizardIndexing);
if (btnWizardBackToStep1) btnWizardBackToStep1.addEventListener("click", () => {
    onboardingStep2.classList.add("hidden");
    onboardingStep1.classList.remove("hidden");
});
if (btnWizardFinishSearching) btnWizardFinishSearching.addEventListener("click", () => {
    hideOnboardingWizard(false);
    searchInput.focus();
});

// Confirm Modal Buttons
if (btnConfirmRemoveCancel) btnConfirmRemoveCancel.addEventListener("click", closeConfirmRemoveModal);
if (btnConfirmRemoveProceed) btnConfirmRemoveProceed.addEventListener("click", executeRemoveFolder);

// Page Load
window.addEventListener("DOMContentLoaded", async () => {
    await checkSystemInfo();
    await loadHorizons();
    await pollIndexStatus();

    const savedSuggestions = localStorage.getItem("compass_show_suggestions");
    if (suggestionsToggle) {
        suggestionsToggle.checked = savedSuggestions === "true";
    }

    if (!searchInput.value.trim()) {
        loadRecommendations();
    }
});
