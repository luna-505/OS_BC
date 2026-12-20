import requests
from pathlib import Path 
from markdownify import markdownify as md
from bs4 import BeautifulSoup

API_URL = "https://support.optisigns.com/api/v2/help_center/articles.json?per_page=100"
OUT_DIR = Path("markdown_articles")

def fetch_article(url: str = API_URL) -> list[dict]: 
    articles = []
    while url: 
        response = requests.get(url, timeout= 30)
        response.raise_for_status()
        data = response.json()
        articles.extend(data["articles"])
        url = data["next_page"]
    return articles

def clean_html(html: str) -> BeautifulSoup:
    soup = BeautifulSoup(html, "html.parser")

    # remove the "Related Articles" heading, the <hr> above it, and everything after it
    heading = soup.find(
        lambda t: t.name in ("h1", "h2", "h3", "h4", "h5", "h6")
        and "related articles" in t.get_text(strip=True).lower()
    )
    if heading:
        prev = heading.find_previous_sibling()
        if prev is not None and prev.name == "hr":
            prev.decompose()
        for sibling in list(heading.find_next_siblings()):
            sibling.decompose()
        heading.decompose()

    # keep embedded videos as plain link instead of dropping 
    for iframe in soup.find_all("iframe"): 
        src = iframe.get("src")
        if src: 
            link = soup.new_tag("a", href=src)
            link.string = f"Embedded video: {src}"
            iframe.replace_with(link)
        else: 
            iframe.decompose()

    return soup 
    

def to_markdown(article: dict) -> str: 
    soup = clean_html(article["body"])
    body_md = md(str(soup), heading_style="ATX")
    header = (
        f"# {article['title']}\n\n"
        f"Article URL: {article['html_url']}\n\n"
    )
    return header + body_md + "\n"

def main() -> None: 
    OUT_DIR.mkdir(exist_ok=True)
    articles = fetch_article(API_URL)
    print(f"Fetched {len(articles)} articles from the API")

    saved = 0 
    for article in articles: 
        path = OUT_DIR / f"{article['id']}.md"
        path.write_text(to_markdown(article), encoding="utf-8")
        saved += 1 
    print(f"Saved {saved} files to {OUT_DIR}")

if __name__ == "__main__":
    main()
