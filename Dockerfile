FROM python:3.11-slim

WORKDIR /app
ARG INSTALL_METASPLOIT=0

# Install system packages needed for PTY terminal
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash curl nmap net-tools iputils-ping tcpdump john procps openssl \
    && rm -rf /var/lib/apt/lists/*

# Python deps
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# App source
COPY backend/ ./backend/
COPY frontend/ ./frontend/
COPY labs/ ./labs/
COPY seed_data.py ./seed_data.py
COPY docker-entrypoint.sh ./docker-entrypoint.sh

# Bundle vendor assets locally (no CDN at runtime)
RUN mkdir -p /app/frontend/vendor/webfonts
RUN BASE=https://cdn.jsdelivr.net/npm && \
    curl -fsSL $BASE/bootstrap@5.3.3/dist/css/bootstrap.min.css -o /app/frontend/vendor/bootstrap.min.css && \
    curl -fsSL $BASE/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js -o /app/frontend/vendor/bootstrap.bundle.min.js && \
    curl -fsSL $BASE/xterm@5.3.0/css/xterm.css -o /app/frontend/vendor/xterm.css && \
    curl -fsSL $BASE/xterm@5.3.0/lib/xterm.js -o /app/frontend/vendor/xterm.js && \
    curl -fsSL $BASE/xterm-addon-fit@0.8.0/lib/xterm-addon-fit.js -o /app/frontend/vendor/addon-fit.js && \
    curl -fsSL $BASE/xterm-addon-web-links@0.9.0/lib/xterm-addon-web-links.js -o /app/frontend/vendor/addon-web-links.js && \
    curl -fsSL $BASE/chart.js@4.4.3/dist/chart.umd.min.js -o /app/frontend/vendor/chart.umd.min.js
RUN FA=https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.0 && \
    curl -fsSL $FA/css/all.min.css -o /app/frontend/vendor/fa.min.css && \
    curl -fsSL $FA/webfonts/fa-solid-900.woff2 -o /app/frontend/vendor/webfonts/fa-solid-900.woff2 && \
    curl -fsSL $FA/webfonts/fa-regular-400.woff2 -o /app/frontend/vendor/webfonts/fa-regular-400.woff2 && \
    curl -fsSL $FA/webfonts/fa-brands-400.woff2  -o /app/frontend/vendor/webfonts/fa-brands-400.woff2
# Fix font-awesome webfont paths in bundled CSS
RUN sed -i 's|../webfonts/|/vendor/webfonts/|g' /app/frontend/vendor/fa.min.css

# Metasploit tools are optional because they add a large build/runtime footprint.
# Enable with: INSTALL_METASPLOIT=1 docker compose up -d --build
RUN if [ "$INSTALL_METASPLOIT" = "1" ]; then \
      curl -fsSL https://raw.githubusercontent.com/rapid7/metasploit-omnibus/master/config/templates/metasploit-framework-wrappers/msfupdate.erb -o msfinstall && \
      chmod +x msfinstall && \
      ./msfinstall && \
      rm -f msfinstall; \
    else \
      echo "Skipping Metasploit install. Set INSTALL_METASPLOIT=1 to include msfconsole."; \
    fi

RUN mkdir -p /app/data
RUN chmod +x /app/docker-entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["/app/docker-entrypoint.sh"]
