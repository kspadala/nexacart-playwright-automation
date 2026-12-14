#!/usr/bin/env python3
"""Build demo/nexacart-demo.html: one self-contained page (no server needed) from the real app's
templates, CSS and JS plus tools/mock_api.js (a browser-side port of the Flask API).
    python tools/build_demo.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
tpl = (ROOT / "app/templates/page.html").read_text()
css = (ROOT / "app/static/style.css").read_text()
js = (ROOT / "app/static/app.js").read_text()
mock = (ROOT / "tools/mock_api.js").read_text()

# ---- page templates: split the Jinja if/elif chain into {name: html} --------------------------
main = tpl.split("<main>")[1].split("</main>")[0]
parts = re.split(r'\{%\s*(?:el)?if page == "(\w+)"\s*%\}|\{%\s*(else)\s*%\}|\{%\s*endif\s*%\}', main)
templates, i = {}, 1
while i < len(parts) - 1:
    if parts[i] or parts[i + 1]:          # skip the closing {% endif %}
        templates[parts[i] or "notfound"] = parts[i + 2].strip()
    i += 3
assert {"login", "register", "shop", "product", "cart", "checkout", "orders", "order", "admin", "notfound"} <= set(templates)

HREF = {"/": "#shop", "/login": "#login", "/register": "#register", "/cart": "#cart", "/checkout": "#checkout",
        "/orders": "#orders", "/admin": "#admin"}


def fix_links(s):
    s = re.sub(r'href="(/[a-z]*)"', lambda m: f'href="{HREF[m.group(1)]}"', s)
    s = s.replace('href="/product/', 'href="#product-')
    return s


header = fix_links(tpl.split("<header", 1)[1].split("</header>")[0])
header = "<header" + header + "</header>"

# ---- app.js: turn the multi-page script into a hash-routed one ---------------------------------
js = fix_links(js)
js = js.replace("const page = document.body.dataset.page;\n", "")
js = js.replace("location.href", "nav.href").replace("location.pathname", "route.path").replace("location.search", "route.search")
js = js.replace("document.body.dataset.productId", "route.id").replace("document.body.dataset.orderId", "route.id")
tail = js.index("  renderNav();\n  if (!['login'")
js = js[:tail] + "  window.__nx = { pages, renderNav, refreshCartCount };\n})();\n"

# ---- CSS: tokenise every colour so dark mode works ---------------------------------------------
for old, new in {"#c7cfe0": "var(--line-strong)", "#e8eefc": "var(--soft)", "#d7e2fb": "var(--soft-h)",
                 "#eef2fb": "var(--head)", "#fdecea": "var(--bad-bg)", "#c5cbd9": "var(--off)",
                 "#fff3da": "var(--warn-bg)", "#e0f3ff": "var(--info-bg)", "#0a6aa1": "var(--info)",
                 "#def5e8": "var(--ok-bg)", "background:#fff}": "background:var(--card);color:var(--ink)}"}.items():
    css = css.replace(old, new)
css = re.sub(r"^:root\{.*?\}\n", "", css, count=1, flags=re.S | re.M)
css = css.replace("a{color:var(--brand)}", "a{color:var(--link)}").replace(
    ".btn.secondary{background:var(--soft);color:var(--brand)}", ".btn.secondary{background:var(--soft);color:var(--link)}").replace(
    "background:var(--soft);color:var(--brand)}", "background:var(--soft);color:var(--link)}")
css = css.replace("nav a:hover{color:var(--brand)}", "nav a:hover{color:var(--link)}")
css = css.replace("body{margin:0;", "body{margin:0;padding-left:max(0px,env(safe-area-inset-left,0px));padding-right:max(0px,env(safe-area-inset-right,0px));")
css = css.replace(".site-header{display:flex;", ".site-header{padding-left:max(16px,env(safe-area-inset-left,0px))!important;padding-right:max(16px,env(safe-area-inset-right,0px))!important;display:flex;")
css = css.replace("position:sticky;top:0;z-index:5}", "position:sticky;top:env(safe-area-inset-top,0px);z-index:5}")
css = css.replace("main{max-width:1100px;margin:0 auto;padding:28px 20px 80px}", "main{max-width:1100px;margin:0 auto;padding:28px max(16px,env(safe-area-inset-right,0px)) 40px max(16px,env(safe-area-inset-left,0px))}")
css = css.replace("[hidden]{display:none!important}", "") + "\n[hidden]{display:none!important}\n"
css += """
.demo-bar{background:var(--soft);color:var(--ink);font-size:.85rem;padding:8px max(16px,env(safe-area-inset-left,0px));display:flex;gap:12px;flex-wrap:wrap;align-items:center;justify-content:space-between}
.demo-bar button{background:none;border:0;color:var(--link);font:inherit;text-decoration:underline;cursor:pointer;padding:0}
.demo-bar code{font-family:ui-monospace,Menlo,monospace;font-size:.8rem}
body::before{content:"";position:fixed;inset:0 0 auto;height:env(safe-area-inset-top,0px);z-index:10;background:var(--card)}
th,td{min-width:0}
.table-wrap{overflow-x:auto}
@media(max-width:560px){.site-header{flex-direction:column;align-items:flex-start;gap:8px}table{font-size:.88rem}th,td{padding:10px 8px}}
@media(prefers-reduced-motion:reduce){#toast{transition:none}}
"""
tokens_light = """--ink:#16213a;--muted:#5a6783;--line:#e1e6f0;--line-strong:#c3cbdd;--bg:#f4f6fb;--card:#ffffff;--brand:#1f5eff;--brand-d:#1647c4;--link:#1a52e0;
--ok:#12703f;--ok-bg:#def5e8;--warn:#9a5b00;--warn-bg:#fff3da;--bad:#b8321f;--bad-bg:#fdecea;--info:#0a6aa1;--info-bg:#e0f3ff;--soft:#e8eefc;--soft-h:#d7e2fb;--head:#eef2fb;--off:#a9b2c6"""
tokens_dark = """--ink:#e6ebf7;--muted:#9aa7c4;--line:#27324b;--line-strong:#3a4766;--bg:#0e1424;--card:#161e33;--brand:#3866ee;--brand-d:#2c55cf;--link:#8fb1ff;
--ok:#5fd69a;--ok-bg:#12382a;--warn:#f0b44c;--warn-bg:#3b2d10;--bad:#ff8a78;--bad-bg:#3d1c19;--info:#7cc8f5;--info-bg:#10304a;--soft:#222d4a;--soft-h:#2b3858;--head:#1d2742;--off:#4a5675"""
theme_css = f":root{{{tokens_light}}}\n@media (prefers-color-scheme: dark){{:root:not([data-theme=\"light\"]){{{tokens_dark};color-scheme:dark}}}}\n:root[data-theme=\"dark\"]{{{tokens_dark};color-scheme:dark}}\n"
# the dark card is the page surface for the toast too; keep error toast readable
css += "#toast.err{background:var(--bad);color:#fff}\n#toast{background:#16213a;color:#fff}\n"

router = r"""
(() => {
  'use strict';
  const templates = %TEMPLATES%;
  const main = document.getElementById('app');
  const KNOWN = ['shop', 'login', 'register', 'cart', 'checkout', 'orders', 'admin'];
  const PATHS = { shop: '/', login: '/login', register: '/register', cart: '/cart', checkout: '/checkout', orders: '/orders', admin: '/admin' };
  let pendingSearch = '', internal = false;

  window.route = { path: '/', search: '', id: null };
  const hashFor = path => {
    let m;
    if (path === '/' || path === '') return 'shop';
    if ((m = /^\/product\/(\d+)$/.exec(path))) return 'product-' + m[1];
    if ((m = /^\/orders\/(NXC-\d+)$/.exec(path))) return 'order-' + m[1];
    return path.replace(/^\//, '').replace(/[^A-Za-z0-9-]/g, '') || 'shop';
  };
  window.go = url => {
    const [path, q] = url.split('?');
    pendingSearch = q ? '?' + q : '';
    const h = '#' + hashFor(path);
    if (location.hash === h) { render(); return; }
    internal = true; location.hash = h;
  };
  window.nav = { set href(v) { window.go(v); }, get href() { return location.href; } };

  function render() {
    const h = location.hash.slice(1) || 'shop';
    let page = 'notfound', id = null, m;
    if (KNOWN.includes(h)) page = h;
    else if ((m = /^product-(\d+)$/.exec(h))) { page = 'product'; id = m[1]; }
    else if ((m = /^order-(NXC-\d+)$/.exec(h))) { page = 'order'; id = m[1]; }
    window.route = { path: id ? (page === 'product' ? '/product/' : '/orders/') + id : (PATHS[page] || '/'), search: internal ? pendingSearch : '', id };
    internal = false; pendingSearch = '';
    main.innerHTML = templates[page];
    window.scrollTo(0, 0);
    document.title = 'NexaCart';
    __nx.renderNav();
    if (!['login', 'register'].includes(page)) __nx.refreshCartCount(); else document.getElementById('cart-count').textContent = '0';
    if (__nx.pages[page]) Promise.resolve(__nx.pages[page]()).catch(() => {});
  }
  window.addEventListener('hashchange', render);
  window.__start = render;
  document.getElementById('reset-demo').addEventListener('click', () => {
    window.nxcResetDemo(); try { localStorage.removeItem('nxc_token'); localStorage.removeItem('nxc_user'); } catch (e) {}
    window.go('/');
    __nx.renderNav();
    const t = document.getElementById('toast'); t.textContent = 'Demo data reset'; t.className = 'show';
    setTimeout(() => { t.className = ''; t.textContent = ''; }, 2500);
  });
})();
""".replace("%TEMPLATES%", json.dumps({k: fix_links(v) for k, v in templates.items()}).replace("</", "<\\/"))

html = f"""<title>NexaCart</title>
<meta name="claude:search" content="NexaCart is a small online shop with a product catalogue, search and category filters, a shopping cart, checkout with a coupon code, order history and an admin screen for updating order status. Everything runs in the browser as a demo, with sample customers and an admin login shown at the top. Looks like a clean storefront with light and dark themes.">
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap">
<style>
{theme_css}body{{background:var(--bg);color:var(--ink);font-family:Inter,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}}
{css}
</style>
<div class="demo-bar" role="note"><span><strong>Demo store.</strong> Your data stays in this browser. Customer: <code>demo@nexacart.com</code> / <code>Test@123</code> &middot; Admin: <code>admin@nexacart.com</code> / <code>Admin@123</code> &middot; Coupon <code>SAVE10</code></span><button type="button" id="reset-demo">Reset demo data</button></div>
{header}
<main id="app"></main>
<div id="toast" role="status" aria-live="polite" data-testid="toast"></div>
<script>
{mock}
</script>
<script>
{router}
</script>
<script>
{js}
window.__start();
</script>
"""
out = ROOT / "demo" / "nexacart-demo.html"
out.parent.mkdir(exist_ok=True)
out.write_text(html)
print(f"wrote {out} ({len(html)//1024} KB)")
