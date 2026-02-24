import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import json
import os
import argparse

BASE_URL = "https://www.kabeltronik.de"
START_PAGE = BASE_URL + "/en/"

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}
SKIP_URL_KEYWORDS = [
    "/en/kabeltronik"
]


# ---------------- Fetch HTML ----------------
def fetch_html(url):
    response = requests.get(url, headers=HEADERS, timeout=15)
    response.raise_for_status()
    return response.text


# ---------------- Extract Level 1 ----------------
def extract_level_1():
    html = fetch_html(START_PAGE)
    soup = BeautifulSoup(html, "html.parser")

    level_1_items = []

    # Main categories (exclude kabeltronik section)
    # links = soup.select("li.parent:not(.kabeltronik) > a.parent")
    links = soup.select("li.parent > a.parent")

    for link in links:
        href = link.get("href")
        name_el = link.select_one("span")

        if not href or not name_el:
            continue

        full_url = urljoin(BASE_URL, href)
        
        if any(skip in full_url for skip in SKIP_URL_KEYWORDS):
            continue

        level_1_items.append({
            "name": name_el.get_text(strip=True),
            "url": full_url
        })

    return level_1_items

# ---------------- Extract Level 2 ----------------
def extract_level_2(level_1_item):
    html = fetch_html(level_1_item["url"])
    soup = BeautifulSoup(html, "html.parser")

    sub_topics = []

    # Find submenu items under this category
    parent_class = level_1_item["url"].split("/")[-1]

    selector = f"li.{parent_class} > ul > li > a"
    links = soup.select(selector)

    for link in links:
        href = link.get("href")
        name_el = link.select_one('span')

        if not href or not name_el:
            continue

        full_url = urljoin(BASE_URL, href)

        sub_topics.append({
            "name": name_el.get_text(strip=True),
            "url": full_url
        })

    return sub_topics


# ---------------- Extract Level 3 ----------------
def extract_level_3(level_1_item, level_2_item):
    html = fetch_html(level_2_item["url"])
    soup = BeautifulSoup(html, "html.parser")

    products = []
    product_links = soup.select("a.artikel")

    for link in product_links:
        href = link.get("href")
        name_el = link.select_one("span.name")
        subtitle_el = link.select_one("span.untertitel")
    
        if not href or not name_el:
            continue

        full_url = urljoin(BASE_URL, href)
        
        name = name_el.get_text(strip=True)
        
        if subtitle_el:
            subtitle = subtitle_el.get_text(strip=True)
            full_name = f"{name} - {subtitle}"
        else:
            full_name = name

        products.append({
            "name": full_name,
            "url": full_url,
            "breadcrumbs": [
                "Products",
                level_1_item["name"],
                level_2_item["name"],
                full_name
            ],
            "sub_topics": []
        })

    return products


# ---------------- Build Structure ----------------
def build_structure():
    data = []

    level_1_items = extract_level_1()
    
    for level_1 in level_1_items:
        
        level_1_node = {
            "name": level_1["name"],
            "url": level_1["url"],
            "breadcrumbs": ["Products", level_1["name"]],
            "sub_topics": []
        }
    
        level_2_items = extract_level_2(level_1)
        
        for level_2 in level_2_items:
            
            level_3_items = extract_level_3(level_1, level_2)

            level_2_node = {
                "name": level_2["name"],
                "url": level_2["url"],
                "breadcrumbs": [
                    "Products",
                    level_1["name"],
                    level_2["name"]
                ],
                "sub_topics": level_3_items
            }

            level_1_node["sub_topics"].append(level_2_node)

        data.append(level_1_node)

    return data


# ---------------- Main ----------------
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, help="Output JSON file path")
    args = parser.parse_args()

    print("Starting scraper...")
    data = build_structure()

    # Create directory automatically
    output_path = args.out
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print(f"Data saved to {output_path}")


if __name__ == "__main__":
    main()
