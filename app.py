import os, io, json, re
from flask import Flask, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename
from openai import OpenAI
from pypdf import PdfReader
from docx import Document
from youtube_transcript_api import YouTubeTranscriptApi

app = Flask(__name__, static_folder="static")
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
ALLOWED = {"pdf","docx","txt"}

def extract_text(file):
    name = secure_filename(file.filename)
    ext = name.rsplit(".",1)[-1].lower()
    if ext == "pdf":
        reader = PdfReader(file)
        return "\\n".join(p.extract_text() or "" for p in reader.pages)
    if ext == "docx":
        doc = Document(file)
        return "\\n".join(p.text for p in doc.paragraphs)
    if ext == "txt":
        return file.read().decode("utf-8", errors="ignore")
    raise ValueError("Please upload a PDF, DOCX, or TXT file.")

def youtube_text(url):
    match = re.search(r"(?:youtu\\.be/|youtube\\.com/(?:watch\\?v=|embed/|shorts/))([\\w-]{11})",url)
    if not match:
        raise ValueError("That doesn't look like a valid YouTube video link.")
    video_id = match.group(1)
    try:
        transcript = YouTubeTranscriptApi().fetch(video_id)
        return "\\n".join(item.text for item in transcript)
    except Exception:
        raise ValueError("Transcript unavailable for this video. Try a video with captions, or upload your notes/transcript.")

def ask_ai(prompt):
    response = client.responses.create(
        model=os.getenv("OPENAI_MODEL","gpt-4.1-mini"),
        input=prompt
    )
    return response.output_text

@app.route("/")
def home():
    return send_from_directory("static","index.html")

@app.route("/api/explain", methods=["POST"])
def explain():
    try:
        content = request.form.get("text","").strip()
        yt = request.form.get("youtube","").strip()
        if "file" in request.files and request.files["file"].filename:
            content += "\\n\\n" + extract_text(request.files["file"])
        if yt:
            content += "\\n\\nYouTube transcript:\\n" + youtube_text(yt)
        if not content:
            return jsonify(error="Upload a file, paste notes, or enter a YouTube link first."),400
        content=content[:45000]
        prompt=f"""You are a kind, clear tutor for a college student.
Explain the supplied material in simple student-friendly language with:
1) A short overview
2) Step-by-step explanation with everyday analogy
3) Important terms/formulas
4) A compact revision summary
5) 5 likely important 2-mark questions with short, accurate answers
6) A focused mini-test of 5 questions (mix of recall and understanding), answers hidden under a separate answer key.
Do not invent facts outside the material; say if something is unclear.
Material:
{content}"""
        return jsonify(explanation=ask_ai(prompt), source_length=len(content))
    except Exception as e:
        return jsonify(error=str(e)),500

@app.route("/api/quiz", methods=["POST"])
def quiz():
    data=request.json or {}
    topic=(data.get("topic") or "").strip()
    material=(data.get("material") or "").strip()
    if not topic and not material:
        return jsonify(error="Enter a topic or provide learning material."),400
    prompt=f"""Create a focused exam practice set for a student.
Topic: {topic}
Material: {material[:25000]}
Give ONLY the most high-value likely exam questions, not an exhaustive list.
Include 10 short 2-mark questions with crisp answer key, then 5 multiple-choice questions with correct option and one-line reason.
Prioritize definitions, key concepts, differences, formulas, and core steps. Keep answers easy to memorize."""
    try: return jsonify(test=ask_ai(prompt))
    except Exception as e: return jsonify(error=str(e)),500

@app.route("/api/visual", methods=["POST"])
def visual():
    data=request.json or {}
    topic=(data.get("topic") or "").strip()
    if not topic: return jsonify(error="Enter a topic to visualize."),400
    try:
        img=client.images.generate(
            model=os.getenv("OPENAI_IMAGE_MODEL","gpt-image-1"),
            prompt=f"Create a clear educational infographic for a student explaining {topic}. Use labeled steps, simple icons, clean readable layout, accurate conceptual illustration, no decorative clutter.",
            size="1024x1024"
        )
        # Return generated image as base64
        import base64
        return jsonify(image="data:image/png;base64,"+base64.b64encode(img.data[0].b64_json.encode()).decode() if False else "data:image/png;base64,"+img.data[0].b64_json)
    except Exception as e:
        return jsonify(error=str(e)),500

if __name__=="__main__":
    app.run(host="0.0.0.0",port=int(os.getenv("PORT",5000)),debug=True)
