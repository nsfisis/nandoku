FROM python:3.12-slim
# pip の版は言語仕様の一部である。23.1〜25.0 では 3×5 に答えが無い(remarks.markdown 参照)。
RUN pip install -q pip==26.0.1
WORKDIR /w
COPY . .
CMD ["./all.sh"]
