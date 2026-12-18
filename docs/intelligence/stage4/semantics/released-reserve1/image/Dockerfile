FROM python:3.12.14-slim-trixie@sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f
WORKDIR /opt/evaluation
COPY requirements.txt requirements-semantic.txt wheels.sha256 ./
RUN --mount=type=bind,source=wheels,target=/opt/evaluation/wheels,readonly \
    sha256sum --check --quiet wheels.sha256 && \
    python -I -m venv --without-pip /opt/runtime && \
    python -I -m pip --python /opt/runtime/bin/python install --no-index --disable-pip-version-check --no-cache-dir --no-compile \
        --find-links=/opt/evaluation/wheels -r requirements.txt -r requirements-semantic.txt && \
    python -I -m pip --python /opt/runtime/bin/python check && \
    /opt/runtime/bin/python -I -B -c "import onnxruntime,numpy,tokenizers,pydantic,fastapi"
USER 1000:1000
WORKDIR /tmp
ENTRYPOINT ["/usr/bin/env","-i","PATH=/opt/runtime/bin:/usr/bin:/bin","HOME=/tmp","LANG=C.UTF-8","/opt/runtime/bin/python","-I","-B"]
