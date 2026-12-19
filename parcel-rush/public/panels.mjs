const titles = { help: 'Field guide', profile: 'Operator profile', settings: 'Settings', orders: 'Order desk', leaderboard: 'Leaderboards', upgrades: 'Equipment upgrades', warehouse: 'Warehouse', employees: 'Crew management', missions: 'Missions & achievements', admin: 'Dispatch administration' };
const orderStatuses = ['Received at Warehouse', 'Scanned', 'Sorted', 'Loaded', 'Out for Delivery', 'Delivered', 'Failed Delivery', 'Customer Complaint', 'Returned', 'Damaged', 'Inspection', 'Cancelled'];
const transitions = { Sorted: [['load', 'Load'], ['cancel', 'Cancel order']], Loaded: [['dispatch', 'Dispatch'], ['cancel', 'Cancel order']], 'Out for Delivery': [['deliver', 'Mark delivered'], ['fail', 'Report failed delivery']], Inspection: [['cancel', 'Cancel order']] };
const date = value => value == null ? '—' : new Date(value).toLocaleString('en-PH', { dateStyle: 'medium', timeStyle: 'short' });
const labelCase = str => str[0].toUpperCase() + str.slice(1);

export function makePanels({ getState, request, element: el, money, number, names }) {
  const dialog = document.getElementById('drawer');
  const title = document.getElementById('drawer-title');
  const content = document.getElementById('drawer-content');
  const notice = document.getElementById('drawer-error');
  let current, epoch = 0, working = false;
  let orderFilters = { q: '', status: '', sort: 'newest', page: 1 };
  let leaderboardFilters = { mode: 'career', period: 'all', metric: 'score' };
  let profileTab = 'register';
  function showError(text) { notice.hidden = !text; notice.textContent = text || ''; }
  function btn(text, action, { primary = false, disabled = false, id } = {}) {
    const button = el('button', text, `button ${primary ? 'primary' : 'secondary'}`);
    button.type = action ? 'button' : 'submit';
    button.disabled = disabled;
    if (id) button.id = id;
    if (action) button.addEventListener('click', action);
    return button;
  }
  function wrap(label, control) {
    const node = el('label', label, control.type === 'checkbox' ? 'inline' : undefined);
    node.append(control);
    return node;
  }
  function field(label, name, config = {}) {
    const input = el('input');
    Object.assign(input, { name }, config);
    return wrap(label, input);
  }
  function select(label, name, options, value) {
    const control = el('select');
    control.name = name;
    for (const row of options) {
      const [val, text] = Array.isArray(row) ? row : [row, row];
      control.add(new Option(text, val));
    }
    if (value != null) control.value = value;
    return wrap(label, control);
  }
  function form(fields, text, submit, id, className = 'panel-form', disabled = false) {
    const node = el('form', null, className);
    if (id) node.id = id;
    node.append(...fields, btn(text, null, { primary: true, disabled }));
    node.addEventListener('submit', event => {
      event.preventDefault();
      void submit(Object.fromEntries(new FormData(node)), node);
    });
    return node;
  }
  function list(cards) {
    const grid = el('div', null, 'panel-grid');
    grid.append(...cards);
    return grid;
  }
  function card(name, description, ...items) {
    const box = el('article', null, 'panel-card');
    box.append(el('h3', name));
    if (description) box.append(el('p', description));
    box.append(...items);
    return box;
  }
  function group(name) { content.append(el('h3', name)); }
  async function mutate(path, data, after) {
    if (working) return;
    working = true;
    const token = epoch;
    content.setAttribute('aria-busy', 'true');
    showError();
    try {
      const result = await request(path, data);
      if (!dialog.open || token !== epoch) return;
      if (result.recoveryCode) return showRecovery(result.recoveryCode);
      if (after) await after(result);
      else refresh();
    } catch (err) { if (dialog.open && token === epoch) showError(err.message); }
    finally {
      working = false;
      content.removeAttribute('aria-busy');
    }
  }
  async function query(path, target, draw) {
    const token = epoch;
    target.setAttribute('aria-busy', 'true');
    try {
      const result = await request(path);
      if (!dialog.open || token !== epoch || !target.isConnected) return;
      target.replaceChildren();
      draw(result);
    } catch (err) { if (dialog.open && token === epoch && target.isConnected) { target.replaceChildren(); showError(err.message); } }
    finally { target.removeAttribute('aria-busy'); }
  }
  function showRecovery(code) {
    title.textContent = 'Save your recovery code';
    const secret = el('p', code, 'recovery-code');
    secret.id = 'recovery-code';
    content.replaceChildren(el('p', 'Copy this code to an offline location now. It is only shown once. Recovering your account generates a new code and invalidates the old one.'), secret,
      btn('I saved my code', refresh, { primary: true }));
    content.querySelector('button').focus();
  }
  function profile() {
    const p = getState().profile;
    content.append(form([
      field('Display name', 'name', { required: true, minLength: 2, maxLength: 30, value: p.name, autocomplete: 'nickname' }),
      field('Avatar (up to 8 characters)', 'avatar', { maxLength: 16, value: p.avatar, required: true }),
    ], 'Save profile', data => mutate('profile', data), 'profile-form'));
    group(p.registered ? 'Account' : 'Save your progress');
    content.append(el('p', p.registered ? 'You are signed in. Your progress is stored with this account.' : 'Register to keep this guest operator’s progress and appear on the leaderboards.'));
    if (p.registered) content.append(btn('Sign out', () => { if (window.confirm('Sign out and return to a new guest operator?')) void mutate('logout', {}); }));
    else {
      const picker = el('div', null, 'action-row');
      for (const [key, text] of [['register', 'Create account'], ['login', 'Sign in'], ['recover', 'Recover account']]) {
        const button = btn(text, () => { profileTab = key; refresh(); }, { primary: profileTab === key });
        button.dataset.account = key;
        button.setAttribute('aria-pressed', String(profileTab === key));
        picker.append(button);
      }
      const controls = [field('Username', 'username', { required: true, minLength: 3, maxLength: 24, pattern: '[a-zA-Z0-9_\\-]{3,24}', autocomplete: 'username' })];
      if (profileTab === 'register') controls.push(field('Email', 'email', { required: true, type: 'email', maxLength: 150, autocomplete: 'email' }));
      if (profileTab === 'recover') controls.push(field('Recovery code', 'code', { required: true, maxLength: 32, minLength: 32, autocomplete: 'off' }));
      controls.push(field(profileTab === 'recover' ? 'New password' : 'Password', 'password', { required: true, type: 'password', minLength: 10, maxLength: 160, autocomplete: profileTab === 'login' ? 'current-password' : 'new-password' }));
      const endpoint = profileTab;
      content.append(picker, form(controls, { register: 'Register', login: 'Sign in', recover: 'Reset password' }[endpoint], data => mutate(endpoint, data), `${endpoint}-form`));
    }
    group('Operator statistics');
    const stats = el('dl', null, 'result-grid');
    for (const [name, val] of [['Career level', p.level], ['Experience', p.xp], ['Shifts', p.stats?.shifts], ['Sorted parcels', p.stats?.sorted], ['Best combo', p.stats?.combo]]) stats.append(el('dt', name), el('dd', number(val)));
    content.append(stats);
  }
  function settings() {
    const s = getState().profile.settings;
    content.append(form([
      ...['music', 'sfx', 'ambient'].map(key => {
        const node = field({ music: 'Music', sfx: 'Sound effects', ambient: 'Warehouse ambience' }[key], key, { type: 'range', min: 0, max: 100, step: 1, value: s[key] });
        const output = el('output', `${s[key]}%`);
        const input = node.querySelector('input');
        input.addEventListener('input', () => { output.value = `${input.value}%`; });
        node.append(output);
        return node;
      }),
      field('Mute all sound', 'muted', { type: 'checkbox', checked: s.muted }),
      field('Reduce motion', 'reducedMotion', { type: 'checkbox', checked: s.reducedMotion }),
    ], 'Save settings', raw => mutate('profile', { settings: { music: Number(raw.music), sfx: Number(raw.sfx), ambient: Number(raw.ambient), muted: raw.muted === 'on', reducedMotion: raw.reducedMotion === 'on' } }), 'settings-form'));
  }
  function upgrades() {
    const { catalog, profile: p } = getState();
    content.append(el('p', `Available balance: ${money(p.money)}`), list(catalog.upgrades.map(u => {
      const level = p.upgrades[u.id] || 0;
      const price = u.base * (level + 1);
      return card(u.name, `${u.description}. ${u.benefit}.`, el('p', `Tier ${level} of ${u.max}`),
        btn(level >= u.max ? 'Max tier' : `Buy · ${money(price)}`, () => mutate('purchase', { id: u.id }), { disabled: level >= u.max || p.money < price }));
    })));
  }
  function warehouse() {
    const { catalog, profile: p } = getState();
    content.append(el('p', `Available balance: ${money(p.money)}`));
    if (Number.isFinite(p.durability)) {
      const price = Math.ceil((100 - p.durability) * 1.5);
      content.append(card('Equipment condition', `${p.durability}% durability`, btn(price ? `Service · ${money(price)}` : 'Fully serviced', () => mutate('warehouse', { action: 'maintain' }), { disabled: !price || price > p.money })));
    }
    content.append(list(catalog.warehouses.map((w, tier) => card(w.name, `${w.capacity} crew capacity · ${money(w.cost)} base shift maintenance`,
      btn(tier === p.warehouse ? 'Current warehouse' : tier < p.warehouse ? 'Unlocked' : `Expand · ${money(w.price)}`, () => mutate('warehouse', { tier }), { disabled: tier !== p.warehouse + 1 || p.money < w.price })) )));
  }
  function employees() {
    const { catalog, profile: p, employees: crew, shift } = getState();
    const locked = ['playing', 'paused'].includes(shift?.state);
    const capacity = catalog.warehouses[p.warehouse]?.capacity;
    const options = catalog.roles.map(r => [r.name, `${r.name} · ${money(r.salary)}/shift`]);
    content.append(el('p', `${crew.length} of ${capacity} positions filled · Balance: ${money(p.money)}.${locked ? ' Crew can be changed between shifts only.' : ''}`));
    group('Hire crew');
    const hiring = form([select('Position', 'role', options)], 'Hire', data => mutate('employee', { action: 'hire', role: data.role }), 'hire-form');
    const description = el('p');
    const role = hiring.elements.role;
    const quote = () => {
      const r = catalog.roles.find(item => item.name === role.value);
      description.textContent = `${r.description} Hiring costs ${money(r.salary * 4)}.`;
      hiring.querySelector('button').disabled = locked || crew.length >= capacity || p.money < r.salary * 4;
    };
    role.addEventListener('change', quote);
    quote();
    content.append(hiring, description);
    group('Roster');
    if (!crew.length) return content.append(el('p', 'No crew hired yet.'));
    content.append(list(crew.map(e => {
      const action = (type, extra) => mutate('employee', { action: type, id: e.id, ...extra });
      return card(`${e.avatar || ''} ${e.name}`.trim(), `${e.role} · ${e.active ? 'On duty' : 'Off duty'} · ${money(e.salary)}/shift`,
        el('p', `Skill ${e.skill}/5 · Energy ${e.energy}/10 · Training ${e.training} · XP ${e.xp}`),
        form([select('Assignment', 'role', options, e.role), field('On duty', 'active', { type: 'checkbox', checked: e.active })], 'Assign', data => action('assign', { role: data.role, active: data.active === 'on' }), undefined, 'panel-form', locked),
        btn(`Train · ${money(25 * e.skill)}`, () => action('train'), { disabled: locked || e.skill >= 5 || p.money < 25 * e.skill }),
        btn('Promote', () => action('promote'), { disabled: locked || e.skill >= 5 || e.training < e.skill * 2 }),
        btn('Rest', () => action('rest'), { disabled: locked }),
        btn('Dismiss', () => { if (window.confirm(`Dismiss ${e.name}?`)) void action('dismiss'); }, { disabled: locked }));
    })));
  }
  function missions() {
    const { missions: active, achievements } = getState();
    function goals(rows) {
      return list(rows.map(g => {
        const progress = el('progress');
        progress.max = g.target;
        progress.value = Math.max(0, Math.min(g.progress, g.target));
        progress.setAttribute('aria-label', `${g.name} progress`);
        return card(g.name, g.description, el('p', `${number(g.progress)} / ${number(g.target)} · ${money(g.reward)} reward`), progress,
          btn(g.claimed ? 'Claimed' : 'Claim reward', () => mutate('claim', { id: g.id }), { disabled: !g.ready }));
      }));
    }
    group('Daily & weekly missions');
    content.append(goals(active));
    group('Career achievements');
    content.append(goals(achievements));
  }
  function orders() {
    content.append(el('p', 'Look up real parcels received during your shifts and move eligible orders through dispatch.'));
    const target = el('section');
    const load = () => {
      showError();
      target.replaceChildren(el('p', 'Loading orders…'));
      void query(`orders?${new URLSearchParams(orderFilters)}`, target, ({ items, total, pages, page }) => {
        target.append(el('p', `${number(total)} matching order${total === 1 ? '' : 's'}`));
        if (!items.length) target.append(el('p', 'No matching orders. Parcels appear here after arriving on your conveyor.'));
        else target.append(list(items.map(order => {
          const history = el('details');
          const timeline = el('ol', null, 'order-history');
          timeline.append(...order.history.map(e => el('li', `${e.status} · ${date(e.at)}`)));
          history.append(el('summary', 'Tracking history'), el('p', `${order.orderId} · ${order.address || order.city}`), timeline);
          const actions = (transitions[order.status] || []).map(([action, text]) => btn(text, () => {
            if (['cancel', 'fail'].includes(action) && !window.confirm(`${text} for ${order.tracking}?`)) return;
            void mutate('order', { tracking: order.tracking, action }, load);
          }, { primary: !['cancel', 'fail'].includes(action) }));
          const item = card(order.tracking, `${order.status} · ${order.customer} · ${order.category} · ${order.city} · ${date(order.created)}`, history, ...actions);
          item.dataset.tracking = order.tracking;
          return item;
        })));
        if (pages > 1) {
          const pagination = el('div', null, 'page-controls');
          pagination.append(btn('Previous', () => { orderFilters.page = page - 1; load(); }, { disabled: page <= 1 }),
            el('span', `Page ${page} of ${pages}`), btn('Next', () => { orderFilters.page = page + 1; load(); }, { disabled: page >= pages }));
          target.append(pagination);
        }
      });
    };
    content.append(form([
      field('Search tracking, customer or city', 'q', { type: 'search', maxLength: 100, value: orderFilters.q }),
      select('Status', 'status', [['', 'All statuses'], ...orderStatuses], orderFilters.status),
      select('Sort by', 'sort', [['newest', 'Newest'], ['oldest', 'Oldest'], ['status', 'Status']], orderFilters.sort),
    ], 'Search', fields => { orderFilters = { ...fields, page: 1 }; load(); }, 'orders-form', 'filters'), target);
    load();
  }
  function leaderboard() {
    const target = el('section');
    const load = () => {
      showError();
      target.replaceChildren(el('p', 'Loading rankings…'));
      void query(`leaderboard?${new URLSearchParams(leaderboardFilters)}`, target, ({ entries, personal }) => {
        if (personal != null) target.append(el('p', `Your rank: ${number(personal)}`));
        const ranking = el('ol', null, 'ranking');
        const metric = leaderboardFilters.metric;
        for (const e of entries) {
          const row = el('li');
          const value = metric === 'profit' ? money(e.value) : `${number(e.value)}${metric === 'accuracy' ? '%' : metric === 'speed' ? ' s' : ''}`;
          row.append(el('strong', `#${e.rank}`), el('span', `${e.avatar || ''} ${e.name}`.trim()), el('strong', value));
          ranking.append(row);
        }
        target.append(entries.length ? ranking : el('p', 'No ranked shifts match these filters. Registered operators can rank by completing a scored shift.'));
      });
    };
    content.append(form([
      select('Mode', 'mode', ['career', 'endless', 'time', 'challenge'].map(mode => [mode, names[mode]]), leaderboardFilters.mode),
      select('Period', 'period', [['day', 'Today'], ['week', 'This week'], ['month', 'This month'], ['all', 'All time']], leaderboardFilters.period),
      select('Metric', 'metric', ['score', 'accuracy', 'sorted', 'speed', 'combo', 'profit', 'level'].map(m => [m, labelCase(m)]), leaderboardFilters.metric),
    ], 'Show rankings', data => { leaderboardFilters = data; load(); }, 'leaderboard-form', 'filters'), target);
    load();
  }
  function admin() {
    content.append(el('p', 'Loading administration…'));
    const update = (data) => mutate('admin', data, async () => { await request('state'); refresh(); });
    void query('admin', content, data => {
      content.append(el('p', `${data.stats.players} registered operators · ${data.stats.shifts} settled shifts · ${data.stats.orders} orders`));
      group('Floor announcement');
      content.append(form([field('Message (leave blank to clear)', 'text', { value: data.announcement, maxLength: 500 })], 'Publish', fields => update({ action: 'announce', text: fields.text }), 'announce-form'));
      function editor(items, title, formId, button, options, controls, onSave) {
        if (!items?.length) return;
        group(title);
        const box = el('section', null, 'panel-card');
        const picker = select(title, 'selection', items.map(item => [String(item.id ?? item.level), options(item)]));
        const dropdown = picker.querySelector('select');
        function draw() {
          const item = items.find(row => String(row.id ?? row.level) === dropdown.value);
          box.replaceChildren(picker, form(controls(item), button, fields => onSave(item, fields), formId, 'filters'));
        }
        dropdown.addEventListener('change', draw);
        draw();
        content.append(box);
      }
      const numeric = (label, key, value, min, max) => field(label, key, { type: 'number', value, min, max, required: true });
      editor(data.levels, 'Career levels', 'admin-level-form', 'Save level', l => `${l.level} · ${l.objective}`, l => [
        field('Objective', 'objective', { value: l.objective, minLength: 2, maxLength: 80, required: true }),
        numeric('Quota', 'quota', l.quota, 1, 150), numeric('Minimum accuracy (%)', 'accuracy', l.accuracy, 50, 100),
        numeric('Shift duration (ms)', 'duration', l.duration, 30000, 300000), numeric('Arrival interval (ms)', 'interval', l.interval, 900, 6000),
        numeric('Reward (₱)', 'money', l.money, 0, 10000), numeric('Reward (XP)', 'xp', l.xp, 0, 5000),
      ], (l, fields) => {
        const { objective, ...numbers } = fields;
        void update({ action: 'level', id: l.level, objective, ...Object.fromEntries(Object.entries(numbers).map(([key, value]) => [key, Number(value)])) });
      });
      editor(data.goals, 'Missions and achievements', 'admin-goal-form', 'Save goal', g => `${g.name} · ${g.period === 'all' ? 'Achievement' : g.period}`, g => [
        field('Name', 'name', { value: g.name, minLength: 2, maxLength: 80, required: true }),
        field('Description', 'description', { value: g.description, minLength: 2, maxLength: 200, required: true }),
        numeric('Target', 'target', g.target, 1, 10000000), numeric('Reward (₱)', 'reward', g.reward, 1, 10000),
      ], (g, f) => update({ action: 'goal', id: g.id, ...f, target: Number(f.target), reward: Number(f.reward) }));
      if (data.events?.length) {
        group('Shift events');
        content.append(form([select('Event override for new shifts', 'name', [['', 'Automatic calendar and random events'], ...data.events.map(e => [e, e])], data.event)],
          'Save event', f => update({ action: 'event', name: f.name }), 'admin-event-form'));
      }
      group('Player access');
      if (!data.players.length) content.append(el('p', 'No registered operators.'));
      else content.append(list(data.players.map(p => card(p.name, p.active ? 'Active' : 'Suspended', btn(p.active ? 'Suspend' : 'Restore', () => {
        const action = p.active ? 'suspend' : 'restore';
        if (window.confirm(`${labelCase(action)} ${p.name}?`)) void update({ action, id: p.id });
      })))));
      if (data.upgrades?.length) {
        group('Upgrade pricing');
        content.append(list(data.upgrades.map(u => card(u.name, `Base price: ${money(u.base)}`, form([field('New base price', 'price', { type: 'number', min: 1, max: 100000, value: u.base, required: true })], 'Update price', f => update({ action: 'price', id: u.id, price: Number(f.price) }))))));
      }
      if (data.rankings?.length) {
        group('Ranking results');
        content.append(list(data.rankings.map(r => card(r.id, `${names[r.mode]} · ${number(r.score)} points`, btn(r.hidden ? 'Restore ranking' : 'Hide ranking', () => update({ action: 'moderate', id: r.id, hidden: !r.hidden }))))));
      }
      group('Audit log');
      const log = el('ul');
      log.append(...data.logs.map(entry => el('li', `${date(entry.at)} · ${entry.action}`)));
      content.append(data.logs.length ? log : el('p', 'No administrative actions yet.'));
    });
  }
  function help() {
    const instructions = el('ol');
    for (const line of [
      'Start in Tutorial to learn the scanner, or use Career to unlock levels.',
      'Select a parcel on the conveyor. The first parcel is selected automatically. Scan it at station A–01 or press Space.',
      'Check the destination. If the scanner requests special handling, use the handling button first.',
      'Tap a lane, press its number (1–8), or drag the parcel onto a lane. Unscanned parcels cannot be routed.',
      'Route parcels before they reach the end of the belt. Correct routes build a combo; mistakes and missed parcels cost points and may cost a life.',
      'P or Escape pauses and resumes an active shift. M toggles sound. Relaxed shifts can be finished from the intake toolbar.',
    ]) instructions.append(el('li', line));
    content.append(instructions);
  }
  const views = { help, profile, settings, upgrades, warehouse, employees, missions, orders, leaderboard, admin };
  function refresh() {
    epoch++;
    showError();
    title.textContent = titles[current] || 'Dispatch operations';
    content.replaceChildren();
    if (!getState() && current !== 'help') {
      content.append(el('p', 'Waiting for the warehouse connection.'), btn('Retry', async () => { try { await request('state'); refresh(); } catch (error) { showError(error.message); } }));
    } else views[current]?.();
  }
  function open(panel) {
    if (!Object.hasOwn(views, panel)) return;
    current = panel;
    if (!dialog.open) dialog.showModal();
    refresh();
  }
  dialog.addEventListener('close', () => { if (!dialog.open) { epoch++; current = undefined; content.replaceChildren(); } });
  return { open, refresh, current: () => current };
}