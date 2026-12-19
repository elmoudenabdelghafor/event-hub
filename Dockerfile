FROM python:3.11-slim-bookworm
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY libs libs
COPY contracts contracts
COPY gateway gateway
COPY services/catalog services/catalog
COPY services/booking services/booking
COPY services/payment services/payment
COPY services/notification services/notification
COPY services/reporting services/reporting
COPY functions functions
ENTRYPOINT ["python","-m","uvicorn","--host","0.0.0.0","--port","8000","--no-access-log","--log-level","warning"]
