FROM python:3.11-slim
ENV MUJOCO_GL=disable
RUN pip install --no-cache-dir mujoco==3.3.0
WORKDIR /tests
COPY . /tests/
RUN chmod +x /tests/test.sh
RUN useradd --create-home --uid 10002 afe \
    && mkdir -p /logs/verifier /run/dilution /run/afe-verifier \
    && chown -R afe:afe /logs /run/dilution /run/afe-verifier
USER afe
