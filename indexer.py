import pprint
import nltk
import pymongo
from nltk import word_tokenize
from nltk.stem import PorterStemmer
from nltk.corpus import stopwords
from pymongo import MongoClient

nltk.download("stopwords")
nltk.download("punkt_tab")

class stemTokenizer:
  def __init__(self):
    self.stemmer = PorterStemmer()
    self.stopWords = set(stopwords.words("english"))

  def __call__(self, doc):
    tokens = word_tokenize(doc.lower()) #convert to lowercase
    return [self.stemmer.stem(t) for t in tokens if t.isalnum() and t not in self.stopWords] #only return stemmed tokens not in stop word list, remove punctuation

def buildIndex(documents, inverted_index):
  tokenizer = stemTokenizer()

  #Remove old index entries before rebuilding
  inverted_index.delete_many({})

  #Create outer dictionary to store terms
  indexData = {}

  for doc in documents.find():
    docId = doc["_id"]
    content = doc["content"]

    #iterate through content, created a dictionary value for every new term
    for pos, term in enumerate(tokenizer(content)):
      #within indexData value is another dictionary containing {docId, [positions]}
      #{term: {docId: [pos1, pos 2, etc.]}}
        if term not in indexData:
          indexData[term] = {}

        #add term positions list in nested dictionary
        if docId not in indexData[term]:
          indexData[term][docId] = []

        indexData[term][docId].append(pos)

  #create a postings list per document containing the term
  for term, docsDict in indexData.items():
    postings = [
      {"docId": docId,
      "tf": len(positions),
      "positions": positions}
      for docId, positions in docsDict.items()
    ]

  #insert term and postings list into the inverted index
    inverted_index.update_one(
      {"term": term},
      {"$set": {"term": term, "postings": postings}},
      upsert=True,
    )


client = MongoClient(host="localhost", port=27017)
db = client["ProfSearch"]
documents = db["documents"]
inverted_index = db["inverted_index"]


if __name__ == "__main__":
  buildIndex(documents, inverted_index)

#print documents to test
for doc in inverted_index.find().limit(3):
  pprint.pprint(doc)
