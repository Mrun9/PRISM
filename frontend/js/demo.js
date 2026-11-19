// PRISM Interactive Video-Style Walkthrough Demo Modal

import { esc, short, icon, illustration, sourceLink } from './ui.js';

export async function openDemo(api) {
  const dialog = document.querySelector('#demo-dialog');
  const opener = document.activeElement;
  if (!dialog) return;

  dialog.innerHTML = `
  <div class="demo-modal-shell">
    <div class="demo-modal-top">
      <div class="demo-badge-wrap">
        <span class="live-dot"></span>
        <span class="demo-eyebrow">PRISM WALKTHROUGH · 24 SECONDS</span>
      </div>
      <button class="demo-close-btn" data-demo-close aria-label="Close demo">${icon('close', 18)}</button>
    </div>
    <div class="demo-loading-state">
      <div class="loader-spinner"></div>
      <p>Loading walkthrough data...</p>
    </div>
  </div>`;

  dialog.showModal();

  let data = null;
  try {
    data = await api('/api/examples/prod_pet_feeder');
  } catch {
    // Deterministic fallback works without API
  }

  if (!dialog.open) return;

  const r = data?.analysis?.report;
  const t = data?.analysis?.trace;
  const product = data?.product;
  const pool = t?.pool_sources?.[0];
  const web = t?.web_sources?.[0];
  const trajectory = r?.failure_trajectories?.[0];
  const test = r?.risks_to_validate?.[0]?.recommended_experiment;

  const scenes = [
    {
      name: 'The Idea',
      step: '01 / SUBMISSION',
      title: '1. A product idea is submitted.',
      body: `
      <div class="demo-scene-grid">
        <div class="demo-visual-side">
          ${illustration('prod_pet_feeder', 'large')}
        </div>
        <div class="demo-info-side">
          <span class="demo-tag">INPUT PRODUCT SPECIFICATION</span>
          <h3>Smart Automatic Pet Feeder</h3>
          <p class="demo-copy">${esc(product?.one_liner || 'A scheduled pet food dispenser with Wi-Fi, optical level sensor, and companion app.')}</p>
          <div class="demo-pill-tags">
            <span>Rotary auger paddle</span>
            <span>Optical anti-jam</span>
            <span>Offline battery backup</span>
          </div>
        </div>
      </div>`,
    },
    {
      name: 'Assumptions',
      step: '02 / EXTRACTION',
      title: '2. PRISM identifies key underlying assumptions.',
      body: `
      <div class="demo-scene-statement">
        <span class="demo-tag">SURFACED ASSUMPTION</span>
        <blockquote class="demo-quote">“${esc(r?.assumptions_evaluated?.[0]?.statement || 'The feeder reliably dispenses meals while the owner is away, despite variations in kibble size.')}”</blockquote>
        <div class="demo-meta-row">
          <span class="status-chip-subtle">Category: Hardware Reliability</span>
          <span class="status-chip-subtle">Criticality: High</span>
          <span class="status-chip-subtle">Confidence: 85%</span>
        </div>
      </div>`,
    },
    {
      name: 'Dataset Pool',
      step: '03 / HELD-IN EVIDENCE',
      title: '3. It retrieves analog evidence from the dataset pool.',
      body: `
      <div class="demo-scene-source">
        <div class="source-header">
          <span class="source-icon-wrap">${icon('database', 22)}</span>
          <div>
            <span class="demo-tag">ANALOG EVIDENCE · DATASET POOL</span>
            <h3>${esc(pool?.title_or_context || 'PetTech Reviews Dataset — 4.2K reviews')}</h3>
          </div>
        </div>
        <blockquote class="demo-quote-sm">${esc(pool ? short(pool.content, 200) : '“In humid summer weather, oily kibble absorbed moisture and clumped together at the chute neck, causing the small motor gears to strip.”')}</blockquote>
        <div class="source-footer">
          <span class="evidence-status-pill badge-supports">Supports Vulnerability</span>
          ${pool ? sourceLink(pool.source_reference) : '<span class="mono small">amazon.com/dp/B08PETLIBRO</span>'}
        </div>
      </div>`,
    },
    {
      name: 'Web Research',
      step: '04 / LIVE SEARCH',
      title: '4. It performs live web research using configured search.',
      body: `
      <div class="demo-scene-source">
        <div class="source-header">
          <span class="source-icon-wrap">${icon('globe', 22)}</span>
          <div>
            <span class="demo-tag">LIVE RESEARCH · SERPER / BRAVE</span>
            <h3>${esc(web?.title || 'Wi-Fi Pet Feeders: Common Reliability Issues (2026)')}</h3>
          </div>
        </div>
        <blockquote class="demo-quote-sm">${esc(web ? short(web.excerpt, 200) : '“Optical dust accumulation on infrared sensors frequently causes false positive jam alerts, halting meal schedules until manual wipe-down.”')}</blockquote>
        <div class="source-footer">
          <span class="evidence-status-pill badge-supports">Verified Citation</span>
          ${web ? sourceLink(web.url) : '<span class="mono small">techreview.com/pet-feeders-2026</span>'}
        </div>
      </div>`,
    },
    {
      name: 'Risk Chain',
      step: '05 / RISK EVOLUTION',
      title: '5. It constructs an evolving risk chain.',
      body: `
      <div class="demo-scene-chain">
        <div class="demo-chain-node">
          <span class="chain-step-num">01 / EVENT</span>
          <strong>Moisture clumping</strong>
          <p>Kibble absorbs moisture and clumps at chute.</p>
        </div>
        <div class="demo-chain-arrow">→</div>
        <div class="demo-chain-node highlight-danger">
          <span class="chain-step-num">02 / FAILURE</span>
          <strong>Auger motor stalls</strong>
          <p>Motor torque insufficient, causing meal to miss.</p>
        </div>
        <div class="demo-chain-arrow">→</div>
        <div class="demo-chain-node highlight-impact">
          <span class="chain-step-num">03 / OUTCOME</span>
          <strong>Customer trust lost</strong>
          <p>Severe anxiety for owner; returns and churn.</p>
        </div>
      </div>`,
    },
    {
      name: 'Validation Tests',
      step: '06 / ACTIONABLE TESTS',
      title: '6. It produces recommended validation experiments.',
      body: `
      <div class="demo-scene-test">
        <div class="test-top">
          <span class="experiment-type-pill">WIZARD OF OZ</span>
          <span class="duration-badge">2 Days Proposed · Budget &lt; $100</span>
        </div>
        <h3>${esc(short(test?.title || 'Screening test: Humidity clumping and motor stall boundaries', 140))}</h3>
        <p class="test-desc">${esc(short(test?.success_threshold || 'Decision criterion: 0 of 10 completed trials exhibit feeding failure under 80% relative humidity. Any jam triggers mechanical redesign.', 240))}</p>
        <div class="test-footer-action">
          <a class="button primary small-btn" href="/examples/prod_pet_feeder" data-demo-exit>
            <span>Explore Saved Analysis</span>
            ${icon('arrow', 14)}
          </a>
        </div>
      </div>`,
    },
  ];

  let elapsed = 0;
  let playing = !matchMedia('(prefers-reduced-motion: reduce)').matches;
  let lastTime = performance.now();
  let currentScene = -1;

  dialog.innerHTML = `
  <div class="demo-modal-shell">
    <div class="demo-modal-top">
      <div class="demo-badge-wrap">
        <span class="live-dot"></span>
        <span class="demo-eyebrow">PRISM WALKTHROUGH · 24 SECONDS</span>
      </div>
      <button class="demo-close-btn" data-demo-close aria-label="Close demo">${icon('close', 18)}</button>
    </div>

    <div class="demo-stage-header">
      <span id="demo-step-badge" class="demo-step-badge">01 / SUBMISSION</span>
      <h2 id="demo-title" class="demo-title-text"></h2>
    </div>

    <div id="demo-scene-content" class="demo-scene-content" aria-live="polite"></div>

    <div class="demo-scene-nav-pills">
      ${scenes
        .map(
          (s, i) => `
        <button class="scene-nav-pill" data-scene="${i}" aria-label="Go to scene ${s.name}">
          <span class="pill-num">0${i + 1}</span>
          <span class="pill-name">${s.name}</span>
        </button>`
        )
        .join('')}
    </div>

    <!-- Playback Controls Bar -->
    <div class="demo-controls-bar">
      <button class="demo-ctrl-btn" data-demo-play aria-label="Pause walkthrough">
        ${icon(playing ? 'pause' : 'play', 16)}
      </button>
      <button class="demo-ctrl-btn" data-demo-replay aria-label="Replay walkthrough">
        ${icon('reset', 15)}
      </button>

      <div class="progress-slider-wrap">
        <input id="demo-progress-slider" type="range" min="0" max="24" step="0.1" value="0" aria-label="Walkthrough timeline position">
      </div>

      <span id="demo-time-display" class="demo-time-display mono">0:00 / 0:24</span>
    </div>
  </div>`;

  function render() {
    const sceneIndex = Math.min(5, Math.floor(elapsed / 4));
    if (sceneIndex !== currentScene) {
      currentScene = sceneIndex;
      dialog.querySelector('#demo-step-badge').textContent = scenes[sceneIndex].step;
      dialog.querySelector('#demo-title').textContent = scenes[sceneIndex].title;
      dialog.querySelector('#demo-scene-content').innerHTML = scenes[sceneIndex].body;

      dialog.querySelectorAll('[data-scene]').forEach((b, i) => {
        b.classList.toggle('active', i === sceneIndex);
        b.setAttribute('aria-current', String(i === sceneIndex));
      });
    }

    const slider = dialog.querySelector('#demo-progress-slider');
    if (slider) slider.value = elapsed;

    const timeDisplay = dialog.querySelector('#demo-time-display');
    if (timeDisplay) {
      timeDisplay.textContent = `0:${String(Math.floor(elapsed)).padStart(2, '0')} / 0:24`;
    }

    const playBtn = dialog.querySelector('[data-demo-play]');
    if (playBtn) {
      playBtn.innerHTML = icon(playing ? 'pause' : 'play', 16);
      playBtn.setAttribute('aria-label', playing ? 'Pause walkthrough' : 'Play walkthrough');
    }
  }

  render();

  const timer = setInterval(() => {
    const now = performance.now();
    if (playing && !document.hidden) {
      elapsed = Math.min(24, elapsed + (now - lastTime) / 1000);
      if (elapsed === 24) playing = false;
    }
    lastTime = now;
    render();
  }, 100);

  const close = () => dialog.close();
  dialog.querySelector('[data-demo-close]').onclick = close;

  dialog.querySelector('[data-demo-play]').onclick = () => {
    if (elapsed >= 24) elapsed = 0;
    playing = !playing;
    lastTime = performance.now();
    render();
  };

  dialog.querySelector('[data-demo-replay]').onclick = () => {
    elapsed = 0;
    playing = true;
    lastTime = performance.now();
    render();
  };

  dialog.querySelector('#demo-progress-slider').oninput = (e) => {
    elapsed = Number(e.target.value);
    lastTime = performance.now();
    render();
  };

  dialog.querySelectorAll('[data-scene]').forEach((b) => {
    b.onclick = () => {
      elapsed = Number(b.dataset.scene) * 4;
      lastTime = performance.now();
      render();
    };
  });

  const onExitClick = (e) => {
    if (e.target === dialog || e.target.closest('[data-demo-exit]')) {
      close();
    }
  };
  dialog.addEventListener('click', onExitClick);

  dialog.addEventListener(
    'close',
    () => {
      clearInterval(timer);
      dialog.removeEventListener('click', onExitClick);
      opener?.focus();
    },
    { once: true }
  );
}
