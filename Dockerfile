FROM python:3.13-alpine

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY engine/ engine/
COPY server/ server/
COPY web/ web/

RUN mkdir -p /app/data

EXPOSE 8766
CMD ["python", "server/server.py"]
