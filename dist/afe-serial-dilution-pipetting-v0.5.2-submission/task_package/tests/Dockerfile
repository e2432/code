FROM python:3.11-slim
WORKDIR /tests
COPY . /tests/
RUN chmod +x /tests/test.sh
RUN useradd --create-home --uid 10002 afe
USER afe
