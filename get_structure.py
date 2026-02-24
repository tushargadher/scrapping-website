#!/usr/bin/env python3
import curl_cffi.requests as requests
from curl_cffi.requests import RequestsError
from bs4 import BeautifulSoup
import json
import argparse
import os
import time
import logging
import sys
from urllib.parse import quote, unquote, urlparse, parse_qs, urljoin
import re
import html as _html
import random

import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ---------------- Logging ----------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(__name__)

# ---------------- General Config ----------------
CONFIG = {
    "use_zyte": False,  # True -> use Zyte API
    "verify_ssl": True  # Disable SSL verification for problematic sites
}

# ---------------- Example Pagination Functions ----------------
def getPaginationUrl(base_url, page_num):
    if page_num == 1:
        return base_url
    return re.sub(r'(\.html)$', f'-{page_num}\\1', base_url)

def getMaxPage(soup):
    try:
        page_info = soup.select_one("div.pagebegin")
        if not page_info:
            return None  # No pagination present
        m = re.search(r'/(\d+)', page_info.get_text(strip=True))
        return int(m.group(1)) if m else None
    except Exception:
        return None

# ---------------- Site Config ----------------
# SITE_CONFIG = {
#     "base_url": "https://odu-connectors.com",
#     "breadcrumb_root": "Products",
#     "skip_empty_levels": False,
#     "levels": {
#         "level_1": {
#             "selector": ".all-product-tools .all-product-tools__products li",
#             "fields": {
#                 "name": {"selector": "h3", "attr": "text"},
#                 "hash_url": {"selector": "", "attr": "id"}
#             },
#             "recursive": False,
#             # can define level here also if level_2 getting from main page (ul.main-nav > li)
#             "level_2": {
#                 "selector": ".views-row__content",
#                 "fields": {
#                     "name": {"selector": "h4", "attr": "text"},
#                     "url": {"selector": "a", "attr": "href"}
#                 },
#                 # "skip_url": ["080mm-crimp-and-poke"],
#                 # "skip_name": ["Mini Reel"],
#                 "recursive": False
#             }
#         },
#         # "level_3": [
#         #     {
#         #         "selector": ".searchByType a.lazy_href",
#         #         "fields": {
#         #             "name": {"selector": ".searchContent p:first-of-type", "attr": "text"},
#         #             "url": {"selector": "", "attr": "href"}
#         #         },
#         #         "recursive": False
#         #     },
#         #     {
#         #         "selector": "#wpc-id-shop-by-type section .MuiGrid-item",
#         #         "fields": {
#         #             "name": {"selector": "a h3", "attr": "text"},
#         #             "url": {"selector": "a", "attr": "href"}
#         #         },
#         #         "recursive": False
#         #     },
#         #     {
#         #         "selector": "#wpc-id-industries .wpc-workstation-blades-container",
#         #         "fields": {
#         #             "name": {"selector": "h3", "attr": "text"},
#         #             "url": {"selector": "a", "attr": "href"}
#         #         },
#         #         "recursive": False
#         #     },
#         #     {
#         #         "selector": ".ofp-2c-homePage-productCategory .product_container a.textOuterLink",
#         #         "fields": {
#         #             "name": {"selector": "p", "attr": "text"},
#         #             "url": {"selector": "", "attr": "href"}
#         #         },
#         #         "recursive": False
#         #     },
#         #     {
#         #         "selector": ".wpc-resources-card-text-container",
#         #         "fields": {
#         #             "name": {"selector": "h2", "attr": "text"},
#         #             "url": {"selector": "a", "attr": "href"}
#         #         },
#         #         "recursive": False
#         #     },
#         #     {
#         #         "custom_function": "getTabletsSeries"
#         #     },
#         #     {
#         #         "selector": ".wpc-vertical-hover-card-container",
#         #         "fields": {
#         #             "name": {"selector": "a", "attr": "aria-label"},
#         #             "url": {"selector": "a", "attr": "href"}
#         #         },
#         #         "recursive": False
#         #     },
#         #     {
#         #         "selector": ".wpc-carousel-container .wpc-grid-row .wpc-grid .wpc-card-content-container",
#         #         "fields": {
#         #             "name": {"selector": "h3.wpc-title-cardlg", "attr": "text"},
#         #             "url": {"selector": "a", "attr": "href"}
#         #         },
#         #         "recursive": False
#         #     },
#         # ],
#         # "level_4": {
#         #     "selector": ".cardItem.largeCard a.lazy_href",
#         #     "fields": {
#         #         "name": {"selector": "h3", "attr": "text"},
#         #         "url": {"selector": "", "attr": "href"}
#         #     },
#         #     "recursive": False
#         # },
#         # "level_5": {
#         #     "selector": ".toby-product-table tr td:first-child strong",
#         #     "fields": {
#         #         "name": {"selector": "", "attr": "text"},
#         #         "hash_url": {"selector": "", "attr": "text"}
#         #     },
#         #     "recursive": False,
#         #     # "url_contain": "/product/",
#         #     # "pagination_next": {"selector": ".page-num a:-soup-contains('Next')"},
#         #     # "pagination_url": getPaginationUrl,
#         #     # "max_page": getMaxPage
#         # },
#         # "level_6": {
#         #     "custom_function": "getProducts"
#         # },
#     }
# }
SITE_CONFIG = {
    "base_url": "https://odu-connectors.com/",
    "breadcrumb_root": "Products",
    "skip_empty_levels": False,
    "levels": {
        "level_1": {
            # Targets category columns inside the Products mega menu only
            "selector": "li.module-nav__item.module-nav__item--hasSubpages ul.module-nav__lvl2 > li.module-nav__item--hasSubpages",
            "fields": {
                "name": {"selector": "a", "attr": "text"},  # first <a> inside the li
                "url":  {"selector": "a", "attr": "href"}
            },
            "skip_url": [
                "/technologies/", "/industries/", "/service/",
                "/company/", "/career/", "/news",
                "inspiration", "new-arrivals", "products-you-dream-of", "custom-solutions",
                "career.odu-connectors.com"  # ← add this
            ],
            "recursive": False
        },
        "level_2": {
            # Individual product cards on each category page
            "selector": "div.cards__wrapper div.cards__card a",
            "fields": {
                "name": {"selector": ".content__headline span.heading", "attr": "text"},
                "url":  {"selector": "", "attr": "href"}
            },
            "recursive": False
        }
    }
}
# ---------------- Limits ----------------
LIMIT_LEVELS = []
SEEN_URLS = set()

# ---------------- Env & Zyte ----------------
ZYTE_API_KEY = os.getenv("ZYTE_API_KEY")
ZYTE_API_URL = "https://api.zyte.com/v1/extract"

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/115.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.5 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36"
]


def fix_encoding(text):
    """Fix mojibake (badly decoded UTF-8 as Latin-1)."""
    if not text:
        return text
    try:
        return text.encode('latin1').decode('utf-8')
    except Exception:
        return text

# ---------------- Fetching ----------------
def get_session(url, max_retries=3, timeout=20):
    last_error = None

    for attempt in range(max_retries):
        try:
            s = requests.Session(impersonate="chrome110")
            s.headers["User-Agent"] = random.choice(USER_AGENTS)
            verify_ssl = CONFIG.get("verify_ssl", True)

            r = s.get(url, timeout=timeout, verify=verify_ssl)

            if r.status_code >= 400:
                logger.warning(f"⚠️ HTTP {r.status_code} for {url} (Attempt {attempt + 1}/{max_retries})")
                time.sleep(2 * (attempt + 1))
                continue

            return r

        except RequestsError as e:
            last_error = e
            wait = 2 ** attempt
            logger.warning(
                f"⚠️ curl_cffi request failed ({attempt + 1}/{max_retries}) for {url}: {e}. "
                f"Retrying in {wait}s..."
            )
            time.sleep(wait)

        except Exception as e:
            last_error = e
            time.sleep(2 * (attempt + 1))

    logger.error(f"❌ All standard retries failed for {url}. Last error: {last_error}")
    return None


def fetch_html_with_zyte(url):
    """Fetch HTML using Zyte API"""
    if not ZYTE_API_KEY:
        logger.error("ZYTE_API_KEY not set, cannot use Zyte API")
        return None
    payload = {"url": url, "browserHtml": True, "javascript": True}
    try:
        resp = requests.post(ZYTE_API_URL, auth=(ZYTE_API_KEY, ""), json=payload, timeout=90)
        if resp.status_code == 200:
            data = resp.json()
            html = data.get("browserHtml")
            if html:
                return fix_encoding(html)
            return html
        else:
            logger.warning("Zyte returned %s for %s", resp.status_code, url)
    except Exception as e:
        logger.error(f"Zyte fetch failed for {url}: {e}")
    return None


def fetch_html(url):
    """
    1. Tries to fetch using curl_cffi (3 retries).
    2. If it fails, falls back to Zyte API.
    """
    if CONFIG.get("use_zyte"):
        return fetch_html_with_zyte(url)

    r = get_session(url, max_retries=3)
    if r:
        encoding = r.charset_encoding or "utf-8"
        try:
            text = r.content.decode(encoding, errors="replace")
        except Exception:
            text = r.text
        return fix_encoding(text)

    logger.warning(f"🚨 Standard fetch failed for {url}. Falling back to Zyte API...")
    return fetch_html_with_zyte(url)

# ---------------- Helpers ----------------
def extract_field(el, field, is_url=False, is_hash=False):
    if isinstance(field, dict):
        sel = field.get("selector", "").strip()
        attr = field.get("attr", "").strip().lower()
        target = el.select_one(sel) if sel else el
        if not target:
            return ""
        if is_hash:
            text_val = target.get_text(strip=True) if attr == "text" or not attr else target.get(attr, "").strip()
            text_val = text_val.replace(" ", "_")
            return f"#{fix_encoding(text_val)}"
        if attr == "text":
            return fix_encoding(target.get_text(strip=True))
        elif attr:
            val = target.get(attr, "").strip()
            return fix_encoding(val)
        return fix_encoding(target.get_text(strip=True))
    if is_hash:
        text_val = el.get_text(strip=True).replace(" ", "_")
        return f"#{text_val}"
    if not field:
        if is_url:
            text_val = el.get_text(strip=True).replace(" ", "_")
            return f"#{text_val}"
        return fix_encoding(el.get_text(strip=True))
    if field == "text":
        return fix_encoding(el.get_text(strip=True))
    val = el.get(field, "").strip()
    return fix_encoding(val)

def clean_folder_name(name: str) -> str:
    invalid_chars = r'[<>:"/\\|?*\x00-\x1F]'
    cleaned = re.sub(invalid_chars, ' ', name)
    cleaned = re.sub(r'^[\s.]+', '', cleaned)
    cleaned = re.sub(r'[\s.]+$', '', cleaned)
    cleaned = re.sub(r'\s+', ' ', cleaned)
    return cleaned[:255]

def format_url_name(url):
    # Get last word from URL
    last_word = url.rstrip('/').split('/')[-1]
    # Replace hyphens with spaces and capitalize first letter of each word
    return last_word.replace('-', ' ').title()

def level_key_to_num(level_key):
    m = re.search(r'(\d+)', level_key)
    return int(m.group(1)) if m else None

def get_limit_for_level(level_num):
    if not level_num:
        return None
    if len(LIMIT_LEVELS) >= level_num:
        val = LIMIT_LEVELS[level_num - 1]
        if val == "*":
            return None
        return int(val)
    return None

# ---------------- Custom Function Runner ----------------
def run_custom_function(func_name, url, breadcrumbs, level_num):
    if func_name not in globals():
        logger.error(f"❌ Custom function '{func_name}' not found.")
        return []
    try:
        func = globals()[func_name]
        logger.info(f"⚙️ Running custom function: {func_name}() for Level {level_num}")
        results = func(url, breadcrumbs, level_num) or []
    except Exception as e:
        logger.exception(f"❌ Error in custom function '{func_name}': {e}")
        return []

    # If there's a next level configured, attempt to populate sub_topics by crawling it.
    next_level_num = level_num + 1
    next_level_key = f"level_{next_level_num}"
    if results and next_level_key in SITE_CONFIG.get("levels", {}):
        logger.info(f"↪️ Custom function returned {len(results)} items — crawling {next_level_key} for each item")
        populated = []

        for item in results:
            try:
                # Defensive defaults if custom function returned plain tuples or strings
                if isinstance(item, dict):
                    item_name = item.get("name")
                    item_url = item.get("url")
                    item_breadcrumbs = item.get("breadcrumbs", breadcrumbs + ([item_name] if item_name else []))
                else:
                    # If user returned simple (name, url) tuples or strings
                    if isinstance(item, (list, tuple)) and len(item) >= 2:
                        item_name, item_url = item[0], item[1]
                        item_name = clean_folder_name(item_name)
                        item_breadcrumbs = [*breadcrumbs, item_name]
                        item = {"name": item_name, "url": item_url, "breadcrumbs": item_breadcrumbs, "sub_topics": []}
                    else:
                        logger.warning(f"Unexpected item format from custom function: {item!r}, skipping recursion")
                        populated.append(item)
                        continue

                if not item_url:
                    logger.warning(f"No URL for item {item_name!r}, skipping next-level crawl")
                    item.setdefault("sub_topics", [])
                    populated.append(item)
                    continue

                # Process sub_topics if they exist
                if item.get("sub_topics"):  # Only process if it has sub_topics
                    logger.info(f"Processing sub_topics for {item_url}")
                    sub_populated = []
                    for sub_item in item["sub_topics"]:
                        sub_item_url = sub_item.get("url")
                        if sub_item_url:
                            # Check if the sub-item itself is a leaf (i.e., no sub_topics)
                            if not sub_item.get("sub_topics"):  # It's a leaf node
                                try:
                                    # Call crawl_level to populate sub_topics at the next level for leaf nodes
                                    sub = crawl_level(sub_item_url, sub_item["breadcrumbs"], next_level_num)
                                    sub_item["sub_topics"] = sub or []
                                except Exception as ce:
                                    logger.exception(f"Error crawling next level for {sub_item_url}: {ce}")
                                    sub_item.setdefault("sub_topics", [])
                            sub_populated.append(sub_item)
                    # Append the populated sub_topics back to the parent
                    item["sub_topics"] = sub_populated
                    populated.append(item)

                else:
                    # If the item has no sub_topics, it is a leaf and should be processed
                    try:
                        # Call crawl_level to populate sub_topics at the next level for leaf nodes
                        sub = crawl_level(item_url, item_breadcrumbs, next_level_num)
                        item["sub_topics"] = sub or []
                    except Exception as ce:
                        logger.exception(f"Error crawling next level for {item_url}: {ce}")
                        item.setdefault("sub_topics", [])
                    populated.append(item)

            except Exception as inner_e:
                logger.exception(f"Error processing returned item from custom function: {inner_e}")
                # Keep the original item if possible
                try:
                    if isinstance(item, dict):
                        item.setdefault("sub_topics", [])
                    populated.append(item)
                except Exception:
                    continue
        return populated

    # No next-level configured or nothing returned — return as-is
    return results

# ---------------- Core Extraction ----------------
def extract_links(soup, selector, fields, base_url, limit=None):
    elements = soup.select(selector)
    results, seen, count = [], set(), 0
    for el in elements:
        name = clean_folder_name(extract_field(el, fields.get("name", "text")))
        if not name:
            continue
        if "hash_url" in fields:
            hash_val = extract_field(el, fields.get("hash_url", "text"), is_hash=True)
            href_val = f"{base_url.rstrip('/')}{hash_val}"
        else:
            href_raw = extract_field(el, fields.get("url", "href"), is_url=True).strip()
            if not href_raw:
                continue
            if href_raw.startswith("#"):
                href_val = f"{base_url.rstrip('/')}{href_raw}"
            else:
                href_val = urljoin(base_url, href_raw)
                if "url_name" in fields:
                    name = clean_folder_name(format_url_name(href_val))
        next_url = href_val.strip()
        if not next_url or next_url in seen:
            continue
        results.append({"name": name, "url": next_url})
        seen.add(next_url)
        count += 1
        if isinstance(limit, int) and count >= limit:
            break
    return results

# ---------------- Pagination Support ----------------
def fetch_all_pages(url, selector, fields, base_url, pagination_cfg=None, limit=None, level_cfg=None):
    all_links, visited = [], set()
    current_url = url
    if level_cfg and level_cfg.get("pagination_url"):
        html = fetch_html(url)
        if not html:
            logger.warning(f"⚠️ Failed to load base page for pagination: {url}")
            return []
        soup = BeautifulSoup(html, "html.parser")
        max_page = None
        if level_cfg.get("max_page"):
            try:
                max_page_func = level_cfg["max_page"]
                max_page = max_page_func(soup)
                if not max_page:
                    return extract_links(soup, selector, fields, url, limit)
            except Exception as e:
                logger.warning(f"⚠️ max_page() function failed for {url}: {e}")
                return extract_links(soup, selector, fields, url, limit)
        page_num = 1
        while True:
            page_url = level_cfg["pagination_url"](url, page_num)
            if page_url in visited:
                break
            visited.add(page_url)
            logger.info(f"➡️ Pagination Page {page_num}: {page_url}")
            html_page = fetch_html(page_url)
            if not html_page:
                break
            soup_page = BeautifulSoup(html_page, "html.parser")
            page_links = extract_links(soup_page, selector, fields, page_url, limit)
            if not page_links:
                break
            all_links.extend(page_links)
            if max_page and page_num >= max_page:
                break
            page_num += 1
        return all_links
    while current_url and current_url not in visited:
        visited.add(current_url)
        html = fetch_html(current_url)
        if not html:
            break
        soup = BeautifulSoup(html, "html.parser")
        page_links = extract_links(soup, selector, fields, current_url, limit)
        all_links.extend(page_links)
        next_sel = pagination_cfg.get("selector") if pagination_cfg else None
        next_el = soup.select_one(next_sel) if next_sel else None
        if not next_el:
            break
        next_href = extract_field(next_el, "href", is_url=True)
        if not next_href:
            break
        next_url = urljoin(current_url, next_href)
        if next_url in visited:
            break
        logger.info(f"➡️  Next page found: {next_url}")
        current_url = next_url
    return all_links


def should_skip_item(name, url, level_cfg=None):
    """Return True if this name or URL should be skipped based on global or level-specific config."""
    # Global skip lists (fallbacks)
    global_skip_urls = SITE_CONFIG.get("skip_url", [])
    global_skip_names = SITE_CONFIG.get("skip_name", [])

    # Level-specific skip lists
    level_skip_urls = (level_cfg or {}).get("skip_url", [])
    level_skip_names = (level_cfg or {}).get("skip_name", [])

    # Combine (level overrides global)
    skip_urls = level_skip_urls or global_skip_urls
    skip_names = level_skip_names or global_skip_names

    # URL check
    for s in skip_urls:
        if s and s.lower() in url.lower():
            logger.debug(f"🚫 Skipping URL due to match: '{s}' in {url}")
            return True

    # Name check
    for s in skip_names:
        if s and s.lower() in name.lower():
            logger.debug(f"🚫 Skipping name due to match: '{s}' in {name}")
            return True

    return False

# ---------------- Per-Level Recursive Logic ----------------
def crawl_level(url, breadcrumbs, level_num):
    logger.info(f"🔍 Crawling Level {level_num}: {url}")
    level_key = f"level_{level_num}"
    levels_cfg = SITE_CONFIG["levels"]
    if level_key not in levels_cfg:
        return []

    raw_cfg = levels_cfg[level_key]

    # Normalize to list-of-variants (each variant is a dict)
    if isinstance(raw_cfg, list):
        variants = raw_cfg
    else:
        variants = [raw_cfg]

    # If any variant is a custom function, run it (and merge results). Support custom_function per-variant.
    merged_results = []
    merged_seen_urls = set()
    limit = get_limit_for_level(level_num)
    # key for seen to prevent re-crawling same url/level
    key = f"{url}#L{level_num}"
    if key in SEEN_URLS:
        return []
    SEEN_URLS.add(key)

    # FIRST: handle custom_function variants - collect their returned nodes, but also process next-level for them
    for var in variants:
        if not isinstance(var, dict):
            continue
        if "custom_function" in var:
            try:
                func_name = var["custom_function"]
                res = run_custom_function(func_name, url, breadcrumbs, level_num)
                for r in res:
                    # Normalize returned node
                    name = r.get("name", "").strip() if isinstance(r.get("name", ""), str) else ""
                    if not name:
                        # try to derive a name
                        name = clean_folder_name(r.get("title", "") or r.get("label", "") or "")
                    # get next_url and make absolute if necessary
                    raw_u = r.get("url", "") or r.get("href", "")
                    if not raw_u:
                        continue
                    next_url = urljoin(url, raw_u)
                    # breadcrumbs
                    node_breadcrumbs = r.get("breadcrumbs") or [*breadcrumbs, name]
                    # ensure structure
                    node = {
                        "name": clean_folder_name(name),
                        "url": next_url,
                        "breadcrumbs": node_breadcrumbs,
                        "sub_topics": r.get("sub_topics", []) or []
                    }

                    # If the caller didn't populate sub_topics and next level exists, run next level to populate it
                    next_level_key = f"level_{level_num + 1}"
                    if (not node["sub_topics"]) and (next_level_key in SITE_CONFIG["levels"]):
                        try:
                            node["sub_topics"] = crawl_level(node["url"], node["breadcrumbs"], level_num + 1)
                        except Exception:
                            logger.exception(f"❌ Error crawling child for custom function node {node['url']} at level {level_num + 1}")

                    if node["url"] and node["url"] not in merged_seen_urls:
                        merged_results.append(node)
                        merged_seen_urls.add(node["url"])
                        if isinstance(limit, int) and len(merged_results) >= limit:
                            break
                if isinstance(limit, int) and len(merged_results) >= limit:
                    break
            except Exception:
                logger.exception(f"❌ Error running custom function {var.get('custom_function')}")

    # Load page HTML once (only if needed)
    need_page_parsing = any("custom_function" not in v for v in variants if isinstance(v, dict))
    if not need_page_parsing:
        # We may already have results via custom_function. Return those (they were already processed for next-level).
        return merged_results

    html = fetch_html(url)

    if not html:
        # If html not available and skip_empty_levels enabled, attempt skipping logic below (same as before)
        skip_enabled = SITE_CONFIG.get("skip_empty_levels", True)
        if skip_enabled:
            next_level = level_num + 1
            while True:
                next_level_key = f"level_{next_level}"
                if next_level_key not in SITE_CONFIG["levels"]:
                    return merged_results or []
                logger.info(f"↪️ Skipping to {next_level_key} for {url}")
                next_results = crawl_level(url, breadcrumbs, next_level)

                if next_results:
                    logger.info(f"✅ Found data at {next_level_key} after skipping {next_level - level_num} level(s)")
                    return next_results
                next_level += 1
        return merged_results

    soup = BeautifulSoup(html, "html.parser")

    # Helper to process inline nested level for a single variant (works on current soup / element)
    def process_nested_level(current_cfg, ctx_soup, current_url, breadcrumbs_ctx, current_level_num):
        results = []
        sel = current_cfg.get("selector", "")
        flds = current_cfg.get("fields", {"name": "text", "url": "href"})
        elements = ctx_soup.select(sel)
        limit_local = get_limit_for_level(current_level_num)
        logger.info(f"🧩 Found {len(elements)} elements for Level {current_level_num} (limit={limit_local})")
        if isinstance(limit_local, int) and len(elements) > limit_local:
            elements = elements[:limit_local]
        next_nested_key = f"level_{current_level_num + 1}"
        for el in elements:
            name = clean_folder_name(extract_field(el, flds.get("name", "text")))
            if not name:
                continue
            href_raw = extract_field(el, flds.get("url", "href"), is_url=True).strip()
            next_url = urljoin(current_url, href_raw) if href_raw and not href_raw.startswith("#") else current_url

            if should_skip_item(name, next_url, current_cfg):
                continue

            # --- hash_url support for nested levels (FIX) ---
            if "hash_url" in flds:
                hash_val = extract_field(el, flds.get("hash_url", "text"), is_hash=True)
                next_url = f"{current_url.rstrip('/')}{hash_val}"
            else:
                href_raw = extract_field(el, flds.get("url", "href"), is_url=True).strip()
                if href_raw.startswith("#"):
                    next_url = f"{current_url.rstrip('/')}{href_raw}"
                elif href_raw:
                    next_url = urljoin(current_url, href_raw)
                else:
                    next_url = current_url

            node = {"name": name, "url": next_url, "breadcrumbs": [*breadcrumbs_ctx, name], "sub_topics": [], "_level": current_level_num}
            if next_nested_key in current_cfg:
                nested_cfg = current_cfg[next_nested_key]
                # nested_cfg might itself be list or dict
                if isinstance(nested_cfg, list):
                    nested_nodes = []
                    for nvar in nested_cfg:
                        nested_nodes.extend(process_nested_level(nvar, el, current_url, [*breadcrumbs_ctx, name], current_level_num + 1))
                    node["sub_topics"] = nested_nodes
                else:
                    node["sub_topics"] = process_nested_level(nested_cfg, el, current_url, [*breadcrumbs_ctx, name], current_level_num + 1)
            results.append(node)
        return results

    # Check if any variant has inline nested levels
    has_inline_nested = any(isinstance(v, dict) and any(k.startswith("level_") for k in v.keys()) for v in variants)

    if has_inline_nested:
        logger.info(f"🔄 Detected inline nested levels inside Level {level_num} config (one or more variants)")
        inline_results = []
        for var in variants:
            if not isinstance(var, dict):
                continue
            if "custom_function" in var:
                continue
            try:
                part = process_nested_level(var, soup, url, breadcrumbs, level_num)
                # After processing inline nested nodes, walk and queue recursion for leaves without sub_topics
                def walk_and_queue_recursion(nodes):
                    stack = list(nodes)
                    while stack:
                        n = stack.pop(0)
                        if n.get("sub_topics"):
                            stack.extend(n["sub_topics"])
                        else:
                            if SITE_CONFIG.get("skip_empty_levels", True):
                                current_level = None
                                for k in sorted(levels_cfg.keys(), key=lambda x: int(x.split("_")[1])):
                                    lvl_num = int(k.split("_")[1])
                                    if lvl_num > n["_level"]:
                                        current_level = lvl_num
                                        break

                                if current_level is None:
                                    continue
                            else:
                                # strict behavior: only try immediate next level
                                current_level = n["_level"] + 1
                                if f"level_{current_level}" not in levels_cfg:
                                    continue

                            while True:
                                next_level_key = f"level_{current_level}"

                                if next_level_key not in SITE_CONFIG["levels"]:
                                    break

                                try:
                                    sub = crawl_level(n["url"], n["breadcrumbs"], current_level)
                                except Exception:
                                    logger.exception(
                                        f"❌ Error crawling nested child {n['url']} at level {current_level}"
                                    )
                                    break

                                if sub:
                                    n["sub_topics"] = sub
                                    break

                                if not SITE_CONFIG.get("skip_empty_levels", True):
                                    break

                                current_level += 1

                    return nodes

                part = walk_and_queue_recursion(part)
                # Merge while deduplicating by URL
                for p in part:
                    u = p.get("url", "")
                    if u and u not in merged_seen_urls:
                        merged_results.append(p)
                        merged_seen_urls.add(u)
                        if isinstance(limit, int) and len(merged_results) >= limit:
                            break
                if isinstance(limit, int) and len(merged_results) >= limit:
                    break
            except Exception:
                logger.exception(f"❌ Error processing inline variant at Level {level_num}")
        # remove internal _level marker before returning
        def remove_internal_level(nodes):
            for n in nodes:
                if "_level" in n:
                    del n["_level"]
                if n.get("sub_topics"):
                    remove_internal_level(n["sub_topics"])
        remove_internal_level(merged_results)
        return merged_results

    # If we are here, no inline nested variants detected (or they were handled). Extract links for each variant (selector/pagination)
    for var in variants:
        if not isinstance(var, dict):
            continue
        if "custom_function" in var:
            # already handled above
            continue
        selector = var.get("selector", "")
        fields = var.get("fields", {"name": "text", "url": "href"})
        pagination_cfg = var.get("pagination_next")
        # If this variant provides pagination_url or pagination config, use fetch_all_pages (it will fetch pages)
        try:
            if pagination_cfg or var.get("pagination_url"):
                part_links = fetch_all_pages(url, selector, fields, url, pagination_cfg, limit, var)
            else:
                # use the already-fetched soup for single-page extract
                part_links = extract_links(soup, selector, fields, url, limit)
        except Exception:
            logger.exception(f"❌ Error extracting links with selector '{selector}' at {url}")
            part_links = []

        # Merge deduplicating by url and respect level limit
        for link in part_links:
            u = link.get("url", "")
            if not u or u in merged_seen_urls:
                continue
            merged_results.append(link)
            merged_seen_urls.add(u)
            if isinstance(limit, int) and len(merged_results) >= limit:
                break
        if isinstance(limit, int) and len(merged_results) >= limit:
            break

    # 🆕 --- Multi-Level Dynamic Skipping Logic with Config Flag (unchanged behavior, but applied after merged results) ---
    skip_enabled = SITE_CONFIG.get("skip_empty_levels", True)
    if not merged_results and skip_enabled:
        next_level = level_num + 1
        while True:
            next_level_key = f"level_{next_level}"
            if next_level_key not in SITE_CONFIG["levels"]:
                return []
            logger.info(f"↪️ Skipping to {next_level_key} for {url}")
            next_results = crawl_level(url, breadcrumbs, next_level)

            if next_results:
                logger.info(f"✅ Found data at {next_level_key} after skipping {next_level - level_num} level(s)")
                return next_results
            next_level += 1
        return []

    # Build final result nodes from merged_results
    results = []
    for link in merged_results:
        name, next_url = link["name"], link["url"]

        if "sub_topics" in link and link["sub_topics"]:
            results.append(link)
            continue

        # Find which variant (if any) caused this URL? Not strictly necessary; use top-level cfg (first matching)
        applicable_cfg = None
        for var in variants:
            if not isinstance(var, dict):
                continue
            applicable_cfg = var
            break
        if should_skip_item(name, next_url, applicable_cfg):
            continue

        node = {"name": name, "url": next_url, "breadcrumbs": [*breadcrumbs, name], "sub_topics": []}

        # follow existing recursive logic
        recursive_flag = any((v.get("recursive") for v in variants if isinstance(v, dict)))
        if recursive_flag:
            html_next = fetch_html(next_url)
            if html_next:
                soup_next = BeautifulSoup(html_next, "html.parser")
                first_selector = variants[0].get("selector", "") if variants else ""
                if first_selector and soup_next.select_one(first_selector):
                    node["sub_topics"] = crawl_level(next_url, [*breadcrumbs, name], level_num)
                else:
                    node["sub_topics"] = crawl_level(next_url, [*breadcrumbs, name], level_num + 1)
        else:
            next_level_key = f"level_{level_num + 1}"
            if next_level_key in levels_cfg:
                node["sub_topics"] = crawl_level(next_url, [*breadcrumbs, name], level_num + 1)
        results.append(node)
    return results

# ---------------- Main ----------------
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, help="Output JSON path")
    parser.add_argument("--limit", type=str, default=None, help="Comma-separated limits per level (e.g. 0,2,*,3)")
    args = parser.parse_args()
    global LIMIT_LEVELS, SEEN_URLS
    LIMIT_LEVELS, SEEN_URLS = [], set()
    if args.limit and "," in args.limit:
        LIMIT_LEVELS = ["*" if p.strip() == "*" else int(p.strip()) for p in args.limit.split(",") if p.strip()]
        logger.info(f"Per-level limits: {LIMIT_LEVELS}")
    base_url = SITE_CONFIG["base_url"]
    breadcrumb_root = SITE_CONFIG["breadcrumb_root"]
    logger.info(f"🌍 Starting crawl from {base_url}")
    data = crawl_level(base_url, [breadcrumb_root], 1)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    logger.info(f"✅ Data saved to {args.out}")

if __name__ == "__main__":
    main()
