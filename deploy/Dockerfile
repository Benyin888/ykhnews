FROM python:3.12-slim

# 只用到标准库，所以没有 pip install 这一步
WORKDIR /app
COPY aggregator.py sources.py build_static.py ./
COPY static ./static
COPY deploy/loop.sh /usr/local/bin/loop.sh

RUN chmod +x /usr/local/bin/loop.sh && mkdir -p /site

ENV PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    BUILD_INTERVAL=21600 \
    TZ=Asia/Shanghai

VOLUME ["/site"]
CMD ["/usr/local/bin/loop.sh"]
