import requests
from bs4 import BeautifulSoup
from pymongo import MongoClient


# Connect to MongoDB
client = MongoClient("mongodb://localhost:27017/")
db = client["ProfSearch"]
documents = db["documents"]
inverted_index = db["inverted_index"]


# Read the saved professor URLs from stored_urls.txt.
def read_urls():
    # Open the URL file.
    with open("stored_urls.txt", encoding="utf-8") as urls_file:
        # Strip whitespace and remove duplicate or blank lines.
        return list(dict.fromkeys(
            line.strip()
            for line in urls_file
            if line.strip()
        ))


# Fetch a page and return the fields needed for one search document.
def extract_document(url, session):
    # Download the page at this URL.
    response = session.get(url)
    response.raise_for_status()

    # Parse the response body as HTML.
    soup = BeautifulSoup(response.text, "html.parser")

    # Find the page heading that contains the professor's name.
    heading = soup.find("h1")
    faculty_name = heading.get_text(" ", strip=True)

    # Prefer the main page content, falling back to the body or whole document.
    main_body = soup.find(id="main-body")
    content_root = (
        main_body.find(class_="fac-staff") # prioritize fac-staff to enhance research interests
        if main_body
        else None
    ) or soup.find("main") or soup.body or soup

    # Find elements that are page structure or code rather than document text.
    for element in content_root.find_all(["script", "style", "nav", "header", "footer", "noscript"]):
        # Remove each unwanted element before extracting readable text.
        element.decompose()

    # Combine the remaining page text into a single string.
    content = content_root.get_text(" ", strip=True)

    # Return the URL, professor name, and page text as a document.
    return {
        "url": url,
        "facultyName": faculty_name,
        "content": content,
    }


def main():
    # Load the URLs collected by the crawler.
    urls = read_urls()

    # Reuse one HTTP session while processing all professor pages.
    with requests.Session() as session:
        # Assign each URL a stable integer ID based on its file order.
        for doc_id, url in enumerate(urls, start=1):
            # Fetch and parse the current professor's page.
            document = extract_document(url, session)

            # Add the required integer document ID.
            document["_id"] = doc_id
            # Insert the document or replace the existing document with this ID.
            documents.replace_one(
                {"_id": doc_id},
                document,
                upsert=True,
            )
            # Report the professor page that was saved.
            print(f"Saved document {doc_id}: {document['facultyName']}")

    # Label the output listing of documents in MongoDB.
    print("\nDocuments in the Project.documents collection:")
    # Read the saved documents in ascending ID order.
    for document in documents.find().sort("_id", 1):
        # Display the document ID, URL, and professor name.
        print(f"\n_id: {document['_id']}")
        print(f"url: {document['url']}")
        print(f"facultyName: {document['facultyName']}")
        # Display the full text extracted from the professor's page.
        print("content:")
        print(document["content"])
        # Separate this document from the next one in the output.
        print("-" * 80)



main()