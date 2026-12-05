FROM postgres:18

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       postgresql-18-pgvector=0.8.7-2.pgdg13+1 \
    && rm -rf /var/lib/apt/lists/*
