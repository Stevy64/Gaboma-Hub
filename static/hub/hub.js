// Les données, permissions, favoris et paiements sont gérés par Django.
// Ce script améliore uniquement le confort de navigation.
document.addEventListener('DOMContentLoaded', () => {
  document.addEventListener('keydown', event => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      const search = document.querySelector('input[name="q"]');
      if (search) { event.preventDefault(); search.focus(); search.select(); }
    }
  });
});

// Aperçu des médias avant enregistrement ; toutes les vérifications restent côté Django.
document.querySelectorAll('input[type="file"][name="logo"], input[type="file"][name="banner"]').forEach(input => {
  let localUrl;
  input.addEventListener('change', () => {
    if (localUrl) { URL.revokeObjectURL(localUrl); localUrl = undefined; }
    const field = input.closest('.journey-field, .field');
    const drop = input.closest('.journey-drop');
    if (!field) return;
    let preview = field.querySelector('.upload-preview');
    const file = input.files[0];
    if (!file || !['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
      if (preview) preview.remove();
      if (drop) drop.classList.remove('is-filled');
      return;
    }
    if (!preview) {
      preview = document.createElement('img');
      preview.className = 'upload-preview' + (input.name === 'logo' ? ' logo-preview' : '');
      preview.alt = 'Aperçu de votre ' + (input.name === 'logo' ? 'logo' : 'bannière');
      field.append(preview);
    }
    localUrl = URL.createObjectURL(file);
    preview.src = localUrl;
    if (drop) {
      drop.classList.add('is-filled');
      drop.dataset.upload = file.name;
    }
  });
});

document.querySelectorAll('input[type="file"][name="showcase"]').forEach((input) => {
  const kept = [];
  const drop = input.closest('.journey-drop');
  const field = input.closest('.journey-field');
  if (!field) return;
  const list = document.createElement('div');
  list.className = 'journey-shots';
  field.append(list);
  let writing = false;
  const paint = () => {
    list.replaceChildren();
    kept.forEach((file, index) => {
      const figure = document.createElement('figure');
      const img = document.createElement('img');
      img.src = URL.createObjectURL(file);
      img.alt = '';
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.setAttribute('aria-label', 'Retirer cette image');
      remove.textContent = '×';
      remove.addEventListener('click', (event) => {
        event.preventDefault();
        event.stopPropagation();
        kept.splice(index, 1);
        sync();
      });
      figure.append(img, remove);
      list.append(figure);
    });
    if (drop) {
      drop.classList.toggle('is-filled', kept.length > 0);
      drop.dataset.upload = kept.length
        ? kept.length + (kept.length > 1 ? ' images' : ' image')
        : 'Ajouter au moins deux images';
    }
  };
  const sync = () => {
    const transfer = new DataTransfer();
    kept.forEach((file) => transfer.items.add(file));
    writing = true;
    input.files = transfer.files;
    writing = false;
    paint();
  };
  input.addEventListener('change', () => {
    if (writing) return;
    [...input.files].forEach((file) => {
      if (['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) kept.push(file);
    });
    sync();
  });
});

// Préférence visuelle seulement ; le catalogue et ses permissions restent côté serveur.
(() => {
  const catalogue = document.querySelector('#app-catalogue');
  const switches = document.querySelectorAll('.layout-choice');
  if (!catalogue) return;
  const applyLayout = mode => {
    if (!['grid', 'list'].includes(mode)) return;
    catalogue.classList.toggle('layout-grid', mode === 'grid');
    catalogue.classList.toggle('layout-list', mode === 'list');
    catalogue.dataset.layout = mode;
    switches.forEach(control => {
      const active = control.dataset.layout === mode;
      control.classList.toggle('selected', active);
      control.setAttribute('aria-pressed', String(active));
    });
    const field = document.querySelector('.search-form input[name="affichage"]');
    if (field) field.value = mode;
  };
  try {
    const explicit = new URL(location.href).searchParams.get('affichage');
    const saved = localStorage.getItem('gaboma-catalogue-layout');
    if (!['grid', 'list'].includes(explicit) && ['grid', 'list'].includes(saved)) applyLayout(saved);
    else localStorage.setItem('gaboma-catalogue-layout', catalogue.dataset.layout);
  } catch (_) { /* Le lien normal reste utilisable si le stockage est désactivé. */ }
  switches.forEach(control => {
    control.addEventListener('keydown', event => {
      if (event.key === ' ') { event.preventDefault(); control.click(); }
    });
    control.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      try { localStorage.setItem('gaboma-catalogue-layout', control.dataset.layout); }
      catch (_) { return; }
      event.preventDefault();
      applyLayout(control.dataset.layout);
      history.replaceState(null, '', control.href);
    });
  });
})();

// Carrousels : défilement natif, tactile, clavier et boutons, sans bibliothèque.
document.querySelectorAll('.app-rail').forEach(rail => {
  const section = rail.closest('.discovery-section');
  const controls = section.querySelector('[data-carousel-controls]');
  const buttons = [...controls.querySelectorAll('button')];
  controls.hidden = false;
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  const move = direction => rail.scrollBy({left: direction * (rail.classList.contains('showcase-track') ? rail.clientWidth + 16 : rail.clientWidth * .8), behavior: reduced() ? 'auto' : 'smooth'});
  const update = () => {
    const max = rail.scrollWidth - rail.clientWidth;
    buttons[0].disabled = rail.scrollLeft < 3;
    buttons[1].disabled = rail.scrollLeft >= max - 3;
    controls.hidden = max < 3;
    const counter = section.querySelector('[data-slide-counter]');
    if (counter) counter.textContent = (Math.round(rail.scrollLeft / (rail.clientWidth + 16)) + 1) + ' / ' + rail.children.length;
  };
  buttons.forEach(button => button.addEventListener('click', () => move(Number(button.dataset.direction))));
  rail.addEventListener('keydown', event => {
    if (event.target !== rail || !['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
    event.preventDefault(); move(event.key === 'ArrowLeft' ? -1 : 1);
  });
  let frame;
  rail.addEventListener('scroll', () => {
    if (frame) return;
    frame = requestAnimationFrame(() => { update(); frame = null; });
  }, {passive:true});
  if ('ResizeObserver' in window) new ResizeObserver(update).observe(rail);
  else window.addEventListener('resize', update);
  update();
});

// Montrer/masquer un mot de passe sans modifier les champs envoyés à Django.
document.querySelectorAll('.hub-form input[type="password"]').forEach(input => {
  const wrap = document.createElement('span'); wrap.className = 'password-wrap';
  input.before(wrap); wrap.append(input);
  const button = document.createElement('button'); button.type = 'button';
  button.className = 'password-toggle'; button.setAttribute('aria-pressed', 'false');
  button.setAttribute('aria-label', 'Afficher le mot de passe');
  button.setAttribute('aria-controls', input.id);
  button.innerHTML = '<svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>';
  button.addEventListener('click', () => {
    const visible = input.type === 'password'; input.type = visible ? 'text' : 'password';
    button.setAttribute('aria-pressed', String(visible));
    button.setAttribute('aria-label', visible ? 'Masquer le mot de passe' : 'Afficher le mot de passe');
  });
  wrap.append(button);
});
document.querySelectorAll('.hub-form textarea[maxlength]').forEach(input => {
  const counter = document.createElement('small'); counter.className = 'field-counter';
  counter.id = input.id + '-counter';
  input.setAttribute('aria-describedby', [input.getAttribute('aria-describedby'), counter.id].filter(Boolean).join(' '));
  input.after(counter);
  const update = () => {
    counter.textContent = input.value.length + ' / ' + input.maxLength;
    counter.classList.toggle('near-limit', input.value.length > input.maxLength * .9);
  };
  input.addEventListener('input', update); update();
});

// Indicateurs réels de navigation et d'envoi : aucune attente artificielle.
(() => {
  const progress = document.querySelector('#navigation-progress');
  const loader = document.querySelector('#hub-loader');
  if (!progress && !loader) return;
  let hideTimer = 0;
  const reset = () => {
    clearTimeout(hideTimer);
    if (progress) progress.hidden = true;
    if (loader) loader.hidden = true;
    document.querySelectorAll('form[aria-busy="true"]').forEach(form => {
      form.removeAttribute('aria-busy'); delete form.dataset.submitting;
      form.querySelectorAll('button[data-busy-disabled]').forEach(button => {
        button.disabled = false; delete button.dataset.busyDisabled;
      });
    });
  };
  const show = () => {
    if (progress) progress.hidden = false;
    if (loader) loader.hidden = false;
    clearTimeout(hideTimer);
    hideTimer = window.setTimeout(reset, 4000);
  };
  window.addEventListener('pageshow', reset);
  window.addEventListener('DOMContentLoaded', reset);
  document.addEventListener('click', event => {
    const link = event.target.closest('a[href]');
    if (!link || link.closest('[data-legal]') || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || link.target || link.hasAttribute('download')) return;
    if (link.classList.contains('layout-choice') || link.closest('.layout-switch')) return;
    const rawHref = link.getAttribute('href') || '';
    if (rawHref.startsWith('#') || rawHref.startsWith('javascript:')) return;
    const url = new URL(link.href, location.href);
    if (url.origin !== location.origin || !['http:', 'https:'].includes(url.protocol)) return;
    if (url.pathname === location.pathname && url.search === location.search) return;
    requestAnimationFrame(() => {
      if (event.defaultPrevented) return;
      show();
    });
  });
  document.addEventListener('submit', event => {
    if (event.defaultPrevented) return;
    const form = event.target;
    if (form.getAttribute('action')?.includes('/favoris/')) return;
    if (form.id === 'catalogue-form') return;
    if (form.dataset.submitting) { event.preventDefault(); return; }
    form.dataset.submitting = 'true'; form.setAttribute('aria-busy', 'true'); show();
    // Après capture du submitter par le navigateur, pour conserver ses éventuels paramètres.
    setTimeout(() => form.querySelectorAll('button[type="submit"]').forEach(button => {
      if (!button.disabled) { button.disabled = true; button.dataset.busyDisabled = 'true'; }
    }), 0);
  });
})();

// Le cœur se met à jour sur place : pas de rechargement de la page.
(() => {
  const sameAction = (form, action) => {
    try { return new URL(form.action, location.href).pathname === action; }
    catch { return false; }
  };
  const paint = (button, liked, pop) => {
    button.classList.toggle('is-favorite', liked);
    button.setAttribute('aria-pressed', liked ? 'true' : 'false');
    if (button.dataset.name) {
      button.setAttribute('aria-label', liked ? `Retirer ${button.dataset.name} des favoris` : `Ajouter ${button.dataset.name} aux favoris`);
    }
    const label = button.querySelector('.favorite-label');
    if (label) label.textContent = liked ? 'Dans mes favoris' : 'Ajouter aux favoris';
    const icon = button.querySelector('.ui-icon');
    if (!icon) return;
    icon.classList.remove('is-pop');
    if (pop && liked) {
      icon.addEventListener('animationend', () => icon.classList.remove('is-pop'), { once: true });
      icon.offsetWidth;
      icon.classList.add('is-pop');
    }
  };
  document.addEventListener('submit', async (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || !form.getAttribute('action')?.includes('/favoris/')) return;
    event.preventDefault();
    event.stopPropagation();
    const action = new URL(form.action, location.href).pathname;
    const forms = [...document.querySelectorAll('form')].filter(other => sameAction(other, action));
    if (forms.some(other => other.dataset.pending)) return;
    forms.forEach(other => { other.dataset.pending = 'true'; });
    const buttons = forms.map(other => other.querySelector('button')).filter(Boolean);
    const source = form.querySelector('button');
    const liked = source ? !source.classList.contains('is-favorite') : true;
    buttons.forEach(button => paint(button, liked, button === source));
    try {
      const response = await fetch(form.action, {
        method: 'POST',
        body: new FormData(form),
        headers: { 'X-Requested-With': 'fetch', 'Accept': 'application/json' },
        credentials: 'same-origin',
      });
      if (response.redirected || !response.headers.get('content-type')?.includes('json')) {
        location.assign(response.url || form.querySelector('[name=next]')?.value || '/');
        return;
      }
      if (!response.ok) throw new Error('favorite');
      const data = await response.json();
      buttons.forEach(button => {
        if (button.classList.contains('is-favorite') !== !!data.liked) paint(button, !!data.liked, false);
      });
      if (!data.liked && new URLSearchParams(location.search).get('vue') === 'favoris') {
        document.querySelectorAll('#app-catalogue .app-card').forEach(card => {
          if (card.querySelector('form') && sameAction(card.querySelector('form'), action)) card.remove();
        });
        const grid = document.querySelector('#app-catalogue');
        const count = document.querySelector('#applications .count');
        if (count) count.textContent = String(grid ? grid.querySelectorAll('.app-card').length : 0);
        if (grid && !grid.querySelector('.app-card') && !grid.querySelector('.empty-state')) {
          const empty = document.createElement('div');
          empty.className = 'empty-state full-grid';
          const title = document.createElement('h3');
          title.textContent = 'Choisissez vos essentiels.';
          const copy = document.createElement('p');
          copy.textContent = 'Touchez le cœur d’une application pour la retrouver ici.';
          empty.append(title, copy);
          grid.append(empty);
        }
      }
    } catch {
      buttons.forEach(button => paint(button, !liked, false));
    } finally {
      forms.forEach(other => { delete other.dataset.pending; });
    }
  }, true);
})();
// Apparitions uniques : le contenu reste visible sans JavaScript.
(() => {
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  if (motion.matches || !('IntersectionObserver' in window)) return;
  const observer = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (!entry.isIntersecting) return;
      if (!motion.matches) entry.target.classList.add('section-arrived');
      observer.unobserve(entry.target);
    });
  }, {threshold: 0.08});
  document.querySelectorAll('.discovery-banner,.discovery-section,.catalogue-kicker,.creator-banner,.apps-section').forEach(section => observer.observe(section));
})();

(() => {
  const jumps = document.querySelector('.section-jumps');
  if (!jumps || !('IntersectionObserver' in window)) return;
  const links = [...jumps.querySelectorAll('a[href^="#"]')];
  const sections = links.map(link => document.querySelector(link.getAttribute('href'))).filter(Boolean);
  if (!sections.length) return;
  const mark = (id) => links.forEach(link => {
    if (link.getAttribute('href') === '#' + id) link.setAttribute('aria-current', 'true');
    else link.removeAttribute('aria-current');
  });
  const spy = new IntersectionObserver(entries => {
    const visible = entries.filter(entry => entry.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
    if (visible) mark(visible.target.id);
  }, { rootMargin: '-20% 0px -55% 0px', threshold: [0.15, 0.4] });
  sections.forEach(section => spy.observe(section));
  links.forEach(link => link.addEventListener('click', () => mark(link.getAttribute('href').slice(1))));
})();

// Feuilles basses : filtres du catalogue et aperçu d'une application.
(() => {
  const sheet = document.querySelector('#hub-sheet');
  if (!sheet) return;
  const card = sheet.querySelector('.hub-sheet-card');
  const body = document.querySelector('#hub-sheet-body');
  const actions = document.querySelector('#hub-sheet-actions');
  const kicker = document.querySelector('#hub-sheet-kicker');
  const title = document.querySelector('#hub-sheet-title');
  if (!card || !body || !actions) return;
  let restore = null;
  let closing = false;
  const finish = () => {
    if (!closing) return;
    closing = false;
    sheet.hidden = true;
    sheet.classList.remove('is-closing');
    card.classList.remove('is-app-preview', 'is-spotlight');
    if (restore) { restore(); restore = null; }
    body.replaceChildren();
    actions.replaceChildren();
    document.body.classList.remove('hub-sheet-open');
  };
  const close = () => {
    if (sheet.hidden || closing) return;
    closing = true;
    sheet.classList.add('is-closing');
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) { finish(); return; }
    const timer = setTimeout(finish, 420);
    card.addEventListener('animationend', (event) => {
      if (event.target !== card) return;
      clearTimeout(timer);
      finish();
    });
  };
  const openSheet = ({ kickerText, titleText, node, actionNodes, restoreNode, variant }) => {
    if (!sheet.hidden) { closing = true; finish(); }
    restore = restoreNode || null;
    card.classList.toggle('is-app-preview', variant === 'app-preview');
    card.classList.toggle('is-spotlight', variant === 'spotlight');
    kicker.textContent = kickerText;
    title.textContent = titleText;
    body.replaceChildren(node);
    actions.replaceChildren(...(actionNodes || []));
    sheet.hidden = false;
    document.body.classList.add('hub-sheet-open');
    sheet.querySelector('.hub-sheet-x').focus();
  };
  document.addEventListener('click', (event) => {
    const spotlight = event.target.closest('[data-spotlight]');
    if (spotlight) {
      event.preventDefault();
      const source = document.querySelector('#spotlight-sheet');
      if (!source || !source.content) return;
      const node = source.content.firstElementChild.cloneNode(true);
      const name = spotlight.getAttribute('data-spotlight-name') || 'votre application';
      const action = spotlight.getAttribute('data-spotlight-action') || '';
      const freeLeft = Number(spotlight.getAttribute('data-free-left') || 0);
      node.querySelectorAll('[data-spotlight-app]').forEach((el) => { el.textContent = name; });
      node.querySelectorAll('form').forEach((form) => { form.action = action; });
      const freeNote = node.querySelector('[data-spotlight-free]');
      if (freeNote && freeLeft > 0) {
        freeNote.hidden = false;
        freeNote.textContent = freeLeft + ' boost' + (freeLeft > 1 ? 's' : '') + ' offert' + (freeLeft > 1 ? 's' : '') + ' ce mois avec Croissance.';
      }
      const pay = node.querySelector('.spotlight-pay');
      const ready = pay.querySelector('[data-pay-ok]');
      const showError = (text) => {
        const error = pay.querySelector('[data-pay-error]');
        error.textContent = text;
        error.hidden = !text;
        if (ready) ready.hidden = true;
        pay.classList.remove('is-error', 'is-ready');
        if (text) {
          void pay.offsetWidth;
          pay.classList.add('is-error');
        }
      };
      const openPay = () => {
        showError('');
        pay.hidden = false;
        const card = pay.querySelector('.spotlight-pay-card');
        card.style.animation = 'none';
        void card.offsetWidth;
        card.style.animation = '';
      };
      node.addEventListener('click', (click) => {
        const choose = click.target.closest('[data-spotlight-choose]');
        if (choose) {
          click.preventDefault();
          const article = choose.closest('.spotlight-offer');
          pay.querySelector('[data-pay-title]').textContent = article.dataset.offerTitle || '';
          pay.querySelector('[data-pay-text]').textContent = article.dataset.offerText || '';
          pay.querySelector('input[name="offer"]').value = article.dataset.offerId || '';
          const freeField = pay.querySelector('[data-pay-free]');
          const payLabel = pay.querySelector('[data-pay-label]');
          const kicker = pay.querySelector('.spotlight-pay-kicker');
          if (freeLeft > 0) {
            if (freeField) freeField.value = '1';
            if (kicker) kicker.textContent = 'Inclus';
            pay.querySelector('[data-pay-price]').textContent = 'Boost offert · ' + (article.dataset.offerPrice || '');
            const payText = 'Utiliser un boost offert';
            if (payLabel) payLabel.textContent = payText;
            else pay.querySelector('[data-pay-submit]').textContent = payText;
          } else {
            if (freeField) freeField.value = '';
            if (kicker) kicker.textContent = 'Paiement';
            pay.querySelector('[data-pay-price]').textContent = article.dataset.offerPrice || '';
            const payText = 'Payer ' + (article.dataset.offerAmount || '') + ' FCFA';
            if (payLabel) payLabel.textContent = payText;
            else pay.querySelector('[data-pay-submit]').textContent = payText;
          }
          openPay();
          return;
        }
        if (click.target.closest('[data-spotlight-pay-close]')) {
          click.preventDefault();
          pay.hidden = true;
        }
      });
      pay.querySelector('form').addEventListener('submit', async (submit) => {
        submit.preventDefault();
        const form = submit.currentTarget;
        const button = form.querySelector('[data-pay-submit]');
        button.disabled = true;
        showError('');
        try {
          const response = await fetch(form.action, {
            method: 'POST',
            body: new FormData(form),
            headers: { 'X-Requested-With': 'fetch' },
          });
          const data = await response.json();
          if (data.applied) {
            pay.classList.remove('is-error');
            pay.classList.add('is-ready');
            if (ready) {
              ready.hidden = false;
              ready.textContent = 'Mise en avant activée.';
            }
            window.setTimeout(() => location.assign(data.redirect || location.href), 480);
            return;
          }
          if (data.checkout_url) {
            pay.classList.remove('is-error');
            pay.classList.add('is-ready');
            if (ready) ready.hidden = false;
            const opening = button.querySelector('[data-pay-label]');
            if (opening) opening.textContent = 'Ouverture…';
            else button.textContent = 'Ouverture…';
            window.setTimeout(() => location.assign(data.checkout_url), 480);
            return;
          }
          showError(data.message || 'Le paiement n’a pas pu démarrer.');
        } catch (_) {
          showError('Le paiement n’a pas pu démarrer. Réessayez dans un instant.');
        }
        button.disabled = false;
      });
      openSheet({ kickerText: name, titleText: 'Booster', node, variant: 'spotlight' });
      return;
    }
    const legal = event.target.closest('[data-legal]');
    if (legal) {
      event.preventDefault();
      event.stopPropagation();
      const source = document.querySelector(legal.dataset.legal === 'faq' ? '#hub-legal-faq' : '#hub-legal-terms');
      if (!source) { location.href = legal.href; return; }
      const node = source.cloneNode(true);
      node.hidden = false;
      openSheet({
        kickerText: 'Gaboma Hub',
        titleText: legal.dataset.legal === 'faq' ? 'Questions fréquentes' : 'Conditions générales d’utilisation',
        node,
      });
      return;
    }
    const install = event.target.closest('[data-install-hub]');
    if (!install) return;
    event.preventDefault();
    const agent = navigator.userAgent || '';
    const platform = /android/i.test(agent) ? 'android' : /iphone|ipad|ipod/i.test(agent) ? 'ios' : 'desktop';
    const androidUrl = install.dataset.android || install.dataset.playStore || '';
    const iosUrl = install.dataset.ios || install.dataset.appStore || '';
    const androidIsStore = !!(install.dataset.playStore && androidUrl === install.dataset.playStore);
    const iosIsStore = !!(install.dataset.appStore && iosUrl === install.dataset.appStore);
    if (!androidUrl && !iosUrl && window.hubInstallPrompt) {
      const prompt = window.hubInstallPrompt;
      window.hubInstallPrompt = null;
      prompt.prompt();
      return;
    }
    const node = document.createElement('div');
    node.className = 'install-sheet';
    const text = document.createElement('p');
    text.className = 'install-sheet-lead';
    const choice = document.createElement('div');
    choice.className = 'install-choice';
    const makeChoice = (href, title, hint, kind, external) => {
      const link = document.createElement('a');
      link.href = href;
      if (external) { link.target = '_blank'; link.rel = 'noopener noreferrer'; }
      const ico = document.createElement('span');
      ico.className = `install-ico${kind === 'ios' ? ' is-ios' : ''}`;
      ico.setAttribute('aria-hidden', 'true');
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', '0 0 24 24');
      svg.setAttribute('aria-hidden', 'true');
      const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      path.setAttribute('d', kind === 'ios'
        ? 'M10 3h4M9 7h6a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2Zm3 14h.01'
        : 'M7 3h10a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Zm5 16h.01M8 7h8');
      svg.append(path);
      ico.append(svg);
      const copy = document.createElement('span');
      const strong = document.createElement('strong');
      strong.textContent = title;
      const small = document.createElement('small');
      small.textContent = hint;
      copy.append(strong, small);
      link.append(ico, copy);
      return link;
    };
    if (androidUrl || iosUrl) {
      text.textContent = 'Choisissez votre téléphone pour télécharger Gaboma Hub.';
      if (androidUrl) {
        choice.append(makeChoice(
          androidUrl,
          'Android',
          androidIsStore ? 'Ouvrir sur Google Play' : 'Télécharger l’APK',
          'android',
          androidIsStore || /^https?:\/\//i.test(androidUrl)
        ));
      }
      if (iosUrl) {
        choice.append(makeChoice(
          iosUrl,
          'iPhone / iPad',
          iosIsStore ? 'Ouvrir sur l’App Store' : 'Télécharger l’application Apple',
          'ios',
          iosIsStore || /^https?:\/\//i.test(iosUrl)
        ));
      } else if (platform === 'ios') {
        const tip = document.createElement('p');
        tip.className = 'install-sheet-lead';
        tip.textContent = 'Sur iPhone, ouvrez aussi le menu Partager, puis « Sur l’écran d’accueil ».';
        node.append(text, choice, tip);
        openSheet({ kickerText: 'Installation', titleText: 'Installer Gaboma Hub', node });
        return;
      }
      node.append(text, choice);
    } else if (platform === 'ios') {
      text.textContent = 'Sur iPhone, ouvrez le menu Partager du navigateur, puis choisissez « Sur l’écran d’accueil ».';
      node.append(text);
    } else {
      text.textContent = 'Aucune application native n’est proposée pour le moment. Utilisez le menu du navigateur, puis « Installer l’application » ou « Ajouter à l’écran d’accueil ».';
      node.append(text);
    }
    openSheet({ kickerText: 'Installation', titleText: 'Installer Gaboma Hub', node });
  }, true);

  const panel = document.querySelector('.filter-panel');
  const options = panel?.querySelector('.filter-options');
  panel?.querySelector('summary')?.addEventListener('click', (event) => {
    if (!options) return;
    event.preventDefault();
    const form = panel.closest('form');
    if (form && !form.id) form.id = 'catalogue-form';
    if (form) options.querySelectorAll('input, select, textarea, button').forEach((field) => field.setAttribute('form', form.id));
    openSheet({
      kickerText: 'Catalogue', titleText: 'Filtres', node: options,
      restoreNode: () => panel.append(options),
    });
  });
  const svgIcon = (pathD) => {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('class', 'app-preview-ico');
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', pathD);
    svg.append(path);
    return svg;
  };
  const linkButton = (className, href, label, external, iconD) => {
    const link = document.createElement('a');
    link.className = className;
    link.href = href;
    const text = document.createElement('span');
    text.textContent = label;
    link.append(text);
    if (iconD) link.append(svgIcon(iconD));
    if (external) { link.target = '_blank'; link.rel = 'noopener noreferrer'; }
    return link;
  };
  document.addEventListener('click', (event) => {
    const preview = event.target.closest('[data-app-preview]');
    if (!preview || event.target.closest('.compact-favorite, .compact-action')) return;
    event.preventDefault();
    event.stopPropagation();

    const name = preview.dataset.name || 'Application';
    const category = preview.dataset.category || 'Application';
    const color = preview.dataset.color || 'sage';
    const creator = (preview.dataset.creator || '').trim();
    const city = (preview.dataset.city || '').trim();
    const score = (preview.dataset.score || '').trim();
    const openUrl = (preview.dataset.open || '').trim();
    const description = (preview.dataset.description || 'Découvrez cette application gabonaise sur Gaboma Hub.').trim();
    const isPremium = preview.dataset.premium === '1';

    let photos = [];
    try { photos = JSON.parse(preview.dataset.photos || '[]'); } catch (_) { photos = []; }
    if (!Array.isArray(photos)) photos = [];
    if (!photos.length && preview.dataset.cover) photos = [{ url: preview.dataset.cover, caption: name }];

    const srcIcon = preview.querySelector('.compact-identity .app-icon, .cover-app-emblem .app-icon');
    const srcFavBtn = preview.querySelector('.compact-favorite .favorite');

    const node = document.createElement('div');
    node.className = 'app-preview is-quiet';

    if (!photos.length) {
      const coverImg = preview.querySelector('.compact-cover img');
      if (coverImg && coverImg.getAttribute('src')) photos = [{ url: coverImg.src, caption: name }];
    }
    const galleryWrap = document.createElement('div');
    galleryWrap.className = `app-preview-gallery-wrap color-${color}`;
    const track = document.createElement('div');
    track.className = 'app-preview-track';
    track.setAttribute('role', 'region');
    track.setAttribute('aria-label', `Images de ${name}`);
    const settleImage = (host, img) => {
      host.classList.add('is-pending');
      const done = () => host.classList.remove('is-pending');
      if (img.complete && img.naturalWidth) { done(); return; }
      img.addEventListener('load', done, { once: true });
      img.addEventListener('error', done, { once: true });
    };
    if (photos.length) {
      photos.forEach((item, idx) => {
        const slide = document.createElement('div');
        slide.className = 'app-preview-slide is-photo';
        const img = document.createElement('img');
        img.alt = item.caption || `${name}, image ${idx + 1}`;
        img.decoding = 'async';
        settleImage(slide, img);
        img.src = item.url;
        slide.append(img);
        track.append(slide);
      });
    } else {
      const slide = document.createElement('div');
      slide.className = 'app-preview-slide is-visual';
      const frame = document.createElement('div');
      frame.className = 'app-preview-frame';
      if (srcIcon) frame.append(srcIcon.cloneNode(true));
      slide.append(frame);
      track.append(slide);
    }
    galleryWrap.append(track);

    if (srcFavBtn) {
      const favBtn = document.createElement('button');
      favBtn.type = 'button';
      favBtn.className = `app-preview-fav${srcFavBtn.classList.contains('is-favorite') ? ' is-favorite' : ''}`;
      favBtn.setAttribute('aria-label', srcFavBtn.getAttribute('aria-label') || 'Favori');
      favBtn.setAttribute('aria-pressed', srcFavBtn.classList.contains('is-favorite') ? 'true' : 'false');
      favBtn.append(svgIcon('M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8Z'));
      favBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        srcFavBtn.click();
        window.setTimeout(() => {
          const on = srcFavBtn.classList.contains('is-favorite');
          favBtn.classList.toggle('is-favorite', on);
          favBtn.setAttribute('aria-pressed', on ? 'true' : 'false');
        }, 120);
      });
      galleryWrap.append(favBtn);
    }

    const slideCount = track.children.length;
    if (slideCount > 1) {
      const dots = document.createElement('div');
      dots.className = 'app-preview-dots';
      const dotBtns = [...track.children].map((_, idx) => {
        const dot = document.createElement('button');
        dot.type = 'button';
        dot.className = idx === 0 ? 'is-active' : '';
        dot.setAttribute('aria-label', `Image ${idx + 1}`);
        dots.append(dot);
        return dot;
      });
      let scrollTimer = 0;
      track.addEventListener('scroll', () => {
        window.clearTimeout(scrollTimer);
        scrollTimer = window.setTimeout(() => {
          const width = track.clientWidth || 1;
          const index = Math.round(track.scrollLeft / width);
          dotBtns.forEach((dot, i) => dot.classList.toggle('is-active', i === index));
        }, 40);
      }, { passive: true });
      galleryWrap.append(dots);
    }

    const characterSrc = sheet.dataset.creatorWelcome || '';
    const bodyPad = document.createElement('div');
    bodyPad.className = 'app-preview-body';
    const copyCol = document.createElement('div');
    copyCol.className = 'app-preview-copycol';
    const h = document.createElement('h3');
    h.className = 'app-preview-name';
    h.textContent = name;
    const catLine = document.createElement('p');
    catLine.className = 'app-preview-cat';
    catLine.textContent = category;
    const copy = document.createElement('p');
    copy.className = 'app-preview-copy';
    copy.textContent = description;
    const meta = document.createElement('p');
    meta.className = 'app-preview-line';
    const bits = [];
    if (isPremium) bits.push('Sélection Premium');
    bits.push(score ? `${score} / 5` : 'Nouveau');
    bits.push(creator || city || 'Gabon');
    meta.textContent = bits.join('  ·  ');
    copyCol.append(h, catLine, copy, meta);
    bodyPad.append(copyCol);
    if (characterSrc) {
      const slot = document.createElement('span');
      slot.className = 'app-preview-character-slot';
      const figure = document.createElement('img');
      figure.className = 'app-preview-character';
      figure.alt = '';
      figure.decoding = 'async';
      settleImage(slot, figure);
      figure.src = characterSrc;
      slot.append(figure);
      bodyPad.append(slot);
    }

    node.append(galleryWrap, bodyPad);

    const buttons = openUrl
      ? [
          linkButton('hub-sheet-next', preview.dataset.detail, 'Voir la fiche', false),
          linkButton('hub-sheet-go', openUrl, 'Ouvrir l’app', true, 'M14 4h6v6M10 14L20 4M20 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h5'),
        ]
      : [
          linkButton('hub-sheet-go', preview.dataset.detail, 'Voir la fiche complète', false, 'M5 12h14M13 5l7 7-7 7'),
        ];

    openSheet({ kickerText: category, titleText: name, node, actionNodes: buttons, variant: 'app-preview' });
  }, true);
  sheet.querySelectorAll('[data-hub-sheet-close]').forEach((button) => button.addEventListener('click', close));
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape' && !sheet.hidden) close(); });
  let startY = 0;
  let dragging = false;
  card.addEventListener('pointerdown', (event) => {
    if (event.button !== 0 || !event.target.closest('.hub-sheet-grab')) return;
    dragging = true;
    startY = event.clientY;
    card.style.transition = 'none';
  });
  card.addEventListener('pointermove', (event) => {
    if (!dragging) return;
    card.style.transform = `translateY(${Math.max(0, event.clientY - startY)}px)`;
  });
  const endDrag = (event) => {
    if (!dragging) return;
    dragging = false;
    const distance = Math.max(0, event.clientY - startY);
    card.style.transition = '';
    card.style.transform = '';
    if (distance > 90) close();
  };
  card.addEventListener('pointerup', endDrag);
  card.addEventListener('pointercancel', endDrag);
})();

// Logos des cartes : lever le squelette dès que l'image est prête.
(() => {
  const settleCover = (cover) => {
    if (!cover || !cover.classList.contains('is-pending')) return;
    const img = cover.querySelector('img');
    const done = () => cover.classList.remove('is-pending');
    if (!img) {
      done();
      return;
    }
    if (!img.getAttribute('src') && !img.dataset.lazySrc) {
      done();
      return;
    }
    if (img.getAttribute('src') && img.complete && img.naturalWidth > 0) {
      done();
      return;
    }
    if (img.getAttribute('src') && img.complete && img.naturalWidth === 0) {
      done();
      return;
    }
    img.addEventListener('load', done, { once: true });
    img.addEventListener('error', done, { once: true });
  };
  const settleAll = (root = document) => {
    (root.querySelectorAll ? root : document)
      .querySelectorAll('.compact-cover.is-pending')
      .forEach(settleCover);
  };
  window.hubSettleCovers = settleAll;
  settleAll();
})();

// Cartes : squelette visible hors écran, révélation à l'approche.
(() => {
  if (!('IntersectionObserver' in window)) return;
  const reveal = (card) => {
    card.querySelectorAll('img[data-lazy-src]').forEach((img) => {
      if (!img.getAttribute('src')) img.src = img.dataset.lazySrc;
      img.removeAttribute('data-lazy-src');
    });
    card.classList.remove('is-lazy');
    card.querySelectorAll('.compact-cover.is-pending').forEach((cover) => {
      const img = cover.querySelector('img');
      if (!img) {
        cover.classList.remove('is-pending');
        return;
      }
      const done = () => cover.classList.remove('is-pending');
      if (img.complete && img.naturalWidth > 0) done();
      else {
        img.addEventListener('load', done, { once: true });
        img.addEventListener('error', done, { once: true });
      }
    });
  };
  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      reveal(entry.target);
      observer.unobserve(entry.target);
    });
  }, { rootMargin: '96px 0px', threshold: 0.01 });
  const arm = (root) => {
    const scope = root || document;
    scope.querySelectorAll('.app-card.compact-card:not([data-lazy-armed])').forEach((card) => {
      card.dataset.lazyArmed = '1';
      const box = card.getBoundingClientRect();
      const near = box.top < window.innerHeight + 72 && box.bottom > -40;
      if (near) {
        reveal(card);
        return;
      }
      card.querySelectorAll('.compact-cover img[src]').forEach((img) => {
        img.dataset.lazySrc = img.getAttribute('src');
        img.removeAttribute('src');
        img.removeAttribute('loading');
      });
      card.classList.add('is-lazy');
      const cover = card.querySelector('.compact-cover');
      if (cover) cover.classList.add('is-pending');
      observer.observe(card);
    });
    if (window.hubSettleCovers) window.hubSettleCovers(scope);
  };
  window.hubArmLazyCards = arm;
  arm(document);
})();

// Le répertoire charge la suite au fil du scroll, comme un flux d'actualité.
(() => {
  const grid = document.querySelector('#app-catalogue');
  const sentinel = document.querySelector('.catalogue-sentinel');
  const feedEnd = document.querySelector('[data-feed-end]');
  const feedTop = document.querySelector('[data-feed-top]');
  const feedMeta = document.querySelector('[data-feed-meta]');
  if (feedTop) {
    feedTop.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
  }
  if (!grid || !sentinel || !('IntersectionObserver' in window)) return;
  const skeletons = sentinel.querySelector('.catalogue-skeletons');
  const loader = sentinel.querySelector('.catalogue-feed-loader');
  const more = sentinel.querySelector('.catalogue-more');
  const isFeed = sentinel.classList.contains('is-feed-sentinel');
  const total = Number(sentinel.dataset.total || feedMeta?.dataset.feedTotal || 0);
  let next = sentinel.dataset.next;
  let busy = false;
  let pagesLoaded = 0;

  const seenKeys = new Set(
    [...grid.querySelectorAll('.app-card')].map((c) => c.dataset.detail || c.querySelector('a')?.getAttribute('href') || '')
  );

  const updateMeta = () => {
    const count = grid.querySelectorAll('.app-card').length;
    const shownEl = document.querySelector('[data-feed-shown]');
    if (shownEl) shownEl.textContent = String(count);
    if (feedMeta && total > 0 && !next) {
      feedMeta.textContent = `${count} application${count > 1 ? 's' : ''}`;
    }
  };

  const finishFeed = () => {
    sentinel.remove();
    observer.disconnect();
    updateMeta();
    if (feedEnd) {
      feedEnd.hidden = false;
      if (feedTop && pagesLoaded > 0) feedTop.hidden = false;
    }
  };

  const take = async () => {
    if (!next || busy) return;
    busy = true;
    let loaded = false;
    if (skeletons && isFeed) skeletons.hidden = false;
    if (loader) loader.hidden = false;
    if (more) more.hidden = true;
    try {
      const response = await fetch(next, { headers: { 'X-Requested-With': 'fetch' } });
      if (!response.ok) throw new Error('catalogue');
      const box = document.createElement('div');
      box.innerHTML = await response.text();
      const frag = document.createDocumentFragment();
      let idx = 0;
      box.querySelectorAll('.app-card').forEach((item) => {
        const key = item.dataset.detail || item.querySelector('a')?.getAttribute('href') || '';
        if (key && seenKeys.has(key)) return;
        if (key) seenKeys.add(key);
        item.classList.add('is-feed-entered');
        item.style.setProperty('--feed-delay', `${Math.min(idx * 18, 100)}ms`);
        idx += 1;
        frag.append(item);
      });
      grid.append(frag);
      if (window.hubArmLazyCards) window.hubArmLazyCards(grid);
      else if (window.hubSettleCovers) window.hubSettleCovers(grid);
      pagesLoaded += 1;
      next = box.querySelector('.catalogue-meta')?.dataset.next || '';
      updateMeta();
      if (!next) {
        finishFeed();
      } else {
        loaded = true;
      }
    } catch {
      if (more) {
        more.hidden = false;
        more.textContent = 'Réessayer le chargement';
      }
    } finally {
      busy = false;
      if (skeletons) skeletons.hidden = true;
      if (loader) loader.hidden = true;
    }
    if (!loaded || !next || !sentinel.isConnected) return;
    // Si l'écran est très grand et que la sentinelle reste visible, précharger le lot suivant.
    requestAnimationFrame(() => {
      if (!sentinel.isConnected || !next || busy) return;
      if (sentinel.getBoundingClientRect().top < window.innerHeight + 360) take();
    });
  };

  if (more) {
    more.addEventListener('click', (event) => {
      event.preventDefault();
      take();
    });
  }
  const observer = new IntersectionObserver((entries) => {
    if (entries.some((entry) => entry.isIntersecting)) take();
  }, { rootMargin: isFeed ? '420px 0px' : '240px 0px' });
  observer.observe(sentinel);
})();

// En-tête toujours visible : se rétrécit dès qu'on descend, partout où il est affiché.
(() => {
  const header = document.querySelector('.header');
  if (!header) return;
  const homeHero = document.querySelector('.hub-hero-wide');
  if (homeHero) document.body.classList.add('has-home-hero');
  let queued = false;
  const apply = (compact) => {
    header.classList.toggle('is-compact', compact);
    document.body.classList.toggle('is-header-compact', compact);
    document.body.classList.toggle('is-studio-compact', compact && document.body.classList.contains('account-studio'));
  };
  const update = () => {
    const y = Math.max(0, window.scrollY);
    const heroBottom = homeHero ? homeHero.getBoundingClientRect().bottom : 0;
    const ocean = document.body.classList.contains('is-search-ocean');
    const progress = Number.parseFloat(getComputedStyle(document.body).getPropertyValue('--ocean-progress')) || 0;
    if (y > 18 || ocean || progress > 0.08 || (homeHero && heroBottom < 64)) apply(true);
    else if (y < 6 && progress < 0.04) apply(false);
    queued = false;
  };
  window.addEventListener('scroll', () => {
    if (!queued) { queued = true; requestAnimationFrame(update); }
  }, {passive: true});
  window.addEventListener('pageshow', update);
  update();
})();

// La barre basse se retire fluidement pendant la descente et réapparaît dès qu'on remonte.
(() => {
  const nav = document.querySelector('.mobile-nav');
  if (!nav) return;
  let last = Math.max(0, window.scrollY);
  let lastSh = document.documentElement.scrollHeight;
  let queued = false;
  let downAcc = 0;
  let upAcc = 0;
  let awayLockUntil = 0;
  let showLockUntil = 0;
  const update = () => {
    const y = Math.max(0, window.scrollY);
    const sh = document.documentElement.scrollHeight;
    const shDelta = sh - lastSh;
    const delta = y - last;
    const nearTop = y <= 28;
    const maxScroll = Math.max(0, sh - window.innerHeight);
    const nearBottom = maxScroll > 120 && y >= maxScroll - 24;
    const focused = nav.contains(document.activeElement);
    // Ignore les micro-variations de scrollY provoquées par la contraction/expansion du header ou le flux infini.
    const layoutShift = Math.abs(shDelta) > 4 && Math.abs(Math.abs(delta) - Math.abs(shDelta)) <= 10;
    if (!layoutShift) {
      if (delta > 0) { downAcc += delta; upAcc = 0; }
      else if (delta < 0) { upAcc += -delta; downAcc = 0; }
    }
    const now = performance.now();
    if (nearTop || nearBottom || focused) {
      nav.classList.remove('is-away');
      document.body.classList.remove('is-nav-away');
      upAcc = 0; downAcc = 0;
    } else if (!layoutShift && now > showLockUntil && y > 56 && (downAcc > 12 || delta > 8)) {
      if (!nav.classList.contains('is-away')) awayLockUntil = now + 380;
      nav.classList.add('is-away');
      document.body.classList.add('is-nav-away');
    } else if (!layoutShift && now > awayLockUntil && (upAcc > 14 || delta < -12)) {
      if (nav.classList.contains('is-away')) showLockUntil = now + 380;
      nav.classList.remove('is-away');
      document.body.classList.remove('is-nav-away');
    }
    last = y;
    lastSh = sh;
    queued = false;
  };
  window.addEventListener('scroll', () => {
    if (!queued) { queued = true; requestAnimationFrame(update); }
  }, { passive: true });
  window.addEventListener('pageshow', () => {
    nav.classList.remove('is-away');
    document.body.classList.remove('is-nav-away');
    last = Math.max(0, window.scrollY);
    lastSh = document.documentElement.scrollHeight;
  });
})();

// Sélecteurs accessibles : le select Django reste la source du formulaire.
(() => {
  let closeCurrent;
  document.querySelectorAll('.search-form select, .hub-form select, .journey-form select').forEach((select, index) => {
    if (select.multiple || select.size > 1 || select.classList.contains('stay-native')) return;
    const labels = [...select.labels];
    const labelText = labels.map(label => { const copy = label.cloneNode(true); copy.querySelectorAll('select,svg').forEach(node=>node.remove()); return copy.textContent.trim(); }).join(' ');
    const wrapper = document.createElement('div'); wrapper.className = 'hub-select';
    const parentLabel = select.closest('label');
    if (parentLabel) parentLabel.after(wrapper); else select.before(wrapper);
    wrapper.append(select);
    const trigger = document.createElement('button'); trigger.type = 'button';
    trigger.className = 'hub-select-trigger'; trigger.id = (select.id || 'hub-select-' + index) + '-trigger';
    trigger.setAttribute('role', 'combobox'); trigger.setAttribute('aria-haspopup', 'listbox');
    trigger.setAttribute('aria-expanded', 'false'); trigger.setAttribute('aria-required', String(select.required));
    labels.forEach((label, i) => { if (!label.id) label.id = trigger.id + '-label-' + i; label.htmlFor = trigger.id; });
    trigger.setAttribute('aria-label', labelText || 'Choisir une option');
    if (select.getAttribute('aria-describedby')) trigger.setAttribute('aria-describedby', select.getAttribute('aria-describedby'));
    const text = document.createElement('span'); trigger.append(text);
    const menu = document.createElement('div'); menu.id = trigger.id + '-options';
    menu.className = 'hub-select-menu'; menu.hidden = true; menu.setAttribute('role', 'listbox');
    menu.setAttribute('aria-label', labelText || 'Options');
    trigger.setAttribute('aria-controls', menu.id);
    const options = [...select.options]; let active = Math.max(0, select.selectedIndex); let buffer = '', typedAt = 0;
    const rows = options.map((option, i) => {
      const row = document.createElement('div'); row.className = 'hub-select-option'; row.tabIndex = -1; row.id = menu.id + '-' + i;
      row.setAttribute('role', 'option'); row.setAttribute('aria-disabled', String(option.disabled)); row.textContent = option.text;
      row.addEventListener('click', () => choose(i)); menu.append(row); return row;
    });
    function sync() {
      text.textContent = select.selectedOptions[0]?.text || 'Choisir'; trigger.disabled = select.disabled;
      rows.forEach((row, i) => row.setAttribute('aria-selected', String(i === select.selectedIndex)));
      trigger.setAttribute('aria-invalid', select.getAttribute('aria-invalid') || 'false');
    }
    function highlight(i) {
      active = i; rows.forEach((row, j) => row.classList.toggle('is-focused', j === i));
      trigger.setAttribute('aria-activedescendant', rows[i]?.id || '');
      rows[i]?.scrollIntoView({block:'nearest'});
    }
    function close() { menu.hidden = true; trigger.setAttribute('aria-expanded', 'false'); trigger.removeAttribute('aria-activedescendant'); }
    function open() {
      if (closeCurrent) closeCurrent(); closeCurrent = close;
      menu.hidden = false; trigger.setAttribute('aria-expanded', 'true'); highlight(Math.max(0, select.selectedIndex));
    }
    function choose(i) {
      if (options[i].disabled) return;
      select.selectedIndex = i; select.dispatchEvent(new Event('input', {bubbles:true}));
      select.dispatchEvent(new Event('change', {bubbles:true})); sync(); close(); trigger.focus();
    }
    trigger.addEventListener('click', () => menu.hidden ? open() : close());
    trigger.addEventListener('keydown', event => {
      if (event.key === 'Tab') { close(); return; }
      if (event.key === 'Escape') { event.preventDefault(); close(); return; }
      if (['Enter', ' '].includes(event.key)) { event.preventDefault(); menu.hidden ? open() : choose(active); return; }
      if (['ArrowDown','ArrowUp','Home','End'].includes(event.key)) {
        event.preventDefault(); if (menu.hidden) { open(); return; }
        const enabled = options.map((o,i)=>o.disabled ? -1 : i).filter(i=>i>=0);
        const at = enabled.indexOf(active);
        const next = event.key === 'Home' ? enabled[0] : event.key === 'End' ? enabled.at(-1) : enabled[Math.max(0,Math.min(enabled.length-1,at+(event.key==='ArrowDown'?1:-1)))];
        if (next !== undefined) highlight(next); return;
      }
      if (event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey) {
        event.preventDefault(); const now = Date.now(); buffer = now-typedAt>700 ? event.key : buffer+event.key; typedAt = now;
        if (menu.hidden) open(); const found = options.findIndex(o=>!o.disabled && o.text.toLocaleLowerCase().startsWith(buffer.toLocaleLowerCase()));
        if (found >= 0) highlight(found);
      }
    });
    wrapper.addEventListener('focusout', event => { if (!wrapper.contains(event.relatedTarget)) close(); });
    document.addEventListener('click', event => { if (!wrapper.contains(event.target)) close(); });
    select.addEventListener('change', sync);
    select.addEventListener('invalid', event => { event.preventDefault(); trigger.setAttribute('aria-invalid','true'); trigger.focus(); });
    select.form?.addEventListener('reset', () => setTimeout(() => { sync(); close(); },0));
    if (parentLabel) {
      const caption = document.createElement('span'); caption.className = 'hub-select-caption'; caption.textContent = labelText; wrapper.append(caption);
    }
    wrapper.append(trigger,menu); select.classList.add('hub-select-native'); select.tabIndex = -1; select.setAttribute('aria-hidden','true'); sync();
  });
})();

// La note est le nombre d'étoiles allumées, de la première jusqu'à celle choisie.
(() => {
  document.querySelectorAll('.rating-picker').forEach(picker => {
    const labels = [...picker.querySelectorAll('label')].filter(label => label.querySelector('input'));
    if (!labels.length) return;
    const paint = (value) => labels.forEach(label => {
      label.classList.toggle('is-on', Number(label.querySelector('input').value) <= value);
    });
    const current = () => {
      const checked = picker.querySelector('input:checked');
      return checked ? Number(checked.value) : 0;
    };
    picker.addEventListener('pointerover', event => {
      const label = event.target.closest('label');
      if (!label || !picker.contains(label)) return;
      const input = label.querySelector('input');
      if (input) paint(Number(input.value));
    });
    picker.addEventListener('pointerleave', () => paint(current()));
    picker.addEventListener('focusin', event => {
      const input = event.target.closest('input');
      if (input && picker.contains(input)) paint(Number(input.value));
    });
    picker.addEventListener('focusout', event => {
      if (!picker.contains(event.relatedTarget)) paint(current());
    });
    picker.addEventListener('change', () => paint(current()));
    paint(current());
  });
})();

(() => {
  const hero = document.querySelector('[data-hero-carousel]');
  if (!hero) return;
  const slides = [...hero.querySelectorAll('.hero-slide')];
  if (slides.length < 2) return;
  const dots = [...hero.querySelectorAll('[data-hero-dot]')];
  let index = 0;
  let timer = 0;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const show = (next) => {
    index = (next + slides.length) % slides.length;
    slides.forEach((slide, i) => slide.classList.toggle('is-active', i === index));
    dots.forEach((dot, i) => dot.setAttribute('aria-current', i === index ? 'true' : 'false'));
  };
  const arm = () => {
    clearInterval(timer);
    if (reduced) return;
    timer = setInterval(() => show(index + 1), 5500);
  };
  hero.querySelector('[data-hero-prev]')?.addEventListener('click', () => { show(index - 1); arm(); });
  hero.querySelector('[data-hero-next]')?.addEventListener('click', () => { show(index + 1); arm(); });
  dots.forEach((dot) => dot.addEventListener('click', () => { show(Number(dot.dataset.heroDot)); arm(); }));
  arm();
})();

// « Explorer le catalogue » descend jusqu'aux premières cartes, sous la recherche.
(() => {
  const cta = document.querySelector('.hub-hero-wide .hero-actions a.hero-primary-cta');
  const target = document.querySelector('.stay-for-you, #app-catalogue') || document.getElementById('applications');
  if (!cta || !target) return;
  cta.addEventListener('click', (event) => {
    event.preventDefault();
    event.stopImmediatePropagation();
    document.querySelector('#hub-loader')?.setAttribute('hidden', '');
    document.querySelector('#navigation-progress')?.setAttribute('hidden', '');
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const header = document.querySelector('.header');
    const offset = (header ? header.getBoundingClientRect().height : 64) + 12;
    const top = Math.max(0, target.getBoundingClientRect().top + window.scrollY - offset);
    window.scrollTo({ top, behavior: reduced ? 'auto' : 'smooth' });
    history.pushState(null, '', '#applications');
  });
})();

// Indicateur hero : scroll vers la suite + disparition au défilement.
(() => {
  const cue = document.querySelector('.hero-scroll-cue');
  const target = document.getElementById('recherche') || document.getElementById('applications');
  if (!cue) return;
  const hide = () => {
    if (window.scrollY > 48) cue.classList.add('is-away');
    else cue.classList.remove('is-away');
  };
  cue.addEventListener('click', (event) => {
    if (!target || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    event.preventDefault();
    document.querySelector('#hub-loader')?.setAttribute('hidden', '');
    document.querySelector('#navigation-progress')?.setAttribute('hidden', '');
    target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    history.pushState(null, '', '#recherche');
  });
  window.addEventListener('scroll', hide, { passive: true });
  hide();
})();

// Accueil dual : mode hero-page exclusif ↔ mode moteur d'applications.
(() => {
  const apps = document.querySelector('#applications[data-search-ocean]');
  if (!apps) return;
  const hero = document.querySelector('.hub-hero-wide.hub-hero-simple');
  const sheet = document.querySelector('[data-search-ocean-root]');
  const forced = apps.dataset.oceanOpen === 'true';
  const reducedMq = window.matchMedia('(prefers-reduced-motion: reduce)');
  const phoneMq = window.matchMedia('(max-width: 760px)');
  const reduced = () => reducedMq.matches;
  const isPhone = () => phoneMq.matches && !!hero;

  document.body.classList.add('home-dual-mode');

  let queued = false;
  let wasOcean = forced;
  let lastPacked = '';
  let current = forced ? 1 : 0;
  let target = current;
  let touchStart = null;

  const clamp = (value) => Math.min(1, Math.max(0, value));
  const smooth = (t) => t * t * (3 - 2 * t);

  const applyMode = (active, progress) => {
    const next = forced || active;
    document.documentElement.style.setProperty('--ocean-progress', progress.toFixed(3));
    if (hero) hero.style.setProperty('--hero-retreat', progress.toFixed(3));
    document.body.classList.toggle('is-search-ocean', next);
    document.body.classList.toggle('is-hero-mode', !next && !!hero);
    document.body.classList.toggle('is-phone-sheet', isPhone());
    if (sheet) sheet.dataset.ocean = next ? 'open' : 'idle';
    apps.dataset.ocean = next ? 'open' : 'idle';
    wasOcean = next;
  };

  const setOcean = (active) => {
    if (forced) active = true;
    if (!isPhone()) {
      applyMode(active, active ? 1 : 0);
      return;
    }
    if (active) (sheet || apps).scrollIntoView({ behavior: reduced() ? 'auto' : 'smooth', block: 'start' });
    else window.scrollTo({ top: 0, behavior: reduced() ? 'auto' : 'smooth' });
  };

  const enterOcean = () => setOcean(true);
  const leaveOcean = () => {
    if (forced) {
      window.location.href = '/';
      return;
    }
    document.body.classList.remove('is-stay-search-open', 'is-stay-phone-open', 'is-stay-pop-open');
    setOcean(false);
  };

  const sample = () => {
    const rect = (sheet || apps).getBoundingClientRect();
    const baseStart = isPhone() ? Math.max(240, window.innerHeight * 0.72) : Math.max(320, window.innerHeight * 0.92);
    const start = Math.min(baseStart, rect.top + window.scrollY);
    const end = isPhone() ? 16 : 48;
    const raw = forced ? 1 : (window.scrollY < 4 ? 0 : clamp((start - rect.top) / Math.max(1, start - end)));
    return { raw, rect };
  };

  const paint = () => {
    const { raw, rect } = sample();
    target = reduced() ? (raw > 0.55 ? 1 : 0) : raw;
    const follow = reduced() ? 1 : (isPhone() ? 0.28 : 0.18);
    current += (target - current) * follow;
    if (Math.abs(target - current) < 0.0015) current = target;
    const progress = reduced() ? current : smooth(current);
    const enter = isPhone() ? (rect.top <= 96 || progress >= 0.78) : (progress >= 0.5 || rect.top <= 140);
    const leave = isPhone() ? (rect.top > 136 || window.scrollY < 32) : ((progress <= 0.22 && rect.top > 200) || window.scrollY < 40);
    const active = forced || (window.scrollY >= (isPhone() ? 32 : 40) && (wasOcean ? !leave : enter));
    const packed = progress.toFixed(3) + ':' + (active ? '1' : '0');
    if (packed !== lastPacked) {
      lastPacked = packed;
      applyMode(active, progress);
    }
    queued = Math.abs(target - current) >= 0.0015;
    if (queued) requestAnimationFrame(paint);
  };

  const arm = () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(paint);
  };

  document.addEventListener('hub:enter-ocean', enterOcean);
  document.addEventListener('hub:leave-ocean', leaveOcean);

  document.querySelectorAll('a[href="#recherche"]').forEach((link) => {
    link.addEventListener('click', (event) => {
      if (!isPhone()) return;
      event.preventDefault();
      enterOcean();
    });
  });

  document.addEventListener('click', (event) => {
    const back = event.target.closest('[data-home-back]');
    if (back) {
      event.preventDefault();
      leaveOcean();
      return;
    }
    if (!isPhone()) return;
    const brand = event.target.closest('a.brand');
    if (brand && document.body.classList.contains('is-search-ocean') && !forced) {
      event.preventDefault();
      leaveOcean();
    }
  });

  const syncViewport = () => {
    lastPacked = '';
    document.body.classList.toggle('is-phone-sheet', isPhone());
    arm();
  };

  window.addEventListener('scroll', arm, { passive: true });
  window.addEventListener('resize', syncViewport, { passive: true });
  window.addEventListener('pageshow', arm);
  phoneMq.addEventListener('change', syncViewport);
  applyMode(forced, forced ? 1 : 0);
  paint();
})();

(() => {
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  document.querySelectorAll('[data-stay-rail]').forEach((section) => {
    const rail = section.querySelector('.stay-rail, .app-grid');
    const buttons = [...section.querySelectorAll('[data-stay-dir]')];
    if (!rail || !buttons.length) return;
    buttons.forEach((button) => {
      button.addEventListener('click', () => {
        rail.scrollBy({
          left: Number(button.dataset.stayDir) * Math.max(240, rail.clientWidth * 0.8),
          behavior: reduced() ? 'auto' : 'smooth',
        });
      });
    });
  });
})();

(() => {
  const dock = document.querySelector('[data-stay-dock]');
  const bar = document.querySelector('[data-stay-bar]');
  if (!dock || !bar) return;
  const phoneMq = window.matchMedia('(max-width: 760px)');
  const isPhone = () => phoneMq.matches;
  const segs = [...bar.querySelectorAll('[data-stay-seg]')];
  const queryInput = bar.querySelector('input[name="q"]');
  const catSelect = bar.querySelector('select[name="categorie"]');
  const sortSelect = bar.querySelector('select[name="tri"]');
  let lastY = window.scrollY;
  let wasStuck = false;
  let compact = false;
  let intent = 0;
  let lockUntil = 0;
  let touchY = null;
  const phoneOpenBtn = dock.querySelector('[data-stay-phone-open]');
  const phoneSummary = dock.querySelector('[data-stay-phone-summary]');
  const phoneSub = dock.querySelector('[data-stay-phone-sub]');
  const queryPreview = bar.querySelector('[data-stay-query-preview]');
  const phoneScrim = dock.querySelector('[data-stay-phone-scrim]');
  const segByName = (name) => segs.find((item) => item.dataset.staySeg === name);

  const refreshPhoneSummary = () => {
    const q = queryInput?.value.trim() || '';
    const cat = bar.querySelector('[data-stay-cat-label]')?.textContent.trim() || 'Toutes';
    const sort = bar.querySelector('[data-stay-sort-label]')?.textContent.trim() || 'Les nouveautés';
    if (queryPreview) queryPreview.textContent = q || 'Nom ou créateur';
    if (phoneSummary) phoneSummary.textContent = q || 'Commencer ma recherche';
    if (phoneSub) phoneSub.textContent = `${cat} · ${sort}`;
  };

  const setPhoneScrim = (on) => {
    document.body.classList.toggle('is-stay-pop-open', on);
  };

  const setCompact = (on) => {
    const next = on && document.body.classList.contains('is-search-ocean');
    if (next === compact) return;
    compact = next;
    document.body.classList.toggle('is-stay-compact', compact);
    if (compact) {
      document.body.classList.remove('is-stay-search-open', 'is-stay-phone-open');
      phoneOpenBtn?.setAttribute('aria-expanded', 'false');
      closeAll();
      refreshPhoneSummary();
    }
    lockUntil = performance.now() + 320;
  };

  const foldPhoneSearch = () => {
    setPhoneScrim(false);
    document.body.classList.remove('is-stay-search-open', 'is-stay-phone-open', 'is-stay-pop-open');
    phoneOpenBtn?.setAttribute('aria-expanded', 'false');
    closeAll();
    if (document.body.classList.contains('is-search-ocean')) setCompact(true);
    refreshPhoneSummary();
  };

  const unfoldPhoneSearch = (seg) => {
    setCompact(false);
    document.body.classList.add('is-stay-search-open');
    phoneOpenBtn?.setAttribute('aria-expanded', 'true');
    setPhoneScrim(true);
    const target = seg || segByName('query');
    if (target) openSeg(target);
  };

  const markCurrent = (pop) => {
    if (!pop) return;
    const cat = catSelect?.value || '';
    const sort = sortSelect?.value || 'recent';
    pop.querySelectorAll('[data-stay-cat]').forEach((btn) => {
      const on = (btn.dataset.stayCat || '') === cat;
      btn.classList.toggle('is-current', on);
      btn.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    pop.querySelectorAll('[data-stay-sort]').forEach((btn) => {
      const on = btn.dataset.staySort === sort;
      btn.classList.toggle('is-current', on);
      btn.setAttribute('aria-selected', on ? 'true' : 'false');
    });
  };

  const setPop = (seg, on) => {
    const pop = seg.querySelector('.stay-pop');
    const hit = seg.querySelector('.stay-seg-hit');
    if (hit && hit.tagName === 'BUTTON') hit.setAttribute('aria-expanded', on ? 'true' : 'false');
    if (!pop) return;
    window.clearTimeout(pop._hideTimer);
    if (on) {
      markCurrent(pop);
      pop.hidden = false;
      pop.offsetWidth;
      pop.classList.add('is-open');
    } else {
      pop.classList.remove('is-open');
      pop._hideTimer = window.setTimeout(() => {
        if (!seg.classList.contains('is-active')) pop.hidden = true;
      }, 280);
    }
  };

  const closeAll = () => {
    segs.forEach((seg) => {
      seg.classList.remove('is-active');
      setPop(seg, false);
    });
    setPhoneScrim(false);
  };

  const openSeg = (seg) => {
    if (compact) {
      if (isPhone()) unfoldPhoneSearch(seg);
      else {
        setCompact(false);
        window.setTimeout(() => { if (seg) openSeg(seg); }, 200);
      }
      return;
    }
    segs.forEach((other) => {
      const on = other === seg;
      other.classList.toggle('is-active', on);
      setPop(other, on);
    });
    if (isPhone() && document.body.classList.contains('is-stay-search-open') && seg) {
      setPhoneScrim(true);
    }
  };

  segs.forEach((seg) => {
    const hit = seg.querySelector('.stay-seg-hit');
    if (!hit) return;
    if (hit.tagName === 'BUTTON') {
      hit.addEventListener('click', (event) => {
        event.stopPropagation();
        if (isPhone() && document.body.classList.contains('is-stay-search-open')) {
          queryInput?.blur();
          openSeg(seg);
          return;
        }
        if (seg.classList.contains('is-active')) closeAll();
        else openSeg(seg);
      });
    } else {
      hit.addEventListener('click', () => {
        if (isPhone() && document.body.classList.contains('is-stay-search-open') && !seg.classList.contains('is-active')) {
          openSeg(seg);
          window.setTimeout(() => queryInput?.focus({ preventScroll: true }), 40);
        }
      });
    }
  });

  queryInput?.addEventListener('focus', () => openSeg(segByName('query')));
  queryInput?.addEventListener('input', () => {
    const needle = queryInput.value.trim().toLowerCase();
    bar.querySelectorAll('[data-stay-fill]').forEach((button) => {
      const name = button.dataset.stayFill.toLowerCase();
      button.hidden = needle && !name.includes(needle);
    });
  });

  bar.addEventListener('click', (event) => {
    const clear = event.target.closest('[data-stay-clear]');
    if (clear) {
      if (queryInput) {
        queryInput.value = '';
        bar.querySelectorAll('[data-stay-fill]').forEach((b) => { b.hidden = false; });
      }
      if (catSelect) catSelect.value = '';
      if (sortSelect) sortSelect.value = 'recent';
      const catLabel = bar.querySelector('[data-stay-cat-label]');
      const sortLabel = bar.querySelector('[data-stay-sort-label]');
      if (catLabel) catLabel.textContent = 'Toutes';
      if (sortLabel) sortLabel.textContent = 'Les nouveautés';
      segs.forEach((s) => markCurrent(s.querySelector('.stay-pop')));
      refreshPhoneSummary();
      openSeg(segByName('query'));
      return;
    }
    const fill = event.target.closest('[data-stay-fill]');
    if (fill && queryInput) {
      queryInput.value = fill.dataset.stayFill;
      refreshPhoneSummary();
      if (isPhone() && document.body.classList.contains('is-stay-search-open')) openSeg(segByName('category'));
      else closeAll();
      return;
    }
    const cat = event.target.closest('[data-stay-cat]');
    if (cat && catSelect) {
      catSelect.value = cat.dataset.stayCat || '';
      const label = bar.querySelector('[data-stay-cat-label]');
      if (label) label.textContent = cat.dataset.stayCatName || 'Toutes';
      markCurrent(cat.closest('.stay-pop'));
      refreshPhoneSummary();
      if (isPhone() && document.body.classList.contains('is-stay-search-open')) {
        openSeg(segByName('sort'));
        return;
      }
      closeAll();
      if (typeof bar.requestSubmit === 'function') bar.requestSubmit();
      else bar.submit();
      return;
    }
    const sort = event.target.closest('[data-stay-sort]');
    if (sort && sortSelect) {
      sortSelect.value = sort.dataset.staySort;
      const label = bar.querySelector('[data-stay-sort-label]');
      if (label) label.textContent = sort.dataset.staySortName;
      markCurrent(sort.closest('.stay-pop'));
      refreshPhoneSummary();
      if (isPhone() && document.body.classList.contains('is-stay-search-open')) return;
      closeAll();
      if (typeof bar.requestSubmit === 'function') bar.requestSubmit();
      else bar.submit();
    }
  });

  document.addEventListener('click', (event) => {
    if (bar.contains(event.target) || event.target.closest('[data-stay-phone-open]')) return;
    if (document.body.classList.contains('is-stay-search-open')) foldPhoneSearch();
    else closeAll();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    if (document.body.classList.contains('is-stay-search-open')) foldPhoneSearch();
    else closeAll();
  });

  phoneOpenBtn?.addEventListener('click', () => unfoldPhoneSearch());
  bar.querySelectorAll('[data-stay-phone-close]').forEach((btn) => {
    btn.addEventListener('click', () => foldPhoneSearch());
  });
  phoneScrim?.addEventListener('click', () => foldPhoneSearch());

  bar.querySelector('.stay-track')?.addEventListener('click', (event) => {
    if (!compact || event.target.closest('.stay-go')) return;
    event.preventDefault();
    const seg = event.target.closest('[data-stay-seg]');
    if (isPhone()) unfoldPhoneSearch(seg);
    else openSeg(seg);
  });

  bar.addEventListener('submit', () => {
    window.setTimeout(foldPhoneSearch, 50);
  });

  let oceanFoldState = null;
  let syncingFold = false;
  const syncPhoneFold = () => {
    if (syncingFold) return;
    const ocean = document.body.classList.contains('is-search-ocean');
    if (oceanFoldState !== null && ocean === oceanFoldState) return;
    oceanFoldState = ocean;
    syncingFold = true;
    try {
      if (ocean) setCompact(false);
      else {
        if (!isPhone()) document.body.classList.remove('is-stay-search-open', 'is-stay-phone-open', 'is-stay-pop-open');
        if (!isPhone()) setPhoneScrim(false);
        setCompact(false);
      }
    } finally {
      syncingFold = false;
    }
  };

  phoneMq.addEventListener('change', () => {
    oceanFoldState = null;
    syncPhoneFold();
  });
  queryInput?.addEventListener('input', refreshPhoneSummary);

  const oceanObs = new MutationObserver(syncPhoneFold);
  oceanObs.observe(document.body, { attributes: true, attributeFilter: ['class'] });
  syncPhoneFold();
  refreshPhoneSummary();

  const triggerQuickSearch = () => {
    if (isPhone()) {
      unfoldPhoneSearch(segByName('query'));
      window.setTimeout(() => queryInput?.focus(), 140);
      return;
    }
    const target = document.getElementById('recherche') || dock;
    const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (target) target.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
    setCompact(false);
    const delay = reduced ? 30 : 420;
    window.setTimeout(() => {
      openSeg(segByName('query'));
      queryInput?.focus({ preventScroll: true });
    }, delay);
  };

  document.querySelectorAll('[data-nav-search]').forEach((btn) => {
    btn.addEventListener('click', (event) => {
      event.preventDefault();
      event.stopPropagation();
      triggerQuickSearch();
    });
  });

  try {
    const params = new URLSearchParams(location.search);
    if (params.get('recherche') === '1') {
      params.delete('recherche');
      const clean = `${location.pathname}${params.toString() ? `?${params.toString()}` : ''}${location.hash}`;
      history.replaceState(null, '', clean);
      window.setTimeout(triggerQuickSearch, 180);
    }
  } catch (_) {}

  window.addEventListener('wheel', (event) => {
    intent = Math.sign(event.deltaY) || intent;
  }, { passive: true });
  window.addEventListener('touchstart', (event) => {
    touchY = event.touches[0]?.clientY ?? null;
  }, { passive: true });
  window.addEventListener('touchmove', (event) => {
    const y = event.touches[0]?.clientY;
    if (y == null || touchY == null) return;
    const delta = touchY - y;
    if (Math.abs(delta) > 6) intent = Math.sign(delta);
    touchY = y;
  }, { passive: true });

  const syncDockSpace = () => {
    if (isPhone() || !document.body.classList.contains('is-search-ocean')) {
      document.documentElement.style.setProperty('--stay-dock-space', '0px');
      return;
    }
    document.documentElement.style.setProperty('--stay-dock-space', `${Math.ceil(dock.getBoundingClientRect().height)}px`);
  };
  if (typeof ResizeObserver === 'function') new ResizeObserver(syncDockSpace).observe(dock);
  window.addEventListener('resize', syncDockSpace, { passive: true });
  syncDockSpace();

  window.addEventListener('scroll', () => {
    const y = Math.max(0, window.scrollY);
    const ocean = document.body.classList.contains('is-search-ocean');
    const filtered = document.body.classList.contains('is-filtered-results');
    const delta = y - lastY;
    // En mode piscine (résultats filtrés), hystérésis large : évite le "rebond"
    // de la barre de recherche à chaque micro-scroll / chargement de page.
    if (filtered) {
      if (document.body.classList.contains('is-stay-search-open')) {
        lastY = y;
        intent = 0;
        return;
      }
      if (y <= 10) setCompact(false);
      else if (y > 72) setCompact(true);
      lastY = y;
      intent = 0;
      return;
    }
    if (isPhone()) {
      if (document.body.classList.contains('is-stay-search-open')) {
        lastY = y;
        intent = 0;
        return;
      }
      if (!ocean) {
        setCompact(false);
      } else if (y <= 16) {
        setCompact(false);
      } else if (performance.now() > lockUntil) {
        if (y > 56 && (intent > 0 || delta > 8)) setCompact(true);
        else if (intent < 0 || delta < -12) setCompact(false);
      }
      lastY = y;
      intent = 0;
      return;
    }
    if (!ocean) {
      setCompact(false);
      document.body.classList.remove('is-stay-phone-open', 'is-stay-search-open');
      lastY = y;
      intent = 0;
      return;
    }
    const stuck = dock.getBoundingClientRect().top <= 1;
    const jumped = Math.abs(delta) > 280 && !intent;
    const dir = intent || (!jumped && delta > 10 ? 1 : !jumped && delta < -10 ? -1 : 0);
    if (performance.now() > lockUntil) {
      if (wasStuck && stuck && dir > 0) setCompact(true);
      else if (dir < 0) setCompact(false);
    }
    wasStuck = stuck;
    lastY = y;
    intent = 0;
  }, { passive: true });
})();

(() => {
  const bindAuthTabs = (root) => {
    root.querySelectorAll('[data-auth-tabs]').forEach((card) => {
      if (card.dataset.boundAuth === '1') return;
      card.dataset.boundAuth = '1';
      const tabs = [...card.querySelectorAll('[data-auth-tab]')];
      const panels = [...card.querySelectorAll('[data-auth-panel]')];
      const title = card.querySelector('[data-auth-title]');
      const sub = card.querySelector('[data-auth-sub]');
      const headline = card.querySelector('[data-auth-headline]');
      const copy = card.querySelector('[data-auth-copy]');
      let moved = false;
      const setMode = (mode) => {
        const current = card.dataset.authMode;
        const isSignup = mode === 'signup';
        card.classList.toggle('is-auth-back', current === 'signup' && mode === 'login');
        card.dataset.authMode = mode;
        tabs.forEach((tab) => tab.setAttribute('aria-selected', String(tab.dataset.authTab === mode)));
        panels.forEach((panel) => {
          const on = panel.dataset.authPanel === mode;
          panel.hidden = !on;
          panel.classList.toggle('is-active', on);
        });
        if (title) title.textContent = isSignup ? 'Créer un compte' : 'Connexion';
        if (sub) sub.textContent = isSignup ? 'Quelques secondes suffisent pour rejoindre la communauté.' : 'Connectez-vous pour accéder à votre espace personnel.';
        if (headline) headline.textContent = isSignup ? 'Rejoignez les talents du Gabon.' : 'Bon retour sur Gaboma Hub.';
        if (copy) copy.textContent = isSignup ? 'Sauvegardez vos favoris, partagez vos avis et publiez vos propres créations.' : 'Retrouvez vos applications favorites, vos avis et votre espace créateur.';
        if (moved) card.querySelector(`[data-auth-panel="${mode}"] input:not([type=hidden])`)?.focus();
      };
      tabs.forEach((tab) => {
        tab.addEventListener('click', (event) => {
          event.preventDefault();
          moved = true;
          setMode(tab.dataset.authTab);
        });
      });
    });
  };
  bindAuthTabs(document);

  const listingRail = document.querySelector('.app-detail.listing .listing-rail');
  const listingViewer = document.querySelector('.app-detail.listing .listing-viewer');
  if (listingRail && listingViewer) {
    const shots = [...listingRail.querySelectorAll('[data-listing-shot]')];
    const viewImg = listingViewer.querySelector('img');
    const viewCaption = listingViewer.querySelector('.listing-viewer-caption');
    let shotIndex = 0;
    const showShot = (index, animate) => {
      if (!shots.length || !viewImg) return;
      shotIndex = (index + shots.length) % shots.length;
      const shot = shots[shotIndex];
      const source = shot.querySelector('img');
      viewImg.src = shot.dataset.full || source?.src || '';
      viewImg.alt = source?.alt || '';
      if (viewCaption) viewCaption.textContent = viewImg.alt;
      if (animate && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
        viewImg.classList.remove('is-swap');
        void viewImg.offsetWidth;
        viewImg.classList.add('is-swap');
      }
      listingViewer.querySelectorAll('.listing-viewer-nav').forEach((button) => {
        button.hidden = shots.length < 2;
      });
    };
    shots.forEach((shot, index) => {
      shot.addEventListener('click', () => {
        showShot(index);
        listingViewer.showModal?.();
      });
    });
    listingViewer.querySelector('[data-listing-close]')?.addEventListener('click', () => listingViewer.close?.());
    listingViewer.querySelector('[data-listing-prev]')?.addEventListener('click', () => showShot(shotIndex - 1, true));
    listingViewer.querySelector('[data-listing-next]')?.addEventListener('click', () => showShot(shotIndex + 1, true));
    listingViewer.addEventListener('click', (event) => {
      if (event.target === listingViewer) listingViewer.close?.();
    });
    const pos = document.querySelector('.app-detail.listing [data-listing-pos]');
    const markShot = () => {
      if (!pos || shots.length < 2) return;
      const railBox = listingRail.getBoundingClientRect();
      let current = 0;
      shots.forEach((shot, index) => {
        if (shot.getBoundingClientRect().left < railBox.left + railBox.width * 0.4) current = index;
      });
      pos.hidden = false;
      pos.textContent = `${current + 1} / ${shots.length} · `;
    };
    listingRail.addEventListener('scroll', markShot, { passive: true });
    markShot();
    listingRail.addEventListener('wheel', (event) => {
      if (Math.abs(event.deltaY) <= Math.abs(event.deltaX)) return;
      const max = listingRail.scrollWidth - listingRail.clientWidth;
      if (max <= 1) return;
      const goingNext = event.deltaY > 0 && listingRail.scrollLeft < max - 1;
      const goingPrev = event.deltaY < 0 && listingRail.scrollLeft > 1;
      if (!goingNext && !goingPrev) return;
      listingRail.scrollLeft += event.deltaY;
      event.preventDefault();
    }, { passive: false });
  }

  document.querySelectorAll('.app-detail.listing .about-app, .app-detail.listing .reviews-section').forEach((section) => {
    window.setTimeout(() => {
      const box = section.getBoundingClientRect();
      const onScreen = box.top < window.innerHeight * 0.92 && box.bottom > 24;
      if (onScreen && parseFloat(getComputedStyle(section).opacity) < 0.08) section.style.animation = 'none';
    }, 500);
  });

  const stickyCta = document.querySelector('.detail-sticky-cta');
  const mainCta = document.querySelector('.detail-actions .primary-button');
  if (stickyCta && mainCta && 'IntersectionObserver' in window) {
    const ctaObs = new IntersectionObserver((entries) => {
      const entry = entries[0];
      const passed = !entry.isIntersecting && entry.boundingClientRect.top < 120;
      stickyCta.classList.toggle('is-visible', passed);
    }, { rootMargin: '-64px 0px 0px 0px', threshold: 0 });
    ctaObs.observe(mainCta);
  }

  if (!document.body.classList.contains('is-guest')) return;
  const dialog = document.querySelector('#hub-auth');
  const body = document.querySelector('#hub-auth-body');
  if (!dialog || !body) return;
  const loginPath = '/compte/login';
  const signupPath = '/inscription';
  const guarded = ['/soumettre', '/mon-espace', '/mes-applications'];
  let lastFocus = null;

  const isLogin = (pathname) => pathname.replace(/\/$/, '') === loginPath;
  const isSignup = (pathname) => pathname.replace(/\/$/, '') === signupPath;
  const isGuarded = (pathname) => guarded.some((path) => pathname === path || pathname.startsWith(path + '/'));

  const close = () => {
    if (dialog.hidden || dialog.classList.contains('is-closing')) return;
    const finish = () => {
      dialog.hidden = true;
      dialog.classList.remove('is-closing');
      document.body.classList.remove('hub-auth-open');
      body.replaceChildren();
      lastFocus?.focus?.();
    };
    dialog.classList.add('is-closing');
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
      finish();
      return;
    }
    window.setTimeout(finish, 280);
  };

  const open = async (next, tab) => {
    lastFocus = document.activeElement;
    const url = new URL(loginPath + '/', location.origin);
    url.searchParams.set('modal', '1');
    if (tab === 'signup') url.searchParams.set('tab', 'signup');
    if (next) url.searchParams.set('next', next);
    dialog.classList.remove('is-closing');
    dialog.hidden = false;
    document.body.classList.add('hub-auth-open');
    body.innerHTML = '<p class="hub-auth-loading">Chargement…</p>';
    try {
      const response = await fetch(url.toString(), { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
      const html = await response.text();
      const parsed = new DOMParser().parseFromString(html, 'text/html');
      const card = parsed.querySelector('.auth-modal-root, .auth-card, .auth-shell') || parsed.body;
      body.replaceChildren(...[...card.childNodes].map((node) => document.importNode(node, true)));
      bindAuthTabs(body);
      const title = body.querySelector('h1');
      if (title && !title.id) title.id = 'hub-auth-title';
      const nextField = body.querySelector('input[name="next"]');
      if (nextField && next) nextField.value = next;
      body.querySelector('[data-auth-panel]:not([hidden]) input:not([type=hidden])')?.focus();
    } catch (_) {
      location.href = url.toString().replace('modal=1&', '').replace('modal=1', '');
    }
  };

  dialog.querySelectorAll('[data-hub-auth-close]').forEach((button) => button.addEventListener('click', close));
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !dialog.hidden) close();
  });

  document.addEventListener('click', (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest('a[href]');
    if (!link || link.target || link.hasAttribute('download') || link.closest('[data-legal]')) return;
    if (link.closest('[data-auth-tabs]')) return;
    const raw = link.getAttribute('href') || '';
    if (raw.startsWith('#') || raw.startsWith('javascript:')) return;
    let url;
    try { url = new URL(link.href, location.href); } catch { return; }
    if (url.origin !== location.origin) return;
    if (isLogin(url.pathname) || isSignup(url.pathname)) {
      event.preventDefault();
      const explicitNext = url.searchParams.get('next');
      const accountSpace = '/mon-espace/';
      open(explicitNext || accountSpace, isSignup(url.pathname) ? 'signup' : url.searchParams.get('tab'));
      return;
    }
    if (isGuarded(url.pathname)) {
      event.preventDefault();
      open(url.pathname + url.search + url.hash);
    }
  }, true);
})();

/* Appui long sur le bouton de compte : le contour se charge, puis une feuille de confirmation s'affiche. */
(() => {
  const modal = document.querySelector('#hub-logout-confirm');
  const form = document.querySelector('#hub-logout-form');
  const triggers = [...document.querySelectorAll('[data-account-hold-logout]')];
  if (!modal || !form) return;

  const HOLD_MS = 560;
  const VISUAL_DELAY = 0;

  let lastFocus = null;
  const isOpen = () => Boolean(modal.open);
  const openModal = () => {
    lastFocus = document.activeElement;
    if (modal.parentElement !== document.body) document.body.appendChild(modal);
    document.documentElement.classList.add('hub-logout-open');
    document.body.classList.add('hub-logout-open');
    try {
      if (typeof modal.showModal === 'function') {
        if (!modal.open) modal.showModal();
      } else {
        modal.setAttribute('open', '');
      }
    } catch {
      modal.setAttribute('open', '');
    }
  };
  const closeModal = () => {
    if (!isOpen() && !modal.hasAttribute('open')) return;
    try { if (modal.open) modal.close(); } catch { /* ignore */ }
    modal.removeAttribute('open');
    document.documentElement.classList.remove('hub-logout-open');
    document.body.classList.remove('hub-logout-open');
    lastFocus?.focus?.();
  };
  modal.addEventListener('cancel', (event) => {
    event.preventDefault();
    closeModal();
  });

  document.querySelectorAll('[data-logout-open]').forEach((btn) => {
    btn.addEventListener('click', (event) => {
      event.preventDefault();
      openModal();
    });
  });
  modal.querySelectorAll('[data-logout-cancel]').forEach((btn) => btn.addEventListener('click', (event) => {
    event.preventDefault();
    closeModal();
  }));
  modal.querySelector('[data-logout-submit]')?.addEventListener('click', (event) => {
    event.preventDefault();
    const loader = document.querySelector('#hub-loader');
    if (loader) loader.hidden = false;
    form.submit();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && isOpen()) closeModal();
  });
  if (!triggers.length) return;

  const applyProgress = (el, p) => {
    el.style.setProperty('--hold-p', Math.max(0, Math.min(1, p)).toFixed(3));
  };

  triggers.forEach((el) => {
    const dest = el.getAttribute('href') || '';
    let rafId = 0;
    let startTime = 0;
    let startX = 0;
    let startY = 0;
    let activePointer = null;
    let triggered = false;

    const stopTick = () => {
      if (rafId) { cancelAnimationFrame(rafId); rafId = 0; }
    };
    const resetVisual = () => {
      stopTick();
      el.classList.remove('is-holding');
      el.style.removeProperty('--hold-p');
    };
    const playHoldDemo = () => {
      el.classList.remove('is-hold-demo');
      void el.offsetWidth;
      el.classList.add('is-hold-demo');
    };
    el.addEventListener('animationend', (event) => {
      if (event.animationName === 'accountHoldHint') el.classList.remove('is-hold-demo');
    });
    const finishHold = () => {
      if (triggered) return;
      triggered = true;
      stopTick();
      applyProgress(el, 1);
      if (typeof navigator.vibrate === 'function') navigator.vibrate(18);
      openModal();
      window.setTimeout(resetVisual, 160);
    };

    const tick = (now) => {
      if (activePointer === null) return;
      const elapsed = now - startTime;
      if (elapsed >= VISUAL_DELAY) {
        el.classList.add('is-holding');
        const p = Math.min(1, (elapsed - VISUAL_DELAY) / (HOLD_MS - VISUAL_DELAY));
        applyProgress(el, p);
        if (p >= 1) {
          finishHold();
          return;
        }
      }
      rafId = requestAnimationFrame(tick);
    };

    const onDown = (event) => {
      if (event.pointerType === 'mouse' && event.button !== 0) return;
      event.preventDefault();
      stopTick();
      triggered = false;
      activePointer = event.pointerId;
      startTime = performance.now();
      startX = event.clientX;
      startY = event.clientY;
      try { el.setPointerCapture(event.pointerId); } catch { /* ignore */ }
      rafId = requestAnimationFrame(tick);
    };

    const onMove = (event) => {
      if (activePointer !== event.pointerId || triggered) return;
      const dy = event.clientY - startY;
      const dx = event.clientX - startX;
      if (Math.abs(dy) > 52 && Math.abs(dy) > Math.abs(dx) * 1.6) {
        resetVisual();
        activePointer = null;
      }
    };

    const onUp = (event) => {
      if (activePointer !== event.pointerId && !triggered) return;
      event.preventDefault();
      const held = activePointer !== null ? performance.now() - startTime : 0;
      activePointer = null;
      if (triggered || isOpen()) return;
      if (held >= HOLD_MS) {
        finishHold();
        return;
      }
      resetVisual();
      if (dest) {
        try { sessionStorage.setItem('hub-hold-demo', '1'); } catch { /* ignore */ }
        const here = window.location.pathname.replace(/\/$/, '');
        let there = dest;
        try { there = new URL(dest, window.location.origin).pathname.replace(/\/$/, ''); } catch { /* ignore */ }
        if (here === there) playHoldDemo();
        else window.location.assign(dest);
      }
    };

    el.addEventListener('pointerdown', onDown, { passive: false });
    el.addEventListener('pointermove', onMove, { passive: true });
    el.addEventListener('pointerup', onUp, { passive: false });
    el.addEventListener('pointercancel', (event) => {
      if (triggered || isOpen()) {
        event.preventDefault();
        return;
      }
      const held = activePointer !== null ? performance.now() - startTime : 0;
      activePointer = null;
      if (held >= HOLD_MS * 0.82) {
        finishHold();
        return;
      }
      resetVisual();
    });
    el.addEventListener('click', (event) => {
      event.preventDefault();
      event.stopImmediatePropagation();
    }, true);
    el.addEventListener('contextmenu', (event) => {
      event.preventDefault();
      finishHold();
    });
  });
  try {
    if (sessionStorage.getItem('hub-hold-demo') === '1') {
      sessionStorage.removeItem('hub-hold-demo');
      window.requestAnimationFrame(() => {
        triggers.forEach((el) => {
          el.classList.remove('is-hold-demo');
          void el.offsetWidth;
          el.classList.add('is-hold-demo');
        });
      });
    }
  } catch { /* ignore */ }
})();

/* Glissière gauche → droite pour soumettre une app. */
(() => {
  const sliders = [...document.querySelectorAll('[data-slide-go]')];
  if (!sliders.length) return;

  sliders.forEach((el) => {
    const knob = el.querySelector('.submit-invite-go-badge');
    const dest = el.getAttribute('href') || '';
    if (!knob || !dest) return;

    const PAD = 6;
    let pointerId = null;
    let startX = 0;
    let startP = 0;
    let max = 1;
    let done = false;
    let moved = false;

    const currentP = () => Number(el.style.getPropertyValue('--slide-p') || 0);
    const measure = () => Math.max(1, el.clientWidth - knob.offsetWidth - PAD * 2);
    const apply = (value) => {
      const p = Math.max(0, Math.min(1, value));
      el.style.setProperty('--slide-p', p.toFixed(3));
      el.style.setProperty('--track', `${max}px`);
      return p;
    };
    const resetSlide = () => {
      done = false;
      pointerId = null;
      el.classList.remove('is-complete', 'is-dragging', 'is-snap', 'is-demo', 'is-hinting');
      max = measure();
      apply(0);
      const loader = document.querySelector('#hub-loader');
      if (loader) loader.hidden = true;
    };
    const snapBack = () => {
      el.classList.add('is-snap');
      apply(0);
      window.setTimeout(() => {
        el.classList.remove('is-snap', 'is-dragging', 'is-demo');
      }, 320);
    };
    const complete = () => {
      if (done) return;
      done = true;
      el.classList.remove('is-demo', 'is-hinting');
      apply(1);
      el.classList.add('is-complete');
      const loader = document.querySelector('#hub-loader');
      if (loader) loader.hidden = false;
      window.setTimeout(() => {
        if (document.visibilityState === 'visible') resetSlide();
      }, 1200);
      window.location.assign(dest);
    };

    apply(0);
    window.addEventListener('pageshow', resetSlide);
    window.addEventListener('pagehide', resetSlide);

    el.addEventListener('pointerdown', (event) => {
      if (done) return;
      if (event.pointerType === 'mouse' && event.button !== 0) return;
      event.preventDefault();
      max = measure();
      pointerId = event.pointerId;
      startX = event.clientX;
      startP = currentP();
      moved = false;
      el.classList.remove('is-snap', 'is-hinting', 'is-demo');
      el.classList.add('is-dragging');
      try { el.setPointerCapture(event.pointerId); } catch { /* ignore */ }
    }, { passive: false });

    el.addEventListener('pointermove', (event) => {
      if (pointerId !== event.pointerId || done) return;
      if (Math.abs(event.clientX - startX) > 10) moved = true;
      const p = apply(startP + (event.clientX - startX) / max);
      if (p >= 0.92) complete();
    });

    const endDrag = (event) => {
      if (pointerId !== event.pointerId) return;
      pointerId = null;
      el.classList.remove('is-dragging');
      if (done) return;
      if (currentP() >= 0.82) complete();
      else snapBack();
    };
    el.addEventListener('pointerup', endDrag);
    el.addEventListener('pointercancel', endDrag);
    el.addEventListener('lostpointercapture', endDrag);
    el.addEventListener('click', (event) => {
      event.preventDefault();
      event.stopImmediatePropagation();
      if (done || pointerId !== null || moved || currentP() > 0.04) return;
      el.classList.remove('is-demo');
      void el.offsetWidth;
      el.classList.add('is-demo');
    }, true);
    el.addEventListener('animationend', (event) => {
      if (event.animationName === 'submitSlideNudge') el.classList.remove('is-demo');
    });
    el.addEventListener('keydown', (event) => {
      if (event.key === 'ArrowRight' || event.key === 'End' || event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        max = measure();
        complete();
      }
    });
  });
})();

/* Onglets de l'espace créateur. */
(() => {
  const root = document.querySelector('[data-studio]');
  const nav = root?.querySelector('.studio-nav');
  if (!root || !nav) return;
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const moveGlider = (index) => {
    nav.style.setProperty('--studio-i', String(index));
    nav.setAttribute('data-studio-index', String(index));
  };
  moveGlider(Number(nav.getAttribute('data-studio-index') || 0));
  const setTab = (id, index) => {
    const from = Number(nav.style.getPropertyValue('--studio-i') || nav.getAttribute('data-studio-index') || 0);
    moveGlider(index);
    root.querySelectorAll('a[data-studio-tab]').forEach((el) => {
      const on = el.getAttribute('data-studio-tab') === id;
      el.classList.toggle('is-active', on);
      el.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    const next = root.querySelector(`[data-studio-panel="${id}"]`);
    const current = root.querySelector('.studio-panel.is-shown');
    if (!next || next === current) return;
    const dir = index >= from ? 1 : -1;
    next.hidden = false;
    next.classList.add('is-shown', 'is-enter');
    next.style.setProperty('--studio-dir', String(dir));
    if (current) {
      current.classList.add('is-leave');
      current.style.setProperty('--studio-dir', String(dir));
      const finish = () => {
        current.hidden = true;
        current.classList.remove('is-shown', 'is-leave', 'is-enter');
      };
      if (reduced) finish();
      else {
        current.addEventListener('animationend', finish, { once: true });
        window.setTimeout(finish, 360);
      }
    }
    next.addEventListener('animationend', () => next.classList.remove('is-enter'), { once: true });
    const url = new URL(window.location.href);
    if (id === 'apps') url.searchParams.delete('vue');
    else url.searchParams.set('vue', id);
    window.history.replaceState({}, '', `${url.pathname}${url.search}${url.hash}`);
  };
  root.querySelectorAll('a[data-studio-tab]').forEach((el) => {
    el.addEventListener('click', (event) => {
      event.preventDefault();
      setTab(el.getAttribute('data-studio-tab'), Number(el.getAttribute('data-studio-nav') || 0));
    });
  });
  root.querySelector('[data-studio-nav="3"]')?.addEventListener('pointerdown', () => moveGlider(3));
  const rows = [...root.querySelectorAll('[data-studio-row]')];
  const query = root.querySelector('[data-studio-query]');
  const chips = [...root.querySelectorAll('[data-studio-status]')];
  const none = root.querySelector('[data-studio-none]');
  if (rows.length && query && chips.length) {
    let status = '';
    const applyRows = () => {
      const text = query.value.trim().toLowerCase();
      let shown = 0;
      rows.forEach((row) => {
        const matchStatus = !status || row.dataset.status === status;
        const matchName = !text || (row.dataset.name || '').includes(text);
        const visible = matchStatus && matchName;
        row.hidden = !visible;
        if (visible) shown += 1;
      });
      if (none) none.hidden = shown !== 0;
    };
    query.addEventListener('input', applyRows);
    chips.forEach((chip) => {
      chip.addEventListener('click', () => {
        status = chip.dataset.studioStatus || '';
        chips.forEach((item) => item.classList.toggle('is-on', item === chip));
        applyRows();
      });
    });
  }
  document.querySelector('#hub-logout-confirm')?.addEventListener('close', () => {
    const active = root.querySelector('a[data-studio-tab].is-active');
    moveGlider(Number(active?.getAttribute('data-studio-nav') || 0));
  });
})();

/* Popup de bienvenue après création de compte. */
(() => {
  const modal = document.querySelector('#hub-welcome-confirm');
  if (!modal) return;
  const openModal = () => {
    if (modal.parentElement !== document.body) document.body.appendChild(modal);
    document.documentElement.classList.add('hub-logout-open');
    document.body.classList.add('hub-logout-open');
    try {
      if (typeof modal.showModal === 'function') {
        if (!modal.open) modal.showModal();
      } else {
        modal.setAttribute('open', '');
      }
    } catch {
      modal.setAttribute('open', '');
    }
  };
  const closeModal = () => {
    try { if (modal.open) modal.close(); } catch { /* ignore */ }
    modal.removeAttribute('open');
    document.documentElement.classList.remove('hub-logout-open');
    document.body.classList.remove('hub-logout-open');
  };
  modal.addEventListener('cancel', (event) => {
    event.preventDefault();
    closeModal();
  });
  modal.querySelectorAll('[data-welcome-close]').forEach((btn) => {
    btn.addEventListener('click', (event) => {
      event.preventDefault();
      closeModal();
    });
  });
  openModal();
})();

/* Photo de profil : envoi immédiat. */
(() => {
  const input = document.querySelector('[data-profile-photo]');
  if (!input) return;
  input.addEventListener('change', () => {
    if (input.files && input.files[0]) input.form?.requestSubmit();
  });
  document.querySelectorAll('[data-photo-pick]').forEach((btn) => {
    btn.addEventListener('click', () => input.click());
  });
})();

/* Ajout d'app : trois étapes, un seul envoi. */
(() => {
  const root = document.querySelector('[data-submit-steps]');
  const form = root?.querySelector('form');
  if (!root || !form) return;
  const steps = [...form.querySelectorAll('[data-step]')];
  const jumps = [...root.querySelectorAll('[data-step-jump]')];
  const dialog = root.querySelector('[data-journey-dialog]');
  const errored = steps.findIndex((step) => step.querySelector('.errorlist:not(:empty), .errorlist li'));
  let index = errored > 0 ? errored : 0;
  let busy = false;
  let closingDialog = false;
  const applyMeta = () => {
    root.setAttribute('data-journey-index', String(index));
    root.style.setProperty('--journey-p', String(index / Math.max(1, steps.length - 1)));
    jumps.forEach((btn, i) => {
      btn.classList.toggle('is-done', i < index);
      btn.setAttribute('aria-current', i === index ? 'step' : 'false');
    });
  };
  const syncDialog = (to) => {
    if (!dialog) return;
    if (to > 0) {
      if (!dialog.open) dialog.showModal();
      dialog.scrollTo({ top: 0, behavior: 'auto' });
      return;
    }
    if (dialog.open) {
      closingDialog = true;
      dialog.close();
      closingDialog = false;
    }
  };
  const place = (to) => {
    steps.forEach((step, i) => {
      const visible = i === 0 || i === to;
      step.hidden = !visible;
      step.classList.toggle('is-active', i === to);
      step.classList.remove('is-leaving', 'is-entering', 'from-left', 'from-right', 'to-left', 'to-right');
    });
  };
  const show = (next, instant) => {
    const to = Math.max(0, Math.min(steps.length - 1, next));
    const from = index;
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const opening = from === 0 || to === 0;
    if (instant || reduce || from === to || opening) {
      index = to;
      place(to);
      applyMeta();
      syncDialog(to);
      return;
    }
    if (busy) return;
    busy = true;
    const dir = to > from ? 1 : -1;
    const current = steps[from];
    const incoming = steps[to];
    incoming.hidden = false;
    incoming.classList.add('is-entering', dir > 0 ? 'from-right' : 'from-left');
    current.classList.add('is-leaving', dir > 0 ? 'to-left' : 'to-right');
    current.classList.remove('is-active');
    void incoming.offsetWidth;
    incoming.classList.add('is-active');
    incoming.classList.remove('from-right', 'from-left');
    index = to;
    applyMeta();
    dialog?.scrollTo({ top: 0, behavior: 'auto' });
    window.setTimeout(() => {
      if (current !== steps[0]) current.hidden = true;
      current.classList.remove('is-leaving', 'to-left', 'to-right');
      incoming.classList.remove('is-entering');
      busy = false;
    }, 240);
  };
  const stepOk = (step) => {
    const fields = [...step.querySelectorAll('input, select, textarea')];
    for (const field of fields) {
      if (field.disabled || field.type === 'hidden') continue;
      if (!field.checkValidity()) {
        field.reportValidity();
        field.focus();
        return false;
      }
    }
    return true;
  };
  form.addEventListener('click', (event) => {
    if (event.target.closest('[data-step-next]')) {
      event.preventDefault();
      if (stepOk(steps[index])) show(index + 1);
    } else if (event.target.closest('[data-step-prev]')) {
      event.preventDefault();
      show(index - 1);
    }
  });
  jumps.forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = Number(btn.getAttribute('data-step-jump') || 0);
      if (target <= index) { show(target, true); return; }
      for (let i = index; i < target; i += 1) {
        if (!stepOk(steps[i])) { show(i, true); return; }
      }
      show(target, true);
    });
  });
  dialog?.querySelector('[data-journey-close]')?.addEventListener('click', () => dialog.close());
  dialog?.addEventListener('click', (event) => {
    if (event.target === dialog) dialog.close();
  });
  dialog?.addEventListener('close', () => {
    if (!closingDialog && index > 0) show(0, true);
  });
  show(index, true);
})();

/* Campagne publicitaire modale (admin → emplacement « modale »). Cookie de session signé. */
(() => {
  const dialog = document.getElementById('hub-campaign-modal');
  if (!dialog || typeof dialog.showModal !== 'function') return;
  const id = dialog.dataset.campaignId;
  if (!id) return;
  const form = document.getElementById('hub-campaign-seen');
  const remember = () => {
    if (!form) return;
    const body = new FormData(form);
    const url = dialog.dataset.campaignDismiss || form.action;
    try {
      if (navigator.sendBeacon) {
        navigator.sendBeacon(url, body);
        return;
      }
    } catch (_) {}
    fetch(url, { method: 'POST', body, credentials: 'same-origin', keepalive: true }).catch(() => {});
  };
  const close = () => {
    if (dialog.open) dialog.close();
  };
  dialog.querySelectorAll('[data-campaign-close]').forEach((node) => node.addEventListener('click', close));
  dialog.addEventListener('click', (event) => {
    const target = event.target;
    if (target === dialog || target instanceof Element && target.classList.contains('hub-campaign-backdrop')) {
      close();
    }
  });
  dialog.addEventListener('close', () => {
    dialog.classList.remove('is-in');
    remember();
  });
  window.setTimeout(() => {
    const auth = document.getElementById('hub-auth');
    if (auth && !auth.hidden) return;
    try {
      dialog.showModal();
      requestAnimationFrame(() => dialog.classList.add('is-in'));
    } catch (_) {}
  }, 700);
})();
