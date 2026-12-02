import requests
from urllib.parse import urljoin

class CRMClient:
    def __init__(self, base_url, token):
        self.base = base_url.rstrip("/") + "/"
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"})
        self.openapi = None

    def _url(self, path):
        return urljoin(self.base, path.lstrip("/"))

    def schema(self):
        if self.openapi is not None:
            return self.openapi
        candidates = [urljoin(self.base, "../openapi.json"), urljoin(self.base, "openapi.json")]
        for u in candidates:
            try:
                r = self.s.get(u, timeout=15)
                if r.ok and "json" in r.headers.get("content-type", ""):
                    self.openapi = r.json()
                    return self.openapi
            except requests.RequestException:
                pass
        self.openapi = {}
        return self.openapi

    def _request(self, method, path, **kwargs):
        r = self.s.request(method, self._url(path), timeout=30, **kwargs)
        if not r.ok:
            raise RuntimeError(f"CRM {method} {path} failed ({r.status_code}): {r.text[:800]}")
        if r.status_code == 204 or not r.text:
            return {}
        try:
            return r.json()
        except ValueError:
            return {"raw": r.text}

    def list_accounts(self):
        collected = []
        for params in ({"limit": 500, "page": 1}, {"q": "bellhaven", "limit": 500, "page": 1}):
            try:
                data = self._request("GET", "accounts", params=params)
            except RuntimeError:
                continue
            if isinstance(data, list):
                return data
            if not isinstance(data, dict):
                continue
            rows = next((data.get(k) for k in ("accounts", "items", "results", "data") if isinstance(data.get(k), list)), None)
            if rows is None:
                continue
            collected = list(rows)
            meta = data.get("pagination") or data.get("meta") or {}
            total = meta.get("total") if isinstance(meta, dict) else None
            page_size = (meta.get("per_page") or meta.get("limit") or len(rows)) if isinstance(meta, dict) else len(rows)
            if total and page_size and len(collected) < int(total):
                page = 2
                while len(collected) < int(total):
                    next_data = self._request("GET", "accounts", params={**params, "page": page})
                    next_rows = next_data if isinstance(next_data, list) else next((next_data.get(k) for k in ("accounts", "items", "results", "data") if isinstance(next_data, dict) and isinstance(next_data.get(k), list)), [])
                    if not next_rows:
                        break
                    collected.extend(next_rows)
                    page += 1
            return collected
        raise RuntimeError("Could not identify account list in CRM response. Inspect /api/docs and adjust list_accounts().")

    def get_account(self, account_id):
        return self._request("GET", f"accounts/{account_id}")

    def update_account(self, account_id, fields):
        return self._request("PATCH", f"accounts/{account_id}", json=fields)

    def create_account(self, fields):
        return self._request("POST", "accounts", json=fields)
