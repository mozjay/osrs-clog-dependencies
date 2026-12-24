"""Downloads the OSRS Wiki tables the generator needs, with a local cache."""

import json
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import requests

API_URL = "https://oldschool.runescape.wiki/api.php"
CLOG_URL = "https://oldschool.runescape.wiki/w/Module:Collection_log/data.json?action=raw"
USER_AGENT = "osrs-clog-dependencies/2.0 (+https://github.com/mozjay/osrs-clog-dependencies)"

CACHE_DIR = Path(__file__).parent.parent / "cache"
CACHE_MAX_AGE_DAYS = 7

REQUEST_DELAY = 1.0  # seconds between requests
MAX_ATTEMPTS = 4
ROWS_PER_REQUEST = 5000  # the most the Bucket API returns at once
TITLES_PER_REQUEST = 50

# Cache name -> (Bucket table, fields)
TABLES = {
    "items": ("infobox_item", [
        "page_name", "page_name_sub", "item_name", "item_id", "version_anchor",
        "default_version", "tradeable", "quest", "removal_date",
    ]),
    "recipe_rows": ("recipe", ["production_json"]),
    "shop_rows": ("storeline", ["sold_item", "sold_by"]),
    "drop_rows": ("dropsline", ["item_name"]),
}


class WikiError(RuntimeError):
    """The wiki couldn't give a complete answer, so the run must not continue."""


class WikiClient:
    def __init__(self, cache_dir: Path = CACHE_DIR, refresh: bool = False,
                 session: Optional[requests.Session] = None):
        self.cache_dir = Path(cache_dir)
        self.refresh = refresh
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.requests_made = 0

    def clog_items(self) -> List[dict]:
        """Every collection log slot: id, name and tabs."""
        return self._cached("clog", lambda: self._get(CLOG_URL))

    def table(self, name: str) -> List[dict]:
        bucket, fields = TABLES[name]
        return self._cached(name, lambda: self._bucket_rows(bucket, fields))

    def redirects(self, names: Iterable[str]) -> Dict[str, str]:
        """Where each name redirects to, as "page" or "page#version". Others are left out."""
        wanted = sorted(set(names))
        cached = self._cached("redirects", dict)
        missing = [name for name in wanted if name not in cached]
        for start in range(0, len(missing), TITLES_PER_REQUEST):
            batch = missing[start:start + TITLES_PER_REQUEST]
            cached.update(self._redirect_batch(batch))
        if missing:
            self._save("redirects", cached)
        return {name: cached[name] for name in wanted if cached[name]}

    def _redirect_batch(self, names: List[str]) -> Dict[str, Optional[str]]:
        query = self._get(API_URL, {
            "action": "query", "titles": "|".join(names), "redirects": 1, "format": "json",
        }).get("query", {})
        normalised = {n["from"]: n["to"] for n in query.get("normalized", [])}
        targets = {
            r["from"]: r["to"] + (f"#{r['tofragment']}" if r.get("tofragment") else "")
            for r in query.get("redirects", [])
        }
        return {name: targets.get(normalised.get(name, name)) for name in names}

    def _bucket_rows(self, bucket: str, fields: List[str]) -> List[dict]:
        select = ",".join(f"'{field}'" for field in fields)
        rows: List[dict] = []
        while True:
            query = f"bucket('{bucket}').select({select}).offset({len(rows)}).limit({ROWS_PER_REQUEST}).run()"
            batch = self._get(API_URL, {"action": "bucket", "query": query, "format": "json"}).get("bucket")
            if batch is None:
                raise WikiError(f"No rows in the response for '{bucket}'")
            if not batch:
                break
            rows.extend(batch)
        if not rows:
            raise WikiError(f"'{bucket}' came back empty")
        print(f"  {bucket}: {len(rows)} rows")
        return rows

    def _get(self, url: str, params: Optional[dict] = None):
        """
        GET some JSON, waiting between requests and longer after a failure.
        The wiki reports a failed query as HTTP 200 with an "error" key, so
        that has to be checked too or it would look like the end of the data.
        """
        for attempt in range(1, MAX_ATTEMPTS + 1):
            time.sleep(REQUEST_DELAY if attempt == 1 else REQUEST_DELAY * 5 ** (attempt - 1))
            self.requests_made += 1
            try:
                response = self.session.get(url, params=params, timeout=60)
                response.raise_for_status()
                data = response.json()
            except (requests.RequestException, ValueError) as e:
                problem = str(e)
            else:
                if not (isinstance(data, dict) and data.get("error")):
                    return data
                problem = str(data["error"])
            print(f"  Request failed (attempt {attempt} of {MAX_ATTEMPTS}): {problem}")
        raise WikiError(f"Gave up after {MAX_ATTEMPTS} attempts: {problem}")

    def _cached(self, name: str, fetch):
        path = self.cache_dir / f"{name}.json"
        if not self.refresh and path.exists():
            age_days = (time.time() - path.stat().st_mtime) / 86400
            if age_days < CACHE_MAX_AGE_DAYS:
                return json.loads(path.read_text(encoding="utf-8"))
        data = fetch()
        self._save(name, data)
        return data

    def _save(self, name: str, data):
        self.cache_dir.mkdir(exist_ok=True)
        path = self.cache_dir / f"{name}.json"
        # Write then rename, so an interrupted run can't leave half a file
        partial = path.with_suffix(".partial")
        partial.write_text(json.dumps(data), encoding="utf-8")
        partial.replace(path)
