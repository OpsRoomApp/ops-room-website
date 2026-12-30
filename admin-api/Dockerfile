FROM python:3.12-alpine

WORKDIR /app

# Local voice provider (provider=local) runs espeak-ng inside the container.
# font-dejavu supplies the DejaVu Sans fonts used by the /flightwatch map.
RUN apk add --no-cache espeak-ng font-dejavu

# Install only what we need
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Run with uvicorn. --no-access-log (round 3): uvicorn's access line writes the
# socket address and the query string of every request. Application logs stay
# on. nginx logs one privacy line per request (no IP, no query string).
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--log-level", "info", "--no-access-log"]
