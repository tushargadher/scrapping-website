import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import json
import os

BASE_URL = "https://www.kilointernational.com/"
HEADERS = {
    "User-Agent": "Mozilla/5.0"
}


# -----------fetch html----------

def fetch_html(url):
   response = requests.get(url,headers=HEADERS,timeout=15)
   response.raise_for_status()   #Check the status code (200 means success)
   return response.text
   
# ----- Extract main categories------

def extract_main_categories():
    html = fetch_html(BASE_URL)
    soup = BeautifulSoup(html,"html.parser")
    categories = []
    # squarespace natigation links
    nav_links = soup.select("div.collection > a")
    # Set items are unordered, unchangeable, and do not allow duplicate values.
    nav_links = nav_links[:2]

    for link in nav_links:
        name = link.get_text(strip=True)
        href = link.get("href")
        
        if not name or not href:
            continue
        full_url = urljoin(BASE_URL,href)
        
        categories.append({
            "name":name.upper(),
            "url":full_url
        })
        
    return categories
    
    
# ---- Extract sub topic----

def extract_sub_topics(category):
    html = fetch_html(category["url"])
    soup = BeautifulSoup(html,"html.parser")
    
    sub_topics = []
    seen = set()
    
    # selector 
    links = soup.select("a.product")
    
    for link in links:
        
        href = link.get("href")
        title_el = link.select_one("div.product-title")

        if not href or not title_el:
            continue
 
        name = title_el.get_text(strip=True)
        full_url = urljoin(category["url"], href)

        if full_url in seen:
            continue
        seen.add(full_url)

        sub_topics.append({
            "name": name,
            "url": full_url,
            "breadcrumbs": [
                "Products",
                category["name"],
                name
            ],
            "sub_topics": []
        })

    return sub_topics


#----- Build final structure ----------

def build_structure():
    data = []
    main_categories = extract_main_categories()

    for cat in main_categories:
        sub_topics = extract_sub_topics(cat)

        node = {
            "name": cat["name"],
            "url": cat["url"],
            "breadcrumbs": ["Products", cat["name"]],
            "sub_topics": sub_topics
        }

        data.append(node)

    return data

# ---------------- Main ----------------
def main():
    print("Starting scraper...")
    data = build_structure()

    os.makedirs("output", exist_ok=True)

    with open("output/topic_structure.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print("Data saved to output/topic_structure.json")


if __name__ == "__main__":
    main()