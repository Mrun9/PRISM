// PRISM Signature Interactive Risk Chain Node-Link Graph

import { esc, human, icon, short, sourceLink, empty } from './ui.js';

function wrap(value, limit = 26, maxLines = 3) {
  const words = String(value || '').split(/\s+/);
  const lines = [];
  let line = '';
  for (const word of words) {
    if ((line + ' ' + word).trim().length > limit && line) {
      lines.push(line);
      line = word;
    } else {
      line = (line + ' ' + word).trim();
    }
  }
  if (line) lines.push(line);
  if (lines.length > maxLines) {
    lines.length = maxLines;
    lines[maxLines - 1] = short(lines[maxLines - 1], limit - 1) + '…';
  }
  return lines;
}

export function graphMarkup(report, selectedAssumption) {
  const assumptions = report.assumptions_evaluated.filter((a) =>
    report.failure_trajectories.some((t) => t.trigger_assumption_id === a.id)
  );

  if (!assumptions.length) {
    return empty('No risk chain recorded', 'Run an analysis to explore failure trajectories.');
  }

  const aid = assumptions.some((a) => a.id === selectedAssumption)
    ? selectedAssumption
    : assumptions[0].id;
  const asm = assumptions.find((a) => a.id === aid);
  const branches = report.failure_trajectories.filter((t) => t.trigger_assumption_id === aid);

  const cardW = 230;
  const cardH = 88;
  const canvasW = 1080;
  const canvasH = Math.max(340, branches.length * 140 + 80);

  const nodes = [];
  const edges = [];

  const add = (kind, x, y, label, trajectory = null, step = null, severity = 'medium') => {
    const id = 'node-' + nodes.length;
    nodes.push({ id, kind, x, y, label, trajectory, step, assumption: asm, severity });
    return id;
  };

  // 1. Root Assumption Node (Left)
  const rootY = (canvasH - cardH) / 2;
  const rootId = add('Assumption', 30, rootY, asm.statement, null, null, 'assumption');

  // Terminal Business Impact Node (Right)
  // Consolidates the terminal outcome for the branches
  const terminalY = (canvasH - cardH) / 2;
  const firstTerminal = branches[0] ? human(branches[0].terminal_outcome) : 'Commercial Risk';
  const terminalLabel = firstTerminal.includes('Traction') || firstTerminal.includes('Erosion')
    ? 'Revenue and market traction at risk'
    : human(firstTerminal) + ' at risk';

  const terminalId = add('Business impact', 820, terminalY, terminalLabel, null, null, 'impact');

  // Middle Branch Nodes (Risks / Failures)
  branches.forEach((t, i) => {
    const spacing = canvasH / (branches.length + 1);
    const branchY = spacing * (i + 1) - cardH / 2;

    const sev = t.severity >= 0.75 ? 'high' : t.severity >= 0.4 ? 'medium' : 'lower';
    const firstStep = t.steps[0];
    const riskLabel = firstStep?.event_description || t.title;

    const riskNodeId = add('Risk', 420, branchY, riskLabel, t, firstStep, sev);

    edges.push({ from: rootId, to: riskNodeId, tid: t.id });
    edges.push({ from: riskNodeId, to: terminalId, tid: t.id });
  });

  // Generate SVG Bezier Curves
  const paths = edges
    .map(({ from, to, tid }) => {
      const a = nodes.find((n) => n.id === from);
      const b = nodes.find((n) => n.id === to);
      const startX = a.x + cardW;
      const startY = a.y + cardH / 2;
      const endX = b.x;
      const endY = b.y + cardH / 2;
      const cp1X = startX + (endX - startX) * 0.5;
      const cp1Y = startY;
      const cp2X = startX + (endX - startX) * 0.5;
      const cp2Y = endY;

      return `
      <path class="graph-edge-path" data-branch="${esc(tid)}" d="M ${startX} ${startY} C ${cp1X} ${cp1Y}, ${cp2X} ${cp2Y}, ${endX} ${endY}" />`;
    })
    .join('');

  // Generate SVG Rich Cards
  const svgNodes = nodes
    .map((n) => {
      const isAssumption = n.kind === 'Assumption';
      const isImpact = n.kind === 'Business impact';
      const isHigh = n.severity === 'high';

      const kindClass = isAssumption ? 'node-assumption' : isImpact ? 'node-impact' : isHigh ? 'node-risk-high' : 'node-risk-medium';

      return `
      <g class="graph-node-group ${kindClass}" id="${n.id}" data-node="${n.id}" data-trajectory="${esc(n.trajectory?.id || '')}" role="button" tabindex="0" aria-label="${esc(n.kind + ': ' + n.label)}" aria-pressed="false" transform="translate(${n.x}, ${n.y})">
        <!-- Card Background -->
        <rect class="node-rect" width="${cardW}" height="${cardH}" rx="12" />
        
        <!-- Header row with Icon & Kind Badge -->
        <g transform="translate(14, 14)">
          <circle cx="10" cy="10" r="10" class="node-icon-bg" />
          <g class="node-icon-svg" transform="translate(3.5, 3.5)">
            ${isAssumption ? icon('target', 13) : isImpact ? icon('chart', 13) : icon('warning', 13)}
          </g>
          <text x="26" y="14" class="node-kind-label">${isAssumption ? 'Assumption' : isImpact ? 'Business impact' : 'Risk'}</text>
        </g>

        <!-- Node Statement Lines -->
        <g transform="translate(14, 46)">
          ${wrap(n.label, 26, 2)
            .map((line, idx) => `<text x="0" y="${idx * 16}" class="node-text-line">${esc(line)}</text>`)
            .join('')}
        </g>
      </g>`;
    })
    .join('');

  return `
  <div class="risk-chain-wrapper">
    <div class="graph-header-toolbar">
      <div class="toolbar-left">
        <label for="graph-assumption" class="toolbar-label">
          <span>Assumptions:</span>
        </label>
        <select id="graph-assumption" class="assumption-select">
          ${assumptions
            .map(
              (a, i) =>
                `<option value="${esc(a.id)}" ${a.id === aid ? 'selected' : ''}>${i + 1}. ${esc(short(a.statement, 90))}</option>`
            )
            .join('')}
        </select>
        <span class="branch-counter-pill">${branches.length} Risk Branch${branches.length !== 1 ? 'es' : ''}</span>
      </div>
      <div class="toolbar-right">
        <div class="zoom-pill-group">
          <button class="zoom-btn" data-zoom="out" aria-label="Zoom out" title="Zoom out">${icon('minus', 15)}</button>
          <button class="zoom-btn" data-zoom="reset" aria-label="Reset zoom" title="Reset zoom">${icon('reset', 14)}</button>
          <button class="zoom-btn" data-zoom="in" aria-label="Zoom in" title="Zoom in">${icon('plus', 15)}</button>
        </div>
      </div>
    </div>

    <div class="graph-main-canvas-area">
      <div class="graph-viewport" tabindex="0" aria-label="Interactive Risk Chain Canvas. Scroll or drag to pan; use controls or +/- to zoom.">
        <div class="graph-sizer" style="width:${canvasW}px;height:${canvasH}px">
          <svg class="risk-svg" width="${canvasW}" height="${canvasH}" viewBox="0 0 ${canvasW} ${canvasH}">
            <defs>
              <filter id="node-shadow" x="-8%" y="-12%" width="120%" height="130%">
                <feDropShadow dx="0" dy="4" stdDeviation="6" flood-color="#4F46E5" flood-opacity="0.06"/>
              </filter>
            </defs>
            <g class="graph-edges-layer">${paths}</g>
            <g class="graph-nodes-layer">${svgNodes}</g>
          </svg>
        </div>
      </div>

      <!-- Right/Bottom Node Inspector Detail Panel -->
      <aside id="node-inspector" class="node-inspector-drawer" aria-live="polite">
        <div class="inspector-empty">
          <p class="muted">Select any node on the graph to inspect its cited evidence and full causal steps.</p>
        </div>
      </aside>
    </div>

    <div class="graph-footer-hint">
      <span>${icon('info', 14)} Click any node to follow its evidence trail. Drag canvas to pan.</span>
    </div>
  </div>
  <script type="application/json" id="graph-data">${JSON.stringify(nodes).replaceAll('<', '\\u003c')}</script>`;
}

export function initGraph(report) {
  const dataEl = document.querySelector('#graph-data');
  if (!dataEl) return () => {};

  const nodes = JSON.parse(dataEl.textContent);
  const inspector = document.querySelector('#node-inspector');
  const vp = document.querySelector('.graph-viewport');
  const svg = document.querySelector('.risk-svg');
  const sizer = document.querySelector('.graph-sizer');
  if (!inspector || !vp || !svg || !sizer) return () => {};

  let scale = 1;
  const baseW = Number(svg.getAttribute('width'));
  const baseH = Number(svg.getAttribute('height'));

  function zoom(value) {
    scale = Math.max(0.65, Math.min(1.6, value));
    svg.style.transform = `scale(${scale})`;
    sizer.style.width = baseW * scale + 'px';
    sizer.style.height = baseH * scale + 'px';
  }

  function selectNode(id) {
    const n = nodes.find((node) => node.id === id);
    if (!n) return;

    // Visual card highlighting
    document.querySelectorAll('[data-node]').forEach((el) => {
      const isSelected = el.dataset.node === id;
      el.classList.toggle('selected', isSelected);
      el.setAttribute('aria-pressed', String(isSelected));
    });

    // Highlight connecting edges
    document.querySelectorAll('[data-branch]').forEach((el) => {
      const match = !n.trajectory || el.dataset.branch === n.trajectory.id;
      el.classList.toggle('highlighted', match);
    });

    const t = n.trajectory;
    const branchIds = t
      ? [
          ...new Set([
            ...(t.supporting_evidence_ids || []),
            ...t.steps.flatMap((s) => s.supporting_passage_ids || []),
          ]),
        ]
      : [
          ...new Set(
            report.failure_trajectories
              .filter((tr) => tr.trigger_assumption_id === n.assumption.id)
              .flatMap((tr) => tr.supporting_evidence_ids || [])
          ),
        ];

    const isStep = n.kind === 'Risk' && n.step;
    const directIds = isStep ? n.step.supporting_passage_ids || [] : branchIds;
    const evidence = report.evidence_gathered.filter((e) => directIds.includes(e.id));
    const audit = t && report.citation_audits?.find((a) => a.trajectory_id === t.id);

    inspector.innerHTML = `
    <div class="inspector-card">
      <div class="inspector-top-row">
        <span class="inspector-badge badge-${n.kind.toLowerCase().replace(/\s+/g, '-')}">${esc(n.kind)}</span>
        ${
          audit
            ? `<span class="audit-status-chip ${audit.citation_supported ? 'passed' : 'review'}">
                ${audit.citation_supported ? '✓ Citation Audit Passed' : '⚠ Hypothesis Under Test'}
               </span>`
            : ''
        }
      </div>

      <h3 class="inspector-title">${esc(n.label)}</h3>

      <div class="inspector-meta-block">
        <span class="inspector-subhead">UNDERLYING ASSUMPTION</span>
        <p class="inspector-desc">${esc(n.assumption.statement)}</p>
      </div>

      ${
        t
          ? `
      <div class="inspector-meta-block">
        <span class="inspector-subhead">FULL RISK EVOLUTION (${t.steps.length} STEPS)</span>
        <div class="steps-flow-timeline">
          ${t.steps
            .map(
              (s, i) => `
            <div class="step-flow-item">
              <span class="step-flow-num">0${i + 1}</span>
              <div class="step-flow-content">
                <strong>${esc(s.event_description)}</strong>
                <p>${esc(s.direct_consequence)}</p>
                <span class="step-passage-badge">${(s.supporting_passage_ids || []).length} cited passages</span>
              </div>
            </div>`
            )
            .join('')}
        </div>
        <div class="terminal-outcome-row">
          <span>Terminal Outcome:</span>
          <strong>${esc(human(t.terminal_outcome))}</strong>
        </div>
      </div>`
          : ''
      }

      <div class="inspector-meta-block">
        <span class="inspector-subhead">SUPPORTING EVIDENCE (${evidence.length})</span>
        ${
          evidence.length
            ? evidence
                .map(
                  (e) => `
          <div class="inspector-source-item">
            <button class="source-link-btn" data-evidence="${esc(e.id)}">${esc(e.title_or_context)}</button>
            <p class="source-snippet">${esc(short(e.content, 160))}</p>
            ${sourceLink(e.source_reference)}
          </div>`
                )
                .join('')
            : '<p class="muted small">No verified citations recorded for this specific node. Treated as an unverified exploratory hypothesis.</p>'
        }
      </div>

      ${
        t
          ? `
      <div class="inspector-actions">
        <button class="button primary small-btn" data-test-risk="${esc(t.id)}">
          <span>View Validation Test</span>
          ${icon('arrow', 14)}
        </button>
      </div>`
          : ''
      }
    </div>`;
  }

  // Node Clicking Handlers
  svg.addEventListener('click', (e) => {
    const nodeEl = e.target.closest('[data-node]');
    if (nodeEl) selectNode(nodeEl.dataset.node);
  });

  svg.addEventListener('keydown', (e) => {
    if (['Enter', ' '].includes(e.key)) {
      const nodeEl = e.target.closest('[data-node]');
      if (nodeEl) {
        e.preventDefault();
        selectNode(nodeEl.dataset.node);
      }
    }
  });

  // Zoom controls
  document.querySelectorAll('[data-zoom]').forEach((b) => {
    b.onclick = () => {
      const action = b.dataset.zoom;
      if (action === 'reset') zoom(1);
      else if (action === 'in') zoom(scale + 0.15);
      else if (action === 'out') zoom(scale - 0.15);
    };
  });

  // Drag-to-pan Canvas
  let drag = null;
  vp.addEventListener('pointerdown', (e) => {
    if (e.pointerType === 'mouse' && !e.target.closest('[data-node]')) {
      drag = { x: e.clientX, y: e.clientY, left: vp.scrollLeft, top: vp.scrollTop };
      vp.setPointerCapture(e.pointerId);
    }
  });

  vp.addEventListener('pointermove', (e) => {
    if (drag) {
      vp.scrollLeft = drag.left - (e.clientX - drag.x);
      vp.scrollTop = drag.top - (e.clientY - drag.y);
    }
  });

  vp.addEventListener('pointerup', () => (drag = null));
  vp.addEventListener('pointercancel', () => (drag = null));

  // Auto-select the first risk branch for immediate visual feedback
  const firstRiskNode = nodes.find((n) => n.kind === 'Risk') || nodes[0];
  if (firstRiskNode) selectNode(firstRiskNode.id);

  return () => {};
}
