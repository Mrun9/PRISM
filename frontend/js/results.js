// PRISM Agent Workspace Results Components

import { esc, human, date, short, safeUrl, sourceLink, icon, illustration, empty, notice } from './ui.js';
import { graphMarkup } from './graph.js';

export const tabs = ['Overview', 'Assumptions', 'Evidence', 'Risk Chain', 'Test Plans'];

export function related(report, aid) {
  return report.failure_trajectories.filter((t) => t.trigger_assumption_id === aid);
}

const severityLevel = (t) => (t.severity >= 0.75 ? 'High' : t.severity >= 0.4 ? 'Medium' : 'Lower');

const severityPill = (t) => {
  const level = severityLevel(t);
  const cls = level.toLowerCase();
  return `<span class="severity-chip chip-${cls}"><span>${level}</span>${icon('chevronRight', 12)}</span>`;
};

export function evidenceItems(analysis) {
  const r = analysis.report;
  const t = analysis.trace || {};
  const pool = t.pool_sources || [];
  const web = t.web_sources || [];
  const passages = t.selected_passages || [];

  const all = new Map([...r.evidence_gathered, ...pool].map((e) => [e.id, { ...e }]));

  web.forEach((w) => {
    if (!all.has(w.evidence_id)) {
      all.set(w.evidence_id, {
        id: w.evidence_id,
        title_or_context: w.title,
        content: w.excerpt,
        source_reference: w.url,
        source_type: 'WEB_RESEARCH',
        harvested_at: w.fetched_at,
      });
    }
  });

  passages.forEach((p) => {
    if (!all.has(p.passage_id)) {
      all.set(p.passage_id, {
        id: p.passage_id,
        title_or_context: p.title,
        content: p.exact_text,
        source_reference: p.source_url,
        source_type: 'CATALOG_PASSAGE',
        harvested_at: p.fetched_at,
      });
    }
  });

  const enriched = [...all.values()].map((e) => {
    const w = web.find((item) => item.evidence_id === e.id);
    const p = passages.find((item) => item.passage_id === e.id);
    const origin = w
      ? 'web'
      : pool.some((item) => item.id === e.id) || e.id.startsWith('catalog_')
      ? 'datasets'
      : e.source_type === 'WEB_RESEARCH'
      ? 'web'
      : 'recorded';

    const relations = r.failure_trajectories.filter(
      (traj) =>
        (traj.supporting_evidence_ids || []).includes(e.id) ||
        traj.steps.some((s) => (s.supporting_passage_ids || []).includes(e.id))
    );

    // Direction alignment badge (Supports, Context, Contradicts)
    const direction =
      e.direction === 'SUPPORTS_VULNERABILITY' || e.direction === 'supports'
        ? 'Supports'
        : e.direction === 'CONTRADICTS_VULNERABILITY'
        ? 'Contradicts'
        : 'Context';

    return {
      ...e,
      origin,
      web: w,
      passage: p,
      relations,
      directionBadge: direction,
      sourceVerified: e.verified === true || (t.verified_evidence_ids || []).includes(e.id),
    };
  });

  // Passage selection can retain several excerpts from the same page under different IDs.
  // Present one source card and preserve every linked trajectory instead of repeating it.
  const unique = new Map();
  enriched.forEach((e) => {
    const url = safeUrl(e.source_reference);
    const key = url ? `url:${url}` : `id:${e.id}`;
    const existing = unique.get(key);
    if (!existing) {
      unique.set(key, e);
      return;
    }
    const relations = new Map(
      [...(existing.relations || []), ...(e.relations || [])].map((relation) => [
        relation.id,
        relation,
      ])
    );
    unique.set(key, {
      ...existing,
      relations: [...relations.values()],
      sourceVerified: existing.sourceVerified || e.sourceVerified,
    });
  });
  return [...unique.values()];
}

function evidenceRow(e, index, standalone = false) {
  const isWeb = e.origin === 'web';
  const iconSvg = isWeb ? icon('globe', 18) : icon('database', 18);
  const badgeCls = e.directionBadge === 'Supports' ? 'badge-supports' : e.directionBadge === 'Contradicts' ? 'badge-contradicts' : 'badge-context';

  // Subtitle metadata
  let metaText = '';
  if (isWeb) {
    let hostname = '';
    try {
      hostname = new URL(e.source_reference).hostname.replace(/^www\./, '');
    } catch {
      hostname = 'Web source';
    }
    metaText = `${hostname} · ${e.web?.fetched_at ? new Date(e.web.fetched_at).toLocaleDateString(undefined, { month: 'short', year: 'numeric' }) : 'Verified'}`;
  } else {
    metaText = e.domain ? `${human(e.domain)} · ${human(e.source_type)}` : `Dataset Pool · ${e.sourceVerified ? 'Verified' : 'Catalog lead'}`;
  }

  return `
  <details class="evidence-card" id="evidence-${esc(e.id)}">
    <summary class="evidence-summary-row">
      <div class="evidence-icon-col">${iconSvg}</div>
      <div class="evidence-main-col">
        <h4 class="evidence-title">${esc(e.title_or_context || 'Recorded Evidence')}</h4>
        <p class="evidence-meta-line">${esc(metaText)}</p>
      </div>
      <div class="evidence-right-col">
        <span class="evidence-status-pill ${badgeCls}">${esc(e.directionBadge)}</span>
        ${
          safeUrl(e.source_reference)
            ? `<a class="evidence-link-btn" href="${esc(safeUrl(e.source_reference))}" target="_blank" rel="noopener noreferrer" title="Open source">${icon('external', 15)}</a>`
            : `<span class="evidence-no-link">${icon('info', 15)}</span>`
        }
      </div>
    </summary>
    <div class="evidence-expanded-body">
      <blockquote class="evidence-quote">${esc(e.content)}</blockquote>
      <div class="evidence-meta-details">
        <div><dt>Source reference</dt><dd>${sourceLink(e.source_reference)}</dd></div>
        <div><dt>Verification</dt><dd>${e.sourceVerified ? '<span class="text-green">✓ Source verified</span>' : '<span class="text-muted">Unverified analog</span>'}</dd></div>
        <div><dt>Retrieved</dt><dd>${esc(date(e.web?.fetched_at || e.harvested_at))}</dd></div>
        ${e.web?.query ? `<div><dt>Query</dt><dd class="mono">“${esc(e.web.query)}”</dd></div>` : ''}
      </div>
      <div class="evidence-claim-links">
        <span class="subhead-small">CLAIM & RISK LINKS</span>
        ${
          e.relations?.length
            ? `<div class="claim-tags">${e.relations.map((t) => `<button class="claim-tag-btn" data-risk="${esc(t.id)}"><span>${esc(t.title)}</span>${icon('arrow', 13)}</button>`).join('')}</div>`
            : '<p class="muted small">General background context; not linked as a direct trigger for a failure mode.</p>'
        }
      </div>
    </div>
  </details>`;
}

export function poolMarkup(pool) {
  if (!pool) return '<p class="muted small">Loading dataset coverage…</p>';
  if (!pool.available) return empty('No local evidence pool', 'Add a supported evidence database and set PRISM_DB_PATH to enable pool retrieval.');

  return `
  <details class="pool-explorer-card">
    <summary class="pool-explorer-summary">
      <div class="pool-summary-left">
        ${icon('database', 20)}
        <div>
          <strong>Held-In Dataset Evidence Pool</strong>
          <span class="muted small">${pool.total.toLocaleString()} records · ${pool.sources.length} source hosts · FTS5 Indexed</span>
        </div>
      </div>
      <div class="pool-summary-toggle">
        <span>Search pool</span>
        ${icon('plus', 16)}
      </div>
    </summary>
    <div class="pool-explorer-body">
      <p class="small muted">${esc(pool.note)} ${pool.verified.toLocaleString()} records carry verified HTTPS source references.</p>
      <form id="pool-search" class="pool-search-form">
        <div class="search-input-wrap">
          ${icon('search', 16)}
          <input id="pool-query" name="query" maxlength="200" required placeholder="Search indexed analog records (e.g. auger jam, battery degradation, timeout)...">
        </div>
        <button class="button primary small-btn" type="submit">Search Pool</button>
      </form>
      <div id="pool-search-results" class="pool-search-results" aria-live="polite"></div>
    </div>
  </details>`;
}

export function poolResults(pool) {
  return `
  <div class="pool-results-header">
    <span class="small muted">${pool.items.length} records matching “${esc(pool.query)}”</span>
  </div>
  <div class="pool-results-list">
    ${
      pool.items.length
        ? pool.items.map((e, i) => evidenceRow({ ...e, origin: 'datasets', directionBadge: 'Supports', sourceVerified: !!e.verified, relations: [] }, i, true)).join('')
        : empty('No matching records found', 'Try a broader failure mechanism term.')
    }
  </div>`;
}

// Run diagnostics are derived from this execution. Cross-run benchmark scores live on
// the dedicated Benchmarks page and must never be presented as measurements of this run.
export function runDiagnosticsWidget(analysis, allEvidence) {
  const report = analysis.report;
  const trace = analysis.trace || {};
  const auditsPassed = (report.citation_audits || []).filter((a) => a.citation_supported).length;
  const auditTotal = (report.citation_audits || []).length;
  const verifiedSources = allEvidence.filter((e) => e.sourceVerified).length;
  const searchQueries = trace.budget_usage?.search_queries ?? trace.web_search_queries?.length ?? 0;

  return `
  <div class="benchmark-widget-card">
    <div class="benchmark-widget-header">
      <div class="header-left">
        ${icon('check', 18)}
        <h4>Run diagnostics</h4>
      </div>
      <span class="info-pill" title="Measured from this analysis trace">i</span>
    </div>
    <div class="benchmark-table-wrap">
      <table class="benchmark-mini-table">
        <thead>
          <tr>
            <th>Measured condition</th>
            <th>Current run</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>Citation audits passed</td>
            <td><strong>${auditsPassed} / ${auditTotal}</strong></td>
          </tr>
          <tr>
            <td>Grounding rate</td>
            <td><strong>${(report.grounding_rate * 100).toFixed(0)}%</strong></td>
          </tr>
          <tr>
            <td>Verified sources</td>
            <td><strong>${verifiedSources} / ${allEvidence.length}</strong></td>
          </tr>
          <tr>
            <td>Search queries</td>
            <td><strong>${searchQueries}</strong></td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="benchmark-widget-footer">
      <a class="text-link small" href="/benchmarks">Open separate benchmark runs ${icon('arrow', 13)}</a>
    </div>
  </div>`;
}

export function resultsMarkup(analysis, state) {
  const r = analysis.report;
  const trace = analysis.trace || {};
  const current = state.tab || 'Overview';
  const allEvidence = evidenceItems(analysis);
  const datasetCount = allEvidence.filter((e) => e.origin === 'datasets').length;
  const webCount = allEvidence.filter((e) => e.origin === 'web').length;
  const datasetVerified = allEvidence.filter((e) => e.origin === 'datasets' && e.sourceVerified).length;
  const webVerified = allEvidence.filter((e) => e.origin === 'web' && e.sourceVerified).length;

  // Counts for Key Takeaways
  const highRisks = r.failure_trajectories.filter((t) => t.severity >= 0.75);
  const mediumRisks = r.failure_trajectories.filter((t) => t.severity >= 0.4 && t.severity < 0.75);
  const lowerRisks = r.failure_trajectories.filter((t) => t.severity < 0.4);

  // Tabs Header Bar matching Image 1 & Image 2
  const nav = `
  <div class="workspace-tabs-bar" role="tablist" aria-label="Analysis results tabs">
    <button role="tab" class="ws-tab-btn ${current === 'Overview' ? 'active' : ''}" id="tab-overview" aria-controls="result-panel" aria-selected="${current === 'Overview'}" tabindex="${current === 'Overview' ? '0' : '-1'}" data-tab="Overview">
      <span>Overview</span>
    </button>
    <button role="tab" class="ws-tab-btn ${current === 'Assumptions' ? 'active' : ''}" id="tab-assumptions" aria-controls="result-panel" aria-selected="${current === 'Assumptions'}" tabindex="${current === 'Assumptions' ? '0' : '-1'}" data-tab="Assumptions">
      <span>Assumptions (${r.assumptions_evaluated.length})</span>
    </button>
    <button role="tab" class="ws-tab-btn ${current === 'Evidence' ? 'active' : ''}" id="tab-evidence" aria-controls="result-panel" aria-selected="${current === 'Evidence'}" tabindex="${current === 'Evidence' ? '0' : '-1'}" data-tab="Evidence">
      <span>Evidence</span>
    </button>
    <button role="tab" class="ws-tab-btn ${current === 'Risk Chain' ? 'active' : ''}" id="tab-risk-chain" aria-controls="result-panel" aria-selected="${current === 'Risk Chain'}" tabindex="${current === 'Risk Chain' ? '0' : '-1'}" data-tab="Risk Chain">
      <span>Risk Chain</span>
    </button>
    <button role="tab" class="ws-tab-btn ${current === 'Test Plans' ? 'active' : ''}" id="tab-test-plans" aria-controls="result-panel" aria-selected="${current === 'Test Plans'}" tabindex="${current === 'Test Plans' ? '0' : '-1'}" data-tab="Test Plans">
      <span>Test Plans</span>
    </button>
  </div>`;

  let body = '';

  if (current === 'Overview') {
    // Primary Risk Evolution sequence for Overview flow
    const primaryTraj = r.failure_trajectories[0];
    const triggerAsm = r.assumptions_evaluated.find((a) => a.id === primaryTraj?.trigger_assumption_id);
    const step1 = primaryTraj?.steps[0];
    const step2 = primaryTraj?.steps[1];

    body = `
    <div class="overview-layout-grid">
      <!-- Left Main Column -->
      <div class="overview-left-col">
        <!-- Key Takeaways -->
        <section class="overview-section">
          <h3 class="section-title-sm">Key Takeaways</h3>
          <div class="takeaways-pill-row">
            <div class="takeaway-pill pill-high">
              <span class="pill-icon">⚠️</span>
              <span class="pill-count">${highRisks.length}</span>
              <span class="pill-label">High Risks</span>
            </div>
            <div class="takeaway-pill pill-medium">
              <span class="pill-icon">⚠️</span>
              <span class="pill-count">${mediumRisks.length}</span>
              <span class="pill-label">Medium</span>
            </div>
            <div class="takeaway-pill pill-lower">
              <span class="pill-icon">✓</span>
              <span class="pill-count">${lowerRisks.length}</span>
              <span class="pill-label">Lower</span>
            </div>
          </div>
        </section>

        <!-- Top Risks -->
        <section class="overview-section">
          <div class="section-header-row">
            <h3 class="section-title-sm">Top Risks</h3>
            <button class="text-link small" data-tab="Risk Chain">See all ${icon('arrow', 12)}</button>
          </div>
          <div class="top-risks-list">
            ${r.failure_trajectories
              .slice(0, 3)
              .map(
                (t) => `
              <div class="top-risk-row" data-risk="${esc(t.id)}" role="button" tabindex="0">
                <span class="risk-row-title">${esc(short(t.title, 96))}</span>
                ${severityPill(t)}
              </div>`
              )
              .join('')}
          </div>
        </section>

        <!-- Risk Evolution Sequence Flow -->
        <section class="overview-section">
          <div class="section-header-row">
            <h3 class="section-title-sm">Risk Evolution</h3>
            <button class="text-link small" data-tab="Risk Chain">Open risk graph ${icon('arrow', 13)}</button>
          </div>
          <div class="risk-evolution-flow-container">
            <div class="flow-node flow-node-start">
              <span class="flow-node-text">${esc(short(triggerAsm?.statement || 'Low trust in automation', 40))}</span>
            </div>
            <div class="flow-arrow">→</div>
            <div class="flow-node flow-node-danger">
              <span class="flow-node-text">${esc(short(step1?.direct_consequence || 'Lower adoption', 35))}</span>
            </div>
            <div class="flow-arrow">→</div>
            <div class="flow-node flow-node-warn">
              <span class="flow-node-text">${esc(short(step2?.emotional_or_friction_impact || 'Smaller user base & higher CAC', 42))}</span>
            </div>
            <div class="flow-arrow">→</div>
            <div class="flow-node flow-node-impact">
              <span class="flow-node-text">${esc(short(human(primaryTraj?.terminal_outcome || 'Commercial risk'), 30))}</span>
            </div>
          </div>
        </section>

        <!-- Executive Summary Collapsible -->
        <details class="summary-disclosure">
          <summary>
            <span>Read full analysis summary</span>
            ${icon('plus', 16)}
          </summary>
          <div class="summary-expanded-text">
            <p>${esc(r.executive_summary)}</p>
          </div>
        </details>
      </div>

      <!-- Right Column: Evidence Summary & Benchmarks -->
      <div class="overview-right-col">
        <!-- Evidence Summary Widget -->
        <div class="overview-card evidence-summary-widget">
          <div class="card-header">
            <h4>Evidence Summary</h4>
            <span class="info-pill" title="Traceable empirical evidence gathered during run">i</span>
          </div>
          <div class="evidence-sources-list">
            <div class="evidence-source-item" data-filter="datasets" data-tab="Evidence" role="button" tabindex="0">
              <div class="source-item-left">
                <span class="source-icon-wrap icon-db">${icon('database', 18)}</span>
                <div>
                  <strong>Dataset Pool</strong>
                  <p class="muted small">${datasetCount} sources · ${datasetVerified} verified</p>
                </div>
              </div>
              <span class="arrow-indicator">${icon('chevronRight', 16)}</span>
            </div>
            <div class="evidence-source-item" data-filter="web" data-tab="Evidence" role="button" tabindex="0">
              <div class="source-item-left">
                <span class="source-icon-wrap icon-web">${icon('globe', 18)}</span>
                <div>
                  <strong>Live Web Search</strong>
                  <p class="muted small">${webCount} sources · ${webVerified} verified</p>
                </div>
              </div>
              <span class="arrow-indicator">${icon('chevronRight', 16)}</span>
            </div>
          </div>
        </div>

        <!-- This run's measured grounding, not a repository benchmark claim. -->
        <div class="overview-card benchmark-summary-widget">
          <div class="card-header">
            <h4>Run quality</h4>
            <span class="info-pill" title="Calculated from this report's citation audits">i</span>
          </div>
          <div class="benchmark-summary-body">
            <div class="benchmark-metric-lead">
              <span class="metric-accent-text">Citation grounding</span>
              <span class="metric-score-badge">${(r.grounding_rate * 100).toFixed(0)}%</span>
            </div>
            <p class="muted small">${r.citation_audits.filter((a) => a.citation_supported).length} of ${r.citation_audits.length} risk chains passed the citation audit.</p>
            <a class="text-link small" href="/benchmarks">View benchmarks ${icon('arrow', 12)}</a>
          </div>
        </div>
      </div>
    </div>`;
  } else if (current === 'Assumptions') {
    body = `
    <div class="assumptions-view-wrapper">
      <div class="view-header-row">
        <div>
          <h2>Assumptions</h2>
          <p class="muted">What must be true for this idea to work.</p>
        </div>
        <span class="count-pill">${r.assumptions_evaluated.length} Assumptions Evaluated</span>
      </div>

      <div class="assumptions-table-card" role="region" aria-label="Assumptions table" tabindex="0">
        <table class="assumptions-table">
          <thead>
            <tr>
              <th style="width: 50%;">Assumption Statement</th>
              <th>Category</th>
              <th>Priority</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${r.assumptions_evaluated
              .map((a) => {
                const risks = related(r, a.id);
                const citedEv = allEvidence.filter((e) =>
                  e.relations.some((t) => t.trigger_assumption_id === a.id)
                );
                return `
              <tr class="assumption-table-row">
                <td>
                  <div class="assumption-text-cell">
                    <strong title="${esc(a.statement)}">${esc(short(a.statement, 132))}</strong>
                    ${
                      a.confidence_score != null
                        ? `<span class="uncertainty-caption">Model confidence: ${(a.confidence_score * 100).toFixed(0)}%</span>`
                        : ''
                    }
                  </div>
                </td>
                <td><span class="category-chip">${esc(human(a.category))}</span></td>
                <td><span class="priority-chip chip-${(a.criticality || 'medium').toLowerCase()}">${esc(human(a.criticality || 'Medium'))}</span></td>
                <td><span class="status-chip-subtle">${esc(human(a.status || 'Active'))}</span></td>
                <td>
                  ${
                    risks.length
                      ? `<button class="action-link-btn" data-risk="${esc(risks[0].id)}">View Risk ${icon('arrow', 13)}</button>`
                      : '<span class="muted small">—</span>'
                  }
                </td>
              </tr>`;
              })
              .join('')}
          </tbody>
        </table>
      </div>
    </div>`;
  } else if (current === 'Evidence') {
    const filter = state.evidenceFilter || 'all';
    const q = (state.evidenceQuery || '').toLowerCase();
    const filtered = allEvidence.filter(
      (e) =>
        (filter === 'all' || e.origin === filter) &&
        (!q || [e.title_or_context, e.content, e.source_reference].join(' ').toLowerCase().includes(q))
    );

    body = `
    <div class="evidence-view-wrapper">
      <div class="evidence-main-layout">
        <!-- Left: Filter Pills & Evidence Cards List -->
        <div class="evidence-list-col">
          <div class="evidence-filters-bar">
            <div class="segmented-pills">
              <button class="filter-pill ${filter === 'all' ? 'active' : ''}" data-filter="all">
                All (${allEvidence.length})
              </button>
              <button class="filter-pill ${filter === 'datasets' ? 'active' : ''}" data-filter="datasets">
                ${icon('database', 14)} Datasets (${datasetCount})
              </button>
              <button class="filter-pill ${filter === 'web' ? 'active' : ''}" data-filter="web">
                ${icon('globe', 14)} Web (${webCount})
              </button>
            </div>
          </div>

          <div class="evidence-cards-container">
            ${
              filtered.length
                ? filtered.map((e, i) => evidenceRow(e, i)).join('')
                : empty('No matching evidence', 'Try clearing your filter.')
            }
          </div>
        </div>

        <!-- Right: Benchmark Comparison Widget matching Image 2 -->
        <div class="evidence-sidebar-col">
          ${runDiagnosticsWidget(analysis, allEvidence)}
        </div>
      </div>
    </div>`;
  } else if (current === 'Risk Chain') {
    body = `
    <div class="risk-chain-view-wrapper">
      ${graphMarkup(r, state.graphAssumption)}
    </div>`;
  } else {
    // Test Plans Tab
    const risks = r.risks_to_validate;

    body = `
    <div class="test-plans-view-wrapper">
      <div class="view-header-row">
        <div>
          <h2>Validation tests</h2>
          <p class="muted">Small experiments for the biggest unknowns.</p>
        </div>
        <span class="count-pill">${risks.length} Proposed Validation Tests</span>
      </div>

      <div class="test-plans-grid">
        ${
          risks.length
            ? risks
                .map((risk, i) => {
                  const exp = risk.recommended_experiment;
                  if (!exp) return '';
                  return `
            <div class="test-plan-card" id="test-${esc(risk.associated_trajectory_id)}">
              <div class="test-plan-card-header">
                <div class="test-plan-header-left">
                  <span class="experiment-type-pill">${esc(human(exp.experiment_type))}</span>
                  <span class="duration-badge">${exp.duration_days} Days Proposed</span>
                </div>
                <span class="cost-badge">${esc(exp.cost_estimate || '< $100')}</span>
              </div>

              <h3 class="test-plan-title">${esc(short(exp.title.replace(/^Proposed screening test:\s*/, ''), 90))}</h3>

              <div class="test-plan-meta-row">
                <span class="subhead-small">HYPOTHESIS / LEARNING QUESTION</span>
                <p class="test-question-text">${esc(short(risk.question_to_validate, 150))}</p>
              </div>

              <details class="test-plan-details">
                <summary>View test protocol ${icon('chevronRight', 13)}</summary>
                <div class="test-plan-meta-row">
                  <span class="subhead-small">EXPERIMENT SETUP & PROTOCOL</span>
                  <p class="setup-desc-text">${esc(exp.setup_description)}</p>
                </div>
                <div class="test-plan-criteria-box">
                  <div class="criteria-item">
                    <span class="subhead-small">SCREENING CRITERION</span>
                    <p><strong>${esc(exp.success_threshold)}</strong></p>
                  </div>
                  <div class="criteria-item">
                    <span class="subhead-small">CRITICAL METRIC</span>
                    <p class="mono">${esc(risk.critical_metric)}</p>
                  </div>
                </div>
              </details>

              <div class="test-plan-card-footer">
                <button class="button secondary small-btn" data-risk="${esc(risk.associated_trajectory_id)}">
                  <span>Inspect Risk Chain</span>
                  ${icon('arrow', 13)}
                </button>
              </div>
            </div>`;
                })
                .join('')
            : empty('No test plans recorded', 'Completed analysis runs generate test plans for each major risk.')
        }
      </div>
    </div>`;
  }

  return `
  ${analysis.evaluation_mode === 'fixture_smoke' ? notice('Offline smoke test — deterministic test fixture. Live agent research disabled.', 'warning') : ''}
  ${analysis.status === 'partial' ? notice('Partial analysis — some retrieval or verification steps could not finish. Treat unverified risks as hypotheses.', 'warning') : ''}
  ${nav}
  <section id="result-panel" class="workspace-tabpanel" role="tabpanel" aria-labelledby="tab-${current.toLowerCase().replace(/\s+/g, '-')}" tabindex="0">
    ${body}
  </section>`;
}
