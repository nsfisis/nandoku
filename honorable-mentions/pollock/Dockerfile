# Environment for running the entry. apt needs the network at build time only;
# nothing does at run time (checked with docker run --network none).
FROM ubuntu:24.04

# numpy comes from apt. No pip, no outside network.
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-numpy \
 && apt-get clean \
 && find /var/lib/apt/lists -type f -delete

WORKDIR /work
COPY . /work

# By default, run the tour of the samples (about a minute)
CMD ["python3", "demo.py"]
