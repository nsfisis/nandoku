FROM ubuntu:24.04

WORKDIR /magi

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        build-essential \
        ca-certificates \
        git \
        ruby

COPY . .

RUN make
CMD ["make", "test"]
