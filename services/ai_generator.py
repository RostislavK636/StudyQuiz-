# services/ai_generator.py
import requests
import json
from config import HF_TOKEN

# flan-t5-large стабильно работает без платного Inference Endpoint
API_URL = "https://api-inference.huggingface.co/models/google/flan-t5-large"


def _generate_fallback_questions(topic_name: str, num_questions: int):
    templates = [
        f"Что такое {topic_name}?",
        f"Какие основные принципы {topic_name}?",
        f"В чем заключается суть {topic_name}?",
        f"Какие характеристики имеет {topic_name}?",
        f"Как применяется {topic_name}?",
    ]
    options = [
        ["Правильный ответ", "Неправильный 1", "Неправильный 2", "Неправильный 3"],
        ["Да", "Нет", "Частично", "Зависит от ситуации"],
        ["Первый вариант", "Второй вариант", "Третий вариант", "Четвертый вариант"],
    ]
    return [
        {
            "question": templates[i % len(templates)],
            "options": options[i % len(options)],
            "correct_answer": options[i % len(options)][0],
        }
        for i in range(num_questions)
    ]


def _query_hf(prompt: str):
    headers = {"Authorization": f"Bearer {HF_TOKEN}"}
    payload = {"inputs": prompt, "parameters": {"max_new_tokens": 300, "temperature": 0.7}}
    try:
        r = requests.post(API_URL, headers=headers, json=payload, timeout=60)
        r.raise_for_status()
        data = r.json()
        if isinstance(data, list) and data and "generated_text" in data[0]:
            return data[0]["generated_text"]
        return str(data)
    except Exception as e:
        print(f"Ошибка HuggingFace API: {e}")
        return ""


def generate_questions(topic_name: str, num_questions: int = 5):
    prompt = (
        f"Создай {num_questions} коротких тестовых вопросов по теме «{topic_name}».\n"
        "Формат строго JSON:\n"
        "[{\"question\": \"...\", \"options\": [\"...\",\"...\",\"...\",\"...\"], "
        "\"correct_answer\": \"один из вариантов\"}]"
    )

    try:
        raw = _query_hf(prompt)
        data = json.loads(raw)
        if isinstance(data, list) and all("question" in d and "options" in d and "correct_answer" in d for d in data):
            return data[:num_questions]
        raise ValueError("Ответ не в формате JSON")
    except Exception as e:
        print(f"Используется локальный генератор, ошибка: {e}")
        return _generate_fallback_questions(topic_name, num_questions)
