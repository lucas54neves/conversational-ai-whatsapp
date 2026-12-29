FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml .
COPY src/ src/
RUN pip install --no-cache-dir .
RUN useradd --system --no-create-home app
USER app
EXPOSE 8000
CMD ["nutrition-tools"]
