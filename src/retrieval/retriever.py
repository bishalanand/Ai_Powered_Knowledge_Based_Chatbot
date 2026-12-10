
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_pinecone import PineconeVectorStore

from src.config.config import settings

embeddings = HuggingFaceEmbeddings(
    model_name="sentence-transformers/all-MiniLM-L6-v2"
)


def get_retriever(user_id: str, doc_id: str):
    """
    Retrieve chunks only from the authenticated user's
    namespace and the selected document.
    """

    namespace = f"user_{user_id.replace('-', '')}"

    vectorstore = PineconeVectorStore(
        index_name=settings.PINECONE_INDEX_NAME,
        embedding=embeddings,
        namespace=namespace
    )

    return vectorstore.as_retriever(
        search_kwargs={
            "k": 5,
            "filter": {
                "doc_id": doc_id
            }
        }
    )
