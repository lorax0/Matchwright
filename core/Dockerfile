# Two images from one file:
#   default target: the hardened CLI (no network, read-only, non-root)
#     docker build -t matchwright core
#     docker run --rm --network none --user 10000 -v "$PWD/io:/io" matchwright \
#         --input /io/data.json --output /io/result.json
#   api: the FastAPI backend used by docker-compose.yml
#     docker build --target api -t matchwright-api core
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY matchwright ./matchwright
RUN pip install --no-cache-dir . && python -c "import ortools.sat.python.cp_model"

FROM base AS api
RUN pip install --no-cache-dir ".[api]"
COPY examples ./examples
ENV MATCHWRIGHT_EXAMPLES=/app/examples
USER 10000
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
CMD ["uvicorn", "matchwright.api:app", "--host", "0.0.0.0", "--port", "8000"]

FROM base AS cli
USER 10000
ENTRYPOINT ["matchwright"]
