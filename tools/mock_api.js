/* NexaCart demo backend: a browser-side port of app/app.py.
   Intercepts fetch('/api/...') and keeps all data in localStorage, so the hosted demo needs no server. */
(() => {
  'use strict';
  // storage with in-memory fallback (private windows / blocked site data)
  try { localStorage.setItem('__t', '1'); localStorage.removeItem('__t'); }
  catch (e) {
    try {
      const m = {};
      Object.defineProperty(window, 'localStorage', { configurable: true, value: {
        getItem: k => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = String(v); }, removeItem: k => { delete m[k]; } } });
    } catch (e2) { /* nothing more to do */ }
  }

  const DB_KEY = 'nxc_demo_db_v1';
  const COUPONS = { SAVE10: 10 }, FREE_FROM = 5000, SHIP_FEE = 499, PAY = ['card', 'paypal', 'cod'], MAXQ = 99;
  const FLOW = { placed: ['processing', 'cancelled'], processing: ['shipped', 'cancelled'], shipped: ['delivered'], delivered: [], cancelled: [] };
  const CANCELLABLE = ['placed', 'processing'];
  const SEED_USERS = [['Demo Customer', 'demo@nexacart.com', 'Test@123', 'customer'], ['Alex Morgan', 'alex.morgan@nexacart.com', 'Shop@2026', 'customer'], ['Store Admin', 'admin@nexacart.com', 'Admin@123', 'admin']];
  const SEED_PRODUCTS = [
    ['EL-001', 'Aero Wireless Headphones', 'Electronics', 'Over-ear Bluetooth headphones with 40h battery.', 8999, 25],
    ['EL-002', 'Pulse Smartwatch', 'Electronics', 'Fitness tracking, GPS and 7-day battery life.', 14900, 15],
    ['EL-003', 'Nova 20K Power Bank', 'Electronics', '20,000 mAh USB-C fast-charging power bank.', 2999, 60],
    ['OD-001', 'Summit Daypack', 'Outdoors', '25L water-resistant daypack with laptop sleeve.', 5450, 40],
    ['OD-002', 'Trail Water Bottle', 'Outdoors', 'Insulated stainless-steel bottle, 750ml.', 1200, 100],
    ['OD-003', 'Ridge Camping Lantern', 'Outdoors', 'Rechargeable LED lantern with dimmer.', 2499, 35],
    ['AP-001', 'Linen Overshirt', 'Apparel', 'Relaxed-fit overshirt in washed European linen.', 4500, 30],
    ['AP-002', 'Everyday Tee', 'Apparel', 'Heavyweight organic cotton t-shirt.', 1500, 120],
    ['AP-003', 'Merino Beanie', 'Apparel', 'Soft ribbed beanie in merino wool.', 1850, 50],
    ['HM-001', 'Ceramic Pour-over Set', 'Home', 'Handmade dripper, carafe and two cups.', 3900, 20],
    ['HM-002', 'Oak Desk Organiser', 'Home', 'Solid oak organiser for desk essentials.', 3200, 22],
    ['ST-001', 'Limited Edition Notebook', 'Stationery', 'A5 dotted notebook. Limited print run.', 999, 3],
    ['HM-003', 'Retired Enamel Mug', 'Home', 'Classic enamel mug. Discontinued.', 750, 0]];

  class ApiError extends Error { constructor(message, status = 400, errors) { super(message); this.status = status; this.errors = errors; } }
  const fresh = () => ({
    users: SEED_USERS.map((u, i) => ({ id: i + 1, name: u[0], email: u[1], password: u[2], role: u[3] })),
    products: SEED_PRODUCTS.map((p, i) => ({ id: i + 1, sku: p[0], name: p[1], category: p[2], description: p[3], price: p[4], stock: p[5] })),
    cart: {}, orders: [], seq: { user: 3, order: 0 } });
  let mem = null;
  const load = () => { try { const raw = localStorage.getItem(DB_KEY); if (raw) return JSON.parse(raw); } catch (e) { /* fall through */ } return mem || fresh(); };
  const save = db => { mem = db; try { localStorage.setItem(DB_KEY, JSON.stringify(db)); } catch (e) { /* in-memory only */ } };
  window.nxcResetDemo = () => { mem = null; try { localStorage.removeItem(DB_KEY); } catch (e) { /* ignore */ } };

  const money = c => Math.round(c) / 100;
  const isInt = (v, lo = 1, hi = MAXQ) => Number.isInteger(v) && v >= lo && v <= hi;
  const asInt = (v, label, lo = 1, hi = MAXQ) => { if (!isInt(v, lo, hi)) throw new ApiError(`${label} must be a whole number between ${lo} and ${hi}`, 400); return v; };
  const mkToken = uid => 'demo.' + btoa(JSON.stringify({ uid, t: Date.now() }));
  const userJson = u => ({ id: u.id, name: u.name, email: u.email, role: u.role });

  function currentUser(db, token) {
    let raw = (token || '').trim();
    if (/^bearer /i.test(raw)) raw = raw.slice(7).trim();
    if (!raw) throw new ApiError('Authentication required', 401);
    let uid;
    try { if (!raw.startsWith('demo.')) throw 0; uid = JSON.parse(atob(raw.slice(5))).uid; } catch (e) { throw new ApiError('Invalid or expired token', 401); }
    const u = db.users.find(x => x.id === uid);
    if (!u) throw new ApiError('Invalid or expired token', 401);
    return u;
  }
  const normCoupon = c => { if (c == null || c === '') return null; c = String(c).trim().toUpperCase(); if (!(c in COUPONS)) throw new ApiError('Invalid coupon code', 400); return c; };
  function pricing(lines, coupon) {
    const sub = lines.reduce((s, l) => s + l.price * l.quantity, 0);
    const disc = coupon ? Math.round(sub * COUPONS[coupon] / 100) : 0;
    const ship = (sub - disc) >= FREE_FROM || sub === 0 ? 0 : SHIP_FEE;
    return { sub, disc, ship, total: sub - disc + ship, pub: { subtotal: money(sub), discount: money(disc), shipping: money(ship), total: money(sub - disc + ship), couponCode: coupon } };
  }
  const productJson = p => ({ id: p.id, sku: p.sku, name: p.name, category: p.category, description: p.description, price: money(p.price), stock: p.stock });
  function cartJson(db, uid, coupon) {
    const c = db.cart[uid] || {};
    const items = Object.keys(c).map(Number).sort((a, b) => a - b).map(pid => {
      const p = db.products.find(x => x.id === pid), q = c[pid];
      return { productId: pid, name: p.name, sku: p.sku, unitPrice: money(p.price), quantity: q, lineTotal: money(p.price * q), stock: p.stock, _p: p.price };
    });
    const pr = pricing(items.map(i => ({ price: i._p, quantity: i.quantity })), coupon);
    items.forEach(i => delete i._p);
    return { items, itemCount: items.reduce((s, i) => s + i.quantity, 0), pricing: pr.pub };
  }
  const orderId = o => 'NXC-' + String(o.id).padStart(6, '0');
  const orderJson = o => ({
    orderId: orderId(o), status: o.status, createdAt: o.createdAt,
    items: o.items.map(i => ({ productId: i.productId, name: i.name, quantity: i.quantity, unitPrice: money(i.price), lineTotal: money(i.price * i.quantity) })),
    subtotal: money(o.sub), discount: money(o.disc), shipping: money(o.ship), total: money(o.total), couponCode: o.coupon,
    paymentMethod: o.payment, shippingAddress: o.address });
  function loadOrder(db, id) {
    const m = /^NXC-(\d{6,})$/.exec(id), o = m && db.orders.find(x => x.id === Number(m[1]));
    if (!o) throw new ApiError('Order not found', 404);
    return o;
  }
  const restock = (db, o) => o.items.forEach(i => { db.products.find(p => p.id === i.productId).stock += i.quantity; });
  function resolveItems(db, raw) {
    const want = new Map();
    raw.forEach(it => {
      if (!it || typeof it !== 'object') throw new ApiError('Invalid item', 400);
      const pid = asInt(it.productId, 'productId', 1, 1e9), q = asInt(it.quantity, 'Quantity');
      want.set(pid, (want.get(pid) || 0) + q);
    });
    return [...want].map(([pid, q]) => {
      const p = db.products.find(x => x.id === pid);
      if (!p) throw new ApiError(`Product ${pid} not found`, 404);
      if (q > p.stock) throw new ApiError(`Insufficient stock for ${p.name}. Only ${p.stock} left`, 409);
      return { productId: pid, name: p.name, quantity: q, price: p.price };
    });
  }
  function validateCheckout(d) {
    const errors = {}, ship = d.shipping && typeof d.shipping === 'object' ? d.shipping : {};
    const labels = { fullName: 'Full name', address: 'Address', city: 'City', postcode: 'Postcode', country: 'Country' };
    Object.keys(labels).forEach(k => { if (!String(ship[k] || '').trim()) errors[k] = `${labels[k]} is required`; });
    const pc = String(ship.postcode || '').trim();
    if (pc && (pc.length < 3 || pc.length > 10)) errors.postcode = 'Postcode must be 3-10 characters';
    if (!PAY.includes(d.paymentMethod)) errors.paymentMethod = 'Payment method must be one of: ' + PAY.join(', ');
    if (Object.keys(errors).length) throw new ApiError('Validation failed', 400, errors);
    const out = {}; Object.keys(labels).forEach(k => { out[k] = String(ship[k]).trim(); }); return out;
  }

  const routes = [];
  const R = (method, pattern, fn) => routes.push([method, new RegExp('^' + pattern + '$'), fn]);
  const needAdmin = u => { if (u.role !== 'admin') throw new ApiError('Admin access required', 403); };

  R('GET', '/api/health', () => [200, { status: 'ok' }]);
  R('POST', '/api/auth/register', ({ db, body }) => {
    const name = (body.name || '').trim(), email = (body.email || '').trim(), pw = body.password || '', errors = {};
    if (name.length < 2) errors.name = 'Full name is required';
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) errors.email = 'A valid email is required';
    if (pw.length < 8) errors.password = 'Password must be at least 8 characters';
    if (Object.keys(errors).length) throw new ApiError('Validation failed', 400, errors);
    if (db.users.some(u => u.email.toLowerCase() === email.toLowerCase())) throw new ApiError('An account with this email already exists', 409);
    const u = { id: ++db.seq.user, name, email, password: pw, role: 'customer' };
    db.users.push(u);
    return [201, { message: 'Account created', token: mkToken(u.id), user: userJson(u) }, true];
  });
  R('POST', '/api/auth/login', ({ db, body }) => {
    const email = (body.email || '').trim(), pw = body.password || '';
    if (!email || !pw) throw new ApiError('Email and password are required', 400);
    const u = db.users.find(x => x.email.toLowerCase() === email.toLowerCase());
    if (!u || u.password !== pw) throw new ApiError('Invalid email or password', 401);
    return [200, { message: 'Login successful', token: mkToken(u.id), user: userJson(u) }];
  });
  R('GET', '/api/auth/me', ({ db, token }) => [200, { user: userJson(currentUser(db, token)) }]);
  R('GET', '/api/products', ({ db, q }) => {
    const s = (q.get('search') || '').trim().toLowerCase(), c = (q.get('category') || '').trim();
    const list = db.products.filter(p => (!s || p.name.toLowerCase().includes(s) || p.description.toLowerCase().includes(s)) && (!c || p.category === c));
    return [200, { products: list.map(productJson), categories: [...new Set(db.products.map(p => p.category))].sort() }];
  });
  R('GET', '/api/products/(\\d+)', ({ db }, id) => {
    const p = db.products.find(x => x.id === Number(id));
    if (!p) throw new ApiError('Product not found', 404);
    return [200, { product: productJson(p) }];
  });
  R('GET', '/api/cart', ({ db, token, q }) => { const u = currentUser(db, token); return [200, cartJson(db, u.id, normCoupon(q.get('coupon')))]; });
  R('POST', '/api/cart', ({ db, token, body }) => {
    const u = currentUser(db, token), pid = asInt(body.productId, 'productId', 1, 1e9), qty = asInt(body.quantity === undefined ? 1 : body.quantity, 'Quantity');
    const p = db.products.find(x => x.id === pid);
    if (!p) throw new ApiError('Product not found', 404);
    const cart = db.cart[u.id] = db.cart[u.id] || {}, n = (cart[pid] || 0) + qty;
    if (p.stock === 0) throw new ApiError(`${p.name} is out of stock`, 409);
    if (n > p.stock) throw new ApiError(`Insufficient stock for ${p.name}. Only ${p.stock} left`, 409);
    cart[pid] = n;
    return [201, { message: 'Added to cart', ...cartJson(db, u.id) }, true];
  });
  R('PUT', '/api/cart/(\\d+)', ({ db, token, body }, id) => {
    const u = currentUser(db, token), pid = Number(id), qty = asInt(body.quantity, 'Quantity'), cart = db.cart[u.id] || {};
    if (!(pid in cart)) throw new ApiError('Item not in cart', 404);
    const p = db.products.find(x => x.id === pid);
    if (qty > p.stock) throw new ApiError(`Insufficient stock for ${p.name}. Only ${p.stock} left`, 409);
    cart[pid] = qty;
    return [200, { message: 'Cart updated', ...cartJson(db, u.id) }, true];
  });
  R('DELETE', '/api/cart/(\\d+)', ({ db, token }, id) => {
    const u = currentUser(db, token), cart = db.cart[u.id] || {};
    if (!(Number(id) in cart)) throw new ApiError('Item not in cart', 404);
    delete cart[Number(id)];
    return [200, { message: 'Removed from cart', ...cartJson(db, u.id) }, true];
  });
  R('DELETE', '/api/cart', ({ db, token }) => { const u = currentUser(db, token); db.cart[u.id] = {}; return [200, { message: 'Cart cleared', ...cartJson(db, u.id) }, true]; });
  R('POST', '/api/orders', ({ db, token, body }) => {
    const u = currentUser(db, token), ship = validateCheckout(body), coupon = normCoupon(body.couponCode);
    const fromCart = body.items === undefined || body.items === null;
    let raw = body.items;
    if (fromCart) { const c = db.cart[u.id] || {}; raw = Object.keys(c).map(k => ({ productId: Number(k), quantity: c[k] })); }
    if (!Array.isArray(raw) || !raw.length) throw new ApiError('No items to order', 400);
    const lines = resolveItems(db, raw), pr = pricing(lines, coupon);
    const o = { id: ++db.seq.order, userId: u.id, status: 'placed', items: lines, sub: pr.sub, disc: pr.disc, ship: pr.ship, total: pr.total,
      coupon, payment: body.paymentMethod, address: ship, createdAt: new Date().toISOString() };
    lines.forEach(l => { db.products.find(p => p.id === l.productId).stock -= l.quantity; });
    if (fromCart) db.cart[u.id] = {};
    db.orders.push(o);
    const j = orderJson(o);
    return [201, { message: 'Order placed successfully', orderId: j.orderId, order: j }, true];
  });
  R('GET', '/api/orders', ({ db, token }) => {
    const u = currentUser(db, token);
    return [200, { orders: db.orders.filter(o => o.userId === u.id).sort((a, b) => b.id - a.id).map(orderJson) }];
  });
  R('GET', '/api/orders/([^/]+)', ({ db, token }, id) => {
    const u = currentUser(db, token), o = loadOrder(db, id);
    if (o.userId !== u.id && u.role !== 'admin') throw new ApiError('You are not authorised to view this order', 403);
    return [200, { order: orderJson(o) }];
  });
  R('POST', '/api/orders/([^/]+)/cancel', ({ db, token }, id) => {
    const u = currentUser(db, token), o = loadOrder(db, id);
    if (o.userId !== u.id) throw new ApiError('You are not authorised to cancel this order', 403);
    if (!CANCELLABLE.includes(o.status)) throw new ApiError(`Order cannot be cancelled once it is ${o.status}`, 409);
    o.status = 'cancelled'; restock(db, o);
    return [200, { message: 'Order cancelled', order: orderJson(o) }, true];
  });
  R('GET', '/api/admin/orders', ({ db, token }) => {
    needAdmin(currentUser(db, token));
    return [200, { orders: [...db.orders].sort((a, b) => b.id - a.id).map(o => ({ ...orderJson(o), customerEmail: db.users.find(u => u.id === o.userId).email })) }];
  });
  R('PUT', '/api/admin/orders/([^/]+)/status', ({ db, token, body }, id) => {
    needAdmin(currentUser(db, token));
    if (!(body.status in FLOW)) throw new ApiError('Invalid status', 400);
    const o = loadOrder(db, id);
    if (!FLOW[o.status].includes(body.status)) throw new ApiError(`Cannot change order from ${o.status} to ${body.status}`, 409);
    o.status = body.status; if (o.status === 'cancelled') restock(db, o);
    return [200, { message: 'Order status updated', order: orderJson(o) }, true];
  });

  const realFetch = window.fetch ? window.fetch.bind(window) : null;
  window.fetch = async (input, init = {}) => {
    const raw = typeof input === 'string' ? input : input.url;
    if (!raw.startsWith('/api/')) return realFetch(input, init);
    const url = new URL(raw, 'http://nexacart.local'), method = (init.method || 'GET').toUpperCase();
    const headers = init.headers || {}, token = headers.Authorization || headers.authorization || '';
    let body = {}; try { body = init.body ? JSON.parse(init.body) : {}; } catch (e) { body = {}; }
    if (!body || typeof body !== 'object') body = {};
    await new Promise(r => setTimeout(r, 40));
    const db = load();
    let status = 404, payload = { message: 'Resource not found' };
    try {
      const hit = routes.map(([m, re, fn]) => (m === method ? [re.exec(url.pathname), fn] : [null])).find(x => x[0]);
      if (hit) {
        const [st, data, changed] = hit[1]({ db, token, body, q: url.searchParams }, ...hit[0].slice(1));
        status = st; payload = data; if (changed) save(db);
      }
    } catch (e) {
      if (!(e instanceof ApiError)) throw e;
      status = e.status; payload = { message: e.message }; if (e.errors) payload.errors = e.errors;
    }
    return new Response(JSON.stringify(payload), { status, headers: { 'Content-Type': 'application/json' } });
  };
})();
