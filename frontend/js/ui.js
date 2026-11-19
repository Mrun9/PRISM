// PRISM User Interface Utilities & Visual Identity

export const esc = (value) =>
  String(value ?? '')
    .replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export const human = (value) =>
  String(value || '')
    .toLowerCase()
    .replaceAll('_', ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());

export const date = (value) =>
  value
    ? new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
    : 'Not recorded';

export const short = (value, n = 150) =>
  String(value || '').length > n ? String(value).slice(0, n).trim() + '…' : String(value || '');

export const safeUrl = (value) => {
  try {
    const u = new URL(value);
    return ['https:', 'http:'].includes(u.protocol) ? u.href : null;
  } catch {
    return null;
  }
};

export const sourceLink = (url, label = 'Open source ↗') =>
  safeUrl(url)
    ? `<a class="source-ext-link" href="${esc(safeUrl(url))}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`
    : `<span class="mono reference">${esc(url || 'No source reference recorded')}</span>`;

// High-fidelity SVG icons matching the PRISM product design
export const icon = (name, size = 18) => {
  const paths = {
    arrow: '<path d="M4 12h14m-6-6 6 6-6 6"/>',
    arrowRight: '<path d="M5 12h14m-6-6 6 6-6 6"/>',
    arrowLeft: '<path d="M19 12H5m6-6-6 6 6 6"/>',
    external: '<path d="M7 17L17 7M7 7h10v10"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    minus: '<path d="M5 12h14"/>',
    close: '<path d="M18 6L6 18M6 6l12 12"/>',
    menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
    panel: '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4v16"/>',
    play: '<path d="m8 5 11 7-11 7Z"/>',
    pause: '<path d="M8 5v14M16 5v14"/>',
    check: '<path d="m4 12 5 5L20 6"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m16.5 16.5 4.5 4.5"/>',
    database: '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5M3 12c0 1.66 4 3 9 3s9-1.34 9-3"/>',
    globe: '<circle cx="12" cy="12" r="10"/><path d="M2 12h20M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>',
    target: '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
    warning: '<path d="m12 3 9 17H3L12 3zM12 9v4m0 4h.01"/>',
    chart: '<path d="M18 20V10M12 20V4M6 20v-6"/>',
    sparkle: '<path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5L12 3z"/>',
    folder: '<path d="M3 7v13a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-7l-2-2H5a2 2 0 0 0-2 2z"/>',
    history: '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5M12 7v5l3 3"/>',
    grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/>',
    share: '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="m8.59 13.51 6.83 3.98M15.41 6.51l-6.82 3.98"/>',
    settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
    file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/>',
    reset: '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/>',
    info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4m0-4h.01"/>',
    chevronRight: '<path d="m9 18 6-6-6-6"/>',
    cpu: '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M9 9h6v6H9zM9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/>',
    shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    zap: '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    paw: '<circle cx="8" cy="8" r="2.5"/><circle cx="16" cy="8" r="2.5"/><circle cx="4.5" cy="13.5" r="2"/><circle cx="19.5" cy="13.5" r="2"/><path d="M7 16c0-2.5 2-4 5-4s5 1.5 5 4-2 5-5 5-5-2.5-5-5z"/>',
    backpack: '<path d="M9 6V4a3 3 0 0 1 6 0v2"/><rect x="5" y="6" width="14" height="15" rx="3"/><path d="M9 10h6m-6 4h6"/>',
    laundry: '<rect x="4" y="3" width="16" height="18" rx="2"/><circle cx="12" cy="13" r="5"/><circle cx="12" cy="13" r="2"/><circle cx="7" cy="6" r="1"/><circle cx="10" cy="6" r="1"/>',
    air: '<path d="M4 8h12a3 3 0 1 0-3-3M3 12h16a3 3 0 1 1-3 3M4 16h8a2.5 2.5 0 1 0-2.5-2.5"/>',
  };
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] || paths.arrow}</svg>`;
};

// Signature PRISM iridescent crystal mark
export const mark = `
<svg class="brand-mark" viewBox="0 0 36 36" fill="none" aria-hidden="true">
  <defs>
    <linearGradient id="prism-grad-a" x1="2" y1="2" x2="34" y2="34" gradientUnits="userSpaceOnUse">
      <stop stop-color="#38BDF8"/>
      <stop offset="0.35" stop-color="#818CF8"/>
      <stop offset="0.7" stop-color="#C084FC"/>
      <stop offset="1" stop-color="#F472B6"/>
    </linearGradient>
    <linearGradient id="prism-grad-b" x1="18" y1="3" x2="18" y2="33" gradientUnits="userSpaceOnUse">
      <stop stop-color="#FFFFFF" stop-opacity="0.9"/>
      <stop offset="0.5" stop-color="#A78BFA" stop-opacity="0.6"/>
      <stop offset="1" stop-color="#4C1D95" stop-opacity="0.2"/>
    </linearGradient>
  </defs>
  <path d="M18 3L33 29L3 29Z" fill="url(#prism-grad-a)" opacity="0.95"/>
  <path d="M18 3L26 29L18 22L10 29Z" fill="url(#prism-grad-b)"/>
  <path d="M18 3L18 22" stroke="#FFFFFF" stroke-width="1.2" stroke-linecap="round" opacity="0.8"/>
  <path d="M18 22L3 29M18 22L33 29" stroke="#E9D5FF" stroke-width="0.8" opacity="0.6"/>
</svg>`;

export const logo = (small = false) =>
  `<a class="logo ${small ? 'small' : ''}" href="/" aria-label="PRISM home">${mark}<span class="logo-wordmark">PRISM</span></a>`;

export const buttonLink = (label, href, cls = 'primary') =>
  `<a class="button ${cls}" href="${href}"><span>${label}</span>${icon('arrow', 16)}</a>`;

// Original transparent optical-prism artwork generated for the PRISM hero.
export function prism() {
  return `
  <div class="prism-hero-container" id="prism-hero-wrap">
    <div class="hero-prism-stage" role="img" aria-label="A luminous glass prism refracting a rainbow spectrum">
      <div class="hero-laser-beam" aria-hidden="true"></div>
      <img src="/assets/prism_hero_clean.png" alt="Luminous optical glass prism refracting a rainbow spectrum" class="hero-prism-generated" draggable="false" />
      <div class="hero-prism-ambient-glow" aria-hidden="true"></div>
    </div>
  </div>`;
}

// 3D Product Illustrations for the sample products matching Image 2
export function illustration(id, size = 'default') {
  if (id.includes('feeder')) {
    return `
    <div class="product-exact-render-wrap ${size}">
      <img src="/assets/product_feeder.png" alt="Smart Pet Feeder" class="product-exact-img" />
    </div>`;
  }
  if (id.includes('backpack')) {
    return `
    <div class="product-exact-render-wrap ${size}">
      <img src="/assets/product_backpack.png" alt="Smart Backpack" class="product-exact-img" />
    </div>`;
  }
  if (id.includes('laundry')) {
    return `
    <div class="product-exact-render-wrap ${size}">
      <div class="product-icon-illustration" role="img" aria-label="Campus laundry availability app">
        ${icon('laundry', 58)}
        <span>LIVE</span>
      </div>
    </div>`;
  }
  return `
  <div class="product-exact-render-wrap ${size}">
    <div class="product-icon-illustration" role="img" aria-label="Product concept">
      ${icon('sparkle', 58)}
    </div>
  </div>`;
}

export const titles = {
  prod_pet_feeder: 'Smart Pet Feeder',
  prod_smart_backpack: 'Smart Backpack',
  prod_laundry_app: 'Campus Laundry App',
};

export const storySubtitles = {
  prod_pet_feeder: 'Automate and monitor pet feeding',
  prod_smart_backpack: 'Safety and tracking for daily use',
  prod_laundry_app: 'See machine availability before walking downstairs',
};

export const domains = {
  prod_pet_feeder: 'CONNECTED HARDWARE',
  prod_smart_backpack: 'SMART BELONGINGS',
  prod_laundry_app: 'CAMPUS IOT',
};

export function exampleTile(p, i) {
  const title = titles[p.id] || p.name;
  const desc = storySubtitles[p.id] || p.one_liner || p.description;
  return `
  <article class="story-product-card" data-example-card="${esc(p.id)}">
    <a href="/workspace?example=${esc(p.id)}" class="story-card-link" aria-label="Open ${esc(title)} in PRISM">
      <div class="story-card-image-wrap">
        ${illustration(p.id)}
      </div>
      <div class="story-card-body">
        <h3 class="story-card-title">${esc(title)}</h3>
        <p class="story-card-desc">${esc(desc)}</p>
        <div class="story-card-footer">
          <span class="story-card-arrow-circle" aria-hidden="true">${icon('arrow', 14)}</span>
        </div>
      </div>
    </a>
  </article>`;
}

export const empty = (title, text, action = '') => `
<div class="empty-state">
  <div class="empty-icon">${icon('file', 32)}</div>
  <h3>${esc(title)}</h3>
  <p>${esc(text)}</p>
  ${action ? `<div class="empty-action">${action}</div>` : ''}
</div>`;

export const notice = (text, cls = '') => `
<div class="notice-banner ${cls}">
  <span class="notice-icon">${icon('info', 18)}</span>
  <div class="notice-text">${text}</div>
</div>`;

// Interactive Luminous Prism Lighting Effect (Smooth cursor response & return)
export function initPrism() {
  const hero = document.querySelector('.hero-section');
  if (!hero) return () => {};

  let targetX = 0;
  let targetY = 0;
  let curX = 0;
  let curY = 0;
  let rafId = null;

  const onMove = (e) => {
    const rect = hero.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
    const y = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
    targetX = x * 12; // pixels of subtle shift
    targetY = y * 8;
  };

  const onLeave = () => {
    targetX = 0;
    targetY = 0;
  };

  const loop = () => {
    curX += (targetX - curX) * 0.08;
    curY += (targetY - curY) * 0.08;
    hero.style.backgroundPosition = `calc(100% + ${curX.toFixed(1)}px) calc(50% + ${curY.toFixed(1)}px)`;
    rafId = requestAnimationFrame(loop);
  };

  hero.addEventListener('pointermove', onMove);
  hero.addEventListener('pointerleave', onLeave);
  rafId = requestAnimationFrame(loop);

  return () => {
    if (rafId) cancelAnimationFrame(rafId);
    hero.removeEventListener('pointermove', onMove);
    hero.removeEventListener('pointerleave', onLeave);
  };
}
