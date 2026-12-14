from playwright.sync_api import Playwright

DEFAULT_PASSWORD = "Passw0rd!23"


class APIUtils:
    """Thin wrapper over Playwright's APIRequestContext for test set-up and API assertions."""

    def __init__(self, playwright: Playwright, base_url: str):
        self.base_url = base_url
        self.ctx = playwright.request.new_context(base_url=base_url)

    def dispose(self):
        self.ctx.dispose()

    @staticmethod
    def _headers(token=None):
        return {"Authorization": token} if token else {}

    # raw verbs (return APIResponse so tests can assert status codes) ----------
    def get(self, path, token=None, **kw):
        return self.ctx.get(path, headers=self._headers(token), **kw)

    def post(self, path, data=None, token=None):
        return self.ctx.post(path, data=data or {}, headers=self._headers(token))

    def put(self, path, data=None, token=None):
        return self.ctx.put(path, data=data or {}, headers=self._headers(token))

    def delete(self, path, token=None):
        return self.ctx.delete(path, headers=self._headers(token))

    # users --------------------------------------------------------------------
    def registerUser(self, email, password=DEFAULT_PASSWORD, name="QA User"):
        r = self.post("/api/auth/register", {"name": name, "email": email, "password": password})
        assert r.status == 201, r.text()
        body = r.json()
        return {"userEmail": email, "password": password, "name": name, "token": body["token"]}

    def getToken(self, user_credentials):
        r = self.post("/api/auth/login", {"email": user_credentials["userEmail"],
                                          "password": user_credentials["password"]})
        assert r.ok, r.text()
        return r.json()["token"]

    # catalog ------------------------------------------------------------------
    def getProducts(self, **params):
        r = self.get("/api/products", params=params or None)
        assert r.ok, r.text()
        return r.json()["products"]

    def getProduct(self, product_id):
        r = self.get(f"/api/products/{product_id}")
        assert r.ok, r.text()
        return r.json()["product"]

    def getProductByName(self, name):
        return next(p for p in self.getProducts() if p["name"] == name)

    # cart ---------------------------------------------------------------------
    def addToCart(self, token, product_id, quantity=1):
        r = self.post("/api/cart", {"productId": product_id, "quantity": quantity}, token)
        assert r.status == 201, r.text()
        return r.json()

    # orders -------------------------------------------------------------------
    def createOrder(self, user_credentials, items=None, shipping=None, payment="card", coupon=None):
        """Create an order via the API and return its orderId (mirrors the original framework helper)."""
        token = user_credentials.get("token") or self.getToken(user_credentials)
        if items is None:
            items = [{"productId": self.getProductByName("Trail Water Bottle")["id"], "quantity": 1}]
        payload = {"items": items, "paymentMethod": payment,
                   "shipping": shipping or {"fullName": "QA User", "address": "1 Test Street", "city": "London",
                                            "postcode": "E1 6AN", "country": "United Kingdom"}}
        if coupon:
            payload["couponCode"] = coupon
        r = self.post("/api/orders", payload, token)
        assert r.status == 201, r.text()
        return r.json()["orderId"]

    def getOrder(self, token, order_id):
        r = self.get(f"/api/orders/{order_id}", token)
        assert r.ok, r.text()
        return r.json()["order"]

    def adminSetStatus(self, admin_token, order_id, status):
        r = self.put(f"/api/admin/orders/{order_id}/status", {"status": status}, admin_token)
        assert r.ok, r.text()
        return r.json()["order"]
