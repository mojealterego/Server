FROM python:3.12-slim
RUN addgroup --system --gid 10001 omega-cas && adduser --system --uid 10001 --ingroup omega-cas omega-cas
WORKDIR /opt/omega-server
COPY atlas /opt/omega-server/atlas
USER 10001:10001
ENTRYPOINT ["python3", "/opt/omega-server/atlas/native_cas_gateway.py"]

