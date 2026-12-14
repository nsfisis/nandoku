# Build needs apt; running needs no network (docker run --network none).
FROM ubuntu:24.04

RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-numpy \
 && apt-get clean \
 && find /var/lib/apt/lists -type f -delete

WORKDIR /work
COPY . /work

# By default, solve every sample and check the answers.
CMD ["python3", "verify_samples.py"]
