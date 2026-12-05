FROM python:3.12.8-slim-bookworm
WORKDIR /app
COPY src ./src
COPY data ./data
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
CMD ["python", "-m", "yubi_bond.cli", "data/sample_bonds.json"]
