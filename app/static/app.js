(() => {
  'use strict';
  const $ = (s, r = document) => r.querySelector(s);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const money = n => '£' + Number(n).toFixed(2);
  const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
  const store = {
    get token() { try { return localStorage.getItem('nxc_token'); } catch { return null; } },
    get user() { try { return JSON.parse(localStorage.getItem('nxc_user') || 'null'); } catch { return null; } },
    save(d) { localStorage.setItem('nxc_token', d.token); localStorage.setItem('nxc_user', JSON.stringify(d.user)); },
    clear() { localStorage.removeItem('nxc_token'); localStorage.removeItem('nxc_user'); },
  };
  const page = document.body.dataset.page;

  async function api(path, opts = {}) {
    const headers = { 'Content-Type': 'application/json' };
    if (store.token) headers['Authorization'] = store.token;
    let res;
    try {
      res = await fetch(path, { method: opts.method || 'GET', headers, body: opts.body ? JSON.stringify(opts.body) : undefined });
    } catch (e) {
      return { ok: false, status: 0, data: { message: 'Network error. Please try again.' } };
    }
    let data = {};
    try { data = await res.json(); } catch { /* non-JSON */ }
    if (res.status === 401 && store.token) { store.clear(); location.href = '/login?expired=1'; }
    return { ok: res.ok, status: res.status, data: data || {} };
  }

  let toastTimer;
  function toast(msg, isError = false) {
    const t = $('#toast');
    t.textContent = msg;
    t.className = 'show' + (isError ? ' err' : '');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { t.className = ''; t.textContent = ''; }, 4000);
  }

  function showErrors(r, sel = '#form-error') {
    const el = $(sel);
    const errs = r.data.errors ? Object.values(r.data.errors) : [];
    el.innerHTML = errs.length
      ? '<ul>' + errs.map(e => `<li>${esc(e)}</li>`).join('') + '</ul>'
      : esc(r.data.message || 'Something went wrong');
    el.hidden = false;
  }
  const hideErrors = (sel = '#form-error') => { const el = $(sel); if (el) el.hidden = true; };
  const safeNext = n => (n && n.startsWith('/') && !n.startsWith('//')) ? n : null;
  const requireLogin = () => {
    if (store.token) return true;
    location.href = '/login?next=' + encodeURIComponent(location.pathname);
    return false;
  };
  const statusBadge = s => `<span class="status status-${esc(s)}" data-testid="order-status">${esc(cap(s))}</span>`;
  const fmtDate = iso => new Date(iso).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });

  // ---- navigation ----------------------------------------------------------
  function renderNav() {
    const u = store.user, on = !!store.token;
    $('#nav-login').hidden = on;
    $('#nav-logout').hidden = !on;
    $('#nav-orders').hidden = !on;
    $('#nav-admin').hidden = !(on && u && u.role === 'admin');
    $('#nav-user').textContent = on && u ? u.name : '';
  }
  async function refreshCartCount() {
    if (!store.token) { $('#cart-count').textContent = '0'; return; }
    const r = await api('/api/cart');
    if (r.ok) $('#cart-count').textContent = r.data.itemCount;
  }
  $('#nav-logout').addEventListener('click', () => { store.clear(); location.href = '/login'; });

  async function addToCart(productId, quantity = 1) {
    if (!store.token) { location.href = '/login?next=' + encodeURIComponent(location.pathname); return; }
    const r = await api('/api/cart', { method: 'POST', body: { productId, quantity } });
    if (r.ok) { toast('Added to cart'); $('#cart-count').textContent = r.data.itemCount; }
    else toast(r.data.message || 'Could not add to cart', true);
  }

  const stockInfo = n => n === 0 ? ['Out of stock', 'stock-out'] : n <= 5 ? [`Only ${n} left`, 'stock-low'] : ['In stock', 'stock-in'];

  // ---- pages ---------------------------------------------------------------
  const pages = {
    login() {
      const p = new URLSearchParams(location.search);
      if (p.get('expired')) showErrors({ data: { message: 'Your session has expired. Please log in again.' } });
      $('#login-form').addEventListener('submit', async e => {
        e.preventDefault(); hideErrors();
        const f = e.target.elements;
        const r = await api('/api/auth/login', { method: 'POST', body: { email: f.email.value.trim(), password: f.password.value } });
        if (!r.ok) return showErrors(r);
        store.save(r.data);
        location.href = safeNext(p.get('next')) || '/';
      });
    },

    register() {
      $('#register-form').addEventListener('submit', async e => {
        e.preventDefault(); hideErrors();
        const f = e.target.elements;
        if (f.password.value !== f.confirm.value) return showErrors({ data: { message: 'Passwords do not match' } });
        const r = await api('/api/auth/register', { method: 'POST', body: { name: f.name.value, email: f.email.value, password: f.password.value } });
        if (!r.ok) return showErrors(r);
        store.save(r.data);
        location.href = '/';
      });
    },

    shop() {
      const grid = $('#product-grid'), catSel = $('#category');
      async function load() {
        const params = new URLSearchParams();
        if ($('#search').value.trim()) params.set('search', $('#search').value.trim());
        if (catSel.value) params.set('category', catSel.value);
        const r = await api('/api/products?' + params);
        if (!r.ok) { grid.innerHTML = '<p class="empty" role="alert">Unable to load products. Please try again.</p>'; $('#result-count').textContent = ''; return; }
        if (catSel.options.length === 1) r.data.categories.forEach(c => catSel.add(new Option(c, c)));
        const list = r.data.products;
        $('#result-count').textContent = `${list.length} product${list.length === 1 ? '' : 's'}`;
        if (!list.length) { grid.innerHTML = '<p class="empty">No products found.</p>'; return; }
        grid.innerHTML = list.map(p => {
          const [label, cls] = stockInfo(p.stock);
          return `<article class="card" data-testid="product-card" data-product-id="${p.id}">
            <h3><a href="/product/${p.id}">${esc(p.name)}</a></h3>
            <p class="cat">${esc(p.category)}</p>
            <p class="price">${money(p.price)}</p>
            <p class="stock ${cls}">${label}</p>
            <div class="actions">
              <a class="btn secondary" href="/product/${p.id}" aria-label="View details for ${esc(p.name)}">View details</a>
              <button type="button" class="btn" data-add="${p.id}" aria-label="Add ${esc(p.name)} to cart" ${p.stock === 0 ? 'disabled' : ''}>Add to cart</button>
            </div></article>`;
        }).join('');
      }
      $('#filter-form').addEventListener('submit', e => { e.preventDefault(); load(); });
      catSel.addEventListener('change', load);
      grid.addEventListener('click', e => { const b = e.target.closest('[data-add]'); if (b) addToCart(Number(b.dataset.add)); });
      load();
    },

    async product() {
      const box = $('#product-detail');
      const r = await api('/api/products/' + document.body.dataset.productId);
      if (!r.ok) { box.innerHTML = '<p class="empty" role="alert">Product not found.</p>'; return; }
      const p = r.data.product, [label, cls] = stockInfo(p.stock);
      box.innerHTML = `<h1>${esc(p.name)}</h1><p class="cat muted">${esc(p.category)} · SKU ${esc(p.sku)}</p>
        <p>${esc(p.description)}</p><p class="price" data-testid="product-price">${money(p.price)}</p>
        <p class="stock ${cls}" data-testid="product-stock">${label}</p>
        <label for="qty">Quantity</label><input id="qty" type="number" min="1" max="99" value="1" style="width:100px">
        <button type="button" class="btn" id="add-btn" ${p.stock === 0 ? 'disabled' : ''}>Add to cart</button>
        <a class="btn secondary" href="/">Back to shop</a>`;
      $('#add-btn').addEventListener('click', () => addToCart(p.id, parseInt($('#qty').value, 10) || 0));
    },

    async cart() {
      if (!requireLogin()) return;
      const box = $('#cart-content');
      async function render() {
        const r = await api('/api/cart');
        if (!r.ok) { box.innerHTML = '<p class="empty" role="alert">Unable to load your cart.</p>'; return; }
        const { items, pricing, itemCount } = r.data;
        $('#cart-count').textContent = itemCount;
        if (!items.length) { box.innerHTML = '<p class="empty">Your cart is empty.</p><a class="btn" href="/">Continue shopping</a>'; return; }
        box.innerHTML = `<table><thead><tr><th>Product</th><th>Price</th><th>Quantity</th><th>Total</th><th></th></tr></thead><tbody>
          ${items.map(i => `<tr data-product-id="${i.productId}"><td>${esc(i.name)}</td><td>${money(i.unitPrice)}</td>
            <td><input type="number" min="1" max="${i.stock}" value="${i.quantity}" data-qty="${i.productId}" aria-label="Quantity for ${esc(i.name)}"></td>
            <td data-testid="line-total">${money(i.lineTotal)}</td>
            <td><button type="button" class="link" data-remove="${i.productId}" aria-label="Remove ${esc(i.name)} from cart">Remove</button></td></tr>`).join('')}
          </tbody></table>
          <dl class="totals panel" style="margin-top:18px;max-width:380px;margin-left:auto">
            <div><dt>Subtotal</dt><dd data-testid="cart-subtotal">${money(pricing.subtotal)}</dd></div>
            <div><dt>Shipping</dt><dd data-testid="cart-shipping">${money(pricing.shipping)}</dd></div>
            <div class="grand"><dt>Total</dt><dd data-testid="cart-total">${money(pricing.total)}</dd></div>
            <a class="btn" href="/checkout" style="text-align:center">Proceed to checkout</a></dl>`;
      }
      box.addEventListener('change', async e => {
        const i = e.target.closest('[data-qty]'); if (!i) return;
        const r = await api('/api/cart/' + i.dataset.qty, { method: 'PUT', body: { quantity: parseInt(i.value, 10) } });
        if (!r.ok) toast(r.data.message || 'Could not update cart', true);
        render();
      });
      box.addEventListener('click', async e => {
        const b = e.target.closest('[data-remove]'); if (!b) return;
        const r = await api('/api/cart/' + b.dataset.remove, { method: 'DELETE' });
        toast(r.ok ? 'Item removed' : (r.data.message || 'Could not remove item'), !r.ok);
        render();
      });
      render();
    },

    async checkout() {
      if (!requireLogin()) return;
      let coupon = null;
      async function loadSummary() {
        const r = await api('/api/cart' + (coupon ? '?coupon=' + encodeURIComponent(coupon) : ''));
        if (!r.ok) return r;
        const { items, pricing } = r.data;
        $('#checkout-empty').hidden = items.length > 0;
        $('#checkout-content').hidden = items.length === 0;
        $('#summary-items').innerHTML = items.map(i => `<li><span>${esc(i.name)} × ${i.quantity}</span><span>${money(i.lineTotal)}</span></li>`).join('');
        $('#summary-totals').innerHTML = `
          <div><dt>Subtotal</dt><dd data-testid="summary-subtotal">${money(pricing.subtotal)}</dd></div>
          <div><dt>Discount</dt><dd data-testid="summary-discount">-${money(pricing.discount)}</dd></div>
          <div><dt>Shipping</dt><dd data-testid="summary-shipping">${money(pricing.shipping)}</dd></div>
          <div class="grand"><dt>Total</dt><dd data-testid="summary-total">${money(pricing.total)}</dd></div>`;
        return r;
      }
      await loadSummary();
      $('#apply-coupon').addEventListener('click', async () => {
        const code = $('#coupon').value.trim().toUpperCase(), msg = $('#coupon-message');
        if (!code) { coupon = null; msg.textContent = ''; await loadSummary(); return; }
        const prev = coupon; coupon = code;
        const r = await loadSummary();
        if (r.ok) msg.textContent = `Coupon ${code} applied`;
        else { coupon = prev; msg.textContent = r.data.message || 'Invalid coupon code'; await loadSummary(); }
      });
      $('#checkout-form').addEventListener('submit', async e => {
        e.preventDefault(); hideErrors();
        const f = e.target.elements, btn = $('#place-order');
        const paymentOutcome = $('#paymentOutcome');
        btn.disabled = true;
        const payload = {
          shipping: { fullName: f.fullName.value, address: f.address.value, city: f.city.value, postcode: f.postcode.value, country: f.country.value },
          paymentMethod: f.paymentMethod.value, couponCode: coupon };
        if (paymentOutcome) payload.paymentOutcome = paymentOutcome.value;
        const r = await api('/api/orders', { method: 'POST', body: payload });
        btn.disabled = false;
        if (!r.ok) return showErrors(r);
        location.href = '/orders/' + r.data.orderId;
      });
    },

    async orders() {
      if (!requireLogin()) return;
      const box = $('#orders-content');
      const r = await api('/api/orders');
      if (!r.ok) { box.innerHTML = '<p class="empty" role="alert">Unable to load your orders.</p>'; return; }
      const orders = r.data.orders || [];
      if (!orders.length) { box.innerHTML = '<p class="empty" data-testid="no-orders">You have no orders yet. Visit the shop to place one.</p>'; return; }
      box.innerHTML = `<table><thead><tr><th>Order ID</th><th>Date</th><th>Status</th><th>Total</th><th></th></tr></thead><tbody>
        ${orders.map(o => `<tr><td>${esc(o.orderId)}</td><td>${fmtDate(o.createdAt)}</td><td>${statusBadge(o.status)}</td>
          <td>${money(o.total)}</td><td><button type="button" class="btn small" data-view="${esc(o.orderId)}">View</button></td></tr>`).join('')}</tbody></table>`;
      box.addEventListener('click', e => { const b = e.target.closest('[data-view]'); if (b) location.href = '/orders/' + b.dataset.view; });
    },

    async order() {
      if (!requireLogin()) return;
      const box = $('#order-content'), id = document.body.dataset.orderId;
      async function render() {
        const r = await api('/api/orders/' + encodeURIComponent(id));
        if (r.status === 403) { box.innerHTML = '<p class="empty" role="alert">You are not authorised to view this order.</p>'; return; }
        if (!r.ok) { box.innerHTML = '<p class="empty" role="alert">Order not found.</p>'; return; }
        const o = r.data.order, a = o.shippingAddress, cancellable = ['placed', 'processing'].includes(o.status);
        box.innerHTML = `<h1>Order <span data-testid="order-id">${esc(o.orderId)}</span></h1>
          <p class="tagline">Thank you for shopping with NexaCart</p>
          <div class="detail-grid">
            <div class="panel"><h2>Items</h2><table><thead><tr><th>Product</th><th>Qty</th><th>Total</th></tr></thead><tbody>
              ${o.items.map(i => `<tr><td>${esc(i.name)}</td><td>${i.quantity}</td><td>${money(i.lineTotal)}</td></tr>`).join('')}</tbody></table>
              <dl class="totals">
                <div><dt>Subtotal</dt><dd data-testid="order-subtotal">${money(o.subtotal)}</dd></div>
                <div><dt>Discount${o.couponCode ? ' (' + esc(o.couponCode) + ')' : ''}</dt><dd data-testid="order-discount">-${money(o.discount)}</dd></div>
                <div><dt>Shipping</dt><dd data-testid="order-shipping">${money(o.shipping)}</dd></div>
                <div class="grand"><dt>Total</dt><dd data-testid="order-total">${money(o.total)}</dd></div></dl></div>
            <div class="panel"><h2>Status</h2><p>${statusBadge(o.status)}</p>
              <h2>Shipping to</h2><p data-testid="order-address">${esc(a.fullName)}<br>${esc(a.address)}<br>${esc(a.city)}, ${esc(a.postcode)}<br>${esc(a.country)}</p>
              <h2>Payment</h2><p data-testid="order-payment">${esc(o.paymentMethod)}</p>
              ${cancellable ? '<button type="button" class="btn danger" id="cancel-order">Cancel order</button>' : ''}
              <p><a href="/orders">Back to my orders</a></p></div></div>`;
        const c = $('#cancel-order');
        if (c) c.addEventListener('click', async () => {
          const cr = await api(`/api/orders/${encodeURIComponent(id)}/cancel`, { method: 'POST' });
          toast(cr.ok ? 'Order cancelled' : (cr.data.message || 'Could not cancel order'), !cr.ok);
          render();
        });
      }
      render();
    },

    async admin() {
      if (!requireLogin()) return;
      const box = $('#admin-content');
      const flow = { placed: ['processing', 'cancelled'], processing: ['shipped', 'cancelled'], shipped: ['delivered'], delivered: [], cancelled: [] };
      async function render() {
        const r = await api('/api/admin/orders');
        if (r.status === 403) { box.innerHTML = '<p class="empty" role="alert">Access denied. Administrator rights are required.</p>'; return; }
        if (!r.ok) { box.innerHTML = '<p class="empty" role="alert">Unable to load orders.</p>'; return; }
        const orders = r.data.orders;
        if (!orders.length) { box.innerHTML = '<p class="empty">No orders yet.</p>'; return; }
        box.innerHTML = `<table><thead><tr><th>Order ID</th><th>Customer</th><th>Status</th><th>Total</th><th>Update status</th></tr></thead><tbody>
          ${orders.map(o => `<tr data-order="${esc(o.orderId)}"><td>${esc(o.orderId)}</td><td>${esc(o.customerEmail)}</td><td>${statusBadge(o.status)}</td><td>${money(o.total)}</td>
            <td>${flow[o.status].length ? `<div class="row"><select aria-label="Status for ${esc(o.orderId)}">${flow[o.status].map(s => `<option value="${s}">${cap(s)}</option>`).join('')}</select>
            <button type="button" class="btn small" data-update="${esc(o.orderId)}" aria-label="Update ${esc(o.orderId)}">Update</button></div>` : '<span class="muted">Final</span>'}</td></tr>`).join('')}</tbody></table>`;
      }
      box.addEventListener('click', async e => {
        const b = e.target.closest('[data-update]'); if (!b) return;
        const status = b.closest('tr').querySelector('select').value;
        const r = await api(`/api/admin/orders/${encodeURIComponent(b.dataset.update)}/status`, { method: 'PUT', body: { status } });
        toast(r.ok ? `Order ${b.dataset.update} updated to ${cap(status)}` : (r.data.message || 'Update failed'), !r.ok);
        render();
      });
      render();
    },
  };

  renderNav();
  if (!['login', 'register'].includes(page)) refreshCartCount();
  if (pages[page]) pages[page]();
})();
