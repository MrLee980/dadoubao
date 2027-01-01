# Offline equivalent of the official linux/amd64 python:3.14-slim-trixie layers.
# sha256:8548aabd3961a19911cca28aabb3791b9301a018a99af27e5105b49db1b15b12
FROM scratch
ADD layer0.tar.gz /
ADD layer1.tar.gz /
ADD layer2.tar.gz /
ADD layer3.tar.gz /
ENV PATH=/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin LANG=C.UTF-8 STATE_DIR=/data PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app
COPY NotoSansCJK-Regular.ttc /usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc
COPY fonts-license /usr/share/doc/fonts-noto-cjk/copyright
COPY wheels/ /wheels/
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --no-index --find-links=/wheels -r requirements.txt && python -m pip check
COPY archive/ ./archive/
COPY maintenance/ ./maintenance/
COPY manage.py ./
COPY web/dist/ ./web/dist/
COPY ops/ ./ops/
RUN chmod -R a+rX /app /usr/share/fonts/opentype/noto && mkdir -p /data && touch /data/.dadoubao && chown -R 10001:10001 /data && chmod 700 /data
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=6s --start-period=30s --retries=3 CMD ["python","ops/health.py"]
CMD ["sh","ops/start.sh"]
