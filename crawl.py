from importlib.metadata import metadata
import os
import time
import curl_cffi.requests as requests
from curl_cffi.requests import RequestsError
from base64 import b64decode
import filetype
import json
import argparse
import sys
from bs4 import BeautifulSoup
from markdownify import markdownify as md
import logging
import random
import re
from urllib.parse import urljoin, urlparse, urlunparse, unquote, parse_qs
from PyPDF2 import PdfReader

# ---------- Logging ----------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()]
)
CONFIG = {
    "verify_ssl": True  # Disable SSL verification for problematic sites
}
logger = logging.getLogger(__name__)

ZYTE_API_KEY = os.getenv("ZYTE_API_KEY")  # set this in your environment
ZYTE_API_URL = "https://api.zyte.com/v1/extract"

class Category:
    def markdown(soup, url):
        markdown = {}
        overview = []
        cat_overview = Core.write_overview_markdown(soup, "#productList", "Category", url)
        overview.append(cat_overview)
        markdown['overview'] = overview
        return markdown


# ---------- Group (Sub-category with product listings) ----------
class Group:
    def markdown(soup, url):
        markdown = {}
        overview = []
        cat_overview = Core.write_overview_markdown(soup, ".product-list-page .table-layout", "", url)
        overview.append(cat_overview)

        markdown['overview'] = overview
        return markdown
    
    def getProducts(url):
        logger.info(f"🧩 Running KEC product scraper for {url}")

        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        part_idx = qs.get("part_idx", [None])[0]

        if not part_idx:
            logger.warning(f"⚠️ part_idx not found in URL: {url}")
            return []

        post_url = "https://www.keccorp.com/en/include/finder.asp"

        headers = {
            "User-Agent": "Mozilla/5.0",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": url
        }

        products = []
        page = 1

        while True:
            logger.info(f"➡️ Fetching part_idx={part_idx}, page={page}")

            params = {
                "part_idx": part_idx,
                "sunsu": "",
                "search_v": "",
                "page": str(page)
            }

            try:
                r = requests.post(post_url, params=params, headers=headers, timeout=30)
                r.raise_for_status()
            except Exception as e:
                logger.warning(f"⚠️ Request failed at page {page}: {e}")
                break

            soup = BeautifulSoup(r.text, "html.parser")

            table = soup.select_one("table.finder-tbl")
            if not table:
                break

            # -----------------------------
            # Extract column headers
            # -----------------------------
            headers_text = []
            for th in table.select("thead th"):
                title = th.get_text(strip=True)
                headers_text.append(title)

            rows = table.select("tbody tr")
            if not rows:
                break

            page_count = 0

            for row in rows:
                cols = row.find_all(["th", "td"])
                if not cols:
                    continue

                # -----------------------------
                # Mandatory fields
                # -----------------------------
                a = cols[0].select_one("a[href]")
                name = a.get_text(strip=True) if a else None
                prod_url = urljoin(url, a["href"]) if a else None

                pdf_link = None
                pdf_btn = cols[0].select_one("button[onclick]")
                if pdf_btn:
                    m = re.search(r"location\.href='([^']+)'", pdf_btn["onclick"])
                    if m:
                        pdf_link = urljoin(url, m.group(1))

                product = {
                    "Product": name,
                    "name": name,
                    "product_page_link": prod_url,
                    "pdf_link": pdf_link,
                    "pdf_filename": name,
                    "image_url": None,
                }

                # -----------------------------
                # Dynamic columns (Package, IF, etc.)
                # -----------------------------
                for idx in range(1, min(len(cols), len(headers_text))):
                    key = headers_text[idx]
                    value = cols[idx].get_text(strip=True) or None
                    product[key] = value

                products.append(product)
                page_count += 1

            logger.info(f"✅ Page {page}: {page_count} products found")

            if page_count == 0:
                break

            page += 1

        logger.info(f"🎯 Total products collected: {len(products)}")
        return products


    def tables(soup, url):
        tables = {}
        products = Group.getProducts(url)
        tables["products"] = products
        return tables

class Product:    
    def tables(soup, url):
        tables = {}
        products = []

        product_data = {}

        # SKU
        sku_tag = soup.select_one("#productSummary h1.product-title")
        if sku_tag:
            product_data["Product"] = sku_tag.get_text(strip=True)

        # Category / Description text (without list)
        category_tag = soup.select_one("#productSummary .product-excerpt")
        if category_tag:
            # get only paragraph text, not list items
            paragraphs = category_tag.find_all("p")
            category_text = " ".join(p.get_text(strip=True) for p in paragraphs)
            product_data["description"] = category_text

        # Features (from <ul><li>)
        features = []
        for li in soup.select("#productSummary .product-excerpt ul li"):
            features.append(li.get_text(strip=True))

        if features:
            product_data["Features"] = features

        product_data["product_page_link"] = url

        # Image URL
        img_tag = soup.select_one("#productGallery img")
        if img_tag:
            product_data["image_url"] = img_tag.get("src")

        products.append(product_data)
        tables["products"] = products
        return tables


    def markdown(soup, url):
        markdown = {}
        overview = []

        #remove #productThumbnails from soup
        for el in soup.select("#productThumbnails"):
            el.decompose()
        prod_overview = Core.write_overview_markdown(soup, "#productWrapper", "", url)
        overview.append(prod_overview)
        markdown['overview'] = overview
        return markdown

    def documentation(soup):
        documents = {}
        metadata = []

        BASE_URL = "https://www.keccorp.com"
        FILE_DOWN_BASE = BASE_URL + "/en/support/image_pack.asp"

        for li in soup.select("ul.download-list li"):

            url = None

            # 1️⃣ location.href='/path'
            onclick_el = li.select_one("[onclick]")
            if onclick_el:
                onclick = onclick_el.get("onclick", "")

                # location.href='/xxx'
                m = re.search(r"location\.href\s*=\s*['\"]([^'\"]+)['\"]", onclick)
                if m:
                    path = m.group(1)
                    url = BASE_URL + path if path.startswith("/") else path

                # javascript:file_down(412,'3')
                m = re.search(r"file_down\((\d+)\s*,\s*['\"](\d+)['\"]\)", onclick)
                if m:
                    idx, gu = m.groups()
                    url = f"{FILE_DOWN_BASE}?idx={idx}&gu={gu}"

            if not url:
                continue

            filename = url.split("/")[-1].split("?")[0]

            # Description from visible text
            txt = li.select_one("p.txt")
            description = txt.get_text(strip=True) if txt else None

            # Date (usually not present → None)
            date = None

            metadata.append({
                "name": filename,
                "url": url,
                "file_path": "",
                "version": None,
                "date": date,
                "language": None,
                "description": description
            })

        if metadata:
            documents["metadata"] = metadata

        return documents

    def images(soup):
        images = {}
        metadata = []

        # Find the image inside .productsBox02-rbox
        img_tag = soup.select_one("#productGallery img")

        if img_tag:
            #use data-src if src not available
            image_url = img_tag.get("src") or img_tag.get("data-src") or None
            if image_url:
                filename = image_url.split("/")[-1]

                metadata.append({
                    "name": filename,
                    "url": image_url,
                    "file_path": "",
                    "version": None,
                    "date": None,
                    "language": None,
                    "description": None
                })

        images_url = []
        for img in soup.select("#productWrapper .product-description img"):
            # 🚫 Skip block diagram (already handled elsewhere)
            if img.select_one(
                ".row.sqs-row .sqs-col-12 .sqs-block-image img"
            ):
                continue

            # Better parent-based check (recommended)
            if img.find_parent("div", class_="sqs-col-12"):
                continue

            thumb_url = img.get("src") or img.get("data-src") or None
            if thumb_url and thumb_url != image_url:
                thumb_filename = thumb_url.split("/")[-1]
                if thumb_url in images_url:
                    continue
                images_url.append(thumb_url)
                metadata.append({
                    "name": thumb_filename,
                    "url": thumb_url,
                    "file_path": "",
                    "version": None,
                    "date": None,
                    "language": None,
                    "description": None
                })

        if metadata:
            images["metadata"] = metadata
        return images
    
    def block_diagrams(soup):
        images = {}
        metadata = []

        for img in soup.select(".row.sqs-row .sqs-col-12 .sqs-block-image img"):
            img_url = img.get("src")
            if img_url:
                img_filename = img_url.split("/")[-1]
                metadata.append({
                    "name": img_filename,
                    "url": img_url,
                    "file_path": "",
                    "version": None,
                    "date": None,
                    "language": None,
                    "description": None
                })

        if metadata:
            images["metadata"] = metadata
        return images


class Core:
    def init(topic_folder, data):
        structure_folders = {
            "documentation": Core.download_general_files,
            "images": Core.download_images_files,
            "block_diagrams": Core.download_block_diagrams_files,
            "design_resources": Core.download_general_files,
            "software_tools": Core.download_general_files,
            "trainings": Core.download_general_files,
            "other": Core.download_general_files,
            "tables": Core.prepare_products_table,
            "markdowns": Core.prepare_markdown_file
        }

        page_type = data.get("page_type", None)
        if page_type  == "product":
            structure_folders_filter = structure_folders
        else:
            structure_folders_filter = {
                k: v for k, v in structure_folders.items() if k in data
            }

        Core.create_output_folders(topic_folder, page_type)

        for folder, method in structure_folders_filter.items():
            final_structure_folder = os.path.join(topic_folder, folder)

            if not data.get(folder):
                continue

            if callable(method):
                try:
                    if folder == "markdowns":
                        success = method(
                            data.get(folder), 
                            final_structure_folder, 
                            "overview.md")
                    elif folder == "tables":
                        success = method(
                            data.get(folder), 
                            final_structure_folder, 
                            "products.json")
                    else:
                        success = method(
                            data.get(folder),
                            final_structure_folder, 
                            3,  #max_retries
                            2,  #retry_delay
                            False #rename_by_detected_type
                        )

                    if success == True:
                        logger.info(f"✅ Successfully processed {folder}")
                    else:
                        logger.error(f"❌ Failed to process {folder}")

                except Exception as cb_err:
                    logger.error(f"⚠️ Callback error for {method}: {cb_err}")

    def create_output_folders(out_dir, type_name=None):
        os.makedirs(out_dir, exist_ok=True)

        if type_name == "product":
            folders = [
                "documentation",
                "images",
                "block_diagrams",
                "design_resources",
                "software_tools",
                "tables",
                "markdowns",
                "trainings",
                "other",
            ]
        else:
            folders = ["tables", "markdowns"]

        dirs = {name: os.path.join(out_dir, name) for name in folders}

        # Create folders
        for folder_path in dirs.values():
            os.makedirs(folder_path, exist_ok=True)

        # File mapping rules
        file_map = {
            "documentation": "metadata.json",
            "images": "metadata.json",
            "block_diagrams": "block_diagram_mappings.json",
            "design_resources": "metadata.json",
            "software_tools": "metadata.json",
            "tables": "metadata.json",
            "markdowns": "overview.md",
            "trainings": "metadata.json",
            "other": "metadata.json",
        }

        # Create blank files
        for folder, file_name in file_map.items():
            if folder in dirs:
                file_path = os.path.join(dirs[folder], file_name)

                # JSON files → write {}
                if file_name.endswith(".json"):
                    with open(file_path, "w", encoding="utf-8") as f:
                        json.dump([], f, indent=2)

                # overview.md → blank file
                else:
                    with open(file_path, "w", encoding="utf-8") as f:
                        f.write("")

        return dirs

    def fetch_html_with_zyte(url: str, max_retries: int = 3) -> str:
        if not ZYTE_API_KEY:
            logger.critical("ZYTE_API_KEY not set in environment")
            sys.exit(1)

        payload = {
            "url": url,
            "browserHtml": True,
            "javascript": True
        }

        for attempt in range(max_retries):
            try:

                resp = requests.post(
                    ZYTE_API_URL,
                    auth=(ZYTE_API_KEY, ""),
                    json=payload,
                    timeout=90
                )

                if resp.status_code == 200:
                    data = resp.json()
                    html = data.get("browserHtml") or data.get("httpResponseBody")
                    if html:
                        logger.info(f"✅ Zyte fetched page successfully on attempt {attempt + 1}")
                        return html
                    else:
                        raise Exception("Zyte returned empty HTML or body")

                raise Exception(f"Zyte API returned {resp.status_code}: {resp.text}")

            except Exception as e:
                logger.warning(f"Attempt {attempt + 1}/{max_retries} failed for {url}: {e}")
                if attempt < max_retries - 1:
                    time.sleep((2 ** attempt) + random.uniform(0, 1))  # exponential backoff
                else:
                    logger.error(f"❌ Failed after {max_retries} attempts for {url}")
                    raise

    def get_requests(url, headers=None, timeout=30,stream=False, retries=3):
        """
        Fetch URL with retry logic:
        1. Try curl_cffi.requests with retries
        2. Fallback to Zyte API with ONLY 1 retry
        """

        headers = headers or {'User-Agent': "Mozilla/5.0"}

        # ----------------------------
        # 1. Regular requests retries
        # ----------------------------
        for attempt in range(retries):
            try:
                logger.info(f"ℹ️ Attempt {attempt + 1}/{retries} (regular request): {url}")

                # Disable SSL verification for problematic sites
                verify_ssl = CONFIG.get("verify_ssl", True)
                response = requests.get(
                    url,
                    headers=headers,
                    timeout=timeout,
                    stream=stream,
                    verify=verify_ssl,
                    impersonate="chrome110"
                )

                # response.encoding = response.apparent_encoding or "utf-8"
                response.raise_for_status()

                logger.info(f"✅ Success (regular request): {url}")
                if stream:
                    return response

                return response.content

            except RequestsError as e:
                if attempt < retries - 1:
                    wait_time = 2 ** attempt
                    logger.warning(
                        f"⚠️ Regular request failed ({attempt + 1}/{retries}) for {url}. "
                        f"Retrying in {wait_time}s..."
                    )
                    time.sleep(wait_time)
                else:
                    logger.error(
                        f"❌ All regular request attempts failed for {url}. "
                        f"Falling back to Zyte API..."
                    )

        # ----------------------------
        # 2. Zyte fallback
        # ----------------------------
        try:
            logger.info(f"ℹ️ Zyte API attempt 1/1: {url}")

            api_response = requests.post(
                ZYTE_API_URL,
                auth=(ZYTE_API_KEY, ""),
                json={
                    "url": url,
                    "httpResponseBody": True,
                },
                timeout=timeout + 30,
            )

            api_response.raise_for_status()

            http_response_body = b64decode(
                api_response.json()["httpResponseBody"]
            )

            logger.info(f"✅ Success (Zyte API): {url}")
            return http_response_body

        except RequestsError as e:
            logger.error(f"❌ Zyte API failed for {url}: {e}")
            return None

    def fetch_html(url: str, runner="request", max_retries=3, selector = None) -> str | None:
        try:
            logger.info("Loading page...")

            if os.path.exists(url):
                with open(url, "r", encoding="utf-8") as fh:
                    return fh.read()

            if runner == "zyte":
                return Core.fetch_html_with_zyte(url, 3, selector)

            # ✅ CORRECT call (named argument!)
            raw = Core.get_requests(url, retries=max_retries)

            if not raw:
                return None

            # ✅ Decode bytes properly
            if isinstance(raw, (bytes, bytearray)):
                return Core.fix_encoding(raw.decode("utf-8", errors="ignore"))

            return raw  # fallback (should not happen)

        except Exception as e:
            logger.error(f"Failed to load {url}: {e}")
            return None

    def fix_encoding(text):
        """Fix mojibake (badly decoded UTF-8 as Latin-1)."""
        if not text:
            return text
        try:
            return text.encode('latin1').decode('utf-8')
        except Exception:
            return text

    def prepare_markdown_file(structure_data, structure_folder, filename="overview.md"):
        if not structure_data or "overview" not in structure_data:
            logger.warning(f"Missing '{structure_folder}.overview' in input data.")
            return 

        overview_list = structure_data["overview"]


        if not isinstance(overview_list, list):
            raise TypeError("md_list must be a list of strings")

        save_path = os.path.join(structure_folder, filename)

        try:
            with open(save_path, "w", encoding="utf-8") as f:
                for md in overview_list:
                    f.write(md)
                    f.write("\n\n")  # optional newline between entries

            logger.info(f"✅ Markdown file created: {save_path}")
            return True

        except Exception as e:
            logger.error(f"❌ Failed to create markdown: {e}")
            return False

    def download_images_files(
        structure_data,
        structure_folder="images",
        max_retries=3,
        retry_delay=2,
        rename_by_detected_type=False
    ):
        REQUIRED_KEYS = ["language", "description", "version", "date"]

        if not structure_data or "metadata" not in structure_data:
            logger.warning(f"Missing '{structure_folder}.metadata' in input data.")
            return

        metadata_list = structure_data["metadata"]
        on_file_downloaded = structure_data.get("callback", None)

        if not isinstance(metadata_list, list):
            logger.warning(f"'{structure_folder}.metadata' must be a list of objects.")
            return

        os.makedirs(structure_folder, exist_ok=True)
        seen_filenames = set()
        first_image_done = False

        for item in metadata_list:
            name = item.get("name")
            url = item.get("url")

            # Fill required keys
            for key in REQUIRED_KEYS:
                item.setdefault(key, None)

            if not name or not url:
                logger.warning(f"⚠️ Skipping entry with missing name or url: {item}")
                continue

            base_name, orig_ext = os.path.splitext(name)
            final_name = name
            save_path = os.path.join(structure_folder, final_name)

            # 👇 Rename using (1), (2), (3)... if file already exists
            counter = 1
            while os.path.exists(save_path) or final_name in seen_filenames:
                final_name = f"{base_name}({counter}){orig_ext}"
                save_path = os.path.join(structure_folder, final_name)
                counter += 1

            # (do NOT add to seen yet — final_name may change below)

            # Retry loop
            attempt = 0
            success = False
            while attempt < max_retries and not success:
                attempt += 1
                try:
                    logger.info(f"⬇️ Downloading {final_name} (attempt {attempt}/{max_retries}) from {url} ...")
                    response = requests.get(url, timeout=30)
                    response.raise_for_status()
                    file_content = response.content

                    if len(file_content) == 0:
                        raise Exception("Empty file content")

                    # Detect file type
                    kind = filetype.guess(file_content)
                    detected_ext = f".{kind.extension}" if kind else orig_ext.lower()

                    # First image gets named "product.xxx"
                    if not first_image_done:
                        final_name = f"product{detected_ext}"
                        save_path = os.path.join(structure_folder, final_name)
                        first_image_done = True

                    # Optional renaming based on detected type
                    elif rename_by_detected_type and detected_ext != orig_ext.lower():
                        base_name_no_ext, _ = os.path.splitext(final_name)
                        counter = 1
                        final_name = f"{base_name_no_ext}({counter}){detected_ext}"
                        save_path = os.path.join(structure_folder, final_name)
                        while os.path.exists(save_path):
                            counter += 1
                            final_name = f"{base_name_no_ext}({counter}){detected_ext}"
                            save_path = os.path.join(structure_folder, final_name)

                    # ✅ Add actual final name to seen set now
                    seen_filenames.add(final_name)

                    # Save file
                    with open(save_path, "wb") as f:
                        f.write(file_content)

                    size = os.path.getsize(save_path)
                    file_path = os.path.join(structure_folder, final_name).replace("\\", "/")

                    # ✅ Update metadata entry
                    item["file_path"] = file_path
                    item["name"] = final_name

                    success = True
                    logger.info(f"✅ Saved: {save_path} ({size} bytes), detected type: {detected_ext}")

                except Exception as e:
                    logger.error(f"❌ Attempt {attempt} failed for {final_name}: {e}")
                    if attempt < max_retries:
                        time.sleep(retry_delay)
                    else:
                        logger.error(f"🚫 Giving up after {max_retries} attempts for {final_name}")
                        status = getattr(response, "status_code", None)
                        if status:
                            item["file_path"] = f"Failed to download : {status}"
                        else:
                            item["file_path"] = "Failed to download"

                finally:
                    if success and callable(on_file_downloaded):
                        try:
                            updated_item = on_file_downloaded(item, file_content, detected_ext)
                            if isinstance(updated_item, dict):
                                item.update(updated_item)
                        except Exception as cb_err:
                            logger.error(f"⚠️ Callback error for {final_name}: {cb_err}")

        # ✅ Save updated metadata.json
        Core.save_metadata(metadata_list, structure_folder)
        return True


    
    def download_block_diagrams_files(
        structure_data,
        structure_folder="documentation",
        max_retries=3,
        retry_delay=2,
        rename_by_detected_type=False
    ):
        REQUIRED_KEYS = ["language", "description", "version", "date"]

        if not structure_data or "metadata" not in structure_data:
            logger.warning(f"Missing '{structure_folder}.metadata' in input data.")
            return

        metadata_list = structure_data["metadata"]
        on_file_downloaded = structure_data.get("callback", None)

        if not isinstance(metadata_list, list):
            logger.warning(f"'{structure_folder}.metadata' must be a list of objects.")
            return

        os.makedirs(structure_folder, exist_ok=True)
        seen_filenames = set()

        for item in metadata_list:
            name = item.get("name")
            url = item.get("url")

            # Fill required keys
            for key in REQUIRED_KEYS:
                item.setdefault(key, None)

            if not name or not url:
                logger.warning(f"⚠️ Skipping entry with missing name or url: {item}")
                continue

            base_name, orig_ext = os.path.splitext(name)
            final_name = name
            save_path = os.path.join(structure_folder, final_name)

            # 👇 Rename using (1), (2), (3)... if file already exists
            counter = 1
            while os.path.exists(save_path) or final_name in seen_filenames:
                final_name = f"{base_name}({counter}){orig_ext}"
                save_path = os.path.join(structure_folder, final_name)
                counter += 1

            seen_filenames.add(final_name)

            # Retry loop
            attempt = 0
            success = False
            while attempt < max_retries and not success:
                attempt += 1
                try:
                    logger.info(f"⬇️ Downloading {final_name} (attempt {attempt}/{max_retries}) from {url} ...")
                    response = requests.get(url, timeout=30)
                    response.raise_for_status()
                    file_content = response.content

                    if len(file_content) == 0:
                        raise Exception("Empty file content")

                    # Detect file type
                    kind = filetype.guess(file_content)
                    detected_ext = f".{kind.extension}" if kind else orig_ext.lower()

                    # Optional renaming based on detected type
                    if rename_by_detected_type and detected_ext != orig_ext.lower():
                        base_name_no_ext, _ = os.path.splitext(final_name)
                        counter = 1
                        final_name = f"{base_name_no_ext}({counter}){detected_ext}"
                        save_path = os.path.join(structure_folder, final_name)
                        while os.path.exists(save_path):
                            counter += 1
                            final_name = f"{base_name_no_ext}({counter}){detected_ext}"
                            save_path = os.path.join(structure_folder, final_name)

                    # Save file
                    with open(save_path, "wb") as f:
                        f.write(file_content)

                    size = os.path.getsize(save_path)
                    file_path = os.path.join(structure_folder, final_name).replace("\\", "/")

                    # ✅ Update metadata entry with final name and path
                    item["file_path"] = file_path
                    item["name"] = final_name

                    success = True
                    logger.info(f"✅ Saved: {save_path} ({size} bytes), detected type: {detected_ext}")

                except Exception as e:
                    logger.error(f"❌ Attempt {attempt} failed for {final_name}: {e}")
                    if attempt < max_retries:
                        time.sleep(retry_delay)
                    else:
                        logger.error(f"🚫 Giving up after {max_retries} attempts for {final_name}")
                        status = getattr(response, "status_code", None)
                        if status:
                            item["file_path"] = f"Failed to download : {status}"
                        else:
                            item["file_path"] = "Failed to download"

                finally:
                    # ✅ Call callback only if file was successfully saved
                    if success and callable(on_file_downloaded):
                        try:
                            updated_item = on_file_downloaded(item, file_content, detected_ext)
                            if isinstance(updated_item, dict):
                                item.update(updated_item)
                        except Exception as cb_err:
                            logger.error(f"⚠️ Callback error for {final_name}: {cb_err}")

        # ✅ Save metadata JSON file
        Core.save_metadata(metadata_list, structure_folder, "block_diagram_mappings.json")
        return True
    
    def get_filename_from_response(response):
        cd = response.headers.get("Content-Disposition", "")
        if not cd:
            return None

        m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', cd)
        if m:
            return m.group(1).strip()

        return None

    def download_general_files(
        structure_data,
        structure_folder="documentation",
        max_retries=3,
        retry_delay=2,
        rename_by_detected_type=False
    ):
        REQUIRED_KEYS = ["language", "description", "version", "date"]

        if not structure_data or "metadata" not in structure_data:
            logger.warning(f"Missing '{structure_folder}.metadata' in input data.")
            return 

        metadata_list = structure_data["metadata"]
        on_file_downloaded = structure_data.get("callback", None)

        if not isinstance(metadata_list, list):
            logger.warning(f"'{structure_folder}.metadata' must be a list of objects.")
            return

        os.makedirs(structure_folder, exist_ok=True)
        seen_filenames = set()

        for item in metadata_list:
            name = item.get("name")
            url = item.get("url")

            # Fill required keys if missing
            for key in REQUIRED_KEYS:
                item.setdefault(key, None)

            if not name or not url:
                logger.warning(f"⚠️ Skipping entry with missing name or url: {item}")
                continue

            base_name, orig_ext = os.path.splitext(name)
            final_name = name
            save_path = os.path.join(structure_folder, final_name)

            # ✅ Handle duplicates with (1), (2), etc.
            counter = 1
            while os.path.exists(save_path) or final_name in seen_filenames:
                final_name = f"{base_name}({counter}){orig_ext}"
                save_path = os.path.join(structure_folder, final_name)
                counter += 1

            seen_filenames.add(final_name)

            # Retry loop
            attempt = 0
            success = False
            while attempt < max_retries and not success:
                attempt += 1
                try:
                    logger.info(f"⬇️ Downloading {final_name} (attempt {attempt}/{max_retries}) from {url} ...")
                    response = requests.get(url, timeout=30)
                    response.raise_for_status()
                    file_content = response.content

                    # 🔹 Prefer server-provided filename
                    server_filename = Core.get_filename_from_response(response)
                    if server_filename:
                        final_name = server_filename
                        base_name, orig_ext = os.path.splitext(final_name)
                        save_path = os.path.join(structure_folder, final_name)

                    if len(file_content) == 0:
                        raise Exception("Empty file content")

                    # Detect file type
                    kind = filetype.guess(file_content)
                    detected_ext = f".{kind.extension}" if kind else orig_ext.lower()

                    # Optional renaming based on detected file type
                    if rename_by_detected_type and detected_ext != orig_ext.lower():
                        base_name_no_ext, _ = os.path.splitext(final_name)
                        final_name = f"{base_name_no_ext}{detected_ext}"
                        save_path = os.path.join(structure_folder, final_name)
                        counter = 1
                        while os.path.exists(save_path):
                            final_name = f"{base_name_no_ext}({counter}){detected_ext}"
                            save_path = os.path.join(structure_folder, final_name)
                            counter += 1

                    # Save file
                    with open(save_path, "wb") as f:
                        f.write(file_content)

                    size = os.path.getsize(save_path)
                    file_path = save_path.replace("\\", "/")

                    # ✅ Update metadata fields
                    item["file_path"] = file_path
                    item["name"] = final_name  # ensure metadata name matches actual file name

                    success = True
                    logger.info(f"✅ Saved: {save_path} ({size} bytes), detected type: {detected_ext}")

                except Exception as e:
                    logger.error(f"❌ Attempt {attempt} failed for {final_name}: {e}")
                    if attempt < max_retries:
                        time.sleep(retry_delay)
                    else:
                        logger.error(f"🚫 Giving up after {max_retries} attempts for {final_name}")
                        status = getattr(response, "status_code", None)
                        if status:
                            item["file_path"] = f"Failed to download : {status}"
                        else:
                            item["file_path"] = "Failed to download"
                finally:
                    # ✅ Call callback only if file was successfully saved
                    if success and callable(on_file_downloaded):
                        try:
                            updated_item = on_file_downloaded(item, file_content, detected_ext)
                            if isinstance(updated_item, dict):
                                item.update(updated_item)
                        except Exception as cb_err:
                            logger.error(f"⚠️ Callback error for {final_name}: {cb_err}")

        # ✅ Save metadata.json with updated names and file paths
        Core.save_metadata(metadata_list, structure_folder)
        return True

    def save_metadata(metadata_list, structure_folder="documentation", filename="metadata.json"):
        if not isinstance(metadata_list, list):
            logger.warning("metadata_list must be a list of objects")
            return

        updated_metadata = []

        for item in metadata_list:
            if not isinstance(item, dict):
                continue

            pdf_path = item.get("file_path")

            # Try reading details from PDF properties if file exists
            if pdf_path and os.path.exists(pdf_path) and pdf_path.lower().endswith(".pdf"):
                try:
                    reader = PdfReader(pdf_path)
                    doc_info = reader.metadata  # PyPDF2 3.x compatible
                    if doc_info:
                        # Fill only existing keys if empty (not add new keys)
                        if not item.get("description") and doc_info.get("/Title"):
                            item["description"] = doc_info.get("/Title")

                        if not item.get("version") and doc_info.get("/Version"):
                            item["version"] = doc_info.get("/Version")

                        if not item.get("date") and doc_info.get("/CreationDate"):
                            raw_date = doc_info.get("/CreationDate")
                            # Convert format like "D:20240506121000Z" -> "2024-05-06"
                            if raw_date.startswith("D:") and len(raw_date) >= 10:
                                item["date"] = f"{raw_date[2:6]}-{raw_date[6:8]}-{raw_date[8:10]}"
                            else:
                                item["date"] = raw_date

                        if not item.get("language") and doc_info.get("/Language"):
                            item["language"] = doc_info.get("/Language")

                except Exception as e:
                    logger.warning(f"Failed to extract PDF metadata for {pdf_path}: {e}")

            updated_metadata.append(item)

        # Save metadata JSON file
        os.makedirs(structure_folder, exist_ok=True)
        save_path = os.path.join(structure_folder, filename)

        with open(save_path, "w", encoding="utf-8") as f:
            json.dump(updated_metadata, f, ensure_ascii=False, indent=4)

        logger.info(f"✅ Metadata saved at: {save_path}")
        return save_path

    
    def prepare_products_table(structure_data, structure_folder="tables", filename="products.json"):
        if not structure_data or "products" not in structure_data:
            logger.warning(f"Missing '{structure_folder}.products' in input data.")
            return 

        products = structure_data["products"]

        if not isinstance(products, list):
            raise TypeError("products must be a list of dictionaries")

        mandatory_fields = [
            "Product",
            "product_page_link",
            "pdf_link",
            "pdf_filename",
            "image_url",
        ]

        products_dict = {}
        for product in products:
            if not isinstance(product, dict):
                raise TypeError(f"Each product must be a dictionary: {product}")

            if "Product" not in product:
                raise ValueError(f"Each product must have a 'Product' key: {product}")
            
            for key in mandatory_fields:
                product.setdefault(key, None)

            # 🔹 Convert ANY single-item list to direct value
            for field, value in list(product.items()):
                if isinstance(value, list) and len(value) == 1:
                    product[field] = value[0]

            key = product["Product"]
            products_dict[key] = product

        save_path = os.path.join(structure_folder, filename)

        try:
            with open(save_path, "w", encoding="utf-8") as f:
                json.dump(products_dict, f, ensure_ascii=False, indent=4)
            logger.info(f"✅ Products JSON saved at: {save_path}")
            return True
        
        except Exception as e:
            logger.error(f"❌ Failed to save products.json: {e}")
            return False

    def write_overview_markdown(soup, div_selector, section_title=None, url=None):
        div = soup.select_one(div_selector)
        if not div:
            return ""
        
        parsed = urlparse(url)
        base_url = f"{parsed.scheme}://{parsed.netloc}"

        for tag in div.select("a[href], img"):
            # Fix anchor URLs
            if tag.name == "a" and tag.get("href"):
                if tag["href"].startswith("/"):
                    tag["href"] = (base_url.rstrip("/") if base_url else "") + tag["href"]

            # Fix image URLs
            elif tag.name == "img":
                src = (
                    tag.get("src")
                    or tag.get("data-src")
                    or tag.get("data-image")
                )

                if not src:
                    continue

                # Make absolute if needed
                if src.startswith("/"):
                    src = (base_url.rstrip("/") if base_url else "") + src

                # Normalize: force real src
                tag["src"] = src

                # Optional cleanup
                tag.attrs.pop("data-src", None)
                tag.attrs.pop("data-image", None)

        
        for btn in div.select("button[onclick]"):
            onclick = btn.get("onclick", "")
            m = re.search(r"location\.href\s*=\s*['\"]([^'\"]+)['\"]", onclick)
            if not m:
                continue

            href = m.group(1)

            # Make absolute if needed
            if href.startswith("/"):
                href = (base_url.rstrip("/") if base_url else "") + href

            # Create <a> tag
            a = soup.new_tag("a", href=href)

            # Preserve button text
            text = btn.get_text(strip=True)
            a.string = text if text else "Download"

            btn.replace_with(a)

        html_content = div.decode_contents().strip()
        if not html_content:
            return ""

        # Convert HTML → Markdown
        markdown_text = md(html_content, heading_style="ATX")

        # Clean up and normalize whitespace
        markdown_text = Core._html_to_str(markdown_text)
        markdown_text = Core.clean_html_spaces(markdown_text)

        # 🔹 Remove excessive blank lines (3+ → 1)
        markdown_text = re.sub(r"\n{3,}", "\n\n", markdown_text.strip())

        # 🔹 Trim leading/trailing spaces per line
        markdown_text = "\n".join(line.strip() for line in markdown_text.splitlines())

        # Add section title if provided
        if section_title:
            section_header = f"## {section_title}\n\n"
        else:
            section_header = ""

        return section_header + markdown_text.strip() + "\n"


    def _html_to_str(html):
        if not html:
            return ""
        if isinstance(html, list):
            return " ".join(str(x) for x in html if x)
        if isinstance(html, (dict, int, float)):
            return str(html)
        return str(html)
    
    def clean_html_spaces(text: str) -> str:
        if not text:
            return ""
        return (
            text.replace("&nbsp;", " ")   # replace HTML non-breaking spaces
                .replace("\xa0", " ")     # replace unicode non-breaking spaces
                .replace("\u00a0", " ")   # extra safety
        )

    def fix_lazy_loaded_images(soup):
        for img in soup.find_all("img"):
            src = img.get("src", "")
            real_src = img.get("data-amsrc")

            if src.startswith("data:image") and real_src:
                img["src"] = real_src

        return soup

def init(url):
    crawl_array = {}
    soup = None
    try:
        html = Core.fetch_html(url, "request")
        if not html:
            logging.error(f"Empty HTML for {url}")
            return None
        soup = BeautifulSoup(html, "html.parser")
        Core.fix_lazy_loaded_images(soup)

    except Exception as e:
        logging.error(f"Failed to load URL/file {url}: {e}")
        return

    if soup.select_one("#productList"):
        crawl_array["page_type"] = "category"
        crawl_array["markdowns"] = Category.markdown(soup, url)

    # Product page (detailed specs)
    elif soup.select_one("#productSummary"):
        crawl_array["page_type"] = "product"
        crawl_array["markdowns"] = Product.markdown(soup, url)
        crawl_array["documentation"] = Product.documentation(soup)
        crawl_array["images"] = Product.images(soup)
        crawl_array["block_diagrams"] = Product.block_diagrams(soup)
        crawl_array["tables"] = Product.tables(soup, url)

    return crawl_array

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Array-driven scraper")
    parser.add_argument("--url", required=True, help="URL or local HTML file path to scrape")
    parser.add_argument("--out", required=True, help="Output directory")
    args = parser.parse_args()

    crawl_array = init(args.url)

    if not crawl_array:
        logger.error("data extraction failed.")
        sys.exit(1)

    Core.init(args.out, crawl_array)

    logger.info("Done")