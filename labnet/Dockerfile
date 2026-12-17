FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
        iproute2 iptables tcpdump procps iputils-ping net-tools ethtool sqlite3 \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir numpy matplotlib
WORKDIR /app
CMD ["sleep", "infinity"]
