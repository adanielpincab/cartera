  let D = null, filtro = { acc: 'todas', tipo: 'todos', q: '' };

  // icono de Hugeicons (ui/imports/hugeicons)
  const ico = name => `<i class="hgi-stroke hgi-${name}"></i>`;

  const e = (n, d = 0) => n === null || n === undefined ? '—'
    : n.toLocaleString('es-ES', { minimumFractionDigits: d, maximumFractionDigits: d });
  const eu = (n, d = 0) => n === null || n === undefined ? '—' : e(n, d) + ' €';
  const pc = (n, d = 1) => n === null || n === undefined ? '—' : (n > 0 ? '+' : '') + e(n, d) + '%';
  const cls = n => n > 0 ? 'green' : n < 0 ? 'red' : 'muted';

  const TITULOS_VISTA = { patrimonio: 'Patrimonio', cartera: 'Cartera', ajustes: 'Ajustes', cuentas: 'Cuentas', add: 'Añadir datos' };

  function go(v) {
    document.querySelectorAll('.view').forEach(x => x.classList.remove('on'));
    document.getElementById('v-' + v).classList.add('on');
    document.querySelectorAll('nav a').forEach(a => a.classList.toggle('on', a.dataset.v === v));
    document.getElementById('hdtitle').textContent = TITULOS_VISTA[v] || v;
    window.scrollTo(0, 0);
  }

  const PAL = ['#4a9eff', '#f7931a', '#22c55e', '#eab308', '#94a3b8', '#a855f7', '#64748b'];
  function donut(items, size = 120, hole = 0.62) {
    const tot = items.reduce((s, i) => s + (i.value_eur || 0), 0) || 1;
    const r = size / 2 - 2, cx = size / 2, cy = size / 2;
    let a0 = -Math.PI / 2, paths = '';
    items.forEach((it, i) => {
      if (!it.value_eur) return;
      const a1 = a0 + 2 * Math.PI * it.value_eur / tot;
      const x0 = cx + r * Math.cos(a0), y0 = cy + r * Math.sin(a0);
      const x1 = cx + r * Math.cos(a1), y1 = cy + r * Math.sin(a1);
      paths += `<path d="M${cx} ${cy} L${x0.toFixed(2)} ${y0.toFixed(2)} A${r} ${r} 0 ${a1 - a0 > Math.PI ? 1 : 0} 1 ${x1.toFixed(2)} ${y1.toFixed(2)}Z" fill="${PAL[i % PAL.length]}"/>`;
      a0 = a1;
    });
    return `<svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">${paths}
  <circle cx="${cx}" cy="${cy}" r="${r * hole}" fill="#0f1729"/></svg>`;
  }

  // ---- evolución del patrimonio (precios históricos, /api/history)
  let HIS = null, HIS_RANGO = '1A';
  const RANGOS = { '1D': 1, '1W': 7, '1M': 30, '3M': 91, '6M': 182, '1A': 365, 'Todo': 0 };

  async function loadHistory() {
    const box = document.getElementById('histchart');
    if (!box) return;
    if (!HIS) box.innerHTML = '<div class="empty">Calculando la evolución con precios históricos…</div>';
    try {
      HIS = await (await fetch('/api/history')).json();
      renderHistory();
    } catch (e) { box.innerHTML = '<div class="empty">No se pudo cargar el histórico.</div>'; }
  }

  function histPuntos() {
    const p = (HIS && HIS.points) || [], r = RANGOS[HIS_RANGO];
    if (!p.length || !r) return p;
    const hoy = new Date(p[p.length - 1].date);
    const desde = new Date(hoy - r * 86400000).toISOString().slice(0, 10);
    return p.filter(x => x.date >= desde);
  }

  function renderHistory() {
    const box = document.getElementById('histchart');
    if (!box || !HIS) return;
    const pts = histPuntos();
    const chips = `<div class="chips rangos">${Object.keys(RANGOS).map(k =>
      `<span class="chipf ${HIS_RANGO === k ? 'on' : ''}" onclick="HIS_RANGO='${k}';renderHistory()">${k}</span>`).join('')}</div>`;
    if (pts.length < 2) { box.innerHTML = chips + '<div class="empty">Aún no hay suficientes días para dibujar la curva.</div>'; return; }
    const W = 600, H = 190, pl = 4, pr = 4, pt = 10, pb = 18;
    const a = pts[0], b = pts[pts.length - 1];
    const vals = pts.map(x => x.net);
    let min = Math.min(...vals), max = Math.max(...vals);
    const marg = (max - min) * 0.06 || 1; min -= marg; max += marg;
    const X = i => pl + i * (W - pl - pr) / (pts.length - 1);
    const Y = v => pt + (max - v) / (max - min) * (H - pt - pb);
    const linea = k => pts.map((x, i) => (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(x[k]).toFixed(1)).join('');
    const area = linea('net') + `L${X(pts.length - 1).toFixed(1)} ${H - pb}L${X(0).toFixed(1)} ${H - pb}Z`;
    const fmtF = d => new Date(d).toLocaleDateString('es-ES', { day: '2-digit', month: 'short', year: '2-digit' });
    box.innerHTML = `
    <div class="histtip" id="histtip">${histTip(b, a, pts)}</div>
    `+ chips + `
    <svg id="histsvg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
      <defs><linearGradient id="histfill" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#4a9eff" stop-opacity="0.35"/>
        <stop offset="100%" stop-color="#4a9eff" stop-opacity="0"/>
      </linearGradient></defs>
      <path d="${area}" fill="url(#histfill)"/>
      <path d="${linea('net')}" fill="none" stroke="#4a9eff" stroke-width="2" vector-effect="non-scaling-stroke"/>
      <line id="histcur" x1="0" x2="0" y1="${pt}" y2="${H - pb}" stroke="#b9c6da" stroke-width="1" vector-effect="non-scaling-stroke" visibility="hidden"/>
    </svg>
    <div class="row histejes"><span>${fmtF(a.date)}</span><span style="margin-left:auto">${fmtF(b.date)}</span></div>
  ${(HIS.missing || []).length ? `<div class="empty">Sin precios históricos para ${HIS.missing.map(s => esc((D.names || {})[s] || s)).join(', ')}:
    se valoran al precio de su última operación.</div>` : ''}`;
    const svg = document.getElementById('histsvg');
    const mover = ev => {
      const r = svg.getBoundingClientRect();
      const i = Math.max(0, Math.min(pts.length - 1, Math.round(((ev.clientX - r.left) / r.width * W - pl) / (W - pl - pr) * (pts.length - 1))));
      const cur = document.getElementById('histcur');
      cur.setAttribute('x1', X(i)); cur.setAttribute('x2', X(i)); cur.setAttribute('visibility', 'visible');
      document.getElementById('histtip').innerHTML = histTip(pts[i], a, pts.slice(0, i + 1));
    };
    svg.addEventListener('pointermove', mover);
    svg.addEventListener('pointerdown', mover);
    svg.addEventListener('pointerleave', () => {
      document.getElementById('histcur').setAttribute('visibility', 'hidden');
      document.getElementById('histtip').innerHTML = histTip(b, a, pts);
    });
  }

  function histTip(p, desde, serie) {
    // método Trade Republic: ganancia del periodo (sin entradas/salidas de
    // efectivo) dividida por el tamaño medio de la cartera en el periodo
    const ganancia = (p.net - desde.net) - (p.contributed - desde.contributed);
    const media = serie && serie.length ? serie.reduce((s, x) => s + x.net, 0) / serie.length : 0;
    const pct = media > 0 ? ganancia / media * 100 : null;
    return `<h1>${eu(p.net)}${pct === null ? '' : ` <span class="pct ${cls(pct)}">${pc(pct, 1)}</span>`}</h1>`;
  }

  // ---- Cartera: sub-pestañas Posiciones · Dividendos · Movimientos
  let SUB = 'posiciones';
  const SUBS = { posiciones: ['Posiciones', 'chart-line-data-01'], dividendos: ['Dividendos', 'banknote'], movs: ['Movimientos', 'transaction'] };

  function renderCartera() {
    document.getElementById('v-cartera').innerHTML = `
  <div class="subtabs">${Object.entries(SUBS).map(([k, [n, i]]) =>
      `<span class="subtab ${SUB === k ? 'on' : ''}" onclick="goCartera('${k}')">${ico(i)} ${n}</span>`).join('')}</div>
  <div id="csub"></div>`;
    ({ posiciones: renderPosiciones, dividendos: renderDividendos, movs: renderMovs })[SUB]();
    if (document.getElementById('v-cartera').classList.contains('on'))
      document.getElementById('hdtitle').textContent = 'Cartera · ' + SUBS[SUB][0];
  }

  function goCartera(sub) {
    SUB = sub;
    go('cartera');
    if (D && !D.empty) renderCartera();
  }

  function renderPosiciones() {
    const TIPOS_POS = { etf: 'ETF', fund: 'Fondo', crypto: 'Cripto', stock: 'Acción' };
    document.getElementById('csub').innerHTML = `
  <h2 class="t">Posiciones</h2>
  <div class="postable">
    <div class="prow phead"><span>Activo</span><span class="r">Cantidad</span><span class="r">Precio</span><span class="r">Coste</span><span class="r">Valor</span><span class="r">Peso</span><span class="r">P&amp;L</span></div>
    ${D.positions.map((p, i) => `<div class="prow">
      <span class="pname2"><b title="${esc(p.name)}">${esc(p.name)}</b><i>${esc(p.symbol)}${p.ticker && p.ticker !== p.symbol ? ' → ' + esc(p.ticker) : ''} · ${TIPOS_POS[p.type] || 'Acción'} · ${esc(p.account)}${p.source === 'finnhub' ? ' · vía Finnhub' : ''}</i></span>
      <span class="r">${e(p.qty, 4)}</span>
      <span class="r">${p.price ? e(p.price, 2) + ' ' + esc(p.ccy) : '<span class="amber">sin precio</span>'}</span>
      <span class="r">${eu(p.cost_eur)}</span>
      <span class="r">${p.resolved ? eu(p.value_eur) : `<span class="link" data-i="${i}" onclick="assignTicker(this.dataset.i)">Asignar ticker</span>`}</span>
      <span class="r">${p.resolved ? e(p.weight, 1) + '%' : '—'}</span>
      <span class="r ${cls(p.pnl_eur)}">${p.resolved ? `${pc(p.pnl_pct)}<i>${eu(p.pnl_eur)}</i>` : '—'}</span>
    </div>`).join('') || '<div class="empty">Sin posiciones abiertas.</div>'}
  </div>
  ${D.positions.some(p => !p.resolved) ? `<div class="empty">Las posiciones sin precio no suman al patrimonio. Asígnales el ticker de
    <a href="https://finance.yahoo.com" target="_blank" rel="noopener">Yahoo Finance</a> (p. ej. IWDA.AS, 500.PA, AAPL)
    o añade una clave de Finnhub en <a href="#" onclick="openAjustes();return false">Ajustes</a> para completar datos.</div>` : ''}`;
  }

  function renderDividendos() {
    document.getElementById('csub').innerHTML = `
  <h2 class="t">Dividendos · ${eu((D.dividends || {}).annual_eur || 0)}/año</h2>
  <div class="postable dtable">
    <div class="prow phead"><span>Activo</span><span class="r">Último dividendo</span><span class="r">Frecuencia</span><span class="r">Anual</span></div>
    ${((D.dividends || {}).rows || []).map(d => `<div class="prow">
      <span class="pname2"><b title="${esc(d.name || d.symbol)}">${esc(d.name || d.symbol)}</b><i>${esc(d.symbol)}</i></span>
      <span class="r">${e(d.per_share, 2)} ${esc(d.ccy)}<i>${d.last_date.slice(8, 10)}/${d.last_date.slice(5, 7)}/${d.last_date.slice(2, 4)}</i></span>
      <span class="r">${d.per_year}x/año</span>
      <span class="r">${eu(d.annual_eur)}</span>
    </div>`).join('') || '<div class="empty">Sin dividendos en cartera.</div>'}
  </div>`;
  }

  async function assignTicker(i) {
    const p = D.positions[i];
    const t = prompt(`Ticker de Yahoo Finance para ${p.name} (${p.symbol}).\nEj.: IWDA.AS, 500.PA, AAPL`, p.ticker || '');
    if (t === null) return;
    const r = await fetch('/api/instruments/' + encodeURIComponent(p.symbol), {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ticker: t })
    });
    const j = await r.json();
    if (!j.ok) { alert(j.error || 'no se pudo guardar'); return; }
    await load(1);
  }

  function renderPatrimonio() {
    const net = D.totals.net_eur, inv = D.totals.invested_pct, liq = 100 - inv;
    let accs = D.by_account.filter(a => a.value_eur / net >= 0.01);
    const resto = D.by_account.filter(a => a.value_eur / net < 0.01);
    if (resto.length) accs = [...accs, { name: 'Otras (' + resto.length + ')', value_eur: resto.reduce((s, a) => s + a.value_eur, 0) }];
    document.getElementById('v-patrimonio').innerHTML = `<div class="dash two">
 <div class="col">
  <div id="histchart"></div>
   </div>
 <div class="col">
 <h2 class="t">Por clase de activo</h2>
 <div class="donutbox clase">${donut(D.by_class, 190, 0.52)}
   <div class="leg">${D.by_class.map((c, i) => `<div class="li"><span class="dot" style="background:${PAL[i % PAL.length]}"></span>
     ${c.name}<b>${e(c.value_eur / net * 100, 1)}%</b><i>${eu(c.value_eur)}</i></div>`).join('')}</div></div>
 <h2 class="t">Por cuenta</h2>
 <div class="donutbox">${donut(accs, 104)}
   <div class="leg">${accs.map((c, i) => `<div class="li"><span class="dot" style="background:${PAL[i % PAL.length]}"></span>
     ${c.name}<b>${e(c.value_eur / net * 100, 1)}%</b><i>${eu(c.value_eur)}</i></div>`).join('')}</div></div>
 </div>
</div>`;
    renderHistory();
    loadHistory();
  }

  const TIPOS = {
    BUY: ['Compra', 'red'], SELL: ['Venta', 'green'], DEPOSIT: ['Aportación', 'muted'],
    WITHDRAWAL: ['Retirada', 'muted'], DIVIDEND: ['Dividendo', 'amber'], FEE: ['Comisión', 'red'],
    INTEREST: ['Interés', 'amber'], CREDIT: ['Ingreso', 'green'], TRANSFER_IN: ['Traspaso +', 'muted'],
    TRANSFER_OUT: ['Traspaso −', 'muted'], TAX: ['Impuesto', 'red'], BONUS_BUY: ['Compra regalada (saveback)', 'green']
  };

  function renderMovs() {
    const accs = ['todas', ...new Set(D.movs.map(m => m.account).filter(Boolean))];
    let rows = D.movs.filter(m =>
      (filtro.acc === 'todas' || m.account === filtro.acc) &&
      (filtro.tipo === 'todos' || m.type === filtro.tipo) &&
      (!filtro.q || ((m.symbol || '') + ' ' + (m.raw_type || '') + ' ' + (m.type || '') + ' ' + (m.notes || '') + ' ' + (m.account || '')).toLowerCase().includes(filtro.q.toLowerCase())));
    const tot = rows.reduce((s, m) => s + (m.amount_eur || 0), 0);
    document.getElementById('csub').innerHTML = `
  <div class="chips">${accs.map(a => `<span class="chipf ${filtro.acc === a ? 'on' : ''}"
    onclick="filtro.acc='${a}';renderMovs()">${a === 'todas' ? 'Todos' : a}</span>`).join('')}</div>
  <div class="chips">${['todos', 'BUY', 'SELL', 'DIVIDEND', 'DEPOSIT', 'FEE'].map(t => `<span class="chipf ${filtro.tipo === t ? 'on' : ''}"
    onclick="filtro.tipo='${t}';renderMovs()">${t === 'todos' ? 'Todo tipo' : (TIPOS[t] || [t])[0]}</span>`).join('')}</div>
  <input class="search" placeholder="Buscar activo, cuenta o nota…" value="${filtro.q}"
    oninput="filtro.q=this.value;renderMovs()">
  <div class="filtrotot">${rows.length} movimientos${filtro.tipo === 'todos' ? '' : ' · ' + eu(tot) + ' neto'}</div>
  <div class="postable mtable">
    <div class="prow phead"><span>Fecha</span><span>Transacción</span><span>Activo</span><span class="r">Importe</span></div>
    ${rows.slice(0, 80).map(m => {
      const [nom, c] = TIPOS[m.type] || [m.type, 'muted'];
      const signo = ['SELL', 'DEPOSIT', 'DIVIDEND', 'INTEREST', 'CREDIT', 'TRANSFER_IN'].includes(m.type) ? '+' : '−';
      const activo = m.symbol ? esc((D.names || {})[m.symbol] || m.symbol) : esc(m.notes || m.account || '—');
      const sub = [m.symbol ? e(m.qty || 0, 2) + ' ' + esc(m.symbol) : '', esc(m.account || ''), m.notes ? esc(m.notes) : ''].filter(Boolean).join(' · ');
      return `<div class="prow">
      <span>${(m.date || '').slice(8, 10)}/${(m.date || '').slice(5, 7)}/${(m.date || '').slice(2, 4)}</span>
      <span><b class="${c}">${nom}</b>${m.raw_type ? `<span class="orig">${esc(m.raw_type)}</span>` : ''}</span>
      <span class="pname2"><b title="${activo}">${activo}</b>${sub ? `<i>${sub}</i>` : ''}</span>
      <span class="r ${c}">${signo}${eu(Math.abs(m.amount_eur || 0), 2)}</span>
      </div>`;
    }).join('') || '<div class="empty">Sin movimientos.</div>'}
  </div>
  <div class="btn" onclick="toggleFiscal(true)">Ver resumen fiscal ${D.fiscal.year} ${ico('arrow-right-01')}</div>
  <div class="btn" onclick="openAdd()">${ico('add-01')} Añadir datos</div>`;
  }

  function toggleFiscal() {
    const f = D.fiscal;
    const prev = Object.entries(f.prev || {}).map(([y, v]) => `<div class="fiscalrow"><div style="flex:1">${y}</div><b class="${cls(v)}">${eu(v)}</b></div>`).join('');
    const html = `<h2 class="t">Resultado fiscal ${f.year}</h2>
  <div class="fiscalrow"><div style="flex:1">Plusvalías / minusvalías realizadas</div><b class="${cls(f.realized)}">${eu(f.realized)}</b></div>
  <div class="fiscalrow"><div style="flex:1">Dividendos cobrados</div><b>${eu(f.rents)}</b></div>
  ${f.sin_coste && f.sin_coste.length ? `<div class="fiscalrow"><div style="flex:1">Ventas sin coste fiable</div><b class="red">${f.sin_coste.length}</b></div>` : ''}
  ${prev ? `<h2 class="t">Años anteriores</h2>${prev}` : ''}
  <div class="empty">Solo realizado: lo latente no tributa hasta que vendas. Los tramos del ahorro y las compensaciones se aplican al declarar.</div>`;
    goCartera('movs');
    document.getElementById('csub').innerHTML = html + `<div class="btn" onclick="renderMovs()">${ico('arrow-left-01')} Volver a movimientos</div>`;
  }

  const CSV_FORM = `
  <h2 class="t">Importar en bulk desde CSV</h2>
  <div class="sub muted">Elige el archivo y revisa la vista previa antes de importar: podrás asignar
    columnas y tipos de tu CSV y corregir las filas con error.
    Sustituye lo importado antes en las cuentas a las que afecta; los apuntes hechos a mano se mantienen.</div>
  <input class="search" type="file" id="scsv" accept=".csv,text/csv" onchange="impFile(this)">
  <div id="imp"></div>`;

  // ---- ajustes
  async function openAjustes(msg) {
    go('ajustes');
    let s;
    try { s = await (await fetch('/api/settings')).json(); } catch (e) { return; }
    const fk = s.finnhub_key;
    document.getElementById('v-ajustes').innerHTML = `
  <h2 class="t">Datos de mercado</h2>
  <div>
    <div class="row" style="gap:8px"><b style="flex:1">${ico('key-01')} Finnhub</b>
      <span class="${fk.set ? 'green' : 'muted'}" style="font-size:11px">${fk.set ? 'configurada ' + esc(fk.hint) : 'sin clave'}</span></div>
    <div class="muted" style="font-size:11.5px;margin:6px 0 10px">Completa lo que falte en Yahoo: símbolos o ISIN que no
      encuentre y precios que no tenga. La clave gratuita se consigue en
      <a href="https://finnhub.io/register" target="_blank" rel="noopener">finnhub.io</a>. Se guarda dentro de la app y nunca se muestra entera.</div>
    <div class="fld"><label>${fk.set ? 'Nueva clave (vacío para no cambiarla)' : 'Clave de API'}</label>
      <input id="aj_fh" type="password" autocomplete="off" placeholder="${fk.set ? esc(fk.hint) : 'tu clave de Finnhub'}"></div>
    <div class="two">
      ${fk.set ? `<div class="btn ghost" onclick="testFinnhub()">${ico('plug-socket')} Probar</div>
      <div class="btn ghost" onclick="saveAjustes({finnhub_key: ''})">${ico('delete-02')} Quitar</div>` : ''}
      <div class="btn" onclick="saveAjustes({finnhub_key: document.getElementById('aj_fh').value.trim() || null})">${ico('floppy-disk')} Guardar</div>
    </div>
  </div>

  <h2 class="t">Actualización</h2>
  <div>
    <div class="fld"><label>Refrescar precios cada (minutos)</label>
      <input id="aj_ttl" type="number" min="1" max="1440" value="${s.price_ttl_min}"></div>
    <div class="btn" onclick="saveAjustes({price_ttl_min: document.getElementById('aj_ttl').value})">${ico('floppy-disk')} Guardar</div>
  </div>
  <div class="empty" id="aj_msg">${msg || ''}</div>`;
  }

  async function saveAjustes(cambios) {
    const msg = document.getElementById('aj_msg');
    if (cambios.finnhub_key === null) delete cambios.finnhub_key;
    if (!Object.keys(cambios).length) { msg.innerHTML = '<span class="amber">Escribe una clave para guardarla.</span>'; return; }
    msg.textContent = cambios.finnhub_key ? 'Comprobando la clave…' : 'Guardando…';
    try {
      const r = await fetch('/api/settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cambios) });
      const j = await r.json();
      if (!j.ok) throw new Error(j.error || 'no se pudo guardar');
      await openAjustes('<span class="green">Guardado.</span>');
      load(1);
    } catch (e) { msg.innerHTML = '<span class="red">' + esc(e.message) + '</span>'; }
  }

  async function testFinnhub() {
    const msg = document.getElementById('aj_msg');
    msg.textContent = 'Probando…';
    const j = await (await fetch('/api/settings/finnhub/test', { method: 'POST' })).json();
    msg.innerHTML = j.ok ? '<span class="green">' + esc(j.message) + '</span>' : '<span class="red">' + esc(j.error) + '</span>';
  }

  // ---- cuentas
  let ACCS = [], ACC_TIPOS = ['broker', 'banco', 'exchange', 'otro'];
  const TIPO_CUENTA_UI = { broker: 'Broker', banco: 'Banco', exchange: 'Exchange cripto', otro: 'Otro' };

  // <option>s de cuentas de la app para los selectores de mapeo (con "Ignorar")
  const accOpts = sel => `<option value="">— sin asignar —</option>` +
    ACCS.map(a => `<option value="${esc(a.name)}" ${a.name === sel ? 'selected' : ''}>${esc(a.name)}</option>`).join('') +
    `<option value="SKIP" ${sel === 'SKIP' ? 'selected' : ''}>Ignorar estas operaciones</option>`;

  async function loadAccounts() {
    try {
      const j = await (await fetch('/api/accounts')).json();
      ACCS = j.accounts || [];
      ACC_TIPOS = j.types || ACC_TIPOS;
    } catch (e) { }
  }

  async function openAccounts(editing) {
    go('cuentas');
    await loadAccounts();
    const form = (a, id) => `
    <div class="fld"><label>Nombre</label><input id="${id}_name" value="${esc(a.name || '')}" placeholder="Trade Republic"></div>
    <div class="two">
      <div class="fld"><label>Tipo</label><select id="${id}_type">${ACC_TIPOS.map(t =>
      `<option value="${t}" ${t === (a.type || 'broker') ? 'selected' : ''}>${TIPO_CUENTA_UI[t] || t}</option>`).join('')}</select></div>
      <div class="fld"><label>Divisa</label><input id="${id}_ccy" value="${esc(a.currency || 'EUR')}" maxlength="3"></div>
    </div>`;
    document.getElementById('v-cuentas').innerHTML = `
  <div class="lbl">CUENTAS</div>
  <div class="big" style="font-size:24px">${ACCS.length ? ACCS.length + (ACCS.length === 1 ? ' cuenta' : ' cuentas') : 'Sin cuentas'}</div>
  <div class="sub muted">Todas las operaciones van a una cuenta. ${ACCS.length ? '' : 'Crea la primera para poder añadir datos.'}</div>
  ${ACCS.map((a, i) => editing === i ? `<div>
    ${form(a, 'ae')}
    <div class="two"><div class="btn ghost" onclick="openAccounts()">Cancelar</div>
      <div class="btn" data-i="${i}" onclick="saveAccount(this.dataset.i)">Guardar</div></div>
    <div class="err" id="ae_err"></div></div>`
        : `<div class="fiscalrow accrow">
    <div style="flex:1;min-width:0"><b>${esc(a.name)}</b>
      <div class="muted">${TIPO_CUENTA_UI[a.type] || a.type} · ${esc(a.currency)} · ${a.activities} operaciones</div></div>
    <button class="iconbtn" title="Editar" onclick="openAccounts(${i})">${ico('pencil-edit-01')}</button>
    <button class="iconbtn" title="Borrar" data-i="${i}" onclick="deleteAccount(this.dataset.i)">${ico('delete-02')}</button>
  </div>`).join('')}
  <h2 class="t">Nueva cuenta</h2>
  <div>${form({}, 'an')}
    <div class="btn" onclick="saveAccount()">Crear cuenta</div>
    <div class="err" id="an_err"></div></div>`;
  }

  async function saveAccount(i) {
    const id = i === undefined ? 'an' : 'ae';
    const body = {
      name: document.getElementById(id + '_name').value,
      type: document.getElementById(id + '_type').value,
      currency: document.getElementById(id + '_ccy').value
    };
    const url = i === undefined ? '/api/accounts' : '/api/accounts/' + encodeURIComponent(ACCS[i].name);
    try {
      const r = await fetch(url, { method: i === undefined ? 'POST' : 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const j = await r.json();
      if (!j.ok) throw new Error(j.error || 'no se pudo guardar');
      await openAccounts();
      if (i !== undefined) await load(1);
    } catch (e) { document.getElementById(id + '_err').textContent = e.message; }
  }

  async function deleteAccount(i) {
    const a = ACCS[i];
    const aviso = a.activities
      ? `¿Borrar la cuenta "${a.name}" y sus ${a.activities} operaciones? No se puede deshacer.`
      : `¿Borrar la cuenta "${a.name}"?`;
    if (!confirm(aviso)) return;
    await fetch('/api/accounts/' + encodeURIComponent(a.name), { method: 'DELETE' });
    await openAccounts();
    await load(1);
  }

  function accCurrency() {
    const a = ACCS.find(x => x.name === document.getElementById('f_acc').value);
    if (a) document.getElementById('f_ccy').value = a.currency;
  }

  // ---- añadir datos: manual o CSV
  async function openAdd() {
    go('add');
    await loadAccounts();
    if (!ACCS.length) {
      document.getElementById('v-add').innerHTML = `
  <div class="lbl">AÑADIR DATOS</div>
  <div class="big" style="font-size:24px">Primero crea una cuenta</div>
  <div class="sub muted">Todas las operaciones van a una cuenta (tu broker, tu banco, tu exchange…).</div>
  <div class="btn" onclick="openAccounts()">${ico('wallet-01')} Crear cuenta</div>`;
      return;
    }
    document.getElementById('v-add').innerHTML = `
  <div class="lbl">AÑADIR DATOS</div>
  <div class="big" style="font-size:24px">¿Cómo quieres añadirlos?</div>
  <div class="addopt" onclick="showSheet()">
    <span class="addic">${ico('note-edit')}</span>
    <div><b>Manual</b><div class="muted">Apunta una operación: compra, venta, dividendo, aportación…</div></div>
  </div>
  <div class="addopt" onclick="renderAddCsv()">
    <span class="addic">${ico('file-import')}</span>
    <div><b>Importar en bulk</b><div class="muted">Muchas operaciones de golpe desde un CSV, con vista previa para corregir errores.</div></div>
  </div>`;
  }

  function renderAddCsv() {
    go('add');
    document.getElementById('v-add').innerHTML = `
  <div class="btn ghost" onclick="openAdd()">${ico('arrow-left-01')} Volver</div>
  ${CSV_FORM}`;
  }

  // ---- importación con vista previa
  const CAMPO_UI = {
    date: 'Fecha', type: 'Tipo', account: 'Cuenta', symbol: 'Activo', qty: 'Cantidad',
    unitPrice: 'Precio', amount: 'Importe', fee: 'Comisión', currency: 'Divisa', notes: 'Notas'
  };
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  let IMP = null;

  async function impFile(input) {
    const f = input.files[0];
    if (!f) return;
    IMP = { csv: await f.text(), accounts: {}, columns: {}, types: {}, overrides: {}, res: null, all: false };
    await loadAccounts();
    await impPreview();
  }

  function impBody(extra) {
    return JSON.stringify({
      csv: IMP.csv, accounts: IMP.accounts, columns: IMP.columns, types: IMP.types,
      overrides: IMP.overrides, ...extra
    });
  }

  async function impPreview() {
    const box = document.getElementById('imp');
    try {
      const r = await fetch('/api/import/preview', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: impBody() });
      const j = await r.json();
      if (!j.ok) throw new Error(j.error || 'fallo');
      IMP.res = j;
      // fijar las columnas detectadas para que no cambien entre vistas previas
      for (const [k, v] of Object.entries(j.columns)) IMP.columns[k] = v || '';
      renderImp();
    } catch (e) {
      box.innerHTML = '<div class="empty"><span class="red">' + esc(e.message) + '</span></div>';
    }
  }

  function renderImp() {
    const j = IMP.res, c = j.counts;
    const colOpts = sel => `<option value="">— ninguna —</option>` +
      j.headers.map(h => `<option value="${esc(h)}" ${h === sel ? 'selected' : ''}>${esc(h)}</option>`).join('');
    const tipoOpts = sel => `<option value="">— sin asignar —</option>` +
      j.known_types.map(t => `<option value="${t}" ${t === sel ? 'selected' : ''}>${(TIPOS[t] || [t])[0]} (${t})</option>`).join('') +
      `<option value="SKIP" ${sel === 'SKIP' ? 'selected' : ''}>Ignorar estas filas</option>`;
    const errores = j.rows.filter(r => r.error);
    const verRows = IMP.all ? errores : errores.slice(0, 30);
    const editables = ['date', 'type', 'account', 'symbol', 'qty', 'unitPrice', 'amount', 'fee', 'currency'];

    document.getElementById('imp').innerHTML = `
  <div class="fiscalrow impsum">
    <span>${c.total} filas</span><span class="green">${c.valid} válidas</span>
    <span class="${c.errors ? 'red' : 'muted'}">${c.errors} con error</span><span class="muted">${c.skipped} ignoradas</span>
  </div>

  <h2 class="t">Cuentas</h2>
  <div class="impacc ${c.unassigned ? 'warn' : ''}">
    <div class="muted">${!j.columns.account
        ? 'Tu CSV no trae columna de cuenta. Elige a qué cuenta van todas las operaciones:'
        : 'Asigna cada cuenta de tu CSV a una cuenta de la app.'}</div>
    ${j.accounts.map((a, i) => `<div class="row imptipo">
      <div style="flex:1;min-width:0"><b>${a.value ? esc(a.value) : '<i class="muted">(sin cuenta)</i>'}</b>
        <div class="muted">${a.count} filas${a.account && a.auto ? ' · detectada' : ''}</div></div>
      <select data-i="${i}" onchange="impAccount(this)">${accOpts(a.account)}</select></div>`).join('')}
    <div class="muted" style="margin:8px 0 0">¿Falta alguna? <a href="#" onclick="openAccounts();return false">Crea la cuenta</a> y vuelve a elegir el archivo.</div>
  </div>

  <h2 class="t">Columnas</h2>
  <div class="impgrid">${j.fields.map(f => `<div class="fld"><label>${CAMPO_UI[f] || f}</label>
    <select data-f="${f}" onchange="IMP.columns[this.dataset.f]=this.value;impPreview()">${colOpts(j.columns[f])}</select></div>`).join('')}</div>

  <h2 class="t">Tipos de tu CSV</h2>
  ${j.types.map((t, i) => `<div class="fiscalrow imptipo ${t.type ? '' : 'bad'}">
    <div style="flex:1;min-width:0"><b>${esc(t.value) || '<i class="muted">(vacío)</i>'}</b>
      <div class="muted">${t.count} filas${t.type && t.auto ? ' · detectado' : ''}</div></div>
    <select data-i="${i}" onchange="impType(this)">${tipoOpts(t.type)}</select></div>`).join('')}

  ${errores.length ? `<h2 class="t">Filas con error (${c.errors})</h2>` : ''}
  ${verRows.map(r => `<div class="improw">
    <div class="row"><b style="flex:1">Línea ${r.line}</b><span class="red">${esc(r.error)}</span></div>
    <div class="impraw">${Object.entries(r.raw).filter(([, v]) => v).map(([k, v]) => `<span><i>${esc(k)}</i> ${esc(v)}</span>`).join('')}</div>
    <div class="impgrid">${editables.map(f => `<div class="fld"><label>${CAMPO_UI[f]}</label>
      <input data-line="${r.line}" data-f="${f}" value="${esc(r.values[f])}" onchange="impEdit(this)"></div>`).join('')}</div>
    <div class="btn ghost" data-line="${r.line}" onclick="impSkipRow(this)">Ignorar esta fila</div>
  </div>`).join('')}
  ${errores.length > verRows.length ? `<div class="btn" onclick="IMP.all=true;renderImp()">Ver las ${errores.length} filas con error</div>` : ''}
  ${c.errors > errores.length ? `<div class="empty">Se muestran ${errores.length} de ${c.errors}.</div>` : ''}

  ${c.unassigned && c.valid ? `<div class="empty"><span class="amber">Asigna una cuenta a las ${c.unassigned} filas pendientes (arriba) para poder importar.</span></div>`
      : c.valid ? `<div class="btn" onclick="impConfirm(${c.errors ? 'true' : 'false'})">${c.errors
        ? `Importar ${c.valid} válidas y descartar ${c.errors} con error` : `Importar ${c.valid} operaciones`}</div>` : ''}
  <div class="empty" id="importmsg"></div>`;
  }

  function impAccount(sel) {
    const v = IMP.res.accounts[sel.dataset.i].value;
    if (sel.value) IMP.accounts[v] = sel.value; else delete IMP.accounts[v];
    impPreview();
  }

  function impType(sel) {
    const v = IMP.res.types[sel.dataset.i].value;
    if (sel.value) IMP.types[v] = sel.value; else delete IMP.types[v];
    impPreview();
  }

  function impEdit(inp) {
    const o = IMP.overrides[inp.dataset.line] = IMP.overrides[inp.dataset.line] || {};
    o[inp.dataset.f] = inp.value;
    impPreview();
  }

  function impSkipRow(btn) {
    IMP.overrides[btn.dataset.line] = { ...(IMP.overrides[btn.dataset.line] || {}), _skip: true };
    impPreview();
  }

  async function impConfirm(onlyValid) {
    const msg = document.getElementById('importmsg');
    msg.textContent = 'Importando…';
    try {
      const r = await fetch('/api/import', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: impBody({ only_valid: onlyValid }) });
      const j = await r.json();
      if (!j.ok) throw new Error(j.error || 'fallo');
      IMP = null;
      msg.textContent = j.activities + ' operaciones importadas. Cargando…';
      SUB = 'movs';
      await load(1);
      goCartera('movs');
    } catch (e) {
      msg.innerHTML = '<span class="red">' + esc(e.message) + '</span>';
    }
  }

  const SIN_DATOS = `<div class="sindatos">
  <div class="big" style="font-size:22px">Sin datos</div>
  <div class="sub muted">Añade datos para comenzar.</div>
  <div class="btn" onclick="openAdd()">${ico('add-01')} Añadir datos</div>
</div>`;

  function render() {
    if (D.empty) {
      ['cartera', 'patrimonio'].forEach(v => document.getElementById('v-' + v).innerHTML = SIN_DATOS);
      document.getElementById('stamp').textContent = 'sin datos';
      return;
    }
    renderPatrimonio(); renderCartera();
    const when = new Date(D.ts * 1000).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' });
    let px = '—';
    if (D.price_ts) {
      const d = new Date(D.price_ts * 1000), hoy = new Date();
      const hm = d.toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' });
      const mismoDia = d.toDateString() === hoy.toDateString();
      px = (mismoDia ? 'precios hoy ' : 'precios ' + d.toLocaleDateString('es-ES', { day: '2-digit', month: '2-digit' }) + ' ') + hm;
    }
    document.getElementById('stamp').textContent = `actualizado ${when} · ${px}`;
  }

  const TIPO_UI = [["BUY", "Compra"], ["SELL", "Venta"], ["DIVIDEND", "Dividendo"],
  ["DEPOSIT", "Aportación"], ["WITHDRAWAL", "Retirada"], ["FEE", "Comisión"]];
  let tipoSel = "BUY";

  function showSheet() {
    document.getElementById('sheet').classList.add('on');
    document.getElementById('f_date').value = new Date().toISOString().slice(0, 10);
    document.getElementById('f_err').textContent = '';
    document.getElementById('tipos').innerHTML = TIPO_UI.map(([v, n]) =>
      `<span class="tipo ${v === tipoSel ? 'on' : ''}" onclick="setTipo('${v}')">${n}</span>`).join('');
    const syms = (D && D.symbols_list) || [];
    document.getElementById('f_acc').innerHTML = ACCS.map(a => `<option value="${esc(a.name)}">${esc(a.name)}</option>`).join('');
    accCurrency();
    document.getElementById('sym_list').innerHTML = syms.map(a => `<option value="${a}">`).join('');
    paintTipo();
  }

  function hideSheet() { document.getElementById('sheet').classList.remove('on'); }

  function setTipo(t) {
    tipoSel = t;
    document.querySelectorAll('#tipos .tipo').forEach((e, i) => e.classList.toggle('on', TIPO_UI[i][0] === t));
    paintTipo();
  }

  function paintTipo() {
    const conActivo = tipoSel === 'BUY' || tipoSel === 'SELL' || tipoSel === 'DIVIDEND';
    document.getElementById('f_sym_wrap').style.display = conActivo ? '' : 'none';
    document.getElementById('f_qty_wrap').style.display = (tipoSel === 'BUY' || tipoSel === 'SELL') ? '' : 'none';
    document.getElementById('f_amt_wrap').style.display = conActivo ? 'none' : '';
  }

  async function saveActivity() {
    const err = document.getElementById('f_err');
    err.textContent = '';
    const body = {
      type: tipoSel,
      date: document.getElementById('f_date').value,
      account: document.getElementById('f_acc').value,
      symbol: document.getElementById('f_sym').value,
      qty: document.getElementById('f_qty').value || null,
      price: document.getElementById('f_px').value || null,
      amount: document.getElementById('f_amt').value || null,
      fee: document.getElementById('f_fee').value || null,
      currency: document.getElementById('f_ccy').value || 'EUR',
      notes: document.getElementById('f_notes').value
    };
    try {
      const r = await fetch('/api/activity', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const j = await r.json();
      if (!j.ok) throw new Error(j.error || 'no se pudo guardar');
      hideSheet();
      SUB = 'movs';
      await load(1);
      goCartera('movs');
    } catch (e) { err.textContent = e.message; }
  }

  async function load(force) {
    document.getElementById('ref').classList.add('spin');
    loadAccounts();
    try {
      const r = await fetch('/api/data' + (force ? '?force=1' : ''));
      D = await r.json();
      try { localStorage.setItem('cartera_last', JSON.stringify(D)); } catch (e) { }
      render();
    } catch (err) {
      try {
        const c = JSON.parse(localStorage.getItem('cartera_last') || 'null');
        if (c) { D = c; render(); document.getElementById('stamp').textContent += ' · sin conexión'; }
        else document.getElementById('stamp').textContent = 'sin conexión';
      } catch (e) { document.getElementById('stamp').textContent = 'sin conexión'; }
    }
    document.getElementById('ref').classList.remove('spin');
  }

  load();
  // refresco automático cada "Refrescar precios cada" minutos (Ajustes)
  (function ciclo() {
    setTimeout(() => load(0).finally(ciclo), ((D && D.refresh_min) || 5) * 60000);
  })();
