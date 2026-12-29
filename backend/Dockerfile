ARG KUBECTL_VERSION=v1.35.0
FROM registry.k8s.io/kubectl:${KUBECTL_VERSION} AS kubectl
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=kubectl /bin/kubectl /usr/local/bin/kubectl
ENV HOME=/tmp
COPY app app
USER 10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
