FROM python:3.12-slim

# The Vizlish wheel to install: a release address by default, or a wheel copied
# into wheels/ (--build-arg VIZLISH_WHEEL=wheels/<file>.whl).
ARG VIZLISH_WHEEL=https://github.com/Rishit-Reddy/vizlish/releases/download/v0.1.0b1/vizlish-0.1.0b1-py3-none-any.whl

# SciLifeLab Serve runs apps as a non-root user with id 1000.
RUN useradd --uid 1000 --create-home vizlish
WORKDIR /home/vizlish
COPY wheels/ wheels/
RUN pip install --no-cache-dir "$VIZLISH_WHEEL" && rm -rf wheels

COPY --chown=vizlish app.py start-script.sh ./
COPY --chown=vizlish example-projects/ example-projects/
USER vizlish

# Projects are read from here; mount the storage holding them at this path.
ENV VIZLISH_PROJECTS=/home/vizlish/projects
EXPOSE 8501
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"
ENTRYPOINT ["./start-script.sh"]
