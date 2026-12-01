/* Court Vision – UI. Recommends only; never touches your Sport5 account. */
const $ = (s, e = document) => e.querySelector(s);
const $$ = (s, e = document) => [...e.querySelectorAll(s)];
const S = { team: localStorage.getItem('cv-team') || 'TP8', state: null, rec: null, players: [], pos: new Set(['G', 'F', 'C']), step: 1, plan: null, planRes: null, inj: null };
const POS_EN = { G: 'Guard', F: 'Forward', C: 'Center', Coach: 'Coach' };
const ROLE = { cap: 'קפטן', start: 'חמישייה', bench: 'ספסל', coach: 'מאמן' };
const api = (p, opt) => fetch(p, opt).then(r => r.json());
const f1 = x => (x == null ? '—' : (+x).toFixed(1));
const r0 = x => (x == null ? '—' : Math.round(x));
const el = (tag, cls, txt) => { const e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; };
const nm = p => (p ? p.name_en || p.name : '');
const pct = x => Math.round(x * 100) + '%';
const firstWhy = (p, n = 2) => (p.why_en || '').split(' · ').filter(Boolean).slice(0, n).join(' · ');
function toast(t) { const x = $('#toast'); x.textContent = t; x.hidden = false; clearTimeout(x._t); x._t = setTimeout(() => (x.hidden = true), 2800); }

/* ---------- state, team, deadline ---------- */
async function loadState() {
  S.state = await api('/api/state');
  const sw = $('#teamSwitch'); sw.replaceChildren();
  S.state.squads.forEach(s => {
    const b = el('button', null, s.team); b.setAttribute('role', 'tab'); b.setAttribute('aria-selected', String(s.team === S.team));
    b.onclick = () => { if (S.team === s.team) return; S.team = s.team; localStorage.setItem('cv-team', s.team); markTeam(); toast('Showing ' + s.team); loadRec(); if (!$('#page-squad').hidden) renderSquad(); };
    sw.append(b);
  });
  $('#roundLabel').textContent = 'Round ' + S.state.round.round;
  $('#bootLine').textContent = `Round ${S.state.round.round} · decide by ${deadlineText()}`;
  tick(); if (!S.ticking) S.ticking = setInterval(tick, 1000);
}
function markTeam() { $$('#teamSwitch button').forEach(x => x.setAttribute('aria-selected', String(x.textContent === S.team))); }
function deadlineText() { return new Date(S.state.round.deadline_utc).toLocaleString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }); }
function leftParts() {
  const ms = new Date(S.state.round.deadline_utc) - new Date(); if (ms <= 0) return null;
  return { d: Math.floor(ms / 864e5), h: Math.floor(ms % 864e5 / 36e5), m: Math.floor(ms % 36e5 / 6e4), s: Math.floor(ms % 6e4 / 1e3) };
}
function tick() {
  if (!S.state) return;
  const t = leftParts(), pad = x => String(x).padStart(2, '0');
  $('#countdown').textContent = t ? `${t.d ? t.d + 'd ' : ''}${pad(t.h)}:${pad(t.m)}:${pad(t.s)}` : 'Closed';
  const dl = $('#decLeft'); if (dl) dl.textContent = t ? `${t.d ? t.d + ' days ' : ''}${t.h} h ${t.m} min left` : 'Window closed';
}

/* ---------- steps & pages ---------- */
function setStep(n) {
  S.step = n; closePage();
  { const hb = $('.menu [data-home]'); if (hb) hb.setAttribute('aria-current', 'page'); }
  [1, 2, 3].forEach(i => { $('#step' + i).hidden = i !== n; });
  $$('#stepper button').forEach(b => { const i = +b.dataset.step; b.setAttribute('aria-selected', String(i === n)); b.classList.toggle('done', i < n); });
  window.scrollTo({ top: 0, behavior: 'smooth' });
}
$$('#stepper button').forEach(b => (b.onclick = () => setStep(+b.dataset.step)));
$('#goTune').onclick = () => setStep(2); $('#goConfirm').onclick = () => setStep(3); $('#goConfirm2').onclick = () => setStep(3); $('#backTune').onclick = () => setStep(2);
const PAGES = { players: ['Players', () => renderPlayers()], planner: ['Plan', () => renderPlanner()], injuries: ['Players', () => renderInj()], league: ['Friends league', () => renderLeague()], ghost: ['Live · Ghost of #1', () => renderGhost()],
  learning: ['Learning', () => renderLearning()], bonus: ['Plan', () => renderBonus()], squad: ['Your squad', () => renderSquad()] };
const GROUPS = { players: ['players', 'injuries'], injuries: ['players', 'injuries'], planner: ['planner', 'bonus'], bonus: ['planner', 'bonus'] };
const SUB_LBL = { players: 'All players', injuries: 'Injuries', planner: 'Season', bonus: 'Bonuses' };
const TOP_OF = { injuries: 'players', bonus: 'planner', learning: 'more', squad: 'more' };
function openPage(k) {
  [1, 2, 3].forEach(i => ($('#step' + i).hidden = true)); $('#stepper').hidden = true; $('#page').hidden = false; $('#homeDone').hidden = true;
  $$('.pg').forEach(p => (p.hidden = p.id !== 'page-' + k)); $('#pageTitle').textContent = PAGES[k][0];
  const top = TOP_OF[k] || k;
  $$('.menu button').forEach(b => b.removeAttribute('aria-current'));
  const cur = top === 'more' ? $('#moreBtn') : $(`.menu > button[data-page="${top}"]`); if (cur) cur.setAttribute('aria-current', 'page');
  const st = $('#subTabs'); st.replaceChildren();
  (GROUPS[k] || []).forEach(s => { const b = el('button', null, SUB_LBL[s]); b.setAttribute('role', 'tab'); b.setAttribute('aria-selected', String(s === k)); b.onclick = () => openPage(s); st.append(b); });
  $('#morePop').hidden = true; $('#moreBtn').setAttribute('aria-expanded', 'false');
  PAGES[k][1](); window.scrollTo({ top: 0 });
}
$('#moreBtn').onclick = e => { e.stopPropagation(); const p = $('#morePop'); p.hidden = !p.hidden; $('#moreBtn').setAttribute('aria-expanded', String(!p.hidden)); };
document.addEventListener('click', e => { if (!e.target.closest('.more-wrap')) { $('#morePop').hidden = true; $('#moreBtn').setAttribute('aria-expanded', 'false'); } });
function closePage() { $('#page').hidden = true; $('#stepper').hidden = false; $$('.menu button').forEach(b => b.removeAttribute('aria-current')); }
$$('.menu button[data-page]').forEach(b => (b.onclick = () => openPage(b.dataset.page)));
$$('.menu [data-home]').forEach(b => (b.onclick = () => goHome()));
$('#pageBack').onclick = () => goHome();

/* ---------- recommendation ---------- */
let recTimer, recSeq = 0;
function params() { return `team=${S.team}&tr=${$('#tr').value}&chase=${$('#chase').value}&coach=${$('#coach').value}&avoid=${$('#avoid').checked ? 1 : 0}&rivals=${$('#rivals').checked ? 1 : 0}&h=${$('#horizon').checked ? 3 : 1}&smart=${$('#smart').checked ? 1 : 0}&goal=${S.goal || 'title'}`; }
function queueRec() { clearTimeout(recTimer); recTimer = setTimeout(loadRec, 250); }
S.unlock = {};
async function loadRec() {
  const my = ++recSeq, team = S.team;
  const m = await api('/api/myteam?team=' + team);
  if (my !== recSeq || team !== S.team) return;
  if (m.done && !S.unlock[team]) { showHome(m); return; }
  hideHome();
  $('main').classList.add('loading');
  const r = await api('/api/recommend?' + params());
  if (my !== recSeq || team !== S.team) return;
  $('main').classList.remove('loading');
  if (r.status !== 'ok') { toast('No valid lineup – try a higher coach price or more transfers'); return; }
  if (S.plan) toast('Your plan was reset to the new recommendation');
  S.plan = null; S.planRes = null; S.rec = r; renderAll();
}
function view() { const V = S.plan && S.planRes && S.planRes.status !== 'invalid' ? S.planRes : null; return { V, L: V ? V.lineup : S.rec.lineup, out: V ? V.out : S.rec.out, total: S.plan ? (S.planRes ? S.planRes.total : null) : S.rec.rec, vice: V ? V.vice : S.rec.vice }; }
function pairsOf(lineup, out) {
  const ins = lineup.filter(p => p.new).map(p => ({ ...p }));
  return out.map(o => { const n = ins.find(p => p.pos === o.pos && !p._u) || ins.find(p => !p._u); if (n) n._u = true; return [o, n]; });
}
function renderAll() { renderDecide(); renderTune(); renderConfirm(); }

/* ① Decide */
async function renderDecide() {
  const r = S.rec, { L, out, total } = view(), rd = S.state.round.round;
  $('#decTitle').textContent = `Round ${rd} · ${S.team}${S.plan ? ' · your plan' : ''}`;
  $('#decScore').textContent = r0(total);
  const g = (total ?? 0) - r.now, gain = $('#decGain'); gain.replaceChildren();
  const up = el('span', 'up', (g >= 0 ? '+' : '−') + f1(Math.abs(g))); gain.append(up, ` vs keeping your squad (${f1(r.now)})`);
  $('#decDeadline').textContent = deadlineText(); tick();
  // race vs the leader
  const rc = $('#decRace'); rc.replaceChildren();
  if (r.beat) {
    const b = r.beat, chip = el('div', 'race-chip');
    chip.append(el('b', null, pct(b.p_beat)), ` chance to outscore ${b.rival} this round`, el('span', null, ` · ${b.rival} expected ~${r0(b.rival_exp)} (squad before his transfers)`));
    if (b.goal === 'beat') chip.append(el('em', null, ' · Goal: beat the league leader'));
    rc.append(chip);
  }
  if (r.title) {
    const t = r.title, chip = el('div', 'race-chip title');
    chip.append(el('b', null, pct(t.p_round)), ` chance to gain ${f1(t.need)}+ on the national top 10 this round`,
      el('span', null, ` · was ${pct(t.p_round_now)} without changes · #${t.pos}, ${t.gap_1st} behind 1st with ${t.rounds_left} rounds left · bonuses ${t.bonuses_left} vs field ${t.field_bonuses_left}`));
    if (t.differentials && t.differentials.length) chip.append(el('em', null, ' · Differentials: ' + t.differentials.join(', ')));
    rc.append(chip);
  }
  // alerts
  const al = $('#decAlerts'); al.replaceChildren();
  if (!S.inj) S.inj = await api('/api/injuries');
  const flagged = (S.inj.rows || []).filter(x => x.mine.includes(S.team) && ['Out', 'Doubtful', 'Unlikely'].includes(x.next_status));
  const outIds = new Set(out.map(p => p.el));
  flagged.forEach(x => {
    const a = el('div', 'alert' + (x.next_status === 'Out' ? ' bad' : ''));
    const name = x.player.split(',').reverse().map(s => s.trim()).join(' ').toLowerCase().replace(/\b\w/g, c => c.toUpperCase());
    const label = { Out: 'is out', Doubtful: 'is doubtful', Unlikely: 'is unlikely to play' }[x.next_status];
    const t = el('div'); t.append(el('b', null, `${name} ${label} in round ${x.next_round}. `), outIds.has(x.player) ? 'The recommendation moves him out.' : 'He stays in your squad – check before the deadline.');
    a.append(t); al.append(a);
  });
  L.filter(p => (p.injury === 'OUT' || p.injury === 'GTD') && p.new).forEach(p => { const a = el('div', 'alert'); a.append(el('b', null, `${nm(p)} is on the injury report. `), 'Double-check his status before you buy him.'); al.append(a); });
  // moves
  const mv = $('#decMoves'); mv.replaceChildren();
  const pairs = pairsOf(L, out);
  if (!pairs.length) mv.append(el('div', 'none', 'No transfers needed – just set the five and the captain.'));
  pairs.forEach(([o, n]) => {
    const row = el('div', 'mv');
    const a = el('div', 'who out'); a.append(el('b', null, nm(o)), el('small', null, `${POS_EN[o.pos]} · ${o.team_en} · ${f1(o.pred)}`));
    const b = el('div', 'who in'); if (n) b.append(el('b', null, nm(n)), el('small', null, `${POS_EN[n.pos]} · ${n.team_en} · ${n.price}M · ${f1(n.pred)}${n.low != null ? ' (' + r0(n.low) + '–' + r0(n.high) + ')' : ''}`), el('span', 'conf ' + (n.conf || 'Medium').toLowerCase(), n.conf || 'Medium'), ...(n.streak ? [el('span', 'streak-mini' + (/likely real|real dip/.test(n.streak) ? ' real' : ' fade'), n.streak)] : []));
    const gg = n ? n.pred - o.pred : 0;
    row.append(a, el('div', 'arrow', '→'), b, el('div', 'gain', (gg >= 0 ? '+' : '−') + f1(Math.abs(gg))));
    if (n && n.why_en) row.append(el('div', 'why', 'Why ' + nm(n).split(' ').slice(-1)[0] + ': ' + firstWhy(n, 3)));
    row.onclick = () => n && openPlayer(n); mv.append(row);
  });
  // trust layer: second opinion + track record
  const tr_ = $('#decTrust'); tr_.replaceChildren();
  if (r.trust) {
    const da = el('div', 'trust-card'); da.append(el('h4', null, 'Second opinion – the case against'));
    const ul = el('ul'); (r.trust.against || []).forEach(x => ul.append(el('li', null, x))); da.append(ul);
    const rec = r.trust.record || {}, tk = el('div', 'trust-card');
    tk.append(el('h4', null, 'Track record'));
    if (rec.rounds) { const ul2 = el('ul'); rec.rounds.forEach(x => ul2.append(el('li', null, `Round ${x.round}: model lineup predicted ${r0(x.pred)}, scored ${r0(x.actual)}`))); tk.append(ul2); }
    tk.append(el('p', 'muted', `${rec.in_range != null ? pct(rec.in_range) + ' of players landed inside their range. ' : ''}${rec.backtest_avg ? 'Since the over-confidence fix, the full-system backtest averages ' + f1(rec.backtest_avg) + ' a round.' : ''}`));
    tr_.append(da, tk);
  }
  const cap = L.find(p => p.role === ROLE.cap), co = L.find(p => p.role === ROLE.coach);
  const cc = $('#decCaptain'); cc.className = 'role-card cap'; cc.replaceChildren();
  const vc = L.find(p => p.id === view().vice);
  if (cap) { cc.append(el('span', 'pts', f1(cap.pred * 2)), el('div', 'lbl', 'Captain · counts double' + (vc ? ' · vice: ' + nm(vc) : '')), el('div', 'nm', nm(cap)), el('div', 'meta', `${cap.team_en}${cap.opp_en ? ' vs ' + cap.opp_en + (cap.home ? ' (home)' : ' (away)') : ''} · ${firstWhy(cap, 1)}`)); cc.onclick = () => openPlayer(cap); }
  if (r.captains && r.captains.length > 1 && !S.plan) {
    const ct = el('div', 'cap-opts'); ct.onclick = e => e.stopPropagation(); const race = r.title ? 'gain the needed pace on the top 10' : 'beat the league leader';
    ct.append(el('h4', null, `Captain options · chance to ${race}`));
    r.captains.slice(0, 4).forEach(c => { const row = el('div', 'cap-row' + (c.chosen ? ' on' : ''));
      row.append(el('b', null, c.name + (c.chosen ? ' ✓' : '')), el('span', null, `${c.p_race != null ? pct(c.p_race) : '—'} · team ${f1(c.ev)} pts · captained by ${pct(c.cap_top100)} of top 100, ${pct(c.cap_friends)} of friends`)); ct.append(row); });
    ct.append(el('p', 'muted', 'A captain the leaders also have doubles their points too, so he gains you less ground. The list is sorted by chance, not just points.'));
    cc.append(ct);
  }
  const kc = $('#decCoach'); kc.replaceChildren();
  if (co) { kc.append(el('span', 'pts', f1(co.pred)), el('div', 'lbl', 'Coach' + (co.new ? ' · new' : '')), el('div', 'nm', nm(co)), el('div', 'meta', `${co.team_en} · ${co.price}M${co.opp_en ? ' · vs ' + co.opp_en : ''}`)); kc.onclick = () => openPlayer(co); }
  if (r.coach_note && co) {
    const n = r.coach_note, d = Math.abs(n.diff);
    kc.append(el('div', 'coach-note', n.diff > 0 ? `Tip: ${n.big} (${n.big_price}M) would add ${f1(d)} – raise “Coach up to” to ${Math.ceil(n.big_price)}M to allow him` : `Your cap is right: ${n.big} (${n.big_price}M) would be ${f1(d)} worse overall`));
  }
}

/* ② Fine-tune: court, controls, your own plan */
const ROW_Y = { G: 72, F: 218, C: 380 }, ROW_X = { 1: [250], 2: [165, 335], 3: [92, 250, 408] }, C_X = { 1: [250], 2: [182, 318] };
function formationSpots(st) {
  const out = new Map();
  ['G', 'F', 'C'].forEach(pos => {
    const row = st.filter(p => p.pos === pos).sort((a, b) => b.pred - a.pred), xs = (pos === 'C' ? C_X : ROW_X)[row.length] || [];
    const order = row.length === 3 ? [row[1], row[0], row[2]] : row;
    order.forEach((p, i) => out.set(p, [xs[i], ROW_Y[pos]]));
  });
  return out;
}
function renderTune() {
  const r = S.rec, { L, total } = view(), mags = $('#magnets'); mags.replaceChildren();
  const st = L.filter(p => p.role === ROLE.cap || p.role === ROLE.start), spots = formationSpots(st), cnt = k => st.filter(p => p.pos === k).length;
  $('#formation').textContent = `${cnt('G')}G · ${cnt('F')}F · ${cnt('C')}C`;
  st.forEach(p => {
    const [x, y] = spots.get(p) || [250, 240];
    const b = el('button', 'mag' + (p.new ? ' new' : '')); b.style.left = (x / 500 * 100) + '%'; b.style.top = (y / 470 * 100) + '%';
    b.setAttribute('aria-label', `${nm(p)}, ${POS_EN[p.pos]}, expected ${f1(p.pred)}`);
    const disc = el('span', 'mag-disc'); disc.append(el('span', 'mag-pts', f1(p.pred)), el('span', 'mag-pos', p.pos));
    if (p.role === ROLE.cap) disc.append(el('span', 'mag-cap', 'C'));
    if (p.id === view().vice) disc.append(el('span', 'mag-cap vice', 'V'));
    if (p.injury === 'OUT' || p.injury === 'GTD') disc.append(el('span', 'mag-flag', '!'));
    b.append(disc, el('span', 'mag-name', nm(p)), el('span', 'mag-meta', `${p.price}M${p.opp_en ? ' · vs ' + p.opp_en : ''}`));
    b.onclick = () => openPlayer(p); mags.append(b);
  });
  // the coach on the sideline, by the bench area
  const co = L.find(p => p.role === ROLE.coach);
  if (co) {
    const b = el('button', 'mag coach' + (co.new ? ' new' : '')); 
    b.setAttribute('aria-label', `Coach ${nm(co)}, expected ${f1(co.pred)}`);
    const disc = el('span', 'mag-disc'); disc.append(el('span', 'mag-pts', f1(co.pred)), el('span', 'mag-pos', 'HC'));
    b.append(disc, el('span', 'mag-name', nm(co)), el('span', 'mag-meta', `Coach · ${co.price}M${co.opp_en ? ' · vs ' + co.opp_en : ''}`));
    b.onclick = () => openPlayer(co); mags.append(b);
  }
  const bench = $('#bench'); bench.replaceChildren();
  L.filter(p => p.role === ROLE.bench).sort((a, b) => 'GFC'.indexOf(a.pos) - 'GFC'.indexOf(b.pos)).forEach(p => {
    const s = el('button', 'seat' + (p.new ? ' new' : '')); s.onclick = () => openPlayer(p);
    const t = el('span'); t.style.minWidth = '0'; t.append(el('div', 'seat-name', nm(p)), el('div', 'seat-meta', `${POS_EN[p.pos]} · ${p.price}M`));
    s.append(el('span', 'seat-pts', f1(p.pred)), t); bench.append(s);
  });
  $('#scoreNow').textContent = f1(r.now);
  $('#scoreLbl').textContent = S.plan ? 'Your plan' : 'Recommended';
  $('#scoreRec').textContent = f1(total);
  if (S.plan) { const dv = total == null ? null : total - r.rec; $('#scoreGain').textContent = dv == null ? 'Not a valid lineup' : `${dv >= 0 ? '+' : '−'}${f1(Math.abs(dv))} vs recommended (${f1(r.rec)})`; }
  else { const g = r.rec - r.now; $('#scoreGain').textContent = g > 0.05 ? `+${f1(g)} vs no changes` : ''; }
  const hv = $('#horizonView'); hv.replaceChildren();
  if (r.horizon) {
    hv.hidden = false; const pr = r.horizon.per_round;
    hv.append(el('div', 'hz-title', `Next ${pr.length} rounds: ${r0(r.horizon.now)} → ${r0(r.horizon.rec)}${r.horizon.mode > 1 ? ' · planned for 3 rounds' : ''}`));
    const row = el('div', 'hz-row');
    pr.forEach(x => { const c = el('div', 'hz'); c.append(el('small', null, 'Round ' + x.round), el('b', null, r0(x.rec)), el('span', null, x.now == null ? '' : 'keep: ' + r0(x.now))); row.append(c); });
    hv.append(row);
  } else hv.hidden = true;
  const mv = $('#moves'); mv.replaceChildren();
  const pairs = recPairs();
  pairs.forEach(([o, n], i) => {
    const off = S.plan && S.plan.off.has(i), row = el('div', 'move' + (off ? ' off' : ''));
    const a = el('div', 'o', nm(o)); a.append(el('small', null, `${f1(o.pred)} · ${o.price}M`));
    const z = el('div', 'i', n ? nm(n) : ''); if (n) z.append(el('small', null, `${f1(n.pred)} · ${n.price}M`));
    const tg = el('button', 'mv-tg', off ? '↺' : '✓'); tg.title = off ? 'Bring this transfer back' : 'Skip this transfer'; tg.setAttribute('aria-label', tg.title);
    tg.onclick = () => { ensurePlan(); off ? S.plan.off.delete(i) : S.plan.off.add(i); planChanged(); };
    row.append(tg, a, el('div', 'arr', '→'), z); mv.append(row);
  });
  (S.plan?.manual || []).forEach(([oid, nid], j) => {
    const o = playerById(oid), n = playerById(nid), row = el('div', 'move manual');
    const a = el('div', 'o', nm(o) || oid); if (o) a.append(el('small', null, `${f1(o.pred)} · ${o.price}M`));
    const z = el('div', 'i', nm(n) || nid); if (n) z.append(el('small', null, `${f1(n.pred)} · ${n.price}M`));
    const x = el('button', 'mv-tg', '×'); x.title = 'Undo your change'; x.setAttribute('aria-label', x.title); x.onclick = () => { S.plan.manual.splice(j, 1); planChanged(); };
    row.append(x, a, el('div', 'arr', '→'), z); mv.append(row);
  });
  if (S.plan) {
    const bar = el('div', 'plan-bar'), capP = S.plan.captain ? playerById(S.plan.captain) : null;
    bar.append(el('span', null, `Your plan · ${S.planRes ? S.planRes.transfers : '…'} transfers${capP ? ' · captain ' + nm(capP) : ''}`));
    const rb = el('button', 'btn small', 'Back to recommended'); rb.onclick = resetPlan; bar.append(rb); mv.append(bar);
  } else if (pairs.length) mv.append(el('div', 'hint', 'Want only part of it? Untick a transfer, or click a player to swap him or make him captain.'));
  const ck = $('#checks'); ck.replaceChildren();
  const EN = { 'תקציב': 'Budget', 'עמדות בחמישייה': 'Positions', 'ספסל': 'Bench G/F/C', 'עד 2 מכל קבוצה': 'Max 2 per club', 'חילופים': 'Transfers', '9 בסגל (8 שחקנים + מאמן)': '9 in squad', 'עמדות (חמישייה + ספסל G/F/C)': 'Positions' };
  (S.plan && S.planRes ? S.planRes.checks : r.checks).forEach(x => {
    let label = EN[x.label]; if (!label) { const m = x.label.match(/^מול (.+): (\d+) שונים, (\d+) משותפים/); label = m ? `vs ${m[1]}: ${m[2]} different` : x.label; }
    const li = el('li', x.ok ? '' : 'bad', (x.ok ? '✓ ' : '✗ ') + label); ck.append(li);
  });
}
$('#tr').oninput = e => { $('#trOut').textContent = e.target.value; queueRec(); };
$('#chase').oninput = e => { const v = +e.target.value; $('#chaseOut').textContent = v < 0 ? 'Protect lead' : v === 0 ? 'Expected' : v <= 0.5 ? 'Differentiate' : 'Bold'; queueRec(); };
$('#coach').oninput = e => { $('#coachOut').textContent = e.target.value + 'M'; queueRec(); };
['#avoid', '#rivals', '#horizon', '#smart'].forEach(s => ($(s).onchange = queueRec));
$$('.goal button').forEach(b => (b.onclick = () => { S.goal = b.dataset.goal; $$('.goal button').forEach(x => x.setAttribute('aria-pressed', String(x === b))); queueRec(); }));

function recPairs() { return S.rec ? pairsOf(S.rec.lineup, S.rec.out) : []; }
function playerById(id) { return (S.planRes?.lineup || []).find(p => p.id === id) || S.rec.lineup.find(p => p.id === id) || S.rec.out.find(p => p.id === id) || S.players.find(p => p.id === id); }
function curIds() { return S.state.squads.find(x => x.team === S.team).ids.map(Number); }
function planIds() {
  let ids = curIds();
  recPairs().forEach(([o, n], i) => { if (S.plan && S.plan.off.has(i)) return; ids = ids.filter(x => x !== o.id); if (n && !ids.includes(n.id)) ids.push(n.id); });
  (S.plan?.manual || []).forEach(([a, b]) => { ids = ids.filter(x => x !== a); if (!ids.includes(b)) ids.push(b); });
  return ids;
}
function ensurePlan() { if (!S.plan) S.plan = { off: new Set(), manual: [], captain: null }; }
function planChanged() { if (S.plan && !S.plan.off.size && !S.plan.manual.length && !S.plan.captain) return resetPlan(); evalPlan(); }
async function evalPlan() {
  const ids = planIds(); if (S.plan.captain && !ids.includes(S.plan.captain)) S.plan.captain = null;
  S.planRes = await api(`/api/evaluate?team=${S.team}&tr=${$('#tr').value}&ids=${ids.join(',')}&captain=${S.plan.captain || 0}`);
  renderAll(); if (S.planRes.status === 'invalid') toast('Not a valid lineup – the bench needs a guard, a forward and a center');
}
function resetPlan() { S.plan = null; S.planRes = null; renderAll(); }

/* ③ Confirm */
function renderConfirm() {
  const { L, out, total, V } = view(), rd = S.state.round.round, list = $('#checklist'); list.replaceChildren();
  $('#confTitle').textContent = `Round ${rd} · ${S.team}`;
  const item = (html, sub) => { const li = el('li'); const cb = el('input'); cb.type = 'checkbox'; cb.onchange = () => li.classList.toggle('done', cb.checked); const t = el('div', 't'); t.append(...html); if (sub) t.append(el('small', null, sub)); li.append(cb, t); list.append(li); };
  pairsOf(L, out).forEach(([o, n]) => item(['Sell ', el('b', null, nm(o)), ' → buy ', el('b', null, n ? nm(n) : '—')], n ? `${POS_EN[n.pos]} · ${n.team_en} · ${n.price}M` : ''));
  const cap = L.find(p => p.role === ROLE.cap); if (cap) item(['Captain: ', el('b', null, nm(cap))], `${cap.team_en}${cap.opp_en ? ' vs ' + cap.opp_en : ''}`);
  const vc = L.find(p => p.id === view().vice); if (vc) item(['Vice-captain: ', el('b', null, nm(vc))], 'Takes over the captaincy if the captain doesn\'t play (Sport5 rule)');
  const five = L.filter(p => p.role === ROLE.cap || p.role === ROLE.start).map(nm), bench = L.filter(p => p.role === ROLE.bench).map(nm);
  item(['Starting five: ', el('b', null, five.join(', '))], 'Bench: ' + bench.join(', '));
  const co = L.find(p => p.role === ROLE.coach); if (co && !co.new) item(['Coach: ', el('b', null, nm(co))], `${co.team_en} · ${co.price}M · no change`);
  const budget = V ? V.budget : S.rec.budget, trn = out.length;
  $('#confTotal').textContent = `Expected ${f1(total)} points · budget ${r0(budget)}M of 100M · ${trn} transfer${trn === 1 ? '' : 's'} · deadline ${deadlineText()}`;
}
$('#madeIt').onclick = async () => {
  const ids = S.plan ? planIds() : S.rec.lineup.map(p => p.id);
  if (ids.length !== 9) { toast('The squad needs 8 players and a coach'); return; }
  const EN = { [ROLE.cap]: 'captain', [ROLE.start]: 'starter', [ROLE.bench]: 'bench', [ROLE.coach]: 'coach' }, roles = {};
  view().L.forEach(p => { roles[p.id] = EN[p.role]; });
  await api('/api/squad', { method: 'POST', body: JSON.stringify({ team: S.team, ids, roles, note: ($('#instNote') || {}).value || '' }) });
  S.unlock[S.team] = false;
  if ($('#instNote')) $('#instNote').value = '';
  toast(`Saved. ${S.team} is set for round ${S.state.round.round} – good luck!`);
  S.inj = null; await loadState(); await loadRec(); setStep(1);
};

/* ---------- pages ---------- */
async function loadPlayers() { S.players = await api('/api/players'); }
['G', 'F', 'C', 'Coach'].forEach(p => {
  const b = el('button', null, POS_EN[p]); b.setAttribute('aria-pressed', String(S.pos.has(p)));
  b.onclick = () => { S.pos.has(p) ? S.pos.delete(p) : S.pos.add(p); b.setAttribute('aria-pressed', String(S.pos.has(p))); renderPlayers(); };
  $('#posChips').append(b);
});
$('#q').oninput = () => renderPlayers(); $('#sort').onchange = () => renderPlayers();
async function renderPlayers() {
  if (!S.players.length) await loadPlayers();
  const q = $('#q').value.trim().toLowerCase(), sort = $('#sort').value;
  let v = S.players.filter(p => S.pos.has(p.pos) && (!q || nm(p).toLowerCase().includes(q) || (p.team_en || '').toLowerCase().includes(q) || p.name.includes(q)));
  const key = { pred: p => -p.pred, value: p => -(p.pred / p.price), own: p => (p.own ?? 1), price: p => -p.price }[sort];
  v = v.sort((a, b) => key(a) - key(b)).slice(0, 150);
  const box = $('#plist'); box.replaceChildren();
  v.forEach(p => {
    const c = el('button', 'pcard'); c.onclick = () => openPlayer(p);
    const mid = el('span'); mid.style.minWidth = '0'; const n = el('div', 'pn', nm(p));
    if (p.injury === 'OUT') n.append(el('span', 'tag out', 'Out')); if (p.injury === 'GTD') n.append(el('span', 'tag gtd', 'Doubtful'));
    mid.append(n, el('div', 'pm', `${POS_EN[p.pos]} · ${p.team_en}${p.opp_en ? ' · vs ' + p.opp_en : ''}`));
    const right = el('span', 'pr', p.price + 'M'); right.append(el('small', null, p.own != null ? `owned ${Math.round(p.own * 100)}%` : ''));
    c.append(el('span', 'pp', f1(p.pred)), mid, right); box.append(c);
  });
}

const NEXT = { Out: ['Out', 'out'], Doubtful: ['Doubtful', 'gtd'], Unlikely: ['Unlikely', 'gtd'], 'Likely back': ['Likely back', 'ok'], Available: ['Available', 'ok'], Watch: ['Watch', 'watch'] };
const NEXT_ORDER = ['Out', 'Doubtful', 'Unlikely', 'Likely back', 'Watch', 'Available'];
const dshort = iso => (iso ? new Date(iso + 'T12:00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }) : '');
const elName = s => s.split(',').reverse().map(x => x.trim()).join(' ').toLowerCase().replace(/\b\w/g, c => c.toUpperCase());
async function renderInj() {
  const d = S.inj = await api('/api/injuries'), box = $('#page-injuries'); box.replaceChildren();
  if (!d.rows.length) { box.append(el('p', 'muted', 'No injury report yet – it arrives with the pre-round run.')); return; }
  const nr = d.rows.find(r => r.next_round)?.next_round;
  box.append(el('p', 'muted', `Round ${d.round} report${d.report_date ? ', published ' + dshort(d.report_date) : ''} (EuroLeague via Eurohoops). The status column is the impact on round ${nr}.`));
  const groups = [['Your players', r => r.mine.length], [`Out for round ${nr}`, r => r.next_status === 'Out' && !r.mine.length], [`Doubtful for round ${nr}`, r => ['Doubtful', 'Unlikely'].includes(r.next_status) && !r.mine.length],
    ['Returning / available', r => ['Likely back', 'Available'].includes(r.next_status) && !r.mine.length], ['Watch list', r => r.next_status === 'Watch' && !r.mine.length]];
  groups.forEach(([t, f]) => {
    const rows = d.rows.filter(f).sort((a, b) => NEXT_ORDER.indexOf(a.next_status) - NEXT_ORDER.indexOf(b.next_status)); if (!rows.length) return;
    box.append(el('h3', 'group-h', t));
    rows.forEach(r => {
      const row = el('div', 'inj-row'), n = el('div', 'nm', elName(r.player)); n.append(el('small', null, r.team_en + (r.mine.length ? ' · ' + r.mine.join(', ') : '')));
      const [lbl, cls] = NEXT[r.next_status] || ['—', 'watch']; const st = el('div', 'st ' + cls, lbl); st.append(el('small', null, nr ? 'round ' + nr : ''));
      const facts = el('div', 'facts');
      if (r.injury) facts.append(el('span', 'fact', r.injury));
      if (r.since_round) facts.append(el('span', 'fact', `Since round ${r.since_round}${r.since_date ? ' · ' + dshort(r.since_date) : ''}`));
      if (r.return_from) facts.append(el('span', 'fact ret', r.return_to && r.return_to !== r.return_from ? `Expected back ${dshort(r.return_from)} – ${dshort(r.return_to)}` : `Expected back ${dshort(r.return_from)}`));
      else if (r.return_note) facts.append(el('span', 'fact ret', r.return_note));
      else if (['Out', 'Doubtful', 'Unlikely'].includes(r.next_status)) facts.append(el('span', 'fact', 'Return date not announced'));
      const body = el('div', 'body'); body.style.minWidth = '0'; body.append(facts, el('p', null, r.text));
      row.append(n, st, body); box.append(row);
    });
  });
}

const STYLE_EN = { safe: 'Safe', balanced: 'Balanced', aggressive: 'Bold' }, STYLE_CHASE = { safe: -0.25, balanced: 0.25, aggressive: 1 };
async function renderLeague() {
  const box = $('#page-league'); box.replaceChildren(el('p', 'muted', 'Running 20,000 simulations of the rest of the season…'));
  const d = await api('/api/sim'); box.replaceChildren();
  const cards = el('div', 'sim-cards');
  ['TP23', 'TP8'].forEach(me => {
    if (!d.styles.balanced[me]) return;
    const c = el('div', 'sim-card'), best = d.best_style[me];
    c.append(el('h3', null, me), el('div', 'sim-big', pct(d.styles.balanced[me].p_first)), el('div', 'muted', `chance to finish 1st · ${pct(d.styles.balanced[me].p_top3)} top 3`));
    c.append(el('p', null, d.leader === me ? 'You lead – the question is how to protect it.' : `To catch ${d.leader} you need about ${d.per_round_to_catch_leader[me]} more points than them every round (${d.rounds_left} rounds left).`));
    const st = el('div', 'sim-styles');
    Object.keys(STYLE_EN).forEach(k => { const x = el('div', 'sim-style' + (k === best ? ' best' : '')); x.append(el('b', null, pct(d.styles[k][me].p_first)), el('span', null, STYLE_EN[k])); st.append(x); });
    const b = el('button', 'btn small', `Use ${STYLE_EN[best].toLowerCase()} style for ${me}`);
    b.onclick = () => { S.team = me; localStorage.setItem('cv-team', me); markTeam(); const ch = $('#chase'); ch.value = STYLE_CHASE[best]; ch.dispatchEvent(new Event('input')); toast(`${me}: ${STYLE_EN[best]} style`); setStep(2); };
    c.append(st, b); cards.append(c);
  });
  box.append(cards);
  const lead = d.table[0].total;
  d.table.forEach((r, j) => {
    const row = el('div', 'lrow' + (['TP23', 'TP8'].includes(r.name) ? ' me' : '')), t = el('div', 'lt'); t.append(el('b', null, r.name), el('small', null, ` · ${r.pace} per round`));
    row.append(el('div', 'lp', j + 1), t, el('div', 'lpts', r.total.toLocaleString('en-GB')), el('div', 'lprob', `${pct(r.p_first)} 1st · ${pct(r.p_top3)} top 3`)); box.append(row);
  });
  const rc = await api('/api/recap');
  if (rc && rc.image) {
    const sec = el('div', 'recap'); sec.append(el('h3', 'group-h', `Round ${rc.round} recap – for the WhatsApp group`));
    const img = el('img'); img.src = '/' + rc.image + '?t=' + Date.now(); img.alt = `Round ${rc.round} recap card`; sec.append(img);
    const bt = el('div', 'actions'); bt.style.justifyContent = 'flex-start';
    const cp = (txt, lbl) => { const b = el('button', 'btn small', lbl); b.onclick = async () => { try { await navigator.clipboard.writeText(txt); toast('Copied – paste it in WhatsApp'); } catch (_) { toast('Copy failed'); } }; return b; };
    const dl = el('a', 'btn small', 'Download image'); dl.href = '/' + rc.image; dl.download = `court-vision-round${rc.round}.png`;
    bt.append(cp(rc.text_he, 'Copy text (Hebrew)'), cp(rc.text_en, 'Copy text (English)'), dl); sec.append(bt);
    box.append(sec);
  }
  box.append(el('p', 'muted', `After round ${d.after_round}. Each team keeps its scoring pace (pulled 30% toward the league average), with ${d.round_sd} points of round-to-round spread. Bold = more variance, 3 fewer expected points; Safe = less variance. Assumes ${d.rounds_left} regular-season rounds left.`));
}

async function renderPlanner() {
  const box = $('#page-planner'); box.replaceChildren(el('p', 'muted', 'Planning the season…'));
  const [d, rd] = await Promise.all([api('/api/planner?team=' + S.team), api('/api/radar?team=' + S.team)]); box.replaceChildren();
  const R = d.rounds.slice(0, 8), vals = d.rounds.map(r => d.totals[r]);
  const best = d.rounds[vals.indexOf(Math.max(...vals))], worst = d.rounds[vals.indexOf(Math.min(...vals))];
  // 1) the headlines
  const sum = el('div', 'pl-sum');
  const card = (lbl, big, sub) => { const c = el('div', 'pl-card'); c.append(el('span', null, lbl), el('b', null, big), el('small', null, sub)); return c; };
  sum.append(card('Easiest round ahead', 'R' + best, `your squad ~${r0(d.totals[best])}`), card('Hardest round ahead', 'R' + worst, `your squad ~${r0(d.totals[worst])}`),
    card('Double-round weeks', d.double.length ? d.double.map(r => 'R' + r).join(' · ') : '—', 'two rounds in one week – plan transfers early'),
    card('Best captain-bonus rounds', d.bonus.length ? d.bonus.map(r => 'R' + r).join(' · ') : '—', 'for triple / double captain'));
  box.append(el('p', 'muted', `${S.team} · your current squad over the next rounds`), sum);
  if (d.tips && d.tips.length) { const tips = el('ul', 'lessons'); d.tips.slice(0, 4).forEach(t => tips.append(el('li', null, t))); box.append(tips); }
  // 2) the schedule grid: next 8 rounds, colour = matchup
  box.append(el('h3', 'group-h', 'Your squad, round by round'));
  const leg = el('div', 'pl-legend'); leg.append(el('span', 'sw soft', 'Soft opponent'), el('span', 'sw mid', 'Average'), el('span', 'sw hard', 'Tough opponent'), el('span', null, '@ = away'));
  box.append(leg);
  const wrap = el('div', 'plan-wrap'), tb = el('table', 'plan clean'); const hd = el('tr'); hd.append(el('th', null, 'Player'));
  R.forEach(r => { const th = el('th', null, 'R' + r); if (d.double.includes(r)) th.append(el('small', null, '2×')); if (d.dates[r]) th.title = d.dates[r]; hd.append(th); });
  tb.append(hd);
  const order = { G: 0, F: 1, C: 2, Coach: 3 };
  d.rows.slice().sort((a, b) => (order[a.pos] ?? 4) - (order[b.pos] ?? 4)).forEach(rw => {
    const tr = el('tr'), name = el('td', 'pn-cell'); name.append(el('b', null, rw.name), el('small', null, `${POS_EN[rw.pos] || 'Coach'} · ${rw.team}`)); tr.append(name);
    rw.cells.slice(0, R.length).forEach(c => {
      const td = el('td', 'pc');
      if (!c) { td.textContent = '–'; tr.append(td); return; }
      const t = (c.f - 1) / 0.25; td.classList.add(t > 0.25 ? 'soft' : t < -0.25 ? 'hard' : 'mid');
      td.append(el('b', null, r0(c.val)), el('small', null, (c.home ? '' : '@') + c.opp)); tr.append(td);
    });
    tb.append(tr);
  });
  const ft = el('tr', 'tot'); ft.append(el('td', null, 'Squad total'));
  R.forEach(r => { const td = el('td', null, r0(d.totals[r])); if (r === best) td.classList.add('high'); if (r === worst) td.classList.add('low'); ft.append(td); });
  tb.append(ft); wrap.append(tb); box.append(wrap);
  // 3) rival radar, folded away
  if (rd && rd.rival) {
    const det = el('details', 'radar'); det.append(el('summary', null, `Rival radar · ${rd.rival} (${rd.total.toLocaleString('en-GB')} pts) – what he is likely to do`));
    det.append(el('p', 'muted', `Captain last round: ${rd.captain || '—'} · ${rd.shared.length} players shared with you · bonuses used: ${rd.bonuses_used || 'none'}`));
    const cols = el('div', 'radar-cols'), a = el('div', 'radar-col'), b = el('div', 'radar-col');
    a.append(el('h4', null, 'Likely to sell'));
    (rd.sells.length ? rd.sells : [{ name: 'Nothing obvious', pred: '', why: '' }]).forEach(x => { const r = el('div', 'rad-row'); r.append(el('b', null, x.name), el('span', null, x.pred !== '' ? `${f1(x.pred)} · ${x.why}` : '')); a.append(r); });
    b.append(el('h4', null, 'Likely to buy'));
    rd.buys.slice(0, 5).forEach(x => { const r = el('div', 'rad-row' + (x.you_have ? ' have' : '')); r.append(el('b', null, x.name), el('span', null, `${f1(x.pred)} · ${x.price}M${x.you_have ? ' · you have him' : ''}`)); b.append(r); });
    cols.append(a, b); det.append(cols); box.append(det);
  }
}

async function renderLearning() {
  const d = await api('/api/learning'), box = $('#page-learning'); box.replaceChildren();
  if (!d.rounds || !d.rounds.length) { box.append(el('p', 'muted', 'No rounds to check yet.')); return; }
  box.append(el('p', 'muted', 'After every round Court Vision compares its pre-round prediction with what happened, and learns from it.'));
  const ls = el('ul', 'lessons'); (d.lessons_en || d.lessons).forEach(l => ls.append(el('li', null, l))); box.append(ls);
  const W = 680, H = 170, n = d.rounds.length, step = (W - 40) / n, mx = Math.max(...d.rounds.map(r => r.best_possible || 0), 1);
  const ns = 'http://www.w3.org/2000/svg', mk = (t, a) => { const e = document.createElementNS(ns, t); for (const k in a) e.setAttribute(k, a[k]); return e; };
  const svg = mk('svg', { viewBox: `0 0 ${W} ${H + 24}`, class: 'learn-chart', role: 'img', 'aria-label': "The model's lineup (actual points) vs the best possible in hindsight, per round" });
  d.rounds.forEach((r, i) => {
    const x = 30 + i * step + step / 2, hb = (r.best_possible || 0) / mx * H, hm = (r.model_lineup_actual || 0) / mx * H;
    svg.append(mk('rect', { x: x - 13, y: H - hb, width: 26, height: hb, rx: 4, class: 'lb' }), mk('rect', { x: x - 13, y: H - hm, width: 26, height: hm, rx: 4, class: 'lm' }));
    const t = mk('text', { x, y: H + 16, 'text-anchor': 'middle' }); t.textContent = 'R' + r.round; svg.append(t);
    const v = mk('text', { x, y: H - hm - 5, 'text-anchor': 'middle', class: 'lv' }); v.textContent = r0(r.model_lineup_actual); svg.append(v);
  });
  box.append(el('h3', 'group-h', "Model's lineup (blue, actual points) vs best possible in hindsight (grey)"), svg);
  const tb = el('div', 'learn-table'); tb.append(...['Round', 'Avg miss', 'Bias', 'Rank corr.', 'In range', 'Coach W/L'].map(h => el('b', null, h)));
  d.rounds.slice().reverse().forEach(r => tb.append(el('span', null, r.round), el('span', null, r.mae), el('span', null, (r.bias > 0 ? '+' : '') + r.bias), el('span', null, r.rank_corr), el('span', null, r.in_range != null ? pct(r.in_range) : '—'), el('span', null, r.coach_dir != null ? pct(r.coach_dir) : '—')));
  box.append(el('h3', 'group-h', 'Accuracy per round'), tb);
  const last = d.rounds[d.rounds.length - 1];
  if (last.misses) { const m = el('ul', 'lessons'); last.misses.forEach(x => m.append(el('li', null, `${x.el ? elName(x.el) : x.name}: expected ${x.pred}, scored ${x.actual}`))); box.append(el('h3', 'group-h', `Biggest misses in round ${last.round}`), m); }
  if (d.you && d.you.length) { const y = el('ul', 'lessons'); d.you.forEach(x => y.append(el('li', null, `Round ${x.round} · ${x.team}: your squad expected ${x.your_pred}, scored ~${x.your_actual_est}`))); box.append(el('h3', 'group-h', 'Your decisions'), y); }
  const c = d.calibration; box.append(el('p', 'muted', `Position calibration: ${c.applied ? 'on' : 'off'} (test error ${c.loo_mae_raw} without, ${c.loo_mae_calibrated} with). Updated ${(d.updated || '').replace('T', ' ')}.`));
}

async function renderBonus() {
  if (!S.players.length) await loadPlayers();
  const d = await api('/api/bonus'), box = $('#page-bonus'); box.replaceChildren();
  const enOf = he => { const base = String(he || '').split(' (')[0].trim(); const p = S.players.find(x => x.name === base); return p ? nm(p) : base; };
  const sorted = [...d].sort((a, b) => b.stack_gain - a.stack_gain), top = new Set(sorted.slice(0, 3).map(x => x.round));
  const mx = Math.max(...d.map(x => x.stack_gain)), mn = Math.min(...d.map(x => x.stack_gain));
  const tl = el('div', 'timeline'); tl.setAttribute('aria-label', 'Value of triple + double captain per round');
  d.forEach((x, i) => { const c = el('div', 'tl-col' + (top.has(x.round) ? ' top' : '') + (i === 0 ? ' now' : '')), bar = el('div', 'tl-bar'); bar.style.height = (30 + 110 * (x.stack_gain - mn) / (mx - mn || 1)) + 'px'; c.title = `Round ${x.round}: ${enOf(x.captain)} · triple + double together ${f1(x.stack_gain)}`; c.append(bar, el('div', 'tl-r', x.round)); tl.append(c); });
  box.append(el('h3', 'group-h', 'Where the bonuses are worth the most'), tl, el('p', 'muted', 'Gold: the 3 rounds where triple + double captain should add the most. Blue: the next round.'));
  const best = sorted[0], cards = el('div', 'bonus-cards');
  [['Triple + double captain', `Best in round ${best.round}: ${enOf(best.captain)}. Stacked in one round, it's your best shot at round king.`],
   ['Full-squad scoring', 'Use it when all three bench players should play big minutes. Can be stacked with triple and double.'],
   ['9 transfers', 'Before the end of the regular season (transfers are free after). Best when the squad needs a rebuild.'],
   ['Cheap coach', `Next round: ${enOf(d[0].cheap_coach)} (${f1(d[0].cheap_coach_pts)}).`]].forEach(([h, t]) => { const c = el('div', 'bcard'); c.append(el('h3', null, h), el('p', null, t)); cards.append(c); });
  box.append(cards);
}

async function renderSquad() {
  if (!S.players.length) await loadPlayers();
  const box = $('#page-squad'); box.replaceChildren();
  const s = S.state.squads.find(x => x.team === S.team); let ids = [...s.ids];
  const card = el('div', 'sq-card'); card.append(el('h3', null, `${S.team} squad`), el('p', 'muted', 'Normally the "I made the changes" button in step 3 saves this for you. Use this page only to fix it by hand.'));
  const list = el('div', 'sq-list');
  const draw = () => { list.replaceChildren(); ids.forEach(id => { const p = S.players.find(x => x.id === id); const ch = el('span', 'sq-chip', p ? `${nm(p)} · ${POS_EN[p.pos]}` : String(id)); const x = el('button', null, '×'); x.setAttribute('aria-label', 'Remove'); x.onclick = () => { ids = ids.filter(i => i !== id); draw(); }; ch.append(x); list.append(ch); }); };
  draw();
  const add = el('div', 'sq-add'), inp = el('input'); inp.setAttribute('list', 'pl'); inp.placeholder = 'Add a player or coach by name';
  const dl = el('datalist'); dl.id = 'pl'; S.players.forEach(p => { const o = el('option'); o.value = nm(p); dl.append(o); });
  const addB = el('button', 'btn small', 'Add'); addB.onclick = () => { const p = S.players.find(x => nm(x) === inp.value); if (p && !ids.includes(p.id)) { ids.push(p.id); inp.value = ''; draw(); } };
  const save = el('button', 'btn small primary', 'Save squad'); save.onclick = async () => { if (ids.length !== 9) { toast('A squad is 8 players and a coach'); return; } await api('/api/squad', { method: 'POST', body: JSON.stringify({ team: S.team, ids }) }); toast('Squad saved'); await loadState(); loadRec(); };
  add.append(inp, dl, addB, save); card.append(list, add); box.append(card);
}

/* ---------- player card ---------- */
async function renderPlanActions(p) {
  const box = $('#dPlan'); box.replaceChildren(); if (!S.rec) return;
  if (!S.players.length) await loadPlayers();
  const squad = planIds(), inSquad = squad.includes(p.id), done = () => { $('#drawer').hidden = true; planChanged(); };
  const row = el('div', 'd-plan-row');
  if (inSquad && p.pos !== 'Coach') { const cb = el('button', 'btn small', 'Make him captain'); cb.onclick = () => { ensurePlan(); S.plan.captain = p.id; done(); }; row.append(cb); }
  const sel = el('select', 'd-plan-sel');
  if (inSquad) {
    sel.append(new Option('Swap him for…', ''));
    S.players.filter(x => x.pos === p.pos && !squad.includes(x.id)).sort((a, b) => b.pred - a.pred).slice(0, 60).forEach(x => sel.append(new Option(`${nm(x)} · ${x.team_en} · ${x.price}M · ${f1(x.pred)}`, x.id)));
    sel.onchange = () => { if (!sel.value) return; ensurePlan(); S.plan.manual.push([p.id, +sel.value]); if (S.plan.captain === p.id) S.plan.captain = null; done(); };
  } else {
    sel.append(new Option('Bring him in for…', ''));
    squad.map(playerById).filter(x => x && x.pos === p.pos).sort((a, b) => a.pred - b.pred).forEach(x => sel.append(new Option(`${nm(x)} · ${x.price}M · ${f1(x.pred)}`, x.id)));
    sel.onchange = () => { if (!sel.value) return; ensurePlan(); S.plan.manual.push([+sel.value, p.id]); done(); };
  }
  row.append(sel); box.append(row);
}
async function openPlayer(p) {
  $('#dName').textContent = nm(p);
  $('#dSub').textContent = `${POS_EN[p.pos]} · ${p.team_en} · ${p.price}M${p.opp_en ? ' · vs ' + p.opp_en + (p.home ? ' (home)' : ' (away)') : ''}${p.own != null ? ' · owned ' + Math.round(p.own * 100) + '%' : ''}`;
  $('#dPred').textContent = f1(p.pred); $('#dRange').textContent = p.low != null ? `range ${r0(p.low)}–${r0(p.high)}` : 'expected';
  $('#dWhy').textContent = (p.why_en || '—') + (p.games != null ? ` · ${p.games} games this season` : '');
  const sk = $('#dStreak') || (() => { const d = el('div', 'streak-tag'); d.id = 'dStreak'; $('#dWhy').after(d); return d; })();
  sk.className = 'streak-tag' + (p.streak ? (/likely real|real dip/.test(p.streak) ? ' real' : ' fade') : '');
  sk.textContent = p.streak ? `${p.streak} (last 3: ${f1(p.last3)} vs his usual ${f1(p.base)})` : '';
  sk.hidden = !p.streak;
  const nx = $('#dNext'); nx.replaceChildren();
  if (p.next && p.next.length) {
    nx.append(el('div', 'd-title', 'Coming rounds'));
    const row = el('div', 'hz-row'), teamEnOf = he => { const code = Object.keys(S.heToCode || {}).length ? S.heToCode[he] : null; return code || he; };
    [{ round: S.state.round.round, opp: p.opp_en, pred: p.pred }, ...p.next.map(x => ({ ...x, opp: x.opp_en || x.opp }))].forEach(x => { const c = el('div', 'hz'); c.append(el('small', null, 'Round ' + x.round), el('b', null, f1(x.pred)), el('span', null, x.opp ? 'vs ' + x.opp : '')); row.append(c); });
    nx.append(row);
  }
  const tune = $('#dTune'); tune.replaceChildren();
  [[1, 'As the model says'], [1.2, 'I believe in him'], [0.6, 'Fewer minutes'], [0, "Don't pick"]].forEach(([m, t]) => {
    const b = el('button', null, t); b.setAttribute('aria-pressed', String(p.note ? p.note === t || (m === 1 && !p.note) : m === 1));
    b.onclick = async () => { await api('/api/override', { method: 'POST', body: JSON.stringify({ id: p.id, mult: m, note: t }) }); toast('Updated: ' + t); $('#drawer').hidden = true; S.players = []; loadRec(); };
    tune.append(b);
  });
  if (p.note) tune.append(el('div', 'hint', 'Your adjustment: ' + p.note));
  renderPlanActions(p);
  $('#drawer').hidden = false; $('#dClose').focus();
  const svg = $('#dChart'); svg.replaceChildren(); if (!p.el) return;
  const g = await api('/api/form?el=' + encodeURIComponent(p.el)); if (!g.length) return;
  const W = 520, H = 150, step = (W - 20) / g.length, bw = Math.min(28, step - 4), mx = Math.max(10, ...g.map(x => x.pts));
  const ns = 'http://www.w3.org/2000/svg', mk = (t, a) => { const e = document.createElementNS(ns, t); for (const k in a) e.setAttribute(k, a[k]); return e; };
  let path = '';
  g.forEach((x, i) => {
    const cx = 14 + i * step + bw / 2, h = Math.max(1, x.pts) / mx * (H - 30);
    svg.append(mk('rect', { class: 'bar' + (x.home ? ' home' : ''), x: cx - bw / 2, y: H - h - 14, width: bw, height: h, rx: 3 }));
    const t = mk('text', { x: cx, y: H - h - 18, 'text-anchor': 'middle' }); t.textContent = x.pts; svg.append(t);
    const r = mk('text', { x: cx, y: H + 2, 'text-anchor': 'middle' }); r.textContent = x.round; svg.append(r);
    path += (i ? 'L' : 'M') + cx + ' ' + (H - 14 - x.min / 40 * (H - 30));
  });
  svg.append(mk('path', { class: 'mline', d: path }));
}
$('#dClose').onclick = () => ($('#drawer').hidden = true);
$('#drawer').onclick = e => { if (e.target.id === 'drawer') $('#drawer').hidden = true; };
document.addEventListener('keydown', e => {
  if ((e.key === 'j' || e.key === 'J') && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName) && !e.metaKey && !e.ctrlKey) { if (!waking) { waking = true; wakeUp(); } return; }
  if (e.key !== 'Escape') return;
  if (typeof stopSpeech === 'function' && stopSpeech()) return; // Esc first silences Jarvis
  $('#drawer').hidden = true;
});

/* ---------- Voice assistant (English, British voice, wake phrase) ---------- */
let voice = null;
function pickVoice() {
  const vs = speechSynthesis.getVoices();
  voice = vs.find(v => /Daniel|דניאל/.test(v.name) && v.lang.replace('_', '-') === 'en-GB') || vs.find(v => v.lang.replace('_', '-') === 'en-GB') || vs.find(v => v.lang.startsWith('en')) || null;
}
if ('speechSynthesis' in window) { speechSynthesis.onvoiceschanged = pickVoice; pickVoice(); }
let macVoice = true, curAudio = null;
function speak(text, after) {
  const say = $('#say'); say.textContent = text; say.hidden = false;
  const done = () => { $('#orb').classList.remove('speaking'); setTimeout(() => (say.hidden = true), 5000); after ? after() : resumeWake(); };
  pauseWake(); if ('speechSynthesis' in window) speechSynthesis.cancel(); if (curAudio) { curAudio.pause(); curAudio = null; }
  if (macVoice) {
    const a = new Audio('/api/speak?text=' + encodeURIComponent(text)); curAudio = a;
    a.onplay = () => $('#orb').classList.add('speaking'); a.onended = done;
    a.onerror = () => { macVoice = false; speakBrowser(text, done); };
    a.play().catch(() => { macVoice = false; speakBrowser(text, done); });
    return;
  }
  speakBrowser(text, done);
}
function stopSpeech() {
  const talking = (curAudio && !curAudio.paused) || ('speechSynthesis' in window && (speechSynthesis.speaking || speechSynthesis.pending)) || $('#orb').classList.contains('speaking') || $('#orb').classList.contains('listening');
  if (!talking) return false;
  if (curAudio) { curAudio.onended = null; curAudio.pause(); curAudio = null; }
  if ('speechSynthesis' in window) speechSynthesis.cancel();
  if (window.introOn) { window.introOn = false; try { fetch('/api/intro_stop'); } catch (_) {} }
  $('#orb').classList.remove('speaking', 'listening'); $('#say').hidden = true;
  if (typeof resumeWake === 'function') resumeWake();
  return true;
}
function speakBrowser(text, done) {
  if (!('speechSynthesis' in window)) { done(); return; }
  const parts = text.match(/[^.!?]+[.!?]*/g) || [text];
  parts.forEach((part, i) => {
    const u = new SpeechSynthesisUtterance(part.trim()); u.lang = 'en-GB'; if (voice) u.voice = voice; u.rate = 0.88; u.pitch = 0.78;
    if (i === 0) u.onstart = () => $('#orb').classList.add('speaking');
    if (i === parts.length - 1) u.onend = done;
    speechSynthesis.speak(u);
  });
}
const title = s => s.split(' ').map(w => w.length <= 2 ? w.toUpperCase() : w.toLowerCase().replace(/(^|-)\S/g, m => m.toUpperCase())).join(' ');
function en(p) {
  if (!p) return '';
  if (p.name_en) return (p.pos === 'Coach' || p.role === 'מאמן') ? `${p.name_en}, the ${p.team_en} coach` : p.name_en;
  if (p.el) { const [last, first] = p.el.split(',').map(x => title(x.trim())); return first ? `${first} ${last}` : last; }
  return p.pos === 'Coach' || p.role === 'מאמן' ? `the ${p.team_en} coach` : p.name;
}
function partOfDay() { const h = new Date().getHours(); return h < 5 ? 'Good evening' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening'; }
function timeLeftWords() {
  const ms = new Date(S.state.round.deadline_utc) - new Date(); if (ms <= 0) return 'The transfer window has already closed';
  const d = Math.floor(ms / 864e5), h = Math.floor(ms % 864e5 / 36e5);
  return `The transfer window closes in ${d ? d + (d === 1 ? ' day and ' : ' days and ') : ''}${h} hour${h === 1 ? '' : 's'}`;
}
const list = a => a.length < 2 ? a.join('') : a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1];
function briefing() {
  const r = S.rec; if (!r) return 'I have not calculated a recommendation yet, sir.';
  const cap = r.lineup.find(p => p.role === 'קפטן'), ins = r.lineup.filter(p => p.new && p.role !== 'מאמן').map(en), outs = r.out.filter(p => p.pos !== 'Coach').map(en);
  const coach = r.lineup.find(p => p.role === 'מאמן');
  let t = `${partOfDay()}, sir. Round ${S.state.round.round}. ${timeLeftWords()}. For ${S.team.replace('TP', 'T P ')}: `;
  t += ins.length ? `I recommend moving out ${list(outs)}, and bringing in ${list(ins)}. ` : 'no player transfers are needed. ';
  t += `Captain: ${en(cap)}. Coach: ${coach.new ? 'switch to ' : ''}${en(coach)}${coach.new ? `, at ${coach.price} million` : ''}. Expected points rise from ${Math.round(r.now)} to ${Math.round(r.rec)}.`;
  const warn = r.lineup.filter(p => p.injury === 'OUT' || p.injury === 'GTD').map(en);
  if (warn.length) t += ` Note: ${list(warn)} ${warn.length > 1 ? 'are' : 'is'} on the injury report.`;
  return t + ' The decision, as always, is yours, sir.';
}

/* Original synthesized "systems online" swell (Web Audio, no external music). */
let AC = null;
function audio() { if (!AC) { const C = window.AudioContext || window.webkitAudioContext; if (C) AC = new C(); } if (AC && AC.state === 'suspended') AC.resume(); return AC; }
async function playOwnIntro() {
  try { // 1) your song in the Music app (Apple Music works) – the server asks Music to play it
    const m = await api('/api/intro');
    if (m && m.ok) { window.introOn = true; $('#orb').classList.add('speaking'); await new Promise(res => setTimeout(res, m.seconds * 1000 + 900)); const cut = !window.introOn; window.introOn = false; $('#orb').classList.remove('speaking'); return cut ? 'stopped' : true; }
  } catch (_) {}
  try { // 2) or a file you own at ui/intro.mp3
    const r = await fetch('/intro.mp3', { method: 'HEAD' }); if (!r.ok) return false;
    const a = new Audio('/intro.mp3'); a.volume = 0.9; await a.play(); $('#orb').classList.add('speaking');
    await new Promise(res => { const stop = () => { const f = setInterval(() => { a.volume = Math.max(0, a.volume - 0.08); if (a.volume <= 0.02) { clearInterval(f); a.pause(); res(); } }, 80); }; setTimeout(stop, 7000); a.onended = res; });
    $('#orb').classList.remove('speaking'); return true;
  } catch (_) { return false; }
}
function playIntro() {
  const ac = audio(); if (!ac) return Promise.resolve();
  const t0 = ac.currentTime + 0.05, out = ac.createGain(); out.gain.value = 0.0; out.connect(ac.destination);
  out.gain.linearRampToValueAtTime(0.22, t0 + 1.2); out.gain.linearRampToValueAtTime(0.0, t0 + 4.2);
  const lp = ac.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.setValueAtTime(400, t0); lp.frequency.exponentialRampToValueAtTime(5000, t0 + 2.4); lp.connect(out);
  [[146.83, 0], [220, 0.15], [293.66, 0.3], [369.99, 0.45], [440, 0.6]].forEach(([f, d]) => {
    ['sawtooth', 'triangle'].forEach((type, i) => { const o = ac.createOscillator(); o.type = type; o.frequency.value = f * (i ? 2 : 1); o.detune.value = i ? 6 : -6;
      const g = ac.createGain(); g.gain.value = i ? 0.05 : 0.08; o.connect(g); g.connect(lp); o.start(t0 + d); o.stop(t0 + 4.4); });
  });
  [0, 0.12, 0.24].forEach((d, i) => { const o = ac.createOscillator(); o.type = 'sine'; o.frequency.value = [1760, 2349, 2960][i]; const g = ac.createGain();
    g.gain.setValueAtTime(0, t0 + 2.2 + d); g.gain.linearRampToValueAtTime(0.08, t0 + 2.22 + d); g.gain.exponentialRampToValueAtTime(0.001, t0 + 3.2 + d);
    o.connect(g); g.connect(ac.destination); o.start(t0 + 2.2 + d); o.stop(t0 + 3.4 + d); });
  $('#orb').classList.add('speaking');
  return new Promise(res => setTimeout(() => { $('#orb').classList.remove('speaking'); res(); }, 3300));
}

/* Wake phrase: "Wake up Jarvis, daddy's home" (any phrase with "Jarvis" works) */
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
let wake = null, wakeOn = false, wakePaused = false, waking = false;
function hint(t) { const h = $('#wakeHint'); h.textContent = t; h.hidden = false; }
const WAKE_RE = /\b(jarvis|jervis|jarvus|jarviss)\b/;  // only the name – no more look-alike words
const IS_SAFARI = /^((?!chrome|android|crios).)*safari/i.test(navigator.userAgent);
let wakeFails = 0;
function startWake() {
  if (IS_SAFARI) { hint('Voice wake works in the Chrome window (Dock icon). In Safari, click the orb to talk.'); return; }
  if (!SR) { hint('Voice wake is not supported in this browser – open Court Vision in Chrome'); return; }
  if (wakeOn) return; wakeOn = true;
  wake = new SR(); wake.lang = 'en-US'; wake.continuous = true; wake.interimResults = true;
  wake.onstart = () => quietHint();
  wake.onaudiostart = () => { wakeFails = 0; };
  wake.onresult = e => {
    const t = Array.from(e.results).slice(e.resultIndex).map(r => r[0].transcript).join(' ').toLowerCase();
    wakeFails = 0;  // it hears fine – nothing is shown or kept, it only waits for the name
    if (!waking && WAKE_RE.test(t)) { waking = true; wakeUp(); }
  };
  wake.onend = () => { if (wakeOn && !wakePaused && wakeFails < 8) setTimeout(() => { try { wake.start(); } catch (_) {} }, 300 + wakeFails * 400); };
  wake.onerror = e => {
    wakeFails++;
    if (e.error === 'not-allowed' || e.error === 'service-not-allowed') { wakeOn = false; hint('Microphone is blocked – allow it for localhost in the browser, then reload'); }
    else if (e.error === 'audio-capture') hint('No microphone found');
    else if (e.error === 'network') hint('Speech service unreachable (needs internet)');
  };
  try { wake.start(); } catch (_) {}
}
function pauseWake() { if (wake && wakeOn) { wakePaused = true; try { wake.abort(); } catch (_) {} } }
function resumeWake() { waking = false; if (wake && wakeOn && wakePaused) { wakePaused = false; try { wake.start(); } catch (_) {} quietHint(); } }
function quietHint() { const h = $('#wakeHint'); h.textContent = '● Say “Jarvis” · or press J'; h.classList.add('quiet'); h.hidden = false; }
async function wakeUp() {
  // "Jarvis" → a short answer and he listens for one command (the intro song plays only when the app opens)
  pauseWake(); $('#boot').hidden = true; audio();
  speak(['Yes, sir?', 'At your service, sir.', 'Sir?', 'Listening, sir.'][Math.floor(Math.random() * 4)], listenCommand);
}
function listenCommand() {
  if (!SR) { speak(briefing()); return; }
  const rec = new SR(); rec.lang = 'en-US'; rec.interimResults = false;
  $('#orb').classList.add('listening'); $('#say').textContent = 'Listening…'; $('#say').hidden = false;
  let got = false;
  rec.onresult = e => { got = true; handleCommand(e.results[0][0].transcript); };
  rec.onerror = () => {};
  rec.onend = () => { $('#orb').classList.remove('listening'); if (!got) { $('#say').hidden = true; resumeWake(); } };
  rec.start();
}
$('#orb').onclick = () => { audio(); pauseWake(); listenCommand(); };
$('#boot').onclick = async () => { $('#boot').hidden = true; audio(); const intro = await playOwnIntro(); if (intro === 'stopped') return; startWake(); speak(briefing()); };

async function handleCommand(raw) {
  const t = raw.toLowerCase(); $('#say').textContent = '“' + raw + '”';
  if (/\b(8|eight)\b|tp ?8/.test(t)) { S.team = 'TP8'; return switchTeamVoice(); }
  if (/23|twenty[- ]three/.test(t)) { S.team = 'TP23'; return switchTeamVoice(); }
  if (/injur/.test(t)) {
    const d = await api('/api/injuries'); const m = d.rows.filter(r => r.mine.length && ['OUT', 'GTD', 'RETURN'].includes(r.status));
    const nm = s => { const [l, f] = s.split(',').map(x => title(x.trim())); return f ? f + ' ' + l : l; };
    return speak(m.length ? 'On the injury report: ' + m.map(r => `${nm(r.player)}, ${{ OUT: 'out', GTD: 'questionable', RETURN: 'returning' }[r.status]}`).join('. ') + '.' : 'Your squad is in one piece, sir. None of your players are on the injury report.');
  }
  if (/bonus/.test(t)) { const d = await api('/api/bonus'); const b = [...d].sort((a, c) => c.stack_gain - a.stack_gain)[0]; return speak(`The best round to stack the triple captain and double captain bonuses is round ${b.round}.`); }
  if (/captain/.test(t)) { const c = S.rec.lineup.find(p => p.role === 'קפטן'); return speak(`I recommend ${en(c)} as captain, sir, with about ${Math.round(c.pred)} expected points, against ${c.opp_en || 'his opponent'}${c.home ? ' at home' : ' on the road'}.`); }
  if (/transfer|change|move/.test(t)) { const r = S.rec; const ins = r.lineup.filter(p => p.new).map(en), outs = r.out.map(en); return speak(ins.length ? `Out: ${list(outs)}. In: ${list(ins)}.` : 'I would leave the squad as it is this round, sir.'); }
  if (/thank|that'?s all|goodbye|bye/.test(t)) return speak(['Very good, sir.', 'Always a pleasure, sir.', 'I shall keep an eye on the injury report, sir.'][Math.floor(Math.random() * 3)]);
  speak(briefing());
}
async function switchTeamVoice() { localStorage.setItem('cv-team', S.team); markTeam(); await loadRec(); speak(briefing()); }

/* ---------- start ---------- */
(async () => { await loadState(); setStep(1); await loadRec(); loadPlayers(); startWake(); })();

/* one tap: the highest predicted score possible with the 9-transfer bonus (still within 100M, 2 per club, positions) */
$('#max9').onclick = () => {
  const set = (id, v) => { const e = $('#' + id); e.value = v; e.dispatchEvent(new Event('input')); };
  set('tr', 9); set('chase', 0); set('coach', $('#coach').max);
  [['smart', true], ['horizon', false], ['avoid', false], ['rivals', false]].forEach(([id, v]) => { const e = $('#' + id); if (e.checked !== v) { e.checked = v; e.dispatchEvent(new Event('change')); } });
  S.goal = 'points'; $$('.goal button').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.goal === 'points')));
  toast(S.team === 'TP23' ? 'Max-points setup. Note: TP23 has already used its 9-transfer bonus' : 'Max points: 9-transfer bonus only');
  queueRec();
};

/* Ghost of #1: the national leader's likely lineup vs yours, swing players, live score (refreshes every minute while games are on) */
let ghostTimer = null;
async function renderGhost() {
  const box = $('#page-ghost'); clearTimeout(ghostTimer);
  if (!box.children.length) box.append(el('p', 'muted', 'Loading the ghost…'));
  const g = await api('/api/ghost?team=' + S.team); box.replaceChildren();
  const live = g.me.games_done > 0 || g.me.rows.some(r => r.status === 'live');
  const head = el('div', 'gh-head');
  const side = (lbl, x, cls) => { const c = el('div', 'gh-side ' + cls); c.append(el('span', 'gh-lbl', lbl), el('b', null, f1(live ? x.live : x.exp)), el('small', null, live ? `projected ${f1(x.proj)}` : `expected · captain ${x.captain}`)); return c; };
  const gap = live ? g.gap_proj : g.gap_exp;
  const mid = el('div', 'gh-gap ' + (gap >= 0 ? 'up' : 'down')); mid.append(el('b', null, (gap >= 0 ? '+' : '−') + f1(Math.abs(gap))), el('small', null, live ? 'projected gap' : 'expected gap'));
  head.append(side(S.team, g.me, 'me'), mid, side('Ghost #1', g.ghost, 'ghost'));
  const sf = g.safety; if (sf) { const s = el('div', 'gh-safe');
    s.append(el('div', null, `Top-100 pace: ~${r0(sf.top100_pace)} a round`), el('div', null, live ? `You need ${r0(sf.need_more_vs_pace)} more to keep pace · ${r0(sf.need_more_vs_ghost)} more to beat the ghost` : `To gain on #1, beat the ghost's ${r0(sf.beat_ghost)}`),
      el('div', null, `Players still to play: you ${sf.you_left} · ghost ${sf.ghost_left}`)); box.append(s); }
  box.append(el('p', 'muted', `Round ${g.round} · the national leader (${g.leader_total.toLocaleString()} pts after round ${g.snapshot_after}) with his 3 most likely transfers: ${g.ghost.likely_buys.join(', ') || 'none'}. ${live ? `Live: ${g.me.games_done} of ${g.me.games} games final.` : 'Live scores start with the first tip-off.'}`), head);
  const sw = el('div', 'gh-swing');
  const col = (title, list, cls) => { const c = el('div', 'gh-col ' + cls); c.append(el('h4', null, title)); const ul = el('ul'); list.forEach(x => ul.append(el('li', null, `${x.name} · ${x.weight > 0 ? '+' : ''}${x.weight}× · ${f1(Math.abs(x.exp))} pts`))); if (!list.length) ul.append(el('li', 'muted', '—')); c.append(ul); return c; };
  sw.append(col('Root for (only you have them)', g.swing.filter(x => x.side === 'yours'), 'yours'), col('Fear (only the ghost has them)', g.swing.filter(x => x.side === 'his'), 'his'));
  box.append(sw);
  const tbl = (title, x) => { const c = el('div', 'gh-tbl'); c.append(el('h4', null, title)); x.rows.forEach(r => { const row = el('div', 'gh-row ' + r.status.replace(' ', '-')); row.append(el('span', 'gh-role', r.role), el('span', 'gh-nm', r.name), el('span', 'gh-v', live ? `${f1(r.now)} → ${f1(r.proj)}` : f1(r.pred))); c.append(row); }); return c; };
  const two = el('div', 'gh-two'); two.append(tbl(S.team + ' (best arrangement of your saved squad)', g.me), tbl('Ghost #1', g.ghost)); box.append(two);
  const say = el('button', 'btn small', 'Jarvis, the ghost report'); say.onclick = () => speak(`${S.team} ${live ? 'is projected at' : 'expects'} ${Math.round(live ? g.me.proj : g.me.exp)}. The ghost of number one ${live ? 'is projected at' : 'expects'} ${Math.round(live ? g.ghost.proj : g.ghost.exp)}. ${gap >= 0 ? 'We gain' : 'We lose'} ${Math.abs(Math.round(gap))} points on him${live ? ' if things hold' : ''}, sir.`);
  box.append(say);
  if (live && g.me.games_done < g.me.games && !$('#page-ghost').hidden) ghostTimer = setTimeout(renderGhost, 60000);
}

/* Home: after "I made the changes" the round is set – show your lineup, no more suggestions */
function hideHome() { $('#homeDone').hidden = true; $('#stepper').hidden = !$('#page').hidden; if ($('#page').hidden) [1, 2, 3].forEach(i => ($('#step' + i).hidden = i !== S.step)); }
function showHome(m) {
  S.homeData = m; const box = $('#homeDone'); box.replaceChildren();
  closePageQuiet(); [1, 2, 3].forEach(i => ($('#step' + i).hidden = true)); $('#stepper').hidden = true; box.hidden = false;
  const hb = $('.menu [data-home]'); if (hb) hb.setAttribute('aria-current', 'page');
  const by = r => m.lineup.filter(p => p.role === r), cap = by(ROLE.cap)[0], vice = m.lineup.find(p => p.id === m.vice);
  const head = el('div', 'home-head');
  const t = el('div'); t.append(el('div', 'eyebrow', `Round ${m.round} · ${S.team} · set ✓`), el('div', 'big-score'));
  t.lastChild.append(el('b', null, r0(m.exp)), el('span', null, 'expected points'));
  t.append(el('div', 'sub', `Saved ${String(m.saved).replace('T', ' ')} · transfers done for this round${m.roles_saved ? '' : ' · captain shown is the best one for these 9'}`));
  const dl = el('div', 'deadline-card'); dl.append(el('span', null, 'Deadline (games start 30 min later)'), el('b', null, deadlineText()), el('em', null, 'Track it live on Ghost #1'));
  head.append(t, dl); box.append(head);
  const card = (p, lbl, mult) => { const c = el('button', 'h-card' + (lbl === 'Captain' ? ' cap' : '')); c.onclick = () => openPlayer(p);
    c.append(el('span', 'h-lbl', lbl + (p.id === m.vice ? ' · vice' : '')), el('b', null, nm(p)), el('small', null, `${POS_EN[p.pos] || 'Coach'} · ${p.team_en}${p.opp_en ? ' · vs ' + p.opp_en : ''}`), el('span', 'h-pts', f1(p.pred * mult))); return c; };
  box.append(courtView(m.lineup, m.vice));
  const act = el('div', 'actions');
  const gh = el('button', 'btn primary', 'Ghost #1 · live'); gh.onclick = () => openPage('ghost');
  const ch = el('button', 'btn small ghost-link', 'I still need to change something'); ch.onclick = () => { S.unlock[S.team] = true; hideHome(); setStep(1); loadRec(); };
  act.append(gh, ch); box.append(act);
}
function closePageQuiet() { $('#page').hidden = true; $$('.menu button').forEach(b => b.removeAttribute('aria-current')); }
function goHome() { closePageQuiet(); const hb = $('.menu [data-home]'); if (hb) hb.setAttribute('aria-current', 'page'); if (S.homeData && !S.unlock[S.team] && S.homeData.done) showHome(S.homeData); else { $('#stepper').hidden = false; setStep(1); } loadRec(); }
$$('.menu [data-home]').forEach(b => (b.onclick = goHome));
$('.brand').style.cursor = 'pointer'; $('.brand').onclick = goHome;

/* the court, read-only: the five in formation, captain/vice badges, coach on the sideline, bench below */
function courtView(L, viceId) {
  const wrap = el('div', 'home-court');
  const frame = el('div', 'court-frame'); const svg = $('#step2 svg.court').cloneNode(true); svg.setAttribute('aria-label', 'Your lineup on the court');
  const mags = el('div', 'magnets'); frame.append(svg, mags);
  const st = L.filter(p => p.role === ROLE.cap || p.role === ROLE.start), spots = formationSpots(st), cnt = k => st.filter(p => p.pos === k).length;
  frame.append(el('span', 'formation', `${cnt('G')}G · ${cnt('F')}F · ${cnt('C')}C`));
  st.forEach(p => {
    const [x, y] = spots.get(p) || [250, 240];
    const b = el('button', 'mag'); b.style.left = (x / 500 * 100) + '%'; b.style.top = (y / 470 * 100) + '%';
    const disc = el('span', 'mag-disc'); disc.append(el('span', 'mag-pts', f1(p.pred * (p.role === ROLE.cap ? 2 : 1))), el('span', 'mag-pos', p.pos));
    if (p.role === ROLE.cap) disc.append(el('span', 'mag-cap', 'C')); if (p.id === viceId) disc.append(el('span', 'mag-cap vice', 'V'));
    if (p.injury === 'OUT' || p.injury === 'GTD') disc.append(el('span', 'mag-flag', '!'));
    b.append(disc, el('span', 'mag-name', nm(p)), el('span', 'mag-meta', p.opp_en ? 'vs ' + p.opp_en : ''));
    b.onclick = () => openPlayer(p); mags.append(b);
  });
  const co = L.find(p => p.role === ROLE.coach);
  if (co) { const b = el('button', 'mag coach'); const disc = el('span', 'mag-disc'); disc.append(el('span', 'mag-pts', f1(co.pred)), el('span', 'mag-pos', 'HC'));
    b.append(disc, el('span', 'mag-name', nm(co)), el('span', 'mag-meta', `Coach${co.opp_en ? ' · vs ' + co.opp_en : ''}`)); b.onclick = () => openPlayer(co); mags.append(b); }
  const bench = el('div', 'bench'); bench.append(el('div', 'bench-title')); bench.firstChild.append('Bench ', el('span', null, 'counts 50%'));
  const row = el('div', 'bench-row');
  L.filter(p => p.role === ROLE.bench).sort((a, b) => 'GFC'.indexOf(a.pos) - 'GFC'.indexOf(b.pos)).forEach(p => {
    const s = el('button', 'seat'); s.onclick = () => openPlayer(p); const t = el('span'); t.style.minWidth = '0';
    t.append(el('div', 'seat-name', nm(p)), el('div', 'seat-meta', `${POS_EN[p.pos]}${p.opp_en ? ' · vs ' + p.opp_en : ''}`)); s.append(el('span', 'seat-pts', f1(p.pred)), t); row.append(s); });
  bench.append(row); wrap.append(frame, bench); return wrap;
}
