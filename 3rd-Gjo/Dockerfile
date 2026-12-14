FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*
WORKDIR /entry
COPY . .
# quines: output == source; relays: output == the next program, around the cycle
CMD ["sh", "verify.sh"]
