"""Khởi tạo toàn bộ hệ thống: CSDL, dữ liệu, các agent và Coordinator."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse

from neo4j.exceptions import Neo4jError, ServiceUnavailable

from .agents.coordinator import Coordinator, CoordinatorConfig
from .agents.chatbot_agent import ChatbotAgent
from .agents.glucose_agent import GlucoseContextAgent, MockCGMAdapter
from .agents.intent_agent import IntentAgent
from .agents.knowledge_agent import KnowledgeAgent
from .agents.meal_planner import MealPlannerAgent
from .agents.predictor import GlucosePredictorAgent
from .agents.profile_agent import ProfileAgent
from .agents.recommender import RecommenderAgent
from .agents.report_composer import ReportComposer
from .agents.safety_agent import SafetyAgent
from .catalog import FoodCatalog
from .config import Settings
from .db import Database
from .kg.graph import KnowledgeGraph
from .kg.neo4j_graph import Neo4jKnowledgeGraph
from .llm.client import BaseLLM, NullLLM, build_llm
from .rag.generation import RagGeneration
from .rag.ranking import MODES
from .rag.retriever import Retriever
from .rag.health_chat import HealthChat


@dataclass
class Services:
    settings: Settings
    db: Database
    catalog: FoodCatalog
    kg: KnowledgeGraph | Neo4jKnowledgeGraph
    retriever: Retriever
    llm: BaseLLM
    coordinator: Coordinator
    health_chat: HealthChat


def build_services(
    settings: Settings | None = None,
    config: CoordinatorConfig | None = None,
    db: Database | None = None,
    llm: BaseLLM | None = None,
    cgm: MockCGMAdapter | None = None,
    audit: bool = True,
) -> Services:
    settings = settings or Settings()
    offline = settings.chatbot_offline or (settings.llm_provider == "none" and llm is None
                                           and not settings.rag_generation_enabled)
    if settings.rag_generation_enabled and settings.rag_retrieval_mode not in MODES:
        raise ValueError(f"Unsupported RAG_RETRIEVAL_MODE: {settings.rag_retrieval_mode}")
    db = db or Database(settings.db_path, audit=audit)
    catalog = FoodCatalog(settings.data_dir / "foods.json")
    source_kg = KnowledgeGraph(catalog, settings.data_dir / "kg_triples.json")
    if settings.kg_backend == "neo4j":
        if offline and urlparse(settings.neo4j_uri).hostname not in {"127.0.0.1", "::1", "localhost"}:
            raise ValueError("Offline chatbot requires a loopback Neo4j URI")
        if not settings.neo4j_password:
            raise ValueError("NEO4J_PASSWORD is required when KG_BACKEND=neo4j")
        try:
            kg = Neo4jKnowledgeGraph(
                source_kg, settings.neo4j_uri, settings.neo4j_user,
                settings.neo4j_password, settings.neo4j_database,
            )
        except (Neo4jError, ServiceUnavailable, OSError, TimeoutError) as exc:
            db.audit("startup", "services", "knowledge", "NEO4J_FALLBACK_NETWORKX", False, 0, type(exc).__name__)
            kg = source_kg
    elif settings.kg_backend == "networkx":
        kg = source_kg
    else:
        raise ValueError(f"Unsupported KG_BACKEND: {settings.kg_backend}")
    retriever = Retriever(settings.data_dir / "corpus")
    health_chat = HealthChat(settings.data_dir / "health_sources.json")
    llm = llm or build_llm(settings)
    route_llm = llm
    rag = None
    if settings.rag_generation_enabled and not offline:
        route_llm = NullLLM("Ra quyết định cục bộ trong profile RAG")
        generator = (llm if settings.rag_deepseek_enabled and llm.name == "deepseek"
                     and settings.llm_base_url.rstrip("/") == "https://api.deepseek.com" else route_llm)
        rag = RagGeneration(retriever, generator)
    if settings.prediction_model not in {"bayesian", "mlp"}:
        raise ValueError(f"Unsupported PREDICTION_MODEL: {settings.prediction_model}")



# // Nạp mô hình và truyền vào agent khi khởi động 
    deep_predictor = None
    if settings.prediction_model == "mlp":
        try:
            from .deep_learning.mlp import DeepLearningPredictor
            deep_predictor = DeepLearningPredictor()
        except (ImportError, OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
            db.audit("startup", "services", "glucose_predictor", "LOAD_M1", False, 0, type(exc).__name__)
    t = settings.safety
    agents = {
        "profile": ProfileAgent(db, catalog),
        "glucose_context": GlucoseContextAgent(db, cgm or MockCGMAdapter(), t.glucose_min_valid, t.glucose_max_valid),
        "intent": IntentAgent(route_llm, catalog),
        "meal_planner": MealPlannerAgent(catalog),
        "glucose_predictor": GlucosePredictorAgent(db, deep_predictor, settings.prediction_model),
        "recommender": RecommenderAgent(db, catalog, settings.reward, seed=settings.random_seed),
        "knowledge": KnowledgeAgent(kg, retriever),
        "safety": SafetyAgent(t, catalog, retriever),
        "report_composer": ReportComposer(route_llm),
    }
    coordinator = Coordinator(db, catalog, agents, settings, config)
    dialogue = None
    if offline:
        from .chat_dialogue import DialogueManager
        from .chat_nlu import LocalNLU

        classifier = None
        try:
            classifier = LocalNLU(settings.chatbot_model_dir)
        except (ImportError, OSError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            db.audit("startup", "services", "chatbot", "LOAD_LOCAL_NLU", False, 0, type(exc).__name__)
        dialogue = DialogueManager(coordinator, classifier)
    chat_llm = NullLLM("Chatbot ngoại tuyến") if offline else route_llm
    agents["chatbot"] = ChatbotAgent(chat_llm, health_chat, catalog, coordinator, rag, dialogue)
    return Services(settings, db, catalog, kg, retriever, llm, coordinator, health_chat)
