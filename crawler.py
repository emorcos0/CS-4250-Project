import json
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlsplit, urlunsplit
from pathlib import Path

# Setting up seed URL.
SEED_URL = (
    "https://www.cpp.edu/cba/international-business-marketing/index.shtml"
)

# Number of professors to find. 13 at least but there exists 17 profs
NUM_TARGETS = 17

# File to save the found URLs to.
URLS_FILE = Path("stored_urls.txt")
CRAWL_LOG_FILE = Path("crawled_pages.jsonl")

# Function to normalize URLs.
def normalize_url(url, base_url=None):
    
    if not url:
        return None

    try:
        # Resolve relative URLs against the current page.
        absolute_url = urljoin(base_url or SEED_URL, url.strip())

        parsed = urlsplit(absolute_url)

        # Remove fragments because they do not identify separate pages.
        normalized = urlunsplit((
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path or "/",
            parsed.query,
            ""
        ))

        return normalized

    # Handle invalid URLs.
    except (ValueError, TypeError):
        return None


# Function to fetch HTML content.
def fetchHTML(url, session):

    
    try:
        response = session.get(url)

        response.raise_for_status()

        # Ignore non-HTML content.
        content_type = response.headers.get("Content-Type", "")

        if "text/html" not in content_type.lower():
            return None

        return response.text

    except requests.RequestException as error:
        print(f"Unable to fetch {url}: {error}")
        return None

# Function to check whether the page is a professor profile. 
def target_page(html):
    
    if not html:
        return False

    soup = BeautifulSoup(html, "html.parser")

    # Faculty profiles have a main heading containing the name.
    heading = soup.find("h1")

    if heading is None or not heading.get_text(strip=True):
        return False

    # Collect page headings.
    headings = {
        h.get_text(" ", strip=True).lower()
        for h in soup.find_all(["h2", "h3", "h4"])
    }

    required_headings = {
        "email",
        "phone number",
        "office location"
    }

    return required_headings.issubset(headings)

# Extract and normalize all links from an html.
def extractLinks(html, current_url):

    soup = BeautifulSoup(html, "html.parser")

    links = []
    seen_links = set()

    for anchor in soup.find_all("a", href=True):

        href = anchor.get("href")

        absolute_url = normalize_url(href, current_url)

        if absolute_url and absolute_url not in seen_links:
            seen_links.add(absolute_url)
            links.append(absolute_url)

    return links


# Store a target URL.
def storePage(url, faculty_name, html, stored_urls, crawled_pages):
    if faculty_name is not None:
        stored_urls.append(url)
    crawled_pages.append({
        "url": url,
        "facultyName": faculty_name,
        "html": html
    })

def crawler(seed, num_targets):
    targets_found = 0
    seed = normalize_url(seed)

    if seed is None:
        print("The seed URL is not a valid absolute HTTP/HTTPS URL.")
        return

    # Deque used as frontier data strucutre. Faster than standard python list.
    frontier = [seed]
    seen = {seed}
    stored_urls = []
    crawled_pages = []
    session = requests.Session()

    while frontier:
        url = frontier.pop(0)
        html = fetchHTML(url, session)

        # Skip pages that could not be fetched.
        if html is None:
            continue

        # Determine whether this is a professor profile.
        if target_page(html):
            soup = BeautifulSoup(html, "html.parser")
            heading = soup.find("h1")
            faculty_name = heading.get_text(" ", strip=True)
            targets_found += 1
        else:
            faculty_name = None

        storePage(
            url,
            faculty_name,
            html,
            stored_urls,
            crawled_pages
        )

        # Stop crawling when the requested number is reached.
        if targets_found == num_targets:
            frontier.clear()
        else:
            # Discover additional links.
            links = extractLinks(html, url)

            for link in links:
                if link not in seen:
                    seen.add(link)
                    frontier.append(link)

    session.close()

    # Save the professor URLs to another file to be used by the parser. 
    try:
        URLS_FILE.write_text(
            "".join(f"{url}\n" for url in stored_urls),
            encoding="utf-8"
        )

        with CRAWL_LOG_FILE.open("w", encoding="utf-8") as log_file:
            for page in crawled_pages:
                log_file.write(
                    json.dumps(page, ensure_ascii=False) + "\n"
                )
    except OSError as error:
        print(f"Unable to save crawler output: {error}")

    for professor_url in stored_urls:
        print(professor_url)


# Execute the crawler.
crawler(SEED_URL, NUM_TARGETS)
