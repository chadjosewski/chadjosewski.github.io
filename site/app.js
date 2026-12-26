(async function () {
  const $ = (s) => document.querySelector(s);
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const fmt = (n) => n.toLocaleString('en-US');

  let data;
  try {
    data = await fetch('data.json', { cache: 'no-cache' }).then((r) => r.json());
  } catch (e) {
    $('#summary').textContent = 'The activity data could not be loaded.';
    return;
  }

  const named = data.series.filter((s) => !s.private);
  data.series.forEach((s) => {
    const rank = named.indexOf(s);
    s.color = s.private ? 'var(--private)' : rank < 8 ? `var(--c${rank})` : 'var(--other)';
    s.on = true;
    s.total = s.commits.reduce((a, b) => a + b, 0);
  });
  let span = 52;

  const legend = $('#legend');
  const toggleAll = $('#toggle-all');
  const legendButtons = [];
  function syncToggleAll() {
    toggleAll.textContent = data.series.some((s) => s.on) ? 'Clear all' : 'Show all';
  }
  data.series.forEach((s) => {
    const li = document.createElement('li');
    const b = document.createElement('button');
    b.type = 'button';
    b.setAttribute('aria-pressed', 'true');
    b.innerHTML = `<span class="swatch" style="background:${s.color}"></span>${esc(s.name)}`;
    b.onclick = () => { s.on = !s.on; b.setAttribute('aria-pressed', String(s.on)); syncToggleAll(); render(); };
    legendButtons.push(b);
    li.append(b);
    legend.append(li);
  });

  toggleAll.onclick = () => {
    const on = !data.series.some((s) => s.on);
    data.series.forEach((s) => { s.on = on; });
    legendButtons.forEach((b) => b.setAttribute('aria-pressed', String(on)));
    syncToggleAll();
    render();
  };

  document.querySelectorAll('.range button').forEach((b) => {
    b.onclick = () => {
      span = Number(b.dataset.weeks);
      document.querySelectorAll('.range button').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
      render();
    };
  });

  function windowStart() { return span ? Math.max(0, data.weeks.length - span) : 0; }

  function render() {
    const from = windowStart();
    const weeks = data.weeks.slice(from);
    const visible = data.series.filter((s) => s.on);
    const totals = weeks.map((_, i) => visible.reduce((a, s) => a + s.commits[from + i], 0));
    const sum = totals.reduce((a, b) => a + b, 0);
    const label = span ? `the last ${span === 13 ? '3' : span === 26 ? '6' : '12'} months` : 'all time';
    $('#summary').textContent = `${fmt(sum)} commits in ${label} across ${data.series.length - (data.privateRepositories ? 1 : 0)} public repositories` +
      (data.privateRepositories ? ` and ${data.privateRepositories} private ones` : '') + `. Updated ${data.generated.slice(0, 10)}.`;
    drawChart(weeks, from, visible, totals);
    drawRepos(from);
  }

  function niceMax(v) {
    const steps = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000];
    const step = steps.find((s) => v / s <= 5) || 5000;
    return { step, max: Math.max(step, Math.ceil(v / step) * step) };
  }

  function drawChart(weeks, from, visible, totals) {
    const W = 940, H = 320, L = 44, R = 10, T = 12, B = 30;
    const pw = W - L - R, ph = H - T - B;
    const { step, max } = niceMax(Math.max(...totals, 1));
    const bw = pw / weeks.length;
    let out = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Stacked bar chart of commits per week">`;
    for (let k = 0; k <= max; k += step) {
      const y = T + ph - (ph * k) / max;
      out += `<line class="grid" x1="${L}" x2="${W - R}" y1="${y}" y2="${y}"/><text x="${L - 8}" y="${y + 4}" text-anchor="end">${k}</text>`;
    }
    const every = Math.max(1, Math.round(weeks.length / 8));
    weeks.forEach((w, i) => {
      let y = T + ph;
      visible.forEach((s) => {
        const v = s.commits[from + i];
        if (!v) return;
        const h = (ph * v) / max;
        y -= h;
        out += `<rect class="bar" data-i="${i}" x="${(L + i * bw + Math.min(1, bw * 0.1)).toFixed(1)}" y="${y.toFixed(1)}" width="${Math.max(bw - 2 * Math.min(1, bw * 0.1), 0.5).toFixed(1)}" height="${h.toFixed(1)}" fill="${s.color}"/>`;
      });
      out += `<rect class="hit" data-i="${i}" x="${(L + i * bw).toFixed(1)}" y="${T}" width="${bw.toFixed(1)}" height="${ph}" fill="transparent"/>`;
      if (i % every === 0) {
        const d = new Date(w + 'T00:00:00Z');
        out += `<text x="${(L + i * bw).toFixed(1)}" y="${H - 8}">${d.toLocaleDateString('en-US', { month: 'short', year: '2-digit', timeZone: 'UTC' })}</text>`;
      }
    });
    out += '</svg>';
    const chart = $('#chart');
    chart.innerHTML = out;
    const tip = $('#tooltip');
    chart.querySelectorAll('rect.hit').forEach((r) => {
      r.addEventListener('mousemove', (e) => {
        const i = Number(r.dataset.i);
        const rows = visible.map((s) => [s.name, s.commits[from + i], s.color]).filter((x) => x[1]).sort((a, b) => b[1] - a[1]);
        tip.innerHTML = `<strong>Week of ${weeks[i]} · ${fmt(totals[i])} commits</strong>` +
          (rows.length ? rows.map(([n, v, c]) => `<div><span><span class="swatch" style="background:${c}"></span> ${esc(n)}</span><span>${v}</span></div>`).join('') : '<div>No commits</div>');
        tip.hidden = false;
        const box = chart.parentElement.getBoundingClientRect();
        let x = e.clientX - box.left + 14;
        if (x + tip.offsetWidth > box.width - 8) x = e.clientX - box.left - tip.offsetWidth - 14;
        tip.style.left = `${x}px`;
        tip.style.top = `${e.clientY - box.top + 10}px`;
      });
      r.addEventListener('mouseleave', () => { tip.hidden = true; });
    });
  }

  function drawRepos(from) {
    const rows = data.series.map((s) => ({ s, inRange: s.commits.slice(from).reduce((a, b) => a + b, 0) }))
      .sort((a, b) => b.inRange - a.inRange || b.s.total - a.s.total);
    $('#repos tbody').innerHTML = rows.map(({ s, inRange }) => {
      const name = s.private
        ? `<span class="swatch" style="background:${s.color}"></span> ${esc(s.name)}<small>${data.privateRepositories} repositories, combined and not named</small>`
        : `<span class="swatch" style="background:${s.color}"></span> <a href="${esc(s.url)}">${esc(s.name)}</a>${s.description ? `<small>${esc(s.description)}</small>` : ''}`;
      return `<tr><td>${name}</td><td>${esc(s.language || '')}</td><td class="num">${fmt(inRange)}</td><td class="num">${fmt(s.total)}</td></tr>`;
    }).join('');
  }

  $('#people tbody').innerHTML = data.contributors.map((c) =>
    `<tr><td><a href="https://github.com/${esc(c.login)}">${esc(c.login)}</a>${c.bot ? ' <small>bot</small>' : ''}</td><td class="num">${fmt(c.public)}</td><td class="num">${fmt(c.private)}</td></tr>`).join('') +
    (data.privateCommitsByOthers ? `<tr><td>Other contributors to private repositories<small>Not named</small></td><td class="num">0</td><td class="num">${fmt(data.privateCommitsByOthers)}</td></tr>` : '');

  $('#method').innerHTML = `Counts come from GitHub's contributor statistics: commits on each repository's default branch, excluding merge commits and empty commits. ` +
    `Forks are left out. Private repositories are counted as one series and never named.` +
    (data.skipped.length ? ` Statistics were not ready for ${data.skipped.length} repositor${data.skipped.length === 1 ? 'y' : 'ies'} on this run.` : '') +
    ` Built from <a href="https://github.com/${esc(data.org)}/${esc(data.org)}.github.io">${esc(data.org)}.github.io</a>.`;

  render();
})();
