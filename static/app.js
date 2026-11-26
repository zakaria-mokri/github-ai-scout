
/**
 * GitHub AI Scout v1.0
 *
 * Features:
 * - Repository quality scoring
 * - AI purpose compatibility scoring
 * - Purpose-aware alternatives
 * - Repository analysis
 * - Keyword watchlists
 * - GitHub discoveries
 * - Saved reports
 * - Ollama health monitoring
 */

// ============================================================
// 1. HELPERS
// ============================================================

const $ = (id) => document.getElementById(id);

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  }[char]));

const safeLink = (url) =>
  /^https:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/?$/.test(
    url || ""
  )
    ? url
    : "#";

const prettyDate = (value) =>
  value
    ? new Date(value).toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short"
      })
    : "Never";

const shortDate = (value) =>
  value
    ? new Date(value).toLocaleDateString(undefined, {
        dateStyle: "medium"
      })
    : "Unknown";

const comma = (value) =>
  Number(value ?? 0).toLocaleString();

function quality(score) {
  return score >= 78
    ? "good"
    : score >= 55
    ? "warn"
    : "";
}

function chip(label, cls = "") {
  return `<span class="chip ${cls}">${esc(label)}</span>`;
}

function list(items) {
  if (!Array.isArray(items) || !items.length) {
    return '<p class="summary-text">No evidence available.</p>';
  }

  return `
    <ul>
      ${items.map((item) => `<li>${esc(item)}</li>`).join("")}
    </ul>
  `;
}

function status(id, content, type = "warn") {
  $(id).innerHTML = content
    ? `<div class="alert ${type}">${esc(content)}</div>`
    : "";
}

// ============================================================
// 2. NOTIFICATIONS
// ============================================================

let toastTimer;

function toast(message) {
  const element = $("toast");

  element.textContent = message;
  element.classList.add("visible");

  clearTimeout(toastTimer);

  toastTimer = setTimeout(() => {
    element.classList.remove("visible");
  }, 3500);
}

// ============================================================
// 3. BACKEND API
// ============================================================

async function api(path, options = {}) {
  const response = await fetch("/api" + path, {
    headers: {
      "Content-Type": "application/json"
    },
    ...options
  });

  let body;

  try {
    body = await response.json();
  } catch {
    throw new Error("Unexpected response from server");
  }

  if (!response.ok) {
    throw new Error(
      typeof body.detail === "string"
        ? body.detail
        : `Request failed (${response.status})`
    );
  }

  return body;
}

// ============================================================
// 4. PAGE NAVIGATION
// ============================================================

function page(name) {
  document.querySelectorAll(".page").forEach((element) => {
    element.classList.toggle(
      "active",
      element.id === "page-" + name
    );
  });

  document.querySelectorAll("[data-page]").forEach((element) => {
    element.classList.toggle(
      "active",
      element.dataset.page === name
    );
  });

  const names = {
    analyze: "Analyze repository",
    watchlists: "Watchlists",
    discoveries: "Discoveries",
    monitor: "Monitoring",
    history: "Reports"
  };

  $("current-page-label").textContent = names[name] || name;

  if (name === "watchlists") {
    loadWatchlists();
  }

  if (name === "discoveries") {
    loadDiscoveries();
  }

  if (name === "history") {
    loadHistory();
  }
  if (name === "monitor") {
    loadMonitor();
  }

  window.scrollTo({
    top: 0,
    behavior: "smooth"
  });
}

document.querySelectorAll("[data-page]").forEach((button) => {
  button.addEventListener("click", () => {
    page(button.dataset.page);
  });
});

// ============================================================
// 5. SCORE VALIDATION
// ============================================================

function normalizeScore(value) {
  // Missing scores must remain missing, not become zero.

  if (
    value === null ||
    value === undefined ||
    value === "" ||
    typeof value === "boolean"
  ) {
    return null;
  }

  const number = Number(value);

  if (
    !Number.isInteger(number) ||
    number < 0 ||
    number > 100
  ) {
    return null;
  }

  return number;
}

function getScoreColor(score) {
  if (score === null) {
    return "#667788";
  }

  if (score >= 80) {
    return "#7cdbb5";
  }

  if (score >= 60) {
    return "#ffca82";
  }

  return "#f6a1a3";
}

// ============================================================
// 6. REUSABLE SCORE DISPLAY
// ============================================================

function scoreRing(score, label) {
  const valid = score !== null;
  const color = getScoreColor(score);

  return `
    <div style="
      display:flex;
      flex-direction:column;
      align-items:center;
      gap:10px;
      min-width:125px;
    ">

      <div
        class="score-ring"
        style="
          --score:${valid ? score : 0};
          --ring-color:${color};
        "
      >
        <div class="score-center">
          <strong>${valid ? score : "N/A"}</strong>
          <small>${valid ? "of 100" : "Not rated"}</small>
        </div>
      </div>

      <div style="
        text-align:center;
        font-size:12px;
        font-weight:600;
        color:#9aaaba;
      ">
        ${esc(label)}
      </div>

    </div>
  `;
}

// ============================================================
// 7. REPOSITORY REPORT
// ============================================================

function renderReport(report) {
  const repo = report.repo;
  const signals = report.signals || {};
  const review = report.review || {};

  const qualityScore = normalizeScore(
    report.quality_score ?? report.score
  );

  const purposeScore = normalizeScore(
    report.purpose_fit_score ??
    review.purpose_fit_score
  );

  const purpose = String(report.purpose ?? "").trim();

  const hasPurpose = Boolean(purpose);

  const simple = review.simple_explanation;
  const simpleAvailable = simple && typeof simple === "object" &&
    typeof simple.what_it_does === "string" && simple.what_it_does.trim();
  const simpleBenefits = Array.isArray(simple?.benefits) ? simple.benefits : [];
  const simpleRisks = Array.isArray(simple?.risks) ? simple.risks : [];

  const simpleHTML = simpleAvailable ? `
    <section class="report-panel simple-explanation" aria-labelledby="simple-explanation-title">
      <div class="simple-heading">
        <div>
          <span class="simple-kicker">THE BIG PICTURE, IN PLAIN ENGLISH</span>
          <h3 id="simple-explanation-title">✦ Explain it better</h3>
        </div>
        <span class="simple-tag">${review.simple_explanation_ai ? "AI simplified" : "Based on available info"}</span>
      </div>
      <div class="simple-main">
        <div class="simple-label">What does it actually do?</div>
        <p>${esc(simple.what_it_does)}</p>
      </div>
      ${simple.everyday_example ? `
        <div class="simple-analogy">
          <span class="simple-analogy-icon" aria-hidden="true">💡</span>
          <div>
            <div class="simple-label">Imagine it like this</div>
            <p>${esc(simple.everyday_example)}</p>
          </div>
        </div>` : ""}
      <div class="simple-columns">
        <div class="simple-column">
          <h4>✓ Why could it be useful?</h4>
          ${list(simpleBenefits)}
        </div>
        <div class="simple-column">
          <h4>⚠ What should you watch out for?</h4>
          ${list(simpleRisks)}
        </div>
      </div>
      ${simple.bottom_line ? `
        <div class="simple-bottom-line">
          <strong>In one sentence:</strong> ${esc(simple.bottom_line)}
        </div>` : ""}
      <p class="simple-caveat">A simple explanation based on available repository information—not proof that the software was tested or is safe.</p>
    </section>` : `
    <section class="report-panel simple-explanation" aria-labelledby="simple-explanation-title">
      <h3 id="simple-explanation-title">✦ Explain it better</h3>
      <p class="summary-text">This saved report was created before plain-language explanations were added. Run a new analysis to generate one.</p>
    </section>`;

  const alternatives = Array.isArray(report.alternatives)
    ? report.alternatives
    : [];

  // ----------------------------------------------------------
  // SCORE CARDS
  // ----------------------------------------------------------

  const qualityHTML = scoreRing(
    qualityScore,
    "Repository Quality"
  );

  const purposeHTML = hasPurpose
    ? scoreRing(
        purposeScore,
        "Purpose Compatibility"
      )
    : "";

  const scoresHTML = `
    <div style="
      display:flex;
      align-items:flex-start;
      justify-content:center;
      gap:20px;
      flex-wrap:wrap;
    ">
      ${qualityHTML}
      ${purposeHTML}
    </div>
  `;

  // ----------------------------------------------------------
  // ALTERNATIVES
  // ----------------------------------------------------------

  const alternativesTitle = hasPurpose
    ? "Purpose-matched alternatives to investigate"
    : "Similar alternatives to investigate";

  let alternativesHTML = "";

  if (alternatives.length) {
    alternativesHTML = alternatives.map((alternative) => `
      <div class="alt">

        <div>
          <a
            href="${esc(safeLink(alternative.url))}"
            target="_blank"
            rel="noopener noreferrer"
          >
            <strong>
              ${esc(alternative.name)} ↗
            </strong>
          </a>

          <p>
            ${esc(
              alternative.description ||
              "No description available."
            )}
          </p>

          <small>
            ${esc(alternative.language || "Various")}
            · ★ ${comma(alternative.stars)}
            · Last push ${shortDate(alternative.last_push)}
          </small>
        </div>

        <button
          class="secondary analyze-alt"
          data-url="${esc(safeLink(alternative.url))}"
        >
          Analyze
        </button>

      </div>
    `).join("");
  } else {
    alternativesHTML = `
      <p class="summary-text">
        No matching alternatives found.
        Try a more specific purpose or repository.
      </p>
    `;
  }

  // ----------------------------------------------------------
  // EVIDENCE BREAKDOWN
  // ----------------------------------------------------------

  const breakdown = Object.entries(
    signals.breakdown || {}
  ).map(([key, value]) => `
    <div class="signal">
      <span>
        ${esc(key.replaceAll("_", " "))}
      </span>
      <strong>${esc(value)}</strong>
    </div>
  `).join("");

  // ----------------------------------------------------------
  // AI / FALLBACK STATUS
  // ----------------------------------------------------------

  const aiStatus = report.ai_used
    ? chip("Ollama AI review", "good")
    : chip("Metadata-only fallback", "warn");

  const verdictStatus = review.verdict === "Avoid"
    ? "warn"
    : quality(qualityScore ?? 0);

  // ----------------------------------------------------------
  // RENDER REPORT
  // ----------------------------------------------------------

  $("report-output").innerHTML = `

    <div class="report">

      <!-- REPORT HEADER -->

      <div class="report-panel">

        <div
          class="report-header"
          style="
            display:flex;
            align-items:center;
            gap:25px;
            flex-wrap:wrap;
          "
        >

          ${scoresHTML}

          <div
            class="report-title"
            style="flex:1;min-width:220px"
          >

            <h2>${esc(repo.full_name)}</h2>

            <p>
              ${esc(
                repo.description ||
                "No repository description"
              )}
            </p>

            <div class="report-metrics">

              ${chip(
                review.verdict || "Not evaluated",
                verdictStatus
              )}

              ${chip(
                "★ " + comma(repo.stars) + " stars"
              )}

              ${chip(
                repo.language || "Unknown language"
              )}

              ${aiStatus}

              ${
                hasPurpose && purposeScore !== null
                  ? chip(
                      "Purpose fit " +
                      purposeScore +
                      "/100",
                      quality(purposeScore)
                    )
                  : ""
              }

            </div>

            <p>
              <a
                href="${esc(safeLink(repo.url))}"
                target="_blank"
                rel="noopener noreferrer"
              >
                View on GitHub ↗
              </a>
            </p>

          </div>
        </div>
      </div>

      <!-- AI ERROR -->

      ${
        report.ai_error
          ? `
            <div class="alert">
              ${esc(report.ai_error)}
            </div>
          `
          : ""
      }

      <!-- SUMMARY -->

      <div class="report-panel">

        <h3>◈ Summary</h3>

        <div class="summary-text">
          ${esc(review.summary)}
        </div>

        <p class="summary-text">
          <strong>Recommendation:</strong>
          ${esc(review.recommendation)}
        </p>

        ${
          hasPurpose
            ? `
              <p class="summary-text">
                <strong>Your purpose:</strong>
                ${esc(purpose)}
              </p>
            `
            : ""
        }

        ${
          review.fit_for_purpose
            ? `
              <p class="summary-text">
                <strong>Fit to your purpose:</strong>
                ${esc(review.fit_for_purpose)}
              </p>
            `
            : ""
        }

        ${
          hasPurpose && purposeScore === null
            ? `
              <p class="summary-text">
                <strong>Purpose Compatibility:</strong>
                Not rated. The AI did not return a valid
                compatibility score.
              </p>
            `
            : ""
        }

      </div>

      <!-- FRIENDLY EXPLANATION FOR NON-TECHNICAL READERS -->

      ${simpleHTML}

      <!-- ANALYSIS GRID -->

      <div class="report-grid">

        <!-- STRENGTHS -->

        <div class="report-panel">

          <h3 style="color:var(--accent)">
            ✓ Strengths
          </h3>

          ${list(review.pros)}

        </div>

        <!-- WEAKNESSES -->

        <div class="report-panel">

          <h3 style="color:var(--amber)">
            ⚑ Weaknesses
          </h3>

          ${list(review.cons)}

        </div>

        <!-- SCORING EVIDENCE -->

        <div class="report-panel full-span">

          <h3>
            ◈ Evidence and scoring signals
          </h3>

          <div class="signal-grid">
            ${breakdown}
          </div>

          <p class="summary-text">

            Last push:
            ${shortDate(repo.pushed_at)}

            · Tests detected:
            ${signals.has_tests ? "Yes" : "No"}

            · CI detected:
            ${signals.has_ci ? "Yes" : "No"}

            · License:
            ${esc(signals.license || "Unknown")}

            · Release found:
            ${signals.has_release ? "Yes" : "No"}

            ${
              signals.tree_truncated
                ? " · File scan was truncated"
                : ""
            }

          </p>

          <p class="summary-text">
            Repository Quality measures observable GitHub
            signals. It does not prove code correctness
            or security.
          </p>

        </div>

        <!-- RISKS -->

        <div class="report-panel full-span">

          <h3>
            ⚠ Risks and uncertainty
          </h3>

          ${list(review.risks)}

        </div>

        <!-- ALTERNATIVES -->

        <div class="report-panel full-span">

          <div class="card-title">

            <strong>
              ↗ ${alternativesTitle}
            </strong>

            <span class="tag">
              Search-based matches
            </span>

          </div>

          <div class="alt-list">
            ${alternativesHTML}
          </div>

          ${
            report.alternatives_error
              ? `
                <p class="summary-text">
                  ${esc(report.alternatives_error)}
                </p>
              `
              : ""
          }

          <p class="summary-text">
            Alternatives are GitHub search candidates,
            not verified functional replacements.
            Compare their actual features before switching.
          </p>

        </div>

      </div>

      <!-- DISCLAIMER -->

      <div class="notice">
        ${esc(
          report.disclaimer ||
          "This automated review is not a security audit."
        )}
      </div>

    </div>
  `;

  // ----------------------------------------------------------
  // ENABLE ALTERNATIVE ANALYSIS BUTTONS
  // ----------------------------------------------------------

  document.querySelectorAll(".analyze-alt").forEach(
    (button) => {
      button.addEventListener("click", () => {
        analyzeOther(button.dataset.url);
      });
    }
  );
}

// ============================================================
// 8. ANALYZE AN ALTERNATIVE
// ============================================================

function analyzeOther(url) {
  $("repo-url").value = url;

  page("analyze");

  $("analysis-form").requestSubmit();
}

// ============================================================
// 9. SUBMIT REPOSITORY FOR ANALYSIS
// ============================================================

$("analysis-form").addEventListener(
  "submit",
  async (event) => {
    event.preventDefault();

    const button = $("analyze-button");

    button.disabled = true;

    button.innerHTML = `
      <span class="loader"></span>
      Analyzing…
    `;

    status(
      "analysis-message",
      "Fetching GitHub evidence and requesting Ollama. " +
      "Local models may take a minute.",
      "ok"
    );

    try {
      const data = await api("/analyze", {
        method: "POST",
        body: JSON.stringify({
          url: $("repo-url").value.trim(),
          purpose: $("purpose").value.trim()
        })
      });

      renderReport(data);

      status("analysis-message", "");

      toast(
        data.ai_used
          ? "AI evaluation complete."
          : "Metadata evaluation complete."
      );

    } catch (error) {
      status(
        "analysis-message",
        error.message,
        "error"
      );

    } finally {
      button.disabled = false;

      button.innerHTML = `
        Analyze repository <span>↗</span>
      `;
    }
  }
);

// ============================================================
// 10. WATCHLIST CARDS
// ============================================================

function watchCard(watchlist) {
  const frequency =
    watchlist.interval_minutes >= 1440
      ? "day"
      : watchlist.interval_minutes >= 60
      ? (
          watchlist.interval_minutes / 60
        ) + " hour(s)"
      : watchlist.interval_minutes + " minutes";

  return `
    <div class="item">

      <div class="item-top">

        <div>

          <h3>
            ◎ ${watchlist.keywords.map(esc).join(" · ")}
          </h3>

          <p>
            Every ${frequency}
            · Last checked:
            ${prettyDate(watchlist.last_checked_at)}
          </p>

          <div class="badges">

            ${watchlist.keywords.map(
              (keyword) => chip(keyword)
            ).join("")}

            ${chip(
              watchlist.last_error
                ? "Last scan failed"
                : "Scheduled",
              watchlist.last_error
                ? "warn"
                : "good"
            )}

          </div>
        </div>

        <div class="item-actions">

          <button
            class="secondary scan-now"
            data-id="${watchlist.id}"
          >
            ↻ Scan now
          </button>

          <button
            class="tertiary remove-watch"
            data-id="${watchlist.id}"
          >
            Delete
          </button>

        </div>
      </div>

      ${
        watchlist.last_error
          ? `
            <div class="alert">
              ${esc(watchlist.last_error)}
            </div>
          `
          : ""
      }

    </div>
  `;
}

// ============================================================
// 11. LOAD WATCHLISTS
// ============================================================

async function loadWatchlists() {
  try {
    const data = await api("/watchlists");

    $("watchlist-items").innerHTML = data.length
      ? data.map(watchCard).join("")
      : `
        <div class="empty-state compact">
          No watchlists yet. Create one above.
        </div>
      `;

    document.querySelectorAll(".scan-now").forEach(
      (button) => {
        button.addEventListener("click", async () => {
          button.disabled = true;

          button.textContent = "Scanning…";

          try {
            const result = await api(
              `/watchlists/${button.dataset.id}/scan`,
              {
                method: "POST"
              }
            );

            toast(
              `Scan finished: ${result.new} new repositories`
            );

            await loadWatchlists();

          } catch (error) {
            status(
              "watch-message",
              error.message,
              "error"
            );

            button.disabled = false;

            button.textContent = "↻ Scan now";
          }
        });
      }
    );

    document.querySelectorAll(".remove-watch").forEach(
      (button) => {
        button.addEventListener("click", async () => {
          if (
            !confirm(
              "Delete this watchlist and its discoveries?"
            )
          ) {
            return;
          }

          try {
            await api(
              `/watchlists/${button.dataset.id}`,
              {
                method: "DELETE"
              }
            );

            toast("Watchlist deleted");

            loadWatchlists();

          } catch (error) {
            toast(error.message);
          }
        });
      }
    );

  } catch (error) {
    status(
      "watch-message",
      error.message,
      "error"
    );
  }
}

// ============================================================
// 12. CREATE WATCHLIST
// ============================================================

$("watch-form").addEventListener(
  "submit",
  async (event) => {
    event.preventDefault();

    const keywords = $("watch-words")
      .value
      .split(",")
      .map((word) => word.trim())
      .filter(Boolean);

    try {
      await api("/watchlists", {
        method: "POST",
        body: JSON.stringify({
          keywords,
          interval_minutes: Number(
            $("watch-frequency").value
          )
        })
      });

      $("watch-words").value = "";

      toast("Watchlist added successfully.");

      loadWatchlists();

    } catch (error) {
      status(
        "watch-message",
        error.message,
        "error"
      );
    }
  }
);

$("refresh-watchlists").addEventListener(
  "click",
  loadWatchlists
);

// ============================================================
// 13. GITHUB DISCOVERIES
// ============================================================

async function loadDiscoveries() {
  try {
    const data = await api("/discoveries");

    $("discovery-items").innerHTML = data.length
      ? data.map((discovery) => `

          <div class="item">

            <div class="item-top">

              <div>

                <h3>
                  <a
                    target="_blank"
                    rel="noopener noreferrer"
                    href="${esc(safeLink(discovery.repo_url))}"
                  >
                    ${esc(discovery.repo_full_name)} ↗
                  </a>
                </h3>

                <p>
                  ${esc(
                    discovery.description ||
                    "No description available."
                  )}
                </p>

                <div class="badges">

                  ${chip(
                    "Match " +
                    discovery.match_score +
                    "/100",
                    quality(discovery.match_score)
                  )}

                  ${chip(
                    "★ " + comma(discovery.stars)
                  )}

                  ${chip(
                    discovery.language ||
                    "Unspecified"
                  )}

                  ${chip(
                    "Created " +
                    shortDate(discovery.repo_created_at)
                  )}

                </div>

                <p style="margin-top:9px">
                  ${esc(discovery.match_reason)}
                </p>

              </div>

              <button
                class="secondary open-discovery"
                data-url="${esc(safeLink(discovery.repo_url))}"
              >
                Analyze
              </button>

            </div>

          </div>

        `).join("")
      : `
          <div class="empty-state compact">
            No discoveries yet.
            Go to Watchlists and run a scan.
          </div>
        `;

    document.querySelectorAll(".open-discovery").forEach(
      (button) => {
        button.addEventListener("click", () => {
          analyzeOther(button.dataset.url);
        });
      }
    );

  } catch (error) {
    toast(error.message);
  }
}

$("refresh-discoveries").addEventListener(
  "click",
  loadDiscoveries
);

// ============================================================
// 14. SAVED ANALYSIS HISTORY
// ============================================================

async function loadHistory() {
  try {
    const data = await api("/history");

    $("history-items").innerHTML = data.length
      ? data.map((item) => {
          const report = item.report;

          const qualityScore = normalizeScore(
            report.quality_score ?? report.score
          );

          const fitScore = normalizeScore(
            report.purpose_fit_score ??
            report.review?.purpose_fit_score
          );

          const hasPurpose = Boolean(
            report.purpose?.trim()
          );

          return `
            <div class="item">

              <div class="item-top">

                <div>

                  <h3>
                    ${esc(item.repo_full_name)}
                  </h3>

                  <p>
                    Evaluated ${prettyDate(item.created_at)}
                  </p>

                  <div class="badges">

                    ${chip(
                      "Quality " +
                      (qualityScore ?? "N/A") +
                      "/100",
                      quality(qualityScore ?? 0)
                    )}

                    ${
                      hasPurpose
                        ? chip(
                            "Purpose fit " +
                            (
                              fitScore === null
                                ? "N/A"
                                : fitScore + "/100"
                            ),
                            fitScore === null
                              ? ""
                              : quality(fitScore)
                          )
                        : ""
                    }

                    ${chip(
                      report.review?.verdict ||
                      "Not evaluated"
                    )}

                    ${chip(
                      report.ai_used
                        ? "AI"
                        : "Baseline"
                    )}

                  </div>
                </div>

                <button
                  class="secondary view-report"
                  data-id="${item.id}"
                >
                  Open report
                </button>

              </div>
            </div>
          `;
        }).join("")
      : `
          <div class="empty-state compact">
            No reports yet.
            Analyze a repository to save one.
          </div>
        `;

    // Compare any two stored reports without making new AI requests.
    const compareUI = $("compare-ui");
    compareUI.hidden = data.length < 2;
    if (data.length >= 2) {
      const options = data.map((item) =>
        `<option value="${Number(item.id)}">${esc(item.repo_full_name)} · ${esc(prettyDate(item.created_at))}</option>`
      ).join("");
      $("compare-left").innerHTML = options;
      $("compare-right").innerHTML = options;
      $("compare-right").selectedIndex = 1;
      $("compare-output").innerHTML = "";
      $("compare-button").onclick = () => {
        const left = data.find(x => String(x.id) === $("compare-left").value);
        const right = data.find(x => String(x.id) === $("compare-right").value);
        if (!left || !right) return;
        if (left.id === right.id) {
          $("compare-output").textContent = "Select two different reports.";
          return;
        }
        function side(item) {
          const r = item.report || {};
          const q = normalizeScore(r.quality_score ?? r.score);
          const f = normalizeScore(r.purpose_fit_score ?? r.review?.purpose_fit_score);
          return `<div class="compare-card">
            <h3>${esc(item.repo_full_name)}</h3>
            <p><strong>Quality:</strong> ${q ?? "N/A"}/100</p>
            <p><strong>Purpose fit:</strong> ${f === null ? "Not rated" : f + "/100"}</p>
            <p><strong>Verdict:</strong> ${esc(r.review?.verdict || "Unknown")}</p>
            <p><strong>Purpose:</strong> ${esc(r.purpose || "None specified")}</p>
            <p>${esc((r.review?.recommendation || "No recommendation").slice(0, 350))}</p>
          </div>`;
        }
        $("compare-output").innerHTML = `<div class="compare-grid">${side(left)}${side(right)}</div>`;
      };
    }

    document.querySelectorAll(".view-report").forEach(
      (button) => {
        button.addEventListener("click", () => {
          const item = data.find(
            (entry) =>
              String(entry.id) === button.dataset.id
          );

          if (!item) {
            return;
          }

          page("analyze");

          renderReport(item.report);

          $("repo-url").value =
            item.report.repo.url;

          if (item.report.purpose !== undefined) {
            $("purpose").value = item.report.purpose;
          }

          status(
            "analysis-message",
            "Showing a saved report from " +
            prettyDate(item.created_at),
            "ok"
          );
        });
      }
    );

  } catch (error) {
    toast(error.message);
  }
}

$("refresh-history").addEventListener(
  "click",
  loadHistory
);

// ============================================================
// 15. BACKGROUND MONITORING DASHBOARD
// ============================================================

async function loadMonitor() {
  try {
    const data = await api("/monitor/status");
    const stats = data.summary.stats;
    const cards = [
      ["Enabled watchlists", stats.watchlists],
      ["Discovered repositories", stats.discoveries],
      ["Discovered in 24h", stats.discoveries_24h],
      ["Failing watchlists", stats.failing],
      ["Alerts queued", stats.pending_alerts],
      ["Alerts sent", stats.sent_alerts]
    ];
    $("monitor-stats").innerHTML = cards.map(([label, value]) => `
      <div class="monitor-stat"><span>${esc(label)}</span>
      <strong>${comma(value)}</strong></div>
    `).join("");

    $("monitor-watchlists").innerHTML = data.watchlists.length
      ? data.watchlists.map(w => {
          const state = w.running ? "Scanning now" :
            w.last_error ? "Retry pending" :
            w.last_scan_partial ? "Partial results" : "Healthy";
          const stateClass = w.last_error ? "monitor-error" :
            w.last_scan_partial ? "monitor-issue" : "";
          return `<div class="item monitor-health">
            <div>
              <h3>${esc(w.keywords.join(" · "))}</h3>
              <p class="${stateClass}">${esc(state)} · ${esc(w.interval_minutes)} min interval</p>
              <p>Last successful scan: ${esc(prettyDate(w.last_success_at))}</p>
              <p>Next eligible scan: ${w.running ? "Running now" : w.next_due_at ? esc(prettyDate(w.next_due_at)) : "As soon as possible"}</p>
              <p>Last results: ${comma(w.last_scan_new)} new · ${comma(w.last_scan_candidates)} candidates</p>
              ${w.last_scan_partial ? '<p class="monitor-issue">Coverage incomplete: GitHub search limits or downtime.</p>' : ''}
              ${w.last_error ? `<p class="monitor-error">${esc(w.last_error)}</p>` : ''}
            </div>
            <div class="badges">${chip(state, w.last_error ? "warn" : w.last_scan_partial ? "warn" : "good")}
              ${chip("Failures: " + w.failure_count)}</div>
          </div>`;
        }).join("")
      : '<div class="empty-state compact">No watchlists configured.</div>';

    $("monitor-events").innerHTML = data.summary.events.length
      ? data.summary.events.map(e => `<div class="item monitor-health">
        <div><h3>${esc(e.status)} · Watchlist ${Number(e.watchlist_id)}</h3>
        <p>${esc(prettyDate(e.created_at))} · ${comma(e.new_count)} new / ${comma(e.candidates_count)} candidates</p>
        ${e.note ? `<p class="monitor-issue">${esc(e.note)}</p>` : ''}
        </div>${chip(e.status, e.status === "failed" || e.status === "partial" ? "warn" : "good")}</div>`).join("")
      : '<div class="empty-state compact">No recorded scan events yet.</div>';
  } catch (error) {
    $("monitor-stats").innerHTML = `<div class="alert error">${esc(error.message)}</div>`;
  }
}

async function loadGitHubQuota() {
  $("monitor-quota").textContent = "Checking GitHub quota…";
  try {
    const data = await api("/github/rate-limit");
    const quota = [
      ["Core API", data.core],
      ["Repository search", data.search],
      ["Code search", data.code_search]
    ];
    $("monitor-quota").innerHTML = quota.map(([title, q]) =>
      `<p class="summary-text"><strong>${esc(title)}:</strong> ${q ?
        `${comma(q.remaining)} / ${comma(q.limit)} remaining · Resets ${esc(prettyDate(new Date(q.reset * 1000)))}`
        : "Not available"}</p>`).join("") +
      '<p class="monitor-muted">GitHub may also apply secondary search limits.</p>';
  } catch (error) {
    $("monitor-quota").innerHTML = `<div class="alert error">${esc(error.message)}</div>`;
  }
}

$("refresh-monitor").addEventListener("click", loadMonitor);
$("refresh-quota").addEventListener("click", loadGitHubQuota);

// ============================================================
// 15. OLLAMA AND GITHUB HEALTH STATUS
// ============================================================

async function loadHealth() {
  try {
    const data = await api("/health");

    const ollamaStatus = $("ollama-status");

    if (data.ollama_reachable && data.model_installed) {
      ollamaStatus.textContent = "● Ollama ready";
    } else if (data.ollama_reachable) {
      ollamaStatus.textContent = "◐ Model missing";
    } else {
      ollamaStatus.textContent = "○ Ollama offline";
    }

    ollamaStatus.classList.toggle(
      "ok",
      data.ollama_reachable && data.model_installed
    );

    ollamaStatus.classList.toggle(
      "warn",
      !data.model_installed
    );

    const githubStatus = $("github-status");

    githubStatus.textContent = data.github_token_set
      ? "● GitHub token set"
      : "○ GitHub public API";

    githubStatus.classList.toggle(
      "ok",
      data.github_token_set
    );

  } catch {
    $("ollama-status").textContent =
      "App connection failed";
  }
}

// ============================================================
// 16. INITIALIZE DASHBOARD
// ============================================================

loadHealth();
