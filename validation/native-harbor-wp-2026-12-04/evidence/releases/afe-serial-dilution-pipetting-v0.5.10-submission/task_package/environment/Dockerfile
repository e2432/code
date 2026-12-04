FROM python:3.11-slim
WORKDIR /work
COPY input/ /work/input/
COPY tools/ /work/tools/
RUN chmod +x /work/tools/check_submission.py
RUN useradd --create-home --uid 10001 afe \
    && mkdir -p /work/output \
    && chown -R afe:afe /work/output
USER afe
