FROM node:24-bookworm-slim AS frontend
WORKDIR /ui
COPY UI/package*.json ./
RUN npm ci --no-audit --no-fund
COPY UI/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates unixodbc \
    && curl -fsSL https://packages.microsoft.com/config/debian/12/packages-microsoft-prod.deb -o /tmp/microsoft.deb \
    && dpkg -i /tmp/microsoft.deb && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 \
    && rm -rf /var/lib/apt/lists/* /tmp/microsoft.deb
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY API ./API
COPY Data/__init__.py Data/database.py Data/local_data.py ./Data/
COPY ["Programming Objects/ProgrammingObjects.sql", "./Programming Objects/ProgrammingObjects.sql"]
COPY --from=frontend /ui/dist ./UI/dist
ENV DB_BACKEND=sqlserver
EXPOSE 8000
CMD ["python","-m","uvicorn","API.main_apis:app","--host","0.0.0.0","--port","8000","--no-access-log"]
