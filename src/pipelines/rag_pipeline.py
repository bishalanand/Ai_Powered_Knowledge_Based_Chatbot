
from src.retrieval.retriever import get_retriever
from src.llm.chatbot import create_chatbot


def build_rag_pipeline(user_id: str, doc_id: str):

    retriever = get_retriever(
        user_id=user_id,
        doc_id=doc_id
    )

    return create_chatbot(retriever)
