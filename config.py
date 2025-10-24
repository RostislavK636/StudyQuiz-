import os
from dotenv import load_dotenv

# Загружаем переменные из .env файла
load_dotenv()

# Токены из переменных окружения
HF_TOKEN = os.getenv('HUGGINGFACE_TOKEN')
BOT_TOKEN = os.getenv('TELEGRAM_TOKEN')

# Другие настройки (если есть)
DB_PATH = os.getenv('DB_PATH')
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')