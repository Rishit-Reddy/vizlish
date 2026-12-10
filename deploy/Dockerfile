FROM python:3.12-slim

# The release wheel by default; pass --build-arg VIZLISH_WHEEL=<url> for another release.
ARG VIZLISH_WHEEL=https://github.com/Rishit-Reddy/vizlish/releases/download/v0.1.0b1/vizlish-0.1.0b1-py3-none-any.whl
RUN pip install --no-cache-dir "$VIZLISH_WHEEL" \
 && useradd --uid 1000 --create-home vizlish

COPY app.py /app/app.py
USER vizlish
ENV VIZLISH_PROJECTS=/projects
EXPOSE 8501
CMD ["vizlish", "run", "/app/app.py", \
     "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true", \
     "--global.developmentMode=false", "--browser.gatherUsageStats=false"]
