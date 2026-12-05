FROM python:3.12.8-slim-bookworm
WORKDIR /app
RUN python -m pip install --no-cache-dir numpy==2.3.5
COPY src ./src
COPY data ./data
COPY benchmarks ./benchmarks
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
CMD ["python", "-m", "yubi_bond.cli", "data/sample_bonds.json"]
