FROM mcr.microsoft.com/playwright/python:v1.56.0-noble
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py panel.html dota.json ./
ENV DATA_DIR=/data PORT=8080
CMD ["python","-u","main.py"]
