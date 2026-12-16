FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY kbsync/ kbsync/
COPY main.py .
RUN useradd --create-home app && chown -R app /app
USER app
# `docker run -e API_KEY=... <image> main.py` -> runs once, exits 0
ENTRYPOINT ["python"]
CMD ["main.py"]
