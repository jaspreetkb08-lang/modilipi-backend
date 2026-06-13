import os
import json
import logging
from flask import Flask, request, jsonify, send_file, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from docx import Document
from io import BytesIO

from translator_engine import analyze_manuscript, chat_with_document
from preprocessing import preprocess_image

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Initial Database with sample documents (starts empty for luxury UX)
DOCUMENTS_DB = []

@app.route('/api/documents', methods=['GET'])
def get_documents():
    """
    Returns the list of parsed documents in the database.
    """
    return jsonify(DOCUMENTS_DB)

@app.route('/api/uploads/<filename>', methods=['GET'])
def serve_upload(filename):
    """
    Serves uploaded manuscript images/documents from the uploads folder.
    """
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/api/upload', methods=['POST'])
def upload_document():
    """
    Handles PDF/Image uploads and triggers image correction & OCR analysis.
    Supports live Gemini analysis if API key is forwarded in header.
    """
    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
        
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No file selected"}), 400

    api_key = request.headers.get('X-Gemini-Key')
    model_name = request.headers.get('X-Gemini-Model', 'gemini-1.5-flash')

    filename = secure_filename(file.filename)
    save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(save_path)
    logger.info(f"File saved to {save_path}")

    # Image enhancement pre-processing simulation
    prep_res = preprocess_image(save_path)
    if prep_res["status"] == "error":
        return jsonify({"error": prep_res["message"]}), 500

    # Call translation/OCR engine
    result = analyze_manuscript(save_path, api_key=api_key, model_name=model_name)
    
    # Construct document DB item
    doc_id = f"doc-{len(DOCUMENTS_DB) + 1}"
    doc_item = {
        "id": doc_id,
        "title": result.get("title", f"Uploaded Document ({filename})"),
        "filename": f"api/uploads/{filename}",
        "script": "Modi Script",
        "script_detected": True,
        "confidence": result.get("confidence", 95.0),
        "raw_ocr": result.get("raw_ocr", ""),
        "marathi": result.get("marathi", ""),
        "english": result.get("english", ""),
        "analysis": result.get("analysis", ""),
        "metadata": result.get("metadata", {}),
        "entities": result.get("entities", {"names": [], "locations": [], "concepts": []})
    }

    DOCUMENTS_DB.insert(0, doc_item)
    return jsonify(doc_item)

@app.route('/api/search', methods=['GET'])
def search_documents():
    """
    Performs full-text search across titles, transliterations, and translations.
    """
    query = request.args.get('q', '').strip().lower()
    if not query:
        return jsonify([])

    results = []
    for doc in DOCUMENTS_DB:
        if (query in doc['title'].lower() or
            query in doc['marathi'].lower() or
            query in doc['english'].lower() or
            query in doc['analysis'].lower()):
            results.append(doc)
            
    return jsonify(results)

@app.route('/api/chat', methods=['POST'])
def chat_assistant():
    """
    Context-aware chatbot assistant query.
    """
    body = request.get_json() or {}
    message = body.get('message')
    doc_id = body.get('document_id')
    chat_history = body.get('chat_history', [])

    if not message or not doc_id:
        return jsonify({"error": "Message and document ID are required"}), 400

    doc_context = next((doc for doc in DOCUMENTS_DB if doc['id'] == doc_id), None)
    if not doc_context:
        return jsonify({"error": "Document not found"}), 404

    api_key = request.headers.get('X-Gemini-Key')
    model_name = request.headers.get('X-Gemini-Model', 'gemini-1.5-flash')

    chat_res = chat_with_document(
        doc_title=doc_context['title'],
        doc_context=doc_context,
        query=message,
        chat_history=chat_history,
        api_key=api_key,
        model_name=model_name
    )

    return jsonify({"response": chat_res})

@app.route('/api/export', methods=['POST'])
def export_document():
    """
    Generates PDF, DOCX, TXT exports on-the-fly.
    """
    body = request.get_json() or {}
    format_type = body.get('format', 'txt')
    title = body.get('title') or 'Exported Document'
    ocr = body.get('ocr') or ''
    marathi = body.get('marathi') or ''
    english = body.get('english') or ''
    analysis = body.get('analysis') or ''

    if format_type == 'json':
        # Return simple JSON object response
        res_data = {
            "title": title,
            "raw_ocr": ocr,
            "marathi_transliteration": marathi,
            "english_translation": english,
            "context_analysis": analysis
        }
        return jsonify(res_data)

    elif format_type == 'txt':
        buffer = BytesIO()
        text_content = f"MODILIPI AI RESEARCH DOSSIER\nTITLE: {title}\n\n1. OCR:\n{ocr}\n\n2. MARATHI:\n{marathi}\n\n3. ENGLISH:\n{english}\n\n4. ANALYSIS:\n{analysis}\n"
        buffer.write(text_content.encode('utf-8'))
        buffer.seek(0)
        return send_file(
            buffer,
            mimetype='text/plain',
            as_attachment=True,
            download_name=f"{secure_filename(title)}.txt"
        )

    elif format_type == 'docx':
        doc = Document()
        doc.add_heading(title, 0)
        
        doc.add_heading('Modi Script OCR Output', level=1)
        doc.add_paragraph(ocr)
        
        doc.add_heading('Devanagari Marathi Transliteration', level=1)
        doc.add_paragraph(marathi)
        
        doc.add_heading('English Translation', level=1)
        doc.add_paragraph(english)
        
        doc.add_heading('Historical Analysis & Context', level=1)
        doc.add_paragraph(analysis)
        
        buffer = BytesIO()
        doc.save(buffer)
        buffer.seek(0)
        return send_file(
            buffer,
            mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            as_attachment=True,
            download_name=f"{secure_filename(title)}.docx"
        )

    elif format_type == 'pdf':
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        styles = getSampleStyleSheet()
        
        import html
        clean_title = html.escape(str(title))
        clean_ocr = html.escape(str(ocr))
        clean_marathi = html.escape(str(marathi))
        clean_english = html.escape(str(english))
        clean_analysis = html.escape(str(analysis))
        
        story = []
        story.append(Paragraph(clean_title, styles['Title']))
        story.append(Spacer(1, 12))
        
        story.append(Paragraph("Modi Script OCR Output", styles['Heading2']))
        story.append(Paragraph(clean_ocr, styles['BodyText']))
        story.append(Spacer(1, 12))
        
        story.append(Paragraph("Devanagari Marathi Transliteration", styles['Heading2']))
        story.append(Paragraph(clean_marathi, styles['BodyText']))
        story.append(Spacer(1, 12))
        
        story.append(Paragraph("English Translation", styles['Heading2']))
        story.append(Paragraph(clean_english, styles['BodyText']))
        story.append(Spacer(1, 12))
        
        story.append(Paragraph("Historical Analysis", styles['Heading2']))
        story.append(Paragraph(clean_analysis, styles['BodyText']))
        
        doc.build(story)
        buffer.seek(0)
        return send_file(
            buffer,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=f"{secure_filename(title)}.pdf"
        )

    return jsonify({"error": "Unsupported export format"}), 400

if __name__ == '__main__':
    # Start flask on port 5002
    app.run(host='0.0.0.0', port=5002, debug=True)
