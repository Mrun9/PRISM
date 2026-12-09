// PRISM Application Router, Navigation & Page Orchestration

import {
  esc,
  human,
  date,
  short,
  icon,
  logo,
  mark,
  buttonLink,
  prism,
  illustration,
  titles,
  storySubtitles,
  domains,
  exampleTile,
  empty,
  notice,
  initPrism,
} from './ui.js';
import { resultsMarkup, poolResults, tabs } from './results.js';
import { initGraph } from './graph.js';
import { openDemo } from './demo.js';

const app = document.querySelector('#app');
const state = {
  config: null,
  examples: [],
  analysis: null,
  product: null,
  tab: 'Overview',
  evidenceFilter: 'all',
  evidenceQuery: '',
  graphAssumption: null,
  pool: null,
  collapsed: false,
  sidebarOpen: false,
  activeCarouselIndex: 0,
};

let cleanup = () => {};
let routeVersion = 0;
let pollTimer = null;
let formProduct = null;

export async function api(path, options = {}) {
  const r = await fetch(path, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(state.config ? { 'X-PRISM-Token': state.config.csrf_token } : {}),
      ...options.headers,
    },
  });
  let data;
  try {
    data = await r.json();
  } catch {
    throw new Error('The local server returned an unreadable response.');
  }
  if (!r.ok) throw new Error(data.error || 'Request failed.');
  return data;
}

function announce(text) {
  const el = document.querySelector('#announcer');
  if (el) el.textContent = text;
}

function header(active = '') {
  return `
  <header class="site-header">
    <div class="nav-inner">
      ${logo()}
      <nav class="site-nav" aria-label="Main navigation">
        <a href="/about" class="nav-link ${active === 'about' ? 'active' : ''}" ${active === 'about' ? 'aria-current="page"' : ''}>About</a>
        <a href="/#how-it-works" class="nav-link">How it works</a>
        <a href="/examples" class="nav-link ${active === 'examples' ? 'active' : ''}" ${active === 'examples' ? 'aria-current="page"' : ''}>Examples</a>
      </nav>
      <div class="nav-actions">
        ${buttonLink('Try PRISM', '/workspace?new=1', 'nav-cta-btn')}
        <button class="mobile-menu-btn icon-button" data-mobile-menu aria-expanded="false" aria-label="Toggle navigation">
          ${icon('menu', 20)}
        </button>
      </div>
    </div>
    <nav class="mobile-nav-drawer" aria-label="Mobile navigation" hidden>
      <a href="/about" class="${active === 'about' ? 'active' : ''}">About</a>
      <a href="/#how-it-works">How it works</a>
      <a href="/examples" class="${active === 'examples' ? 'active' : ''}">Examples</a>
      <a href="/workspace?new=1" class="mobile-cta-link">Start a new analysis →</a>
    </nav>
  </header>`;
}

function footer() {
  return `
  <footer class="site-footer">
    <div class="footer-top-row">
      <div class="footer-brand">
        ${logo(true)}
      </div>
      <nav class="footer-links" aria-label="Footer navigation">
        <a href="/about">About</a>
        <a href="/examples">Examples</a>
        <a href="/benchmarks">Benchmarks</a>
        <a href="/workspace?new=1">Agent Workspace ${icon('external', 13)}</a>
      </nav>
    </div>
    <div class="footer-bottom-row">
      <p class="footer-copy">PRISM — Product Risk Identification and Simulation for Markets</p>
    </div>
  </footer>`;
}

// ---------------------------------------------------------------- Landing Page
function home() {
  document.body.className = 'marketing home';
  document.title = 'PRISM — Turn ideas into safer products.';

  app.innerHTML = `
  ${header()}
  <main id="main">
    <!-- Hero Section with a native SVG luminous prism -->
    <section class="hero-section">
      <div class="hero-inner-container">
        <div class="hero-content-col">
          <div class="hero-eyebrow-badge">
            <span>PRODUCT RISK ANALYSIS</span>
            <span class="eyebrow-line"></span>
          </div>
          <h1 class="hero-headline" tabindex="-1">
            Turn ideas into<br>
            <span class="hero-glow-text">safer products.</span>
          </h1>
          <p class="hero-lead">Find product risks early and learn what to test before you build.</p>
          <div class="hero-cta-group">
            <a class="hero-btn-primary" href="/workspace?new=1">
              <span>Try PRISM</span>
              ${icon('arrow', 16)}
            </a>
            <button class="hero-btn-demo" type="button" data-demo aria-haspopup="dialog">
              <span class="demo-play-icon">${icon('play', 14)}</span>
              <span>Watch demo (1:17)</span>
            </button>
          </div>
        </div>

        <div class="hero-visual-col">
          ${prism()}
        </div>
      </div>
    </section>

    <!-- Organic Dark-to-Light Curved Divider -->
    <div class="curved-transition-divider" aria-hidden="true">
      <svg viewBox="0 0 1440 96" fill="none" preserveAspectRatio="none">
        <path d="M0,0 C320,80 840,96 1440,24 L1440,96 L0,96 Z" fill="#F8F9FD"/>
      </svg>
    </div>

    <!-- The Problem Reality-Check Strip -->
    <section class="home-problem-section">
      <div class="section-header-center">
        <h2 class="section-title">Find problems before production</h2>
        <p class="section-subtitle">A prototype test can reveal problems while the design is still easy to change.</p>
      </div>

      <div class="home-problem-grid">
        <div class="home-problem-card">
          <h3 class="home-problem-title">Hidden Assumptions</h3>
          <p class="home-problem-desc">Will customers clean the sensor? Will it work in a humid kitchen?</p>
        </div>
        <div class="home-problem-card">
          <h3 class="home-problem-title">Cascading Failures</h3>
          <p class="home-problem-desc">A jam can stall a pet feeder’s motor and leave a pet without a meal.</p>
        </div>
        <div class="home-problem-card">
          <h3 class="home-problem-title">Prototype Tests</h3>
          <p class="home-problem-desc">Test a prototype in humid conditions and check whether every meal dispenses.</p>
        </div>
      </div>
    </section>

    <!-- How PRISM Works Section -->
    <section class="section how-it-works-section" id="how-it-works">
      <div class="section-header-center">
        <h2 class="section-title">How PRISM Works</h2>
        <p class="section-subtitle">Follow a product idea from its first assumptions to a prototype test.</p>
      </div>

      <div class="workflow-tabs-strip" role="tablist" aria-label="Pipeline stages">
        <button role="tab" class="workflow-tab-btn active" id="wf-tab-0" data-workflow="0" aria-selected="true" aria-controls="wf-preview-panel" tabindex="0">
          <span class="wf-tab-title">Assumptions</span>
        </button>
        <button role="tab" class="workflow-tab-btn" id="wf-tab-1" data-workflow="1" aria-selected="false" aria-controls="wf-preview-panel" tabindex="-1">
          <span class="wf-tab-title">Evidence</span>
        </button>
        <button role="tab" class="workflow-tab-btn" id="wf-tab-2" data-workflow="2" aria-selected="false" aria-controls="wf-preview-panel" tabindex="-1">
          <span class="wf-tab-title">Risk Evolution</span>
        </button>
        <button role="tab" class="workflow-tab-btn" id="wf-tab-3" data-workflow="3" aria-selected="false" aria-controls="wf-preview-panel" tabindex="-1">
          <span class="wf-tab-title">Test Plans</span>
        </button>
      </div>

      <div id="wf-preview-panel" class="workflow-preview-panel" role="tabpanel" aria-labelledby="wf-tab-0"></div>
    </section>

    <!-- Minimal About Teaser -->
    <section class="section about-teaser-section">
      <div class="teaser-minimal-strip">
        <div class="teaser-brand-col">
          <span class="teaser-mark">${mark}</span>
          <div>
            <h3 class="teaser-title">PRISM Methodology</h3>
            <p class="teaser-copy">See how PRISM uses evidence to trace failures.</p>
          </div>
        </div>
        <a class="teaser-link-pill" href="/about">
          <span>Read methodology</span>
          ${icon('arrow', 14)}
        </a>
      </div>
    </section>
  </main>
  ${footer()}`;

  showWorkflow(0);
  cleanup = initPrism();

  document.querySelector('.workflow-tabs-strip').addEventListener('keydown', (event) => {
    const current = Number(event.target.dataset.workflow);
    if (!Number.isInteger(current)) return;
    const last = workflowScenes.length - 1;
    const next = {
      ArrowLeft: current === 0 ? last : current - 1,
      ArrowRight: current === last ? 0 : current + 1,
      Home: 0,
      End: last,
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    showWorkflow(next);
    document.getElementById(`wf-tab-${next}`).focus();
  });

  const track = document.querySelector('.stories-carousel-track');
  if (track) {
    track.onkeydown = (e) => {
      if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
        e.preventDefault();
        slideCarousel(e.key === 'ArrowLeft' ? -1 : 1);
      }
    };
  }
}

const workflowScenes = [
  // 01: Assumptions
  `
  <div class="wf-stage-showcase">
    <div class="wf-stage-visual">
      <img src="/assets/stage_01_assumptions.jpg" alt="PRISM Stage 1: Questioning Unstated Product Assumptions" class="wf-diagram-img" />
    </div>
    <div class="wf-stage-narrative">
      <div class="wf-narrative-header">
        <h3 class="wf-narrative-title">Find what you're taking for granted.</h3>
        <p class="wf-narrative-desc">PRISM reads your product spec and finds what needs to be true for the idea to work.</p>
      </div>
      <div class="wf-chips-row">
        <div class="wf-chip">
          <span class="wf-chip-icon chip-amber">${icon('cpu', 16)}</span>
          <div class="wf-chip-content">
            <span class="wf-chip-label">Physical Tolerances</span>
            <span class="wf-chip-sub">Motor torque, friction, thermal limits</span>
          </div>
        </div>
        <div class="wf-chip">
          <span class="wf-chip-icon chip-violet">${icon('shield', 16)}</span>
          <div class="wf-chip-content">
            <span class="wf-chip-label">Customer Habits</span>
            <span class="wf-chip-sub">Will users actually clean the sensor?</span>
          </div>
        </div>
        <div class="wf-chip">
          <span class="wf-chip-icon chip-blue">${icon('globe', 16)}</span>
          <div class="wf-chip-content">
            <span class="wf-chip-label">Operating Environment</span>
            <span class="wf-chip-sub">Humidity, dust, drops, weak Wi-Fi</span>
          </div>
        </div>
      </div>
      <div class="wf-stage-nav-row">
        <button class="wf-next-btn" data-workflow="1">
          <span>Next step · Evidence</span>
          ${icon('arrowRight', 14)}
        </button>
      </div>
    </div>
  </div>`,

  // 02: Evidence
  `
  <div class="wf-stage-showcase">
    <div class="wf-stage-visual">
      <img src="/assets/stage_02_evidence.jpg" alt="Searching past product failures for evidence" class="wf-diagram-img" />
    </div>
    <div class="wf-stage-narrative">
      <div class="wf-narrative-header">
        <h3 class="wf-narrative-title">Look for similar failures.</h3>
        <p class="wf-narrative-desc">Look for past failures in customer reviews, recalls, and engineering reports.</p>
      </div>
      <div class="wf-chips-row">
        <div class="wf-chip">
          <span class="wf-chip-icon chip-green">${icon('database', 16)}</span>
          <div class="wf-chip-content">
            <span class="wf-chip-label">Failure Records</span>
            <span class="wf-chip-sub">Recall data and customer reviews</span>
          </div>
        </div>
        <div class="wf-chip">
          <span class="wf-chip-icon chip-cyan">${icon('globe', 16)}</span>
          <div class="wf-chip-content">
            <span class="wf-chip-label">Optional Web Search</span>
            <span class="wf-chip-sub">Engineering reports and forums</span>
          </div>
        </div>
        <div class="wf-chip">
          <span class="wf-chip-icon chip-emerald">${icon('check', 16)}</span>
          <div class="wf-chip-content">
            <span class="wf-chip-label">Source Checks</span>
            <span class="wf-chip-sub">Check which sources support a risk</span>
          </div>
        </div>
      </div>
      <div class="wf-stage-nav-row">
        <button class="wf-next-btn" data-workflow="2">
          <span>Next step · Risk chains</span>
          ${icon('arrowRight', 14)}
        </button>
      </div>
    </div>
  </div>`,

  // 03: Risk Evolution
  `
  <div class="wf-stage-showcase">
    <div class="wf-stage-visual">
      <img src="/assets/stage_03_risk_evolution.jpg" alt="PRISM Stage 3: Compounding Causal Failure Cascades" class="wf-diagram-img" />
    </div>
    <div class="wf-stage-narrative">
      <div class="wf-narrative-header">
        <h3 class="wf-narrative-title">See how one failure leads to another.</h3>
        <p class="wf-narrative-desc">Trace how a fault affects the product and the people using it.</p>
      </div>
      <div class="wf-chips-row">
        <div class="wf-chip">
          <span class="wf-chip-icon chip-amber">${icon('zap', 16)}</span>
          <div class="wf-chip-content">
            <span class="wf-chip-label">Failure Chains</span>
            <span class="wf-chip-sub">Swollen kibble → Motor stall → Missed meal</span>
          </div>
        </div>
        <div class="wf-chip">
          <span class="wf-chip-icon chip-coral">${icon('warning', 16)}</span>
          <div class="wf-chip-content">
            <span class="wf-chip-label">Risk Priorities</span>
            <span class="wf-chip-sub">See which failures could do the most harm</span>
          </div>
        </div>
        <div class="wf-chip">
          <span class="wf-chip-icon chip-violet">${icon('chart', 16)}</span>
          <div class="wf-chip-content">
            <span class="wf-chip-label">Evidence Review</span>
            <span class="wf-chip-sub">Check for gaps in the chain</span>
          </div>
        </div>
      </div>
      <div class="wf-stage-nav-row">
        <button class="wf-next-btn" data-workflow="3">
          <span>Next step · Test plans</span>
          ${icon('arrowRight', 14)}
        </button>
      </div>
    </div>
  </div>`,

  // 04: Testing Plans
  `
  <div class="wf-stage-showcase">
    <div class="wf-stage-visual">
      <img src="/assets/stage_04_test_plans.jpg" alt="PRISM Stage 4: Pre-Tooling Screening Test Protocols" class="wf-diagram-img" />
    </div>
    <div class="wf-stage-narrative">
      <div class="wf-narrative-header">
        <h3 class="wf-narrative-title">Get tests you can run this week.</h3>
        <p class="wf-narrative-desc">Get a prototype test with a clear pass or fail threshold.</p>
      </div>
      <div class="wf-chips-row">
        <div class="wf-chip">
          <span class="wf-chip-icon chip-green">${icon('check', 16)}</span>
          <div class="wf-chip-content">
            <span class="wf-chip-label">Stress Tests</span>
            <span class="wf-chip-sub">Humidity, drops, and temperature changes</span>
          </div>
        </div>
        <div class="wf-chip">
          <span class="wf-chip-icon chip-violet">${icon('sparkle', 16)}</span>
          <div class="wf-chip-content">
            <span class="wf-chip-label">Pass Criteria</span>
            <span class="wf-chip-sub">For example, no jams in 10 trials</span>
          </div>
        </div>
        <div class="wf-chip">
          <span class="wf-chip-icon chip-blue">${icon('arrow', 16)}</span>
          <div class="wf-chip-content">
            <span class="wf-chip-label">Test Setup</span>
            <span class="wf-chip-sub">Use a prototype or bench rig</span>
          </div>
        </div>
      </div>
      <div class="wf-stage-nav-row">
        <a class="wf-try-btn" href="/workspace?new=1">
          <span>Start analysis</span>
          ${icon('arrowRight', 14)}
        </a>
      </div>
    </div>
  </div>`,
];

function showWorkflow(index) {
  document.querySelectorAll('[role=tab][data-workflow]').forEach((b) => {
    const isSel = Number(b.dataset.workflow) === index;
    b.classList.toggle('active', isSel);
    b.setAttribute('aria-selected', String(isSel));
    b.tabIndex = isSel ? 0 : -1;
  });

  const panel = document.querySelector('#wf-preview-panel');
  if (!panel) return;
  panel.setAttribute('aria-labelledby', `wf-tab-${index}`);
  panel.innerHTML = workflowScenes[index] || '';
}

function slideCarousel(direction) {
  const track = document.querySelector('.stories-carousel-track');
  const card = track?.querySelector('.example-card');
  if (!track || !card) return;

  const cardWidth = card.getBoundingClientRect().width + 24;
  track.scrollBy({
    left: direction * cardWidth,
    behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',
  });

  state.activeCarouselIndex = Math.max(0, Math.min(state.examples.length - 1, state.activeCarouselIndex + direction));
  document.querySelectorAll('.indicator-dot').forEach((dot, i) => {
    dot.classList.toggle('active', i === state.activeCarouselIndex);
  });
}

// ---------------------------------------------------------------- About Page
function about() {
  document.body.className = 'marketing about-view';
  document.title = 'Methodology & Architecture — PRISM';

  app.innerHTML = `
  ${header('about')}
  <main id="main" class="about-page-main">
    <section class="about-hero-section">
      <div class="about-hero-inner">
        <h1 class="about-hero-headline" tabindex="-1">
          How PRISM analyzes product risk
        </h1>
        <p class="about-hero-lead">
          Start with a product spec. PRISM finds assumptions, checks them against past failures, and proposes tests you can run before production.
        </p>
      </div>
    </section>

    <section class="about-content-section bg-white">
      <div class="about-content-wrapper">
        <h2 class="section-title">From spec to test plan</h2>
        <ol class="about-pipeline-diagram">
          <li class="pipeline-step-card">
            <h3 class="pipeline-step-title">Find assumptions</h3>
            <p class="pipeline-step-desc">Identify what the design assumes about the hardware, its users, and where they use it.</p>
          </li>
          <li class="pipeline-step-card">
            <h3 class="pipeline-step-title">Check the evidence</h3>
            <p class="pipeline-step-desc">Search past incidents and optional web sources. Audit citations to see which claims the sources support.</p>
          </li>
          <li class="pipeline-step-card">
            <h3 class="pipeline-step-title">Trace failures</h3>
            <p class="pipeline-step-desc">Use Language Agent Tree Search (LATS) to explore how a fault could lead to further failures.</p>
          </li>
          <li class="pipeline-step-card">
            <h3 class="pipeline-step-title">Plan a test</h3>
            <p class="pipeline-step-desc">Define a prototype test and a measurable threshold for passing.</p>
          </li>
        </ol>
      </div>
    </section>

    <section class="about-content-section bg-light">
      <div class="about-content-wrapper">
        <h2 class="section-title">How we evaluate PRISM</h2>
        <p class="section-subtitle">Our benchmarks compare PRISM with a single-prompt baseline on past product failures. Both use the same model within each comparison.</p>
        <a class="teaser-link-pill" href="/benchmarks">
          View benchmarks ${icon('arrow', 14)}
        </a>
      </div>
    </section>

    <section class="about-content-section bg-white about-cta-section">
      <div class="about-content-wrapper">
        <div class="about-cta-card">
          <div class="about-cta-glow"></div>
          <div class="about-cta-content">
            <h2 class="about-cta-title">Try it on a product idea</h2>
            <div class="about-cta-buttons">
              ${buttonLink('Start analysis', '/workspace?new=1', 'primary cta-large')}
              ${buttonLink('Browse examples', '/examples', 'secondary cta-large')}
            </div>
          </div>
        </div>
      </div>
    </section>
  </main>
  ${footer()}`;
}

// ---------------------------------------------------------------- Examples Page
function examples() {
  document.body.className = 'marketing examples-view';
  document.title = 'Examples — PRISM';

  app.innerHTML = `
  ${header('examples')}
  <main id="main" class="section examples-page-container">
    <div class="page-header-block">

      <h1 class="page-title" tabindex="-1">Sample Products</h1>
      <p class="page-desc">Open a sample product to explore its report or run your own analysis.</p>
    </div>

    <div class="examples-grid-container">
      ${state.examples.map(exampleTile).join('')}
    </div>

  </main>
  ${footer()}`;
}

// ---------------------------------------------------------------- Workspace Shell
function shell(active, content, backLink = null, product = null) {
  document.body.className = `workspace-app ${state.collapsed ? 'sidebar-collapsed' : ''} ${state.sidebarOpen ? 'sidebar-open' : ''}`;

  app.innerHTML = `
  <div class="app-workspace-layout">
    <!-- Collapsible Sidebar -->
    <aside class="app-sidebar" aria-label="Agent workspace sidebar">
      <div class="sidebar-top-header">
        ${logo()}
        <button class="sidebar-collapse-toggle icon-button" data-collapse aria-label="Toggle sidebar width" aria-expanded="${!state.collapsed}">
          ${icon('panel', 18)}
        </button>
      </div>

      <div class="sidebar-action-wrap">
        <a class="new-analysis-pill-btn ${active === 'compose' ? 'active' : ''}" href="/workspace?new=1">
          ${icon('plus', 16)}
          <span>New Analysis</span>
        </a>
      </div>

      <nav class="sidebar-nav-list" aria-label="Workspace views">
        <a href="/history" class="sidebar-nav-item ${active === 'history' ? 'active' : ''}" title="Projects">
          ${icon('folder', 18)}
          <span>Projects</span>
        </a>
        <a href="/examples" class="sidebar-nav-item ${active === 'examples' ? 'active' : ''}" title="Examples">
          ${icon('grid', 18)}
          <span>Examples</span>
        </a>
        <a href="/benchmarks" class="sidebar-nav-item ${active === 'benchmarks' ? 'active' : ''}" title="Benchmarks">
          ${icon('chart', 18)}
          <span>Benchmarks</span>
        </a>
      </nav>

      <div class="sidebar-bottom-section">
        <button class="sidebar-nav-item settings-btn" data-settings title="Settings">
          ${icon('settings', 18)}
          <span>Settings</span>
        </button>
      </div>
    </aside>

    <!-- Main Workspace Column -->
    <div class="app-workspace-body">
      <!-- Top Action Bar matching Image 1 & Image 2 -->
      <header class="workspace-top-bar">
        <div class="top-bar-left">
          <button class="icon-button mobile-workspace-menu" data-sidebar aria-label="Open sidebar navigation" aria-expanded="${state.sidebarOpen}">
            ${icon('menu', 20)}
          </button>
          ${backLink
            ? `<a class="workspace-back-link" href="${esc(backLink.href || '/workspace?new=1')}">
                <span class="back-arrow">←</span>
                <span class="back-title">${esc(backLink.label)}</span>
              </a>`
            : `<span class="workspace-view-label">New analysis</span>`}
        </div>

        ${active === 'compose'
          ? ''
          : `<div class="top-bar-right">
              <button class="top-share-btn" data-share aria-label="Share analysis" title="Share analysis link">
                ${icon('share', 15)}
                <span>Share</span>
              </button>
              <a class="run-analysis-pill-btn" href="/workspace?new=1">
                ${icon('plus', 13)}
                <span>New Analysis</span>
              </a>
            </div>`}
      </header>

      <!-- Main Workspace Scrollable Viewport -->
      <main id="main" class="workspace-main-viewport">
        ${content}
      </main>
    </div>
  </div>`;
}

// ---------------------------------------------------------------- New Analysis Form
function form(product = null) {
  formProduct = product;
  state.product = product;
  state.analysis = null;
  document.title = 'New Analysis — PRISM';
  const c = state.config || {};
  const live = c.providers?.navigator;

  const stored = product || {
    name: '',
    description: '',
    one_liner: '',
    features: [],
    target_personas: [],
    operational_context: '',
  };

  const formContent = `
  <div class="new-analysis-view chat-start-view">
    <div class="new-analysis-header">
      <span class="composer-brand-mark">${mark}</span>
      <h1 class="view-main-title" tabindex="-1">What are you building?</h1>
      <p>Start with a product idea to explore its risks and what to test.</p>
    </div>

    <form id="analysis-form" class="clean-form-container idea-composer">
      <div class="composer-main-fields">
        <label for="product-name" class="sr-only">Product name</label>
        <input id="product-name" name="name" class="composer-name-input" required maxlength="160" placeholder="Name your idea" value="${esc(stored.name)}">
        <label for="product-description" class="sr-only">Describe the product idea</label>
        <textarea id="product-description" name="description" class="composer-prompt-input" rows="5" required minlength="20" maxlength="10000" placeholder="What are you building, and who will use it?">${esc(stored.description)}</textarea>
      </div>

      <details class="form-details-accordion composer-options" ${product ? 'open' : ''}>
        <summary class="details-summary-row">
          <span>${icon('plus', 15)} Add details and research options</span>
          ${icon('plus', 16)}
        </summary>
        <div class="details-fields-grid">
          <div class="form-group">
            <label for="product-pitch" class="form-label">One-Line Value Proposition</label>
            <input id="product-pitch" name="one_liner" class="form-input" maxlength="500" value="${esc(stored.one_liner)}" placeholder="Automated pet feeding with remote monitoring">
          </div>

          <div class="form-group">
            <label for="product-features" class="form-label">
              Key Features
              <span class="label-hint">One per line: Feature Name — Description</span>
            </label>
            <textarea id="product-features" name="features" class="form-textarea" rows="3">${esc(stored.features.map((f) => f.name + ' — ' + f.description).join('\n'))}</textarea>
          </div>

          <div class="form-group">
            <label for="product-personas" class="form-label">
              Target Personas
              <span class="label-hint">One per line: Persona Name — Context</span>
            </label>
            <textarea id="product-personas" name="personas" class="form-textarea" rows="2">${esc(stored.target_personas.map((p) => p.name + ' — ' + p.role_or_context).join('\n'))}</textarea>
          </div>

          <div class="form-group">
            <label for="product-context" class="form-label">Operating Environment</label>
            <textarea id="product-context" name="context" class="form-textarea" rows="2" placeholder="e.g. Kitchen or laundry room; temperature 60-85°F, ambient relative humidity 40-80%">${esc(stored.operational_context || '')}</textarea>
          </div>
          <div class="execution-options-card">
            <div class="option-col">
              <label class="form-label">Execution Engine</label>
              <select name="provider" id="provider" class="form-select">
                <option value="navigator" ${!live ? 'disabled' : ''}>Live Agent · UF NaviGator (70B)${!live ? ' (no key)' : ''}</option>
                <option value="mock" ${!live ? 'selected' : ''}>Offline Smoke Test (Deterministic)</option>
              </select>
            </div>
            <div class="option-col">
              <label class="form-label">Evidence Gathering</label>
              <select name="web_search" id="web-search" class="form-select" ${!live ? 'disabled' : ''}>
                <option value="off">Dataset Pool Only</option>
                <option value="serper" ${!c.providers?.serper ? 'disabled' : ''} ${c.default_search === 'serper' ? 'selected' : ''}>Serper Web Search${!c.providers?.serper ? ' (no key)' : ''}</option>
                <option value="brave" ${!c.providers?.brave ? 'disabled' : ''} ${c.default_search === 'brave' ? 'selected' : ''}>Brave Search${!c.providers?.brave ? ' (no key)' : ''}</option>
                <option value="duckduckgo">DuckDuckGo · Free / No key</option>
              </select>
            </div>
          </div>
        </div>
      </details>

      <div class="form-submit-footer">
        <span class="composer-status">${c.pool_available ? 'Evidence pool connected' : 'Ready for a local analysis'}</span>
        <button class="button primary composer-send-button" type="submit" id="run-button">
          <span>Analyze idea</span>
          ${icon('arrow', 16)}
        </button>
      </div>

      <div id="form-error" role="alert"></div>
    </form>

  </div>`;

  shell('compose', formContent);
  if (!live && document.querySelector('#web-search')) {
    document.querySelector('#web-search').value = 'off';
  }
}

function productFromForm(formEl) {
  const d = new FormData(formEl);
  const base = formProduct || {};
  const split = (text) => text.split(/\s+—\s+/);
  const description = d.get('description').trim();

  return {
    ...base,
    id: base.id || 'prod_' + crypto.randomUUID().replaceAll('-', '').slice(0, 12),
    name: d.get('name').trim(),
    description,
    one_liner: d.get('one_liner').trim() || short(description, 200),
    operational_context: d.get('context').trim() || null,
    features: d
      .get('features')
      .split('\n')
      .map((s) => s.trim())
      .filter(Boolean)
      .map((line, i) => {
        const [name, ...rest] = split(line);
        const original = base.features?.find((f) => f.name === name);
        return {
          ...original,
          id: original?.id || 'feature_' + (i + 1),
          name,
          description: rest.join(' — ') || name,
          critical_dependencies: original?.critical_dependencies || [],
        };
      }),
    target_personas: d
      .get('personas')
      .split('\n')
      .map((s) => s.trim())
      .filter(Boolean)
      .map((line, i) => {
        const [name, ...rest] = split(line);
        const original = base.target_personas?.find((p) => p.name === name);
        return {
          ...original,
          id: original?.id || 'persona_' + (i + 1),
          name,
          role_or_context: rest.join(' — ') || name,
        };
      }),
  };
}

// Product Header Row inside the Workspace View (Matching Image 1 & 2)
function workspaceProductHeader(analysis, product) {
  const pId = product?.id || 'prod_pet_feeder';
  const pName = titles[pId] || product?.name || analysis.report.product_name;
  const pDesc = pId === 'prod_pet_feeder'
    ? 'Automated pet feeding and remote monitoring'
    : (storySubtitles[pId] || product?.one_liner || short(analysis.report.executive_summary, 120));

  const iconName = pId.includes('feeder')
    ? 'paw'
    : pId.includes('backpack')
      ? 'backpack'
      : pId.includes('laundry')
        ? 'laundry'
        : 'sparkle';

  return `
  <div class="workspace-product-hero-card">
    <div class="product-hero-left">
      <div class="product-icon-container">
        <span class="product-icon-symbol">${icon(iconName, 24)}</span>
      </div>
      <div class="product-title-block">
        <h1 class="product-main-heading" tabindex="-1">${esc(pName)}</h1>
        <p class="product-subheading">${esc(pDesc)}</p>
      </div>
    </div>
  </div>`;
}

function renderAnalysis(analysis, product, marketing = false) {
  state.analysis = analysis;
  state.product = product;
  document.title = `${analysis.report.product_name} — PRISM Workspace`;

  const backLink = { label: 'New analysis', href: '/workspace?new=1' };

  const content = `
  <div class="analysis-results-container">
    ${workspaceProductHeader(analysis, product)}
    <div id="results" class="results-viewport-area">
      ${resultsMarkup(analysis, state)}
    </div>
  </div>`;

  if (marketing) {
    document.body.className = 'marketing';
    app.innerHTML = `
    ${header('examples')}
    <main id="main" class="section example-detail-page">
      <a class="back-nav-link" href="/examples">← Back to Example Library</a>
      <div class="example-detail-content">
        ${content}
      </div>
    </main>
    ${footer()}`;
  } else {
    shell('new', content, backLink, product);
  }

  bindResults();
}

function bindResults() {
  cleanup();
  cleanup = () => {};
  if (state.tab === 'Risk Chain') {
    cleanup = initGraph(state.analysis.report);
  }
}

function refreshResults(focus = false) {
  const el = document.querySelector('#results');
  if (!el || !state.analysis) return;
  el.innerHTML = resultsMarkup(state.analysis, state);
  bindResults();
  if (focus) {
    document.querySelector('[role="tab"][aria-selected="true"]')?.focus({ preventScroll: true });
  }
}

async function ensurePool() {
  if (state.pool) return;
  try {
    state.pool = await api('/api/pool');
    if (state.tab === 'Evidence') refreshResults();
  } catch {
    // Evidence view remains functional without pool metadata
  }
}

async function exampleDetail(id, version) {
  const d = await api('/api/examples/' + encodeURIComponent(id));
  if (version !== routeVersion) return;
  if (d.analysis) {
    renderAnalysis(d.analysis, d.product, false);
  } else {
    document.body.className = 'marketing';
    app.innerHTML = `
    ${header('examples')}
    <main id="main" class="section example-detail-page">
      <a class="back-nav-link" href="/examples">← All examples</a>
      <div class="concept-layout">
        <div>
          <span class="subhead-small">PRODUCT SPECIFICATION</span>
          <h1 tabindex="-1">${esc(d.product.name)}</h1>
          <p class="lead">${esc(d.product.description)}</p>
          ${buttonLink('Analyze with PRISM', '/workspace?example=' + encodeURIComponent(id))}
        </div>
        ${illustration(id)}
      </div>
      ${empty('No saved analysis yet', 'Run a new PRISM analysis to inspect assumptions, evidence, and risk chains.')}
    </main>
    ${footer()}`;
  }
}

function progressView(job) {
  document.title = `Analyzing ${job.product.name} — PRISM`;
  shell(
    'new',
    `
    <div class="run-progress-view">
      <span class="subhead-small">${job.provider === 'mock' ? 'OFFLINE SMOKE TEST' : 'LIVE AGENT REASONING ENGINE'}</span>
      <h1 tabindex="-1" class="progress-product-title">${esc(job.product.name)}</h1>
      <div id="progress-content" class="progress-content-panel"></div>
      <a class="text-link" href="/history">View run history ${icon('arrow', 14)}</a>
    </div>`
  );
  updateProgress(job);
}

const stageLabels = {
  queued: 'Queued',
  preparing: 'Preparing isolated evidence snapshot',
  assumptions: 'Extracting implicit assumptions',
  evidence: 'Investigating dataset pool & web research',
  risk_chain: 'Simulating compounding risk tree (LATS)',
  verification: 'Executing citation verification audits',
  test_plans: 'Designing actionable validation tests',
  completed: 'Completed',
  failed: 'Execution halted',
  interrupted: 'Interrupted',
};

function updateProgress(job) {
  const el = document.querySelector('#progress-content');
  if (!el) return;
  const isFailed = ['failed', 'interrupted'].includes(job.status);

  el.innerHTML = `
  <div class="progress-active-stage-card ${isFailed ? 'failed' : ''}">
    <div class="stage-icon-wrap">
      ${isFailed ? icon('close', 24) : '<div class="loader-pulse"></div>'}
    </div>
    <div class="stage-info-text">
      <h2>${esc(stageLabels[job.stage] || job.status)}</h2>
      <p role="status">${esc(job.detail)}</p>
    </div>
  </div>

  <div class="progress-meta-info">
    <span>${job.provider === 'mock' ? 'Deterministic smoke test' : 'NaviGator (70B) · Budget bounded'}</span>
    <span>Started ${esc(date(job.created_at))}</span>
  </div>

  <ol class="progress-event-timeline">
    ${(job.events || [])
      .slice(-6)
      .map(
        (e) => `
      <li>
        <span class="event-time">${esc(new Date(e.at).toLocaleTimeString())}</span>
        <div class="event-desc">
          <strong>${esc(stageLabels[e.stage] || e.stage)}</strong>
          <p>${esc(e.detail)}</p>
        </div>
      </li>`
      )
      .join('')}
  </ol>

  ${isFailed ? buttonLink('Start New Analysis', '/workspace') : ''}`;
}

async function followRun(id, version) {
  try {
    const job = await api('/api/runs/' + encodeURIComponent(id));
    if (version !== routeVersion) return;
    if (job.status === 'completed') {
      renderAnalysis(job.result, job.product);
      announce('Analysis complete');
      return;
    }
    if (!document.querySelector('#progress-content')) progressView(job);
    else updateProgress(job);

    if (['queued', 'running'].includes(job.status)) {
      pollTimer = setTimeout(() => followRun(id, version), 2000);
    }
  } catch (e) {
    if (version !== routeVersion) return;
    const el = document.querySelector('#progress-content');
    if (el) {
      el.innerHTML = notice(`${esc(e.message)} <button class="button small-btn" data-resume-run="${esc(id)}">Reconnect</button>`, 'warning');
    }
  }
}

async function history(version) {
  const jobs = await api('/api/runs');
  if (version !== routeVersion) return;
  document.title = 'Saved Projects — PRISM';

  const completedCount = jobs.filter((j) => j.status === 'completed').length;
  const runningCount = jobs.filter((j) => ['running', 'queued'].includes(j.status)).length;

  shell(
    'history',
    `
    <div class="history-view-container">
      <div class="history-header-card">
        <div class="history-header-left">
          <div class="history-eyebrow-row">
            <span class="subhead-small">WORKSPACE STORAGE</span>
            <span class="history-count-badge">${jobs.length} Saved Analysis${jobs.length === 1 ? '' : 'es'}</span>
          </div>
          <h1 class="history-title" tabindex="-1">Saved Projects</h1>
          <p class="history-subtitle">Browse, search, and reopen your saved product investigations, causal risk models, and verification traces.</p>
        </div>
        <div class="history-header-actions">
          <a class="history-new-btn" href="/workspace?new=1">
            ${icon('plus', 16)}
            <span>New Analysis</span>
          </a>
        </div>
      </div>

      ${
        jobs.length
          ? `
      <!-- Quick Stats Ribbon -->
      <div class="history-stats-grid">
        <div class="history-stat-card">
          <div class="history-stat-icon-wrap violet">
            ${icon('folder', 20)}
          </div>
          <div class="history-stat-data">
            <span class="history-stat-label">Total Projects</span>
            <strong class="history-stat-val">${jobs.length}</strong>
          </div>
        </div>
        <div class="history-stat-card">
          <div class="history-stat-icon-wrap green">
            ${icon('check', 20)}
          </div>
          <div class="history-stat-data">
            <span class="history-stat-label">Completed Analyses</span>
            <strong class="history-stat-val">${completedCount}</strong>
          </div>
        </div>
        <div class="history-stat-card">
          <div class="history-stat-icon-wrap blue">
            ${icon('database', 20)}
          </div>
          <div class="history-stat-data">
            <span class="history-stat-label">Evidence Engine</span>
            <strong class="history-stat-val">Empirical + Web</strong>
          </div>
        </div>
        <div class="history-stat-card">
          <div class="history-stat-icon-wrap purple">
            ${icon('cpu', 20)}
          </div>
          <div class="history-stat-data">
            <span class="history-stat-label">Reasoning Engine</span>
            <strong class="history-stat-val">PRISM Multi-Agent</strong>
          </div>
        </div>
      </div>

      <!-- Search and Filter Bar -->
      <div class="history-controls-bar">
        <div class="history-search-wrap">
          <span class="history-search-icon">${icon('search', 16)}</span>
          <input type="search" id="project-search-input" class="history-search-input" placeholder="Search saved projects by name, features, or keywords..." aria-label="Search saved projects" autocomplete="off" />
          <button id="project-search-clear" class="history-search-clear" style="display: none;" title="Clear search">${icon('close', 14)}</button>
        </div>
        <div class="history-filters-wrap">
          <button class="history-filter-pill active" data-filter="all">All (${jobs.length})</button>
          <button class="history-filter-pill" data-filter="completed">Completed (${completedCount})</button>
          ${runningCount > 0 ? `<button class="history-filter-pill" data-filter="running">In Progress (${runningCount})</button>` : ''}
        </div>
      </div>

      <!-- Projects Grid -->
      <div id="projects-grid" class="history-projects-grid">
        ${jobs
          .map((j) => {
            const prod = j.product || {};
            const personasCount = (prod.target_personas || []).length;
            const featuresCount = (prod.features || []).length;
            const desc =
              prod.one_liner ||
              (prod.description
                ? short(prod.description, 160)
                : 'Interactive PRISM product risk investigation and counterfactual verification model.');
            const searchTerms = [
              prod.name,
              prod.one_liner,
              prod.description,
              j.provider,
              j.web_search,
              j.status,
              j.id,
            ]
              .filter(Boolean)
              .join(' ')
              .toLowerCase();

            return `
          <article class="history-project-card" data-card-id="${esc(j.id)}" data-search="${esc(searchTerms)}" data-status="${esc(j.status)}">
            <div class="project-card-header">
              <div class="project-card-icon-title">
                <div class="project-icon-box">
                  ${icon('file', 20)}
                </div>
                <div>
                  <h3 class="project-card-name">${esc(prod.name || 'Untitled Analysis')}</h3>
                  <span class="project-card-date">${icon('history', 13)} ${esc(date(j.created_at))}</span>
                </div>
              </div>
              <span class="project-status-badge ${j.status}">
                <span class="status-dot"></span>
                ${esc(human(j.status))}
              </span>
            </div>

            <p class="project-card-desc">${esc(desc)}</p>

            <div class="project-spec-pills-row">
              ${personasCount ? `<span class="proj-spec-pill" title="${personasCount} Personas">${icon('target', 12)} ${personasCount} Persona${personasCount !== 1 ? 's' : ''}</span>` : ''}
              ${featuresCount ? `<span class="proj-spec-pill" title="${featuresCount} Features">${icon('check', 12)} ${featuresCount} Feature${featuresCount !== 1 ? 's' : ''}</span>` : ''}
              <span class="proj-spec-pill" title="Evidence Search Backend">${icon('search', 12)} ${esc(human(j.web_search || 'None'))}</span>
              <span class="proj-spec-pill" title="Reasoning Engine">${icon('cpu', 12)} ${esc(j.provider === 'mock' ? 'Offline' : human(j.provider))}</span>
            </div>

            <div class="project-card-footer">
              <span class="project-card-id-label">ID: <code>${esc(j.id.slice(0, 16))}...</code></span>
              <a href="/workspace?run=${esc(j.id)}" class="project-open-link" aria-label="Open ${esc(prod.name)} analysis">
                <span>Open Analysis</span>
                ${icon('arrow', 14)}
              </a>
            </div>
          </article>`;
          })
          .join('')}
      </div>

      <!-- Empty Search Results Notice -->
      <div id="projects-search-empty" class="history-search-empty" style="display: none;">
        <div class="empty-icon">${icon('search', 28)}</div>
        <h3>No matching projects found</h3>
        <p>Try searching for a different keyword or reset your filter.</p>
        <button class="button small-btn" id="reset-search-btn">Clear Search Filter</button>
      </div>`
          : `
      <div class="empty-state" style="padding: 64px 24px; background: #FFFFFF; border: 1px dashed #CBD5E1; border-radius: var(--radius-lg); text-align: center; max-width: 680px; margin: 40px auto; box-shadow: var(--shadow-subtle);">
        <div style="width: 64px; height: 64px; border-radius: 50%; background: #EDE9FE; color: #6D28D9; display: flex; align-items: center; justify-content: center; margin: 0 auto 20px;">
          ${icon('folder', 32)}
        </div>
        <h2 style="font-size: 22px; font-weight: 700; color: var(--text-main); margin-bottom: 8px;">No Saved Projects Yet</h2>
        <p style="color: var(--text-muted); font-size: 14px; line-height: 1.6; max-width: 440px; margin: 0 auto 24px;">Run your first product analysis in the PRISM workspace to extract implicit assumptions, search live empirical recall cases, and generate counterfactual risk models.</p>
        <a class="button primary" href="/workspace?new=1" style="display: inline-flex; align-items: center; gap: 8px; padding: 12px 24px; font-size: 15px; border-radius: 8px; text-decoration: none;">
          ${icon('plus', 16)}
          <span>Start New Analysis</span>
        </a>
      </div>`
      }
    </div>`
  );

  if (jobs.length) {
    initHistoryInteractivity();
  }
}

function initHistoryInteractivity() {
  const searchInput = document.querySelector('#project-search-input');
  const searchClear = document.querySelector('#project-search-clear');
  const resetBtn = document.querySelector('#reset-search-btn');
  const filterPills = document.querySelectorAll('.history-filter-pill');
  const cards = document.querySelectorAll('.history-project-card');
  const emptyNotice = document.querySelector('#projects-search-empty');

  let activeFilter = 'all';

  function applyFilters() {
    const q = (searchInput?.value || '').toLowerCase().trim();
    if (searchClear) {
      searchClear.style.display = q ? 'flex' : 'none';
    }

    let visibleCount = 0;
    cards.forEach((card) => {
      const searchData = card.dataset.search || '';
      const status = card.dataset.status || '';

      const matchesSearch = !q || searchData.includes(q);
      const matchesFilter =
        activeFilter === 'all' ||
        (activeFilter === 'completed' && status === 'completed') ||
        (activeFilter === 'running' && ['running', 'queued'].includes(status));

      if (matchesSearch && matchesFilter) {
        card.style.display = '';
        visibleCount++;
      } else {
        card.style.display = 'none';
      }
    });

    if (emptyNotice) {
      emptyNotice.style.display = visibleCount === 0 ? 'block' : 'none';
    }
  }

  if (searchInput) {
    searchInput.addEventListener('input', applyFilters);
  }

  if (searchClear) {
    searchClear.addEventListener('click', () => {
      if (searchInput) searchInput.value = '';
      applyFilters();
      searchInput?.focus();
    });
  }

  if (resetBtn) {
    resetBtn.addEventListener('click', () => {
      if (searchInput) searchInput.value = '';
      activeFilter = 'all';
      filterPills.forEach((p) => p.classList.toggle('active', p.dataset.filter === 'all'));
      applyFilters();
      searchInput?.focus();
    });
  }

  filterPills.forEach((pill) => {
    pill.addEventListener('click', () => {
      filterPills.forEach((p) => p.classList.remove('active'));
      pill.classList.add('active');
      activeFilter = pill.dataset.filter;
      applyFilters();
    });
  });

  cards.forEach((card) => {
    card.addEventListener('click', (e) => {
      if (e.target.closest('a')) return;
      const runId = card.dataset.cardId;
      if (runId) navigate(`/workspace?run=${encodeURIComponent(runId)}`);
    });
  });
}

// ---------------------------------------------------------------- Benchmarks View
const metricDefs = [
  ['grounding_rate', 'Verified Grounding', 'percent'],
  ['real_failure_recall', 'Empirical Recall', 'percent'],
  ['average_compounding_depth', 'Mean Step Depth', 'number'],
  ['taxonomy_entropy', 'Taxonomy Entropy', 'number'],
  ['hallucination_rate', 'Flagged / Unverified', 'percent'],
];

function formatMetricVal(v, type) {
  return typeof v === 'number'
    ? type === 'percent'
      ? (v * 100).toFixed(1) + '%'
      : v.toFixed(2)
    : 'Not recorded';
}

async function benchmarks(version, id) {
  const d = await api('/api/benchmarks' + (id ? '?run=' + encodeURIComponent(id) : ''));
  if (version !== routeVersion) return;
  document.title = 'Quantitative Benchmarks — PRISM';
  const b = d.selected;

  shell(
    'benchmarks',
    `
    <div class="benchmarks-view-container">
      <div class="view-header-row">
        <div>
          <h1 tabindex="-1">Quantitative Benchmarks</h1>
          <p class="muted">Compare PRISM and baseline results on past product failures.</p>
        </div>
      </div>

      <!-- Empirical 15-Product Benchmark Evaluation Leaderboard -->
      <div class="benchmark-empirical-card">
        <div style="display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 12px; margin-bottom: 8px;">
          <div>
            <h2>Empirical 15-Product Evaluation Leaderboard</h2>
            <p class="subtitle" style="margin-bottom: 0;">Direct apple-to-apple comparison across 105 blind evaluation runs (15 hardware &amp; medical products &times; 7 systems, 5 risks each, 75 risks total per model).</p>
          </div>
          <span class="badge-pill-subtle badge-pill-violet" style="font-size: 12px; padding: 4px 10px;">105 Evaluation Runs</span>
        </div>

        <div class="table-scroll-wrap" role="region" aria-label="15-Product empirical comparison table" tabindex="0" style="margin-top: 16px;">
          <table class="benchmark-full-table">
            <thead>
              <tr>
                <th style="width: 50px; text-align: center;">Rank</th>
                <th style="text-align: left;">System</th>
                <th style="text-align: right;">Evaluated Products</th>
                <th style="text-align: right;">Mode Causal Depth (steps)</th>
                <th style="text-align: right;">Cascading Ratio (% multi-step)</th>
                <th style="text-align: right;">Mode Categories Covered (/6)</th>
                <th style="text-align: right;">Avg Latency (s)</th>
                <th style="text-align: right;">Cost / Product</th>
                <th style="text-align: right;">Total Cost</th>
              </tr>
            </thead>
            <tbody>
              <tr class="highlight-row">
                <td style="text-align: center;"><span class="rank-badge rank-badge-1">1</span></td>
                <td>
                  <strong>PRISM</strong>
                  <span class="badge-pill-subtle badge-pill-violet">Research-Enabled</span>
                  <small class="muted block">21.6k Recall Cases + Serper Live Search</small>
                </td>
                <td>15</td>
                <td><span class="mode-badge-highlight">2 steps</span></td>
                <td><strong>68.0%</strong> <small class="muted">(51/75)</small></td>
                <td>2 / 6</td>
                <td>146.7 s</td>
                <td>$0.00</td>
                <td>$0.00</td>
              </tr>
              <tr>
                <td style="text-align: center;"><span class="rank-badge rank-badge-2">2</span></td>
                <td>
                  <strong>PRISM-no_help</strong>
                  <span class="badge-pill-subtle badge-pill-slate">Input-Only</span>
                  <small class="muted block">Zero External Search / Database</small>
                </td>
                <td>15</td>
                <td>1 step</td>
                <td><strong>58.7%</strong> <small class="muted">(44/75)</small></td>
                <td>2 / 6</td>
                <td>77.1 s</td>
                <td>$0.00</td>
                <td>$0.00</td>
              </tr>
              <tr>
                <td style="text-align: center;"><span class="rank-badge rank-badge-other">3</span></td>
                <td>
                  <strong>Gemini 3.8 Flash (High)</strong>
                  <small class="muted block">Google DeepMind</small>
                </td>
                <td>15</td>
                <td>1 step</td>
                <td>32.0% <small class="muted">(24/75)</small></td>
                <td>3 / 6</td>
                <td>56.2 s</td>
                <td>$0.0032</td>
                <td>$0.0486</td>
              </tr>
              <tr>
                <td style="text-align: center;"><span class="rank-badge rank-badge-other">4</span></td>
                <td>
                  <strong>llama-3.3-70b-instruct</strong>
                  <small class="muted block">Meta / Groq</small>
                </td>
                <td>15</td>
                <td>1 step</td>
                <td>24.0% <small class="muted">(18/75)</small></td>
                <td>2 / 6</td>
                <td>25.5 s</td>
                <td>$0.0007</td>
                <td>$0.0109</td>
              </tr>
              <tr>
                <td style="text-align: center;"><span class="rank-badge rank-badge-other">5</span></td>
                <td>
                  <strong>GPT-OSS 120B</strong>
                  <small class="muted block">Open Source Foundry</small>
                </td>
                <td>15</td>
                <td>1 step</td>
                <td>13.3% <small class="muted">(10/75)</small></td>
                <td>4 / 6</td>
                <td>5.4 s</td>
                <td>$0.0023</td>
                <td>$0.0345</td>
              </tr>
              <tr>
                <td style="text-align: center;"><span class="rank-badge rank-badge-other">6</span></td>
                <td>
                  <strong>Claude Sonnet 4.6</strong>
                  <small class="muted block">Anthropic (Thinking Enabled)</small>
                </td>
                <td>15</td>
                <td>1 step</td>
                <td>12.0% <small class="muted">(9/75)</small></td>
                <td>4 / 6</td>
                <td>50.9 s</td>
                <td>$0.0904</td>
                <td>$1.3559</td>
              </tr>
              <tr>
                <td style="text-align: center;"><span class="rank-badge rank-badge-other">7</span></td>
                <td>
                  <strong>Claude Opus 4.6</strong>
                  <small class="muted block">Anthropic (Thinking Enabled)</small>
                </td>
                <td>15</td>
                <td>1 step</td>
                <td>8.0% <small class="muted">(6/75)</small></td>
                <td>4 / 6</td>
                <td>52.2 s</td>
                <td>$0.4715</td>
                <td>$7.0720</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Special Distribution & Causal Analysis Card -->
      <div class="benchmark-empirical-card">
        <div style="display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 12px; margin-bottom: 8px;">
          <div>
            <h2>The Distribution Behind PRISM's 2-Step Mode</h2>
            <p class="subtitle" style="margin-bottom: 0;">Empirical causal step distribution across all 75 failure risks generated by PRISM across 15 products.</p>
          </div>
          <span class="badge-pill-subtle badge-pill-violet" style="font-size: 12px; padding: 4px 10px;">Statistical Mode: 2 Steps</span>
        </div>

        <div class="mode-distribution-container">
          <!-- Subcard 1: PRISM Distribution Table & Bars -->
          <div class="distribution-subcard">
            <h3>PRISM Causal Step Distribution (75 Risks)</h3>
            <p>Every risk is modeled as a causal propagation graph. PRISM is the only evaluated system where multi-hop propagation is the absolute statistical mode.</p>

            <div style="margin: 16px 0;">
              <div class="dist-bar-row">
                <span class="dist-bar-label">2 Steps:</span>
                <div class="dist-bar-track">
                  <div class="dist-bar-fill highlight" style="width: 45.3%;"></div>
                </div>
                <span class="dist-bar-value">34 risks (45.3%)</span>
              </div>
              <div class="dist-bar-row">
                <span class="dist-bar-label">1 Step:</span>
                <div class="dist-bar-track">
                  <div class="dist-bar-fill" style="width: 32.0%;"></div>
                </div>
                <span class="dist-bar-value">24 risks (32.0%)</span>
              </div>
              <div class="dist-bar-row">
                <span class="dist-bar-label">3 Steps:</span>
                <div class="dist-bar-track">
                  <div class="dist-bar-fill highlight" style="width: 21.3%; background: #A78BFA;"></div>
                </div>
                <span class="dist-bar-value">16 risks (21.3%)</span>
              </div>
              <div class="dist-bar-row">
                <span class="dist-bar-label">4 Steps:</span>
                <div class="dist-bar-track">
                  <div class="dist-bar-fill highlight" style="width: 1.3%; background: #C4B5FD;"></div>
                </div>
                <span class="dist-bar-value">1 risk (1.3%)</span>
              </div>
            </div>

            <table class="distribution-table">
              <thead>
                <tr>
                  <th>Causal Depth</th>
                  <th style="text-align: right;">Risks Count</th>
                  <th style="text-align: right;">Percentage</th>
                  <th style="text-align: left;">Escalation Pattern</th>
                </tr>
              </thead>
              <tbody>
                <tr class="highlight">
                  <td><strong>2 Steps (Mode)</strong></td>
                  <td><strong>34</strong></td>
                  <td><strong>45.3%</strong></td>
                  <td style="font-size: 12px;">Trigger &rarr; Intermediate State &rarr; Failure</td>
                </tr>
                <tr>
                  <td>1 Step</td>
                  <td>24</td>
                  <td>32.0%</td>
                  <td style="font-size: 12px;">Trigger &rarr; Direct Failure (Single-Hop)</td>
                </tr>
                <tr>
                  <td>3 Steps</td>
                  <td>16</td>
                  <td>21.3%</td>
                  <td style="font-size: 12px;">Multi-Stage Cascading Propagation</td>
                </tr>
                <tr>
                  <td>4 Steps</td>
                  <td>1</td>
                  <td>1.3%</td>
                  <td style="font-size: 12px;">Deep Complex Escalation Chain</td>
                </tr>
              </tbody>
            </table>

            <div class="dist-stat-callout">
              <div>
                <span style="font-size: 12px; color: var(--text-muted); text-transform: uppercase; font-weight: 600; display: block;">Multi-Step Cascading Total (&ge; 2 Steps)</span>
                <strong>51 / 75 Risks (68.0%)</strong>
              </div>
              <span class="badge-pill-subtle badge-pill-violet" style="font-size: 12px;">2.1&times; Foundation Model Avg</span>
            </div>
          </div>

          <!-- Subcard 2: Architectural Analysis & Why Mode = 2 / 6 Categories -->
          <div class="distribution-subcard">
            <h3>Causal Depth vs. Foundation Models &amp; Category Focus</h3>
            <ul class="explanation-list">
              <li>
                <strong>Why Foundation Models Mode at 1 Step:</strong>
                All general-purpose LLMs evaluated mode at <strong>1 step</strong> (Claude Opus: 92.0%, Claude Sonnet: 88.0%, GPT-OSS: 86.7%, Llama 3.3: 76.0%, Gemini 3.8: 68.0%). They generate 1-hop direct assertions (<em>&ldquo;A causes Failure&rdquo;</em>), bypassing the intermediate physical transitions where preventive engineering controls must be installed.
              </li>
              <li>
                <strong>The Value of PRISM's 2-Step Mode:</strong>
                PRISM's counterfactual engine forces multi-hop propagation (<em>&ldquo;A &rarr; B &rarr; Failure&rdquo;</em>), systematically isolating root triggers from intermediate compounding phenomena (e.g. <em>thermal drift &rarr; sensor uncalibration &rarr; runaway</em>), revealing the exact intervention points for reliability teams.
              </li>
              <li>
                <strong>Why Mode = 2 Categories / 6 is Structurally Sound:</strong>
                Real-world field recalls are overwhelmingly concentrated in <em>Physical</em> and <em>Integration</em> mechanics (thermal, electrical, mechanical, and material degradation). Foundation models prompt-engineer artificial spread across 4+ categories to satisfy superficial quotas, whereas PRISM concentrates on the high-severity physical failure vectors that actually cause recalls.
              </li>
            </ul>
          </div>
        </div>
      </div>


      ${
        !b
          ? empty('No benchmark scorecards recorded', 'Run the benchmark CLI (.venv/bin/python benchmarks/run_evals.py) to save evaluations.')
          : `
      <div class="benchmark-picker-card">
        <label for="benchmark-select" class="picker-label">Saved Evaluation Run:</label>
        <select id="benchmark-select" class="benchmark-run-select">
          ${d.runs
            .map(
              (r) => `
            <option value="${esc(r.id)}" ${r.id === b.id ? 'selected' : ''}>
              ${esc(date(r.timestamp))} · ${esc(r.provider)} · ${r.products.length} product${r.products.length !== 1 ? 's' : ''}
            </option>`
            )
            .join('')}
        </select>
        <div class="picker-badges">
          <span class="status-chip-subtle">${esc(human(b.evaluation_mode))}</span>
          <span class="status-chip-subtle">${esc(human(b.analysis_status))}</span>
        </div>
      </div>

      <!-- Main Benchmark Table -->
      <div class="benchmark-scorecards-grid">
        ${b.products
          .map(
            (p) => `
          <div class="benchmark-product-card">
            <h3 class="product-card-title">${esc(p.product_name)}</h3>
            <div class="table-scroll-wrap" role="region" aria-label="Benchmark comparison table" tabindex="0">
              <table class="benchmark-full-table">
                <thead>
                  <tr>
                    <th>Method</th>
                    ${metricDefs.map(([, label]) => `<th>${label}</th>`).join('')}
                  </tr>
                </thead>
                <tbody>
                  ${['prism', 'baseline']
                    .map(
                      (k) => `
                    <tr class="${k === 'prism' ? 'highlight-row' : ''}">
                      <td>
                        <strong>${esc(p[k].system_name || human(k))}</strong>
                        <small class="muted block">${esc(human(p[k].conditions?.status || ''))}</small>
                      </td>
                      ${metricDefs.map(([key, , type]) => `<td>${formatMetricVal(p[k][key], type)}</td>`).join('')}
                    </tr>`
                    )
                    .join('')}
                </tbody>
              </table>
            </div>

            <details class="benchmark-conditions-disclosure">
              <summary>
                <span>View Evaluation Conditions & Trace</span>
                ${icon('plus', 14)}
              </summary>
              <div class="conditions-grid-content">
                ${['prism', 'baseline']
                  .map((k) => {
                    const c = p[k].conditions || {};
                    return `
                  <div class="cond-block">
                    <h4>${esc(p[k].system_name || human(k))}</h4>
                    <dl class="cond-meta">
                      <div><dt>Evidence citations</dt><dd>${c.source_count ?? 0}</dd></div>
                      <div><dt>Web searches</dt><dd>${c.web_queries ?? 0}</dd></div>
                      <div><dt>Dataset queries</dt><dd>${c.pool_queries ?? 0}</dd></div>
                      <div><dt>Scenarios generated</dt><dd>${p[k].total_trajectories_or_scenarios ?? 'Not recorded'}</dd></div>
                    </dl>
                  </div>`;
                  })
                  .join('')}
              </div>
            </details>
          </div>`
          )
          .join('')}
      </div>`
      }
    </div>`
  );
}

// ---------------------------------------------------------------- Routing
async function navigate(url, replace = false) {
  const target = new URL(url, location.origin);
  if (replace) historyReplace(target.href);
  else window.history.pushState({}, '', target.href);
  await renderRoute(true);
}

function historyReplace(target) {
  const urlStr = typeof target === 'string' ? target : target.href;
  window.history.replaceState({}, '', urlStr);
}

export async function renderRoute(focus = false) {
  const version = ++routeVersion;
  clearTimeout(pollTimer);
  cleanup();
  cleanup = () => {};
  state.sidebarOpen = false;
  state.tab = 'Overview';
  state.graphAssumption = null;
  state.evidenceFilter = 'all';
  state.evidenceQuery = '';
  state.analysis = null;

  const url = new URL(location.href);
  const path = url.pathname;

  try {
    if (path === '/') home();
    else if (path === '/about') about();
    else if (path === '/examples') examples();
    else if (path.startsWith('/examples/')) {
      loading(false);
      await exampleDetail(path.split('/')[2], version);
    } else if (path === '/workspace' || path === '/report.html') {
      const isNew = url.searchParams.has('new');
      const id = url.searchParams.get('example');
      const run = url.searchParams.get('run');
      if (run) {
        loading(true);
        await followRun(run, version);
      } else if (isNew || !id) {
        form(null);
      } else {
        const prod = state.examples.find((p) => p.id === id) || state.examples[0];
        if (prod) {
          loading(true);
          try {
            const data = await api('/api/examples/' + encodeURIComponent(prod.id));
            if (data.analysis) {
              renderAnalysis(data.analysis, data.product, false);
            } else {
              form(prod);
            }
          } catch {
            form(prod);
          }
        } else {
          form(null);
        }
      }
    } else if (path === '/history') {
      loading(true);
      await history(version);
    } else if (path === '/benchmarks') {
      loading(true);
      await benchmarks(version, url.searchParams.get('run'));
    } else {
      document.body.className = 'marketing';
      app.innerHTML = `
      ${header()}
      <main id="main" class="section">
        ${empty('Page not found', 'Return to PRISM home to start exploring.', buttonLink('Go Home', '/'))}
      </main>
      ${footer()}`;
    }

    if (version !== routeVersion) return;
    if (url.hash) {
      requestAnimationFrame(() => document.getElementById(url.hash.slice(1))?.scrollIntoView());
    } else {
      window.scrollTo(0, 0);
      if (focus) document.querySelector('h1')?.focus({ preventScroll: true });
    }
  } catch (e) {
    if (version !== routeVersion) return;
    shell(
      'new',
      `
      <div class="route-error-wrap">
        ${empty('This view could not load', e.message)}
        <button class="button secondary" data-retry>Try again ${icon('reset', 16)}</button>
      </div>`
    );
  }
}

function loading(isWorkspace) {
  if (isWorkspace) {
    shell(
      'new',
      `
      <div class="page-loading-wrap" role="status">
        <div class="loader-spinner"></div>
        <p>Opening research workspace…</p>
      </div>`
    );
  } else {
    document.body.className = 'marketing';
    app.innerHTML = `
    ${header()}
    <main id="main" class="section page-loading-wrap" role="status">
      <div class="loader-spinner"></div>
      <p>Loading...</p>
    </main>`;
  }
}

function goTab(tabName, focus = false) {
  state.tab = tabName;
  refreshResults(focus);
  if (tabName === 'Evidence') ensurePool();
}

// ---------------------------------------------------------------- Global Event Listeners
app.addEventListener('click', async (e) => {
  const b = e.target.closest('button, a.starter-pill-btn, div[data-filter], div[data-risk]');
  if (!b) return;

  if (b.hasAttribute('data-demo')) {
    e.preventDefault();
    openDemo();
  }
  if (b.hasAttribute('data-mobile-menu')) {
    const nav = document.querySelector('.mobile-nav-drawer');
    if (nav) {
      nav.hidden = !nav.hidden;
      b.setAttribute('aria-expanded', String(!nav.hidden));
    }
  }
  if (b.classList.contains('story-nav-pill')) {
    const idx = Number(b.dataset.storyIdx);
    document.querySelectorAll('.story-nav-pill').forEach((btn, i) => btn.classList.toggle('active', i === idx));
    document.querySelectorAll('.carousel-indicators-row .indicator-dot').forEach((dot, i) => dot.classList.toggle('active', i === idx));
    const card = document.querySelectorAll('.story-product-card')[idx];
    card?.scrollIntoView({ behavior: 'smooth', inline: 'start', block: 'nearest' });
  }
  if (b.hasAttribute('data-workflow')) {
    const index = Number(b.dataset.workflow);
    showWorkflow(index);
    if (e.detail === 0) document.getElementById(`wf-tab-${index}`).focus();
  }
  if (b.hasAttribute('data-carousel')) {
    slideCarousel(Number(b.dataset.carousel));
  }
  if (b.hasAttribute('data-collapse')) {
    if (window.innerWidth <= 760) {
      state.sidebarOpen = false;
      document.body.classList.remove('sidebar-open');
    } else {
      state.collapsed = !state.collapsed;
      document.body.classList.toggle('sidebar-collapsed', state.collapsed);
      b.setAttribute('aria-expanded', String(!state.collapsed));
    }
  }
  if (b.hasAttribute('data-sidebar')) {
    state.sidebarOpen = !state.sidebarOpen;
    document.body.classList.toggle('sidebar-open', state.sidebarOpen);
  }
  if (b.dataset.tab) {
    goTab(b.dataset.tab, true);
  }
  if (b.dataset.filter) {
    state.evidenceFilter = b.dataset.filter;
    if (state.tab !== 'Evidence') goTab('Evidence');
    else refreshResults();
  }
  if (b.dataset.risk) {
    const t = state.analysis?.report?.failure_trajectories.find((tr) => tr.id === b.dataset.risk);
    if (t) {
      state.graphAssumption = t.trigger_assumption_id;
      goTab('Risk Chain');
    }
  }
  if (b.dataset.evidence) {
    state.evidenceFilter = 'all';
    state.evidenceQuery = '';
    goTab('Evidence');
    const detail = document.getElementById('evidence-' + b.dataset.evidence);
    if (detail) {
      detail.open = true;
      detail.scrollIntoView({ block: 'center' });
    }
  }
  if (b.dataset.testRisk) {
    goTab('Test Plans');
    const d = document.getElementById('test-' + b.dataset.testRisk);
    if (d) {
      d.scrollIntoView({ block: 'start' });
    }
  }
  if (b.hasAttribute('data-retry')) {
    renderRoute(true);
  }
  if (b.dataset.resumeRun) {
    followRun(b.dataset.resumeRun, routeVersion);
  }
  if (b.hasAttribute('data-share')) {
    if (navigator.clipboard) {
      navigator.clipboard.writeText(location.href);
      announce('Link copied to clipboard');
      const orig = b.innerHTML;
      b.innerHTML = icon('check', 16);
      setTimeout(() => (b.innerHTML = orig), 1500);
    }
  }
  if (b.hasAttribute('data-settings')) {
    alert(`PRISM Settings:\n• Default Model: ${state.config?.model || 'llama-3.3-70b-instruct'}\n• Search: ${state.config?.default_search || 'None'}\n• Dataset Pool: ${state.config?.pool_available ? 'Connected' : 'Unavailable'}`);
  }
});

document.addEventListener('click', (e) => {
  const a = e.target.closest('a');
  if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || e.button !== 0 || a.target || a.download) return;
  const url = new URL(a.href, location.href);
  if (url.origin !== location.origin || !['http:', 'https:'].includes(url.protocol)) return;
  if (url.pathname.startsWith('/api/')) return;
  if (location.pathname === url.pathname && url.hash) {
    e.preventDefault();
    history.pushState({}, '', url.href);
    const targetEl = document.getElementById(url.hash.slice(1));
    if (targetEl) targetEl.scrollIntoView({ behavior: 'smooth' });
    return;
  }
  e.preventDefault();
  navigate(url.href);
});

app.addEventListener('change', async (e) => {
  if (e.target.id === 'graph-assumption') {
    state.graphAssumption = e.target.value;
    refreshResults();
  }
  if (e.target.id === 'benchmark-select') {
    navigate('/benchmarks?run=' + encodeURIComponent(e.target.value));
  }
  if (e.target.id === 'provider') {
    const isMock = e.target.value === 'mock';
    const search = document.querySelector('#web-search');
    if (search) {
      search.disabled = isMock;
      search.value = isMock ? 'off' : state.config.default_search;
    }
  }
});

let searchDebounce;
app.addEventListener('input', (e) => {
  if (e.target.id === 'evidence-query') {
    state.evidenceQuery = e.target.value;
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(() => {
      if (state.tab !== 'Evidence') return;
      refreshResults();
      const input = document.querySelector('#evidence-query');
      input?.focus();
    }, 200);
  }
});

app.addEventListener('submit', async (e) => {
  e.preventDefault();
  if (e.target.id === 'analysis-form') {
    const button = document.querySelector('#run-button');
    const error = document.querySelector('#form-error');
    button.disabled = true;
    button.innerHTML = '<span>Starting…</span>';
    error.textContent = '';
    try {
      const d = new FormData(e.target);
      const job = await api('/api/runs', {
        method: 'POST',
        body: JSON.stringify({
          product: productFromForm(e.target),
          provider: d.get('provider'),
          web_search: d.get('web_search') || 'off',
        }),
      });
      navigate('/workspace?run=' + encodeURIComponent(job.id));
    } catch (err) {
      error.innerHTML = notice(esc(err.message), 'warning');
      button.disabled = false;
      button.innerHTML = `<span>Run Analysis</span>${icon('arrow', 16)}`;
    }
  }
  if (e.target.id === 'pool-search') {
    const output = document.querySelector('#pool-search-results');
    const button = e.target.querySelector('button');
    button.disabled = true;
    output.textContent = 'Searching indexed records…';
    try {
      const d = await api('/api/pool?q=' + encodeURIComponent(new FormData(e.target).get('query')));
      output.innerHTML = poolResults(d);
    } catch (err) {
      output.innerHTML = notice(esc(err.message), 'warning');
    } finally {
      button.disabled = false;
    }
  }
});

window.addEventListener('popstate', () => renderRoute(true));

// Initialize Application
async function init() {
  try {
    [state.config, state.examples] = await Promise.all([api('/api/config'), api('/api/examples')]);
    await renderRoute();
  } catch (e) {
    document.body.className = 'marketing';
    app.innerHTML = `
    ${header()}
    <main id="main" class="section">
      ${empty('Start the PRISM server', e.message)}
      <p class="server-command">Run <code>PYTHONPATH=src .venv/bin/python -m prism.web</code> in your terminal.</p>
      <button class="button secondary" data-retry>Try Again</button>
    </main>`;
  }
}

init();
