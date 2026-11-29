import math
import os
import re
from collections import Counter, defaultdict

from pymongo import MongoClient

from indexer import stemTokenizer


MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DATABASE_NAME = "ProfSearch"
PAGE_SIZE = 5

#Use smoothed IDF so every indexed term has a positive weight.
def inverse_document_frequency(total_documents, document_frequency):
    return math.log(
        (total_documents + 1) / (document_frequency + 1)
    ) + 1

#Use logarithmic TF weighting.
def term_weight(term_frequency, idf):
    return (1 + math.log(term_frequency)) * idf

#Calculate the length of every document vector for cosine similarity.
def calculate_document_norms(total_documents, inverted_index):
    squared_norms = defaultdict(float)

    for entry in inverted_index.find({}, {"postings": 1}):
        postings = entry.get("postings", [])
        document_frequency = len(postings)
        idf = inverse_document_frequency(
            total_documents,
            document_frequency,
        )

        for posting in postings:
            doc_id = posting["docId"]
            tf = posting["tf"]
            weight = term_weight(tf, idf)
            squared_norms[doc_id] += weight * weight

    return {
        doc_id: math.sqrt(value)
        for doc_id, value in squared_norms.items()
    }


def search_documents(
    query,
    documents,
    inverted_index,
    tokenizer,
    total_documents,
    document_norms,
):
    #Return faculty documents ranked with TF-IDF cosine similarity.
    query_terms = tokenizer(query)
    query_counts = Counter(query_terms)

    if not query_counts:
        return []

    scores = defaultdict(float)
    query_squared_norm = 0.0

    for term, query_tf in query_counts.items():
        index_entry = inverted_index.find_one({"term": term})

        # Terms absent from the corpus contribute no score.
        if index_entry is None:
            continue

        postings = index_entry.get("postings", [])
        document_frequency = len(postings)
        idf = inverse_document_frequency(
            total_documents,
            document_frequency,
        )
        query_weight = term_weight(query_tf, idf)
        query_squared_norm += query_weight * query_weight

        for posting in postings:
            document_weight = term_weight(posting["tf"], idf)
            scores[posting["docId"]] += (
                query_weight * document_weight
            )

    query_norm = math.sqrt(query_squared_norm)
    if query_norm == 0:
        return []

    ranked_ids = []

    for doc_id, dot_product in scores.items():
        document_norm = document_norms.get(doc_id, 0)

        if document_norm == 0:
            continue

        cosine_score = dot_product / (query_norm * document_norm)
        ranked_ids.append((doc_id, cosine_score))


    ranked_ids.sort(key=lambda item: item[1], reverse=True)

    if not ranked_ids:
        return []

    id_order = [doc_id for doc_id, _ in ranked_ids]
    score_by_id = dict(ranked_ids)
    found_documents = documents.find(
        {"_id": {"$in": id_order}}
    )
    documents_by_id = {
        document["_id"]: document
        for document in found_documents
    }

    results = []
    for doc_id in id_order:
        document = documents_by_id.get(doc_id)
        if document is None:
            continue

        results.append(
            {
                "docId": doc_id,
                "score": score_by_id[doc_id],
                "url": document["url"],
                "facultyName": document["facultyName"],
                "content": document["content"],
            }
        )

    return results

#Return a short portion of content near the first query word.
def make_snippet(content, query, length=180):
    clean_content = " ".join(str(content).split())
    query_words = re.findall(r"[a-z0-9]+", query.lower())
    lower_content = clean_content.lower()

    match_position = None
    for word in query_words:
        position = lower_content.find(word)
        if position != -1:
            match_position = position
            break

    if match_position is None:
        snippet = clean_content[:length]
        return snippet + ("..." if len(clean_content) > length else "")

    half_length = length // 2
    start = max(0, match_position - half_length)
    end = min(len(clean_content), start + length)
    snippet = clean_content[start:end]

    if start > 0:
        snippet = "..." + snippet
    if end < len(clean_content):
        snippet += "..."

    return snippet

#Display exactly five or fewer results for the requested page.
def display_page(results, query, page_number):
    total_pages = max(
        1,
        math.ceil(len(results) / PAGE_SIZE),
    )
    page_number = max(1, min(page_number, total_pages))

    start = (page_number - 1) * PAGE_SIZE
    end = start + PAGE_SIZE
    page_results = results[start:end]

    print(f"\nPage {page_number} of {total_pages}")
    print("-" * 80)

    for number, result in enumerate(
        page_results,
        start=start + 1,
    ):
        print(f"{number}. {result['facultyName']}")
        print(f"   Score: {result['score']:.4f}")
        print(f"   URL: {result['url']}")
        print(
            "   Snippet: "
            f"{make_snippet(result['content'], query)}"
        )
        print()

    return total_pages


def main():
    with MongoClient(
        MONGO_URI,
        serverSelectionTimeoutMS=5000,
    ) as client:
        db = client[DATABASE_NAME]
        documents = db["documents"]
        inverted_index = db["inverted_index"]

        total_documents = documents.count_documents({})
        if total_documents == 0:
            print("No documents found. Run parser.py first.")
            return

        tokenizer = stemTokenizer()
        document_norms = calculate_document_norms(
            total_documents,
            inverted_index,
        )

        while True:
            try:
                query = input(
                    "\nEnter a search query, or q to quit: "
                ).strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if query.lower() in {"q", "quit", "exit"}:
                break

            if not query:
                print("Please enter a query.")
                continue

            results = search_documents(
                query,
                documents,
                inverted_index,
                tokenizer,
                total_documents,
                document_norms,
            )

            if not results:
                print("No matching faculty pages were found.")
                continue

            page_number = 1

            while True:
                total_pages = display_page(
                    results,
                    query,
                    page_number,
                )

                try:
                    command = input(
                        "n=next, p=previous, b=new query, q=quit: "
                    ).strip().lower()
                except (EOFError, KeyboardInterrupt):
                    print()
                    return

                if command in {"q", "quit", "exit"}:
                    return
                if command in {"b", "back"}:
                    break
                if command in {"n", "next"}:
                    page_number = min(page_number + 1, total_pages)
                elif command in {"p", "previous", "prev"}:
                    page_number = max(page_number - 1, 1)


if __name__ == "__main__":
    main()
