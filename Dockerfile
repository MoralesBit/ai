# Usamos una imagen de Python ligera
FROM python:3.9-slim

# Creamos una carpeta de trabajo
WORKDIR /app

# Copiamos los archivos necesarios
COPY requirements.txt .
COPY app.py .

# Instalamos las librerías
RUN pip install --no-cache-dir -r requirements.txt

# Puerto 7860 para Hugging Face
EXPOSE 7860

# Comando para iniciar la app de Gradio
CMD ["python", "app.py"]
