FROM python:3.12-slim

WORKDIR /usr/app

# Install dependencies first, so Docker can cache this layer between code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the app
COPY . .

EXPOSE 8000
CMD [ "python", "main.py" ]
