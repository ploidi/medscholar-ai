FROM debian:trixie-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates python3 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY medscholar ./medscholar
COPY data ./data
RUN useradd --system --uid 10001 medscholar && mkdir -p /app/var && chown 10001 /app/var
USER 10001
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8000
ENTRYPOINT ["python3", "-m", "medscholar"]
CMD ["serve", "--host", "0.0.0.0", "--public-demo"]
