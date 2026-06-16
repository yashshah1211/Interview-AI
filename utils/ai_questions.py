from openai import OpenAI
from dotenv import load_dotenv

import os

load_dotenv()

client = OpenAI(
    api_key=os.getenv(
        "OPENROUTER_API_KEY"
    ),
    base_url="https://openrouter.ai/api/v1"
)


def generate_questions(
    resume_text,
    role
):

    prompt = f"""
    You are an interview coach.

    Based on this resume:

    {resume_text}

    Generate 8 interview
    questions for a
    {role} role.

    Mix:
    - technical questions
    - behavioral questions
    - resume-specific questions

    Keep them realistic.

    Return ONLY questions.
    """

    response = client.chat.completions.create(
        model="openai/gpt-4o-mini",
        messages=[
            {
                "role":
                "user",

                "content":
                prompt
            }
        ]
    )

    return response.choices[
        0
    ].message.content