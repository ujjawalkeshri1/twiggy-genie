FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY frontend/streamlit_app.py /app/streamlit_app.py
COPY frontend/public /app/public
COPY backend/app /app/app
COPY .streamlit /app/.streamlit
EXPOSE 8501
CMD ["streamlit", "run", "streamlit_app.py", "--server.address=0.0.0.0", "--server.port=8501"]
