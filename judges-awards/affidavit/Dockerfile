FROM rust:1.92-slim
WORKDIR /affidavit
COPY . .
RUN cargo build --release && cp target/release/affidavit /usr/local/bin/affidavit
ENTRYPOINT ["affidavit"]
