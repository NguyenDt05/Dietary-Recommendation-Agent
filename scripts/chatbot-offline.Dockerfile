FROM python:3.13-slim
RUN python -m pip install --no-cache-dir fastapi uvicorn pydantic numpy networkx neo4j httpx scikit-learn pytest
ARG WITH_TORCH=1
RUN if [ "$WITH_TORCH" = "1" ]; then python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch>=2.5,<3"; fi
ENV PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 LLM_PROVIDER=none CHATBOT_OFFLINE=true RAG_DEEPSEEK_ENABLED=false RAG_GENERATION_ENABLED=false KG_BACKEND=networkx PREDICTION_MODEL=bayesian
WORKDIR /workspace
