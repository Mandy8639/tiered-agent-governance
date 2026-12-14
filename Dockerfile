FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY eval_gov ./eval_gov

RUN pip install --no-cache-dir .

EXPOSE 8000

CMD ["uvicorn", "tiered_governance.api:app", "--host", "0.0.0.0", "--port", "8000"]
