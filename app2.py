from fastapi import (
    FastAPI,
    Request,
    UploadFile,
    File,
    Form
)

from fastapi.templating import (
    Jinja2Templates
)

from fastapi.responses import (
    FileResponse
)

import os
import uuid
import fitz
import re

from openai import OpenAI
from dotenv import load_dotenv

from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer
)

from reportlab.lib.styles import (
    getSampleStyleSheet
)


load_dotenv()

app = FastAPI()

templates = Jinja2Templates(
    directory="templates"
)

UPLOAD_FOLDER = "uploads"

os.makedirs(
    UPLOAD_FOLDER,
    exist_ok=True
)

client = OpenAI(

    base_url=
    "https://openrouter.ai/api/v1",

    api_key=
    os.getenv(
        "OPENROUTER_API_KEY"
    )
)

latest_report = {}


def extract_resume_text(
    pdf_path
):

    text = ""

    pdf_document = fitz.open(
        pdf_path
    )

    for page in pdf_document:

        text += (
            page.get_text()
        )

    return text



def generate_questions(
    resume_text,
    role,
    difficulty
):

    prompt = f"""
You are an expert
interview coach.

Based on this resume:

{resume_text}

Generate 8 realistic
interview questions for:

{role}

Difficulty level:
{difficulty}

Rules:

If difficulty is EASY:
- ask beginner-level questions
- basic concepts
- simple behavioral questions

If difficulty is MEDIUM:
- balanced interview
- realistic company-level questions
- moderate technical depth

If difficulty is HARD:
- challenging interview questions
- deeper technical thinking
- situational problem solving
- tougher resume-based questions

If difficulty is EXPERT:
- FAANG / Big 4 / top-tier level
- very advanced technical depth
- difficult behavioral scenarios
- case-study style questions
- deep domain expertise

Always personalize
questions using the
candidate's resume.

Mix:
- technical
- behavioral
- resume-specific

Return ONLY questions.
One per line.
"""

    response = (
        client.chat.completions.create(

            model=
            "openai/gpt-4o-mini",

            messages=[
                {
                    "role":
                    "user",

                    "content":
                    prompt
                }
            ]
        )
    )

    return (
        response
        .choices[0]
        .message.content
    )



def evaluate_interview(
    questions,
    answers,
    role
):

    qa_text = ""

    for q, a in zip(
        questions,
        answers
    ):

        qa_text += f"""

Question:
{q}

Answer:
{a}

"""

    prompt = f"""
You are an expert
interview evaluator.

Role:
{role}

Evaluate this interview:

{qa_text}

Be realistic and strict.

Return your response
in EXACT format:

OVERALL_SCORE:
84/100

QUESTION_FEEDBACK:

Q1
Score: 8/10
Feedback: Strong answer.

Q2
Score: 7/10
Feedback: Needs examples.

STRENGTHS:
- Technical knowledge
- Communication
- Clarity

WEAKNESSES:
- Confidence
- Metrics
- Structure

HIRING_RECOMMENDATION:
Likely to clear first-round interviews.
"""

    response = (
        client.chat.completions.create(

            model=
            "openai/gpt-4o-mini",

            messages=[
                {
                    "role":
                    "user",

                    "content":
                    prompt
                }
            ]
        )
    )

    return (
        response
        .choices[0]
        .message.content
    )


def parse_evaluation(
    evaluation
):

    score_match = re.search(
        r"OVERALL_SCORE:\s*(.*)",
        evaluation
    )

    overall_score = (
        score_match.group(1)
        if score_match
        else "N/A"
    )

    strengths = re.findall(
        r"STRENGTHS:\s*((?:- .*\n?)*)",
        evaluation
    )

    weaknesses = re.findall(
        r"WEAKNESSES:\s*((?:- .*\n?)*)",
        evaluation
    )

    recommendation = re.search(
        r"HIRING_RECOMMENDATION:\s*(.*)",
        evaluation,
        re.DOTALL
    )

    question_feedback = re.findall(
        r"(Q\d+.*?)((?=Q\d+)|(?=STRENGTHS:))",
        evaluation,
        re.DOTALL
    )

    parsed_questions = []

    for q in question_feedback:

        parsed_questions.append(
            q[0].strip()
        )

    return {

        "overall_score":
        overall_score,

        "strengths":
        strengths[0].split("\n")
        if strengths else [],

        "weaknesses":
        weaknesses[0].split("\n")
        if weaknesses else [],

        "recommendation":
        recommendation.group(1)
        if recommendation
        else "",

        "question_feedback":
        parsed_questions
    }


@app.get("/")
async def home(
    request: Request
):

    return templates.TemplateResponse(
        request=request,
        name="index.html"
    )


@app.post("/upload")
async def upload_resume(
    request: Request,
    role: str = Form(...),
    difficulty: str = Form(...),
    resume: UploadFile = File(...)
):

    unique_filename = (
        f"{uuid.uuid4()}_"
        f"{resume.filename}"
    )

    file_path = os.path.join(
        UPLOAD_FOLDER,
        unique_filename
    )

    with open(
        file_path,
        "wb"
    ) as file:

        content = await resume.read()

        file.write(
            content
        )

    resume_text = (
        extract_resume_text(
            file_path
        )
    )

    questions_text = (
        generate_questions(
            resume_text,
            role,
            difficulty
        )
    )

    questions = [

        q.strip()

        for q in
        questions_text.split(
            "\n"
        )

        if q.strip()
    ]

    return templates.TemplateResponse(

        request=request,

        name="interview.html",

        context={

            "role":
            role,

            "questions":
            questions
        }
    )



@app.post("/evaluate")
async def evaluate_answers(

    request: Request,

    role: str = Form(...),

    question: list[str] = Form(...),

    answer: list[str] = Form(...)

):

    global latest_report

    evaluation = (
        evaluate_interview(
            question,
            answer,
            role
        )
    )

    parsed = parse_evaluation(
        evaluation
    )

    latest_report = {

        "role":
        role,

        "overall_score":
        parsed[
            "overall_score"
        ],

        "strengths":
        parsed[
            "strengths"
        ],

        "weaknesses":
        parsed[
            "weaknesses"
        ],

        "recommendation":
        parsed[
            "recommendation"
        ],

        "question_feedback":
        parsed[
            "question_feedback"
        ]
    }

    return templates.TemplateResponse(

        request=request,

        name="results.html",

        context={

            "role":
            role,

            **parsed
        }
    )


@app.get(
    "/download-report"
)
async def download_report():

    global latest_report

    file_path = (
        "interview_report.pdf"
    )

    doc = SimpleDocTemplate(
        file_path
    )

    styles = (
        getSampleStyleSheet()
    )

    story = []

    story.append(
        Paragraph(
            "Interview AI Report",
            styles["Title"]
        )
    )

    story.append(
        Spacer(1, 20)
    )

    story.append(
        Paragraph(
            f"Role: {latest_report.get('role', 'N/A')}",
            styles["Heading2"]
        )
    )

    story.append(
        Paragraph(
            f"Overall Score: {latest_report.get('overall_score', 'N/A')}",
            styles["Heading2"]
        )
    )

    story.append(
        Spacer(1, 12)
    )

    story.append(
        Paragraph(
            "Question Performance",
            styles["Heading2"]
        )
    )

    for item in latest_report.get(
        "question_feedback",
        []
    ):

        story.append(
            Paragraph(
                item,
                styles["BodyText"]
            )
        )

    story.append(
        Spacer(1, 12)
    )

    story.append(
        Paragraph(
            "Strengths",
            styles["Heading2"]
        )
    )

    for item in latest_report.get(
        "strengths",
        []
    ):

        if item.strip():

            story.append(
                Paragraph(
                    item,
                    styles["BodyText"]
                )
            )

    story.append(
        Spacer(1, 12)
    )

    story.append(
        Paragraph(
            "Areas to Improve",
            styles["Heading2"]
        )
    )

    for item in latest_report.get(
        "weaknesses",
        []
    ):

        if item.strip():

            story.append(
                Paragraph(
                    item,
                    styles["BodyText"]
                )
            )

    story.append(
        Spacer(1, 12)
    )

    story.append(
        Paragraph(
            "Hiring Recommendation",
            styles["Heading2"]
        )
    )

    story.append(
        Paragraph(
            latest_report.get(
                "recommendation",
                "N/A"
            ),
            styles["BodyText"]
        )
    )

    doc.build(
        story
    )

    return FileResponse(

        file_path,

        media_type=
        "application/pdf",

        filename=
        "Interview_Report.pdf"
    )


if __name__ == "__main__":

    import uvicorn

    uvicorn.run(
        "app2:app",
        host="127.0.0.1",
        port=8000,
        reload=True
    )