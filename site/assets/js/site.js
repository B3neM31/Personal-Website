(function () {
  'use strict';

  /* 1. Lebenslauf: Druckfunktion */
  var printBtn = document.getElementById('cv-print-btn');
  if (printBtn) {
    printBtn.addEventListener('click', function () {
      window.print();
    });
  }

  /* 2. Projekte & Blog: Kategorie- und Stichwortfilter */
  var projectSearchEl = document.getElementById('projects-search');
  if (projectSearchEl) {
    var buttons = Array.prototype.slice.call(document.querySelectorAll('.filter-btn'));
    var rows = Array.prototype.slice.call(document.querySelectorAll('.post-row'));
    var countEl = document.getElementById('projects-count');
    var emptyEl = document.getElementById('projects-empty');
    var resetEl = document.getElementById('projects-reset');
    var totalProjects = rows.length;
    var activeCategory = 'alle';

    function setActiveButton(cat) {
      activeCategory = cat || 'alle';
      buttons.forEach(function (b) {
        b.setAttribute('aria-pressed', b.getAttribute('data-filter') === activeCategory ? 'true' : 'false');
      });
    }

    function applyProjectFilters() {
      var rawQuery = projectSearchEl.value.trim().toLowerCase();
      var tokens = rawQuery ? rawQuery.split(/\s+/).filter(Boolean) : [];
      var visible = 0;

      rows.forEach(function (row) {
        var cat = row.getAttribute('data-category');
        var matchCat = activeCategory === 'alle' || cat === activeCategory;
        var text = row.getAttribute('data-search') || '';
        var matchQuery = true;
        for (var i = 0; i < tokens.length; i += 1) {
          if (text.indexOf(tokens[i]) === -1) {
            matchQuery = false;
            break;
          }
        }
        var show = matchCat && matchQuery;
        row.hidden = !show;
        if (show) visible += 1;
      });

      if (countEl) {
        countEl.textContent = visible + ' von ' + totalProjects + ' Beiträgen';
      }
      if (emptyEl) {
        emptyEl.hidden = visible !== 0;
      }
    }

    buttons.forEach(function (btn) {
      btn.addEventListener('click', function () {
        setActiveButton(btn.getAttribute('data-filter'));
        applyProjectFilters();
      });
    });

    projectSearchEl.addEventListener('input', applyProjectFilters);

    if (resetEl) {
      resetEl.addEventListener('click', function () {
        projectSearchEl.value = '';
        setActiveButton('alle');
        applyProjectFilters();
      });
    }

    if (window.URLSearchParams) {
      var params = new URLSearchParams(window.location.search);
      var initCat = params.get('kategorie');
      var initQ = params.get('q');
      if (initCat && buttons.some(function (b) { return b.getAttribute('data-filter') === initCat; })) {
        setActiveButton(initCat);
      }
      if (initQ) {
        projectSearchEl.value = initQ;
      }
    }

    applyProjectFilters();
  }

  /* 3. Stipendien: Kombinierbare Kriterien- und Stichwortsuche */
  var stipSearchEl = document.getElementById('stip-search');
  if (stipSearchEl) {
    var cards = Array.prototype.slice.call(document.querySelectorAll('.scholarship-card'));
    var foerderartEl = document.getElementById('filter-foerderart');
    var fachEl = document.getElementById('filter-fachrichtung');
    var phaseEl = document.getElementById('filter-studienphase');
    var regionEl = document.getElementById('filter-region');
    var fristEl = document.getElementById('filter-frist');
    var includeAllEl = document.getElementById('filter-include-all-fields');
    var stipCountEl = document.getElementById('stip-count');
    var stipEmptyEl = document.getElementById('stip-empty');
    var stipResetEl = document.getElementById('stip-reset');
    var totalStip = cards.length;

    function hasToken(attrValue, target) {
      if (!target) return true;
      if (!attrValue) return false;
      return attrValue.split('|').indexOf(target) !== -1;
    }

    function applyStipFilters() {
      var query = stipSearchEl.value.trim().toLowerCase();
      var tokens = query ? query.split(/\s+/).filter(Boolean) : [];
      var foerderart = foerderartEl ? foerderartEl.value : '';
      var fach = fachEl ? fachEl.value : '';
      var phase = phaseEl ? phaseEl.value : '';
      var region = regionEl ? regionEl.value : '';
      var frist = fristEl ? fristEl.value : '';
      var includeAll = includeAllEl ? includeAllEl.checked : true;
      var visible = 0;

      cards.forEach(function (card) {
        var matchFoerder = hasToken(card.getAttribute('data-foerderart'), foerderart);
        var matchFach = true;
        if (fach) {
          var fachAttr = card.getAttribute('data-fachrichtung');
          matchFach =
            hasToken(fachAttr, fach) ||
            (includeAll && fach !== 'Alle Fachrichtungen' && hasToken(fachAttr, 'Alle Fachrichtungen'));
        }
        var matchPhase = hasToken(card.getAttribute('data-studienphase'), phase);
        var matchRegion = hasToken(card.getAttribute('data-region'), region);
        var matchFrist = !frist || card.getAttribute('data-frist') === frist;
        var text = card.getAttribute('data-search') || '';
        var matchQuery = true;
        for (var i = 0; i < tokens.length; i += 1) {
          if (text.indexOf(tokens[i]) === -1) {
            matchQuery = false;
            break;
          }
        }

        var show = matchFoerder && matchFach && matchPhase && matchRegion && matchFrist && matchQuery;
        card.hidden = !show;
        if (show) visible += 1;
      });

      if (stipCountEl) {
        stipCountEl.textContent = visible + ' von ' + totalStip + ' Programmen';
      }
      if (stipEmptyEl) {
        stipEmptyEl.hidden = visible !== 0;
      }
    }

    [stipSearchEl, foerderartEl, fachEl, phaseEl, regionEl, fristEl, includeAllEl].forEach(function (el) {
      if (!el) return;
      el.addEventListener(el === stipSearchEl ? 'input' : 'change', applyStipFilters);
    });

    if (stipResetEl) {
      stipResetEl.addEventListener('click', function () {
        stipSearchEl.value = '';
        [foerderartEl, fachEl, phaseEl, regionEl, fristEl].forEach(function (el) {
          if (el) el.value = '';
        });
        if (includeAllEl) includeAllEl.checked = true;
        applyStipFilters();
      });
    }

    applyStipFilters();
  }
})();
