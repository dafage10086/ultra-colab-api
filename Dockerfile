FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY config.example.json ./
ENV ULTRA_COLAB_HOST=0.0.0.0 \
    ULTRA_COLAB_PORT=8790 \
    ULTRA_NO_BROWSER=1
EXPOSE 8790
CMD ["python", "-m", "app.main"]
