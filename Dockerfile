FROM python:3.12.8-slim-bookworm
WORKDIR /app
COPY requirements.lock .
RUN python -m pip install --no-cache-dir -r requirements.lock
COPY src ./src
COPY data ./data
COPY benchmarks ./benchmarks
COPY tests ./tests
COPY Makefile .
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
CMD ["python", "-m", "yubi_bond.cli", "data/sample_bonds.json"]
