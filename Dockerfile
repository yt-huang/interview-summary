FROM python:3.12-alpine
RUN pip install pymysql
WORKDIR /app
COPY . /app
EXPOSE 8030
ENV PORT=8030
CMD ["python3", "server/server.py"]
