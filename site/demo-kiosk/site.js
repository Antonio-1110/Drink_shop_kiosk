/* The drink kiosk's own pieces of the shared takeout site: a drawn cup for drinks without a photo, the Nutri-Grade mark, and
   the locker's pickup code. The site itself is in the POS repo (web/order.*); sites/README.md there lists what a piece can do. */
(function () {
  const { t } = I18N, { esc } = UI;

  // The same rules as kiosk-app/src/drinkLook.js, so a drink looks the same on both screens. kiosk-app/src/site.test.js compares them.
  const LOOKS = [
    [/mango/i, { liquid: '#f2b23e', top: '#f7cf73', backdrop: '#fbefd6' }],
    [/passion/i, { liquid: '#e9a23b', top: '#f3c46b', backdrop: '#fbeed8', seeds: true }],
    [/lemon/i, { liquid: '#c98b3c', top: '#ead27a', backdrop: '#f8f0d6', slice: true }],
    [/brown sugar/i, { liquid: '#efe2cf', top: '#f6eee2', base: '#7a4321', backdrop: '#f3e6d6' }],
    [/matcha/i, { liquid: '#93ac5f', top: '#dfe6c8', backdrop: '#eaf0dc' }],
    [/latte|coffee|espresso/i, { liquid: '#a8774f', top: '#e9d8c4', backdrop: '#f1e5d8' }],
    [/oat|milk tea/i, { liquid: '#c99c6f', top: '#ecdcc7', backdrop: '#f4e9dc' }],
    [/oolong/i, { liquid: '#b97a3c', top: '#d6a368', backdrop: '#f4e7d6' }],
    [/green tea|jasmine/i, { liquid: '#c8b45a', top: '#e2d58e', backdrop: '#f2eed6' }],
  ];
  const BY_CATEGORY = {
    'Milk Tea': { liquid: '#c99c6f', top: '#ecdcc7', backdrop: '#f4e9dc' },
    'Fruit Tea': { liquid: '#e39a54', top: '#f1c58c', backdrop: '#fbecdc' },
    Smoothie: { liquid: '#e7a0a0', top: '#f3cccc', backdrop: '#fbe8e6' },
    Coffee: { liquid: '#a8774f', top: '#e9d8c4', backdrop: '#f1e5d8' },
  };
  const PLAIN = { liquid: '#b98a52', top: '#d9b98c', backdrop: '#f3ebe0' };
  function look(name, category) {
    const match = LOOKS.find(([words]) => words.test(name));
    return { ...(match ? match[1] : BY_CATEGORY[category] || PLAIN), pearls: /pearl|boba/i.test(name) };
  }
  const dots = (n, draw) => Array.from({ length: n }, (_, i) => draw(i)).join('');
  function picture(dish, category) {
    const l = look(dish.name, category), id = 'cup-' + esc(dish.id);
    return `<svg viewBox="0 0 200 220" aria-hidden="true"><defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${l.top}"/><stop offset=".35" stop-color="${l.liquid}"/><stop offset="1" stop-color="${l.base || l.liquid}"/></linearGradient></defs>
      <rect x="-400" y="-400" width="1000" height="1020" fill="${l.backdrop}"/><ellipse cx="100" cy="206" rx="54" ry="6" fill="#2b2320" opacity=".08"/>
      <rect x="112" y="10" width="11" height="80" rx="5.5" transform="rotate(12 117 50)" fill="#2b2320" opacity=".85"/>
      <path d="M46 62 H154 L141 196 Q140 202 134 202 H66 Q60 202 59 196 Z" fill="url(#${id})"/>
      ${l.pearls ? dots(14, i => `<circle cx="${70 + (i % 7) * 10 + (i > 6 ? 5 : 0)}" cy="${i > 6 ? 183 : 193}" r="5" fill="#3a2418"/>`) : ''}${l.seeds ? dots(9, i => `<circle cx="${68 + i * 8}" cy="${110 + (i * 17) % 60}" r="2.4" fill="#4b2e14" opacity=".6"/>`) : ''}
      ${l.slice ? '<circle cx="84" cy="118" r="17" fill="#f6e48b" stroke="#fff6c9" stroke-width="3" opacity=".9"/>' : ''}
      <path d="M40 48 H160 L144 198 Q143 206 135 206 H65 Q57 206 56 198 Z" fill="#fff" fill-opacity=".22" stroke="#2b2320" stroke-opacity=".18" stroke-width="2"/>
      <rect x="34" y="42" width="132" height="12" rx="6" fill="#fff" stroke="#2b2320" stroke-opacity=".15" stroke-width="2"/><path d="M58 70 L66 186" stroke="#fff" stroke-opacity=".55" stroke-width="6" stroke-linecap="round"/></svg>`;
  }

  // HPB's Nutri-Grade mark. A menu must show it beside every C or D drink; A and B are optional and stay off, to keep the menu calm.
  // The base works out the grade (dish.info); this only shows it.
  function badge(dish) {
    const { nutri_grade: grade, sugar_percent: sugar } = dish.info || {};
    if (grade !== 'C' && grade !== 'D') return '';
    const words = sugar == null ? '' : t('kiosk.sugar', { percent: sugar });
    return `<span class="nutri" role="img" aria-label="${esc(['Nutri-Grade ' + grade, words].filter(Boolean).join(', '))}"><b class="nutri-${grade}">${grade}</b><span><small>Nutri-Grade</small>${words ? `<strong>${esc(words)}</strong>` : ''}</span></span>`;
  }

  // What opens the pickup locker: the QR code to scan or the PIN to key in, on the screen beside the lockers.
  function collect({ order, pin, qr }) {
    if (order.status === 'placed') return `<p class="m">${t('kiosk.later')}</p>`;
    if (!['queued', 'making', 'ready'].includes(order.status) || !(pin || qr)) return '';
    const img = qr ? QR.dataUrl(qr, 6) : '';
    return `<h2>${t('kiosk.collect')}</h2>${img ? `<img class="qr" src="${img}" alt="${esc(t('kiosk.qr'))}"><p class="m">${t('kiosk.scan')}</p>` : ''}
      ${pin ? `<p class="m">${t(img ? 'kiosk.or_pin' : 'kiosk.pin')}</p><div class="ono" role="text" aria-label="${esc(pin.split('').join(' '))}">${esc(pin)}</div>` : ''}`;
  }

  // Nobody works at a kiosk, so nothing here may send a customer to "the staff".
  const words = {
    en: { 'kiosk.sugar': '{percent}% sugar', 'kiosk.collect': 'Collect your drink', 'kiosk.qr': 'Pickup QR code', 'kiosk.scan': 'Hold this up to the scanner beside the lockers.', 'kiosk.or_pin': 'Or key in this PIN:', 'kiosk.pin': 'Key in this PIN beside the lockers:',
      'kiosk.later': 'Your pickup code shows here once you have paid.', 'to.b_ready': 'Open your locker with the code below.',
      'to.s_failed': 'We couldn’t make your drink', 'to.b_failed': 'The shop has been told. If it can’t be made, your payment goes back to you by itself.' },
    'zh-Hant': { 'kiosk.sugar': '含糖 {percent}%', 'kiosk.collect': '領取飲品', 'kiosk.qr': '取餐 QR Code', 'kiosk.scan': '請對準取餐櫃旁的掃描器。', 'kiosk.or_pin': '或輸入取餐碼：', 'kiosk.pin': '請在取餐櫃旁輸入取餐碼：',
      'kiosk.later': '付款後，取餐碼會顯示在這裡。', 'to.b_ready': '請用下方的取餐碼打開取餐櫃。',
      'to.s_failed': '很抱歉，飲品製作失敗', 'to.b_failed': '已通知店家。如果無法製作，款項會自動退回。' },
    'zh-Hans': { 'kiosk.sugar': '含糖 {percent}%', 'kiosk.collect': '领取饮品', 'kiosk.qr': '取餐二维码', 'kiosk.scan': '请对准取餐柜旁的扫码器。', 'kiosk.or_pin': '或输入取餐码：', 'kiosk.pin': '请在取餐柜旁输入取餐码：',
      'kiosk.later': '付款后，取餐码会显示在这里。', 'to.b_ready': '请用下方的取餐码打开取餐柜。',
      'to.s_failed': '很抱歉，饮品制作失败', 'to.b_failed': '已通知门店。如果无法制作，款项会自动退回。' },
  };
  ORD.addon({ words, picture, badge, collect, notes: false });      // no notes: the machine can't read them
})();
