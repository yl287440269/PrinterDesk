FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PRINTERDESK_DATA=/data
WORKDIR /app
RUN groupadd --gid 10001 printerdesk && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin printerdesk \
    && mkdir -p /data && chown 10001:10001 /data && chmod 700 /data
COPY --chown=10001:10001 app.py snmp.py healthcheck.py /app/
COPY --chown=10001:10001 web/ /app/web/
USER 10001:10001
EXPOSE 8765/tcp
CMD ["python", "/app/app.py", "--port", "8765", "--listen", "0.0.0.0"]
