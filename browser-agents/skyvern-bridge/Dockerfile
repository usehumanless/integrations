FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .
ENV PORT=8787
EXPOSE 8787
USER nobody
CMD ["humanless-skyvern-bridge"]
