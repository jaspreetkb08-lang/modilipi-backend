import unittest
import json
import sys
import os

# Adjust path to import backend modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app import app, DOCUMENTS_DB

class TestModiLipiBackend(unittest.TestCase):
    def setUp(self):
        self.app = app.test_client()
        self.app.testing = True
        # Clear and populate test document dynamically for testing
        DOCUMENTS_DB.clear()
        DOCUMENTS_DB.append({
            "id": "test-doc",
            "title": "Chhatrapati Shivaji Maharaj Royal Decree (Adnyapatra)",
            "filename": "shivaji_edict.png",
            "script": "Modi Script",
            "script_detected": True,
            "confidence": 96.8,
            "raw_ocr": "𑘭𑘿𑘪𑘭𑘿𑘝𑘿𑘧𑘰𑘗𑘿𑘗𑘰 𑘎𑘰𑘨𑘿𑘧𑘰 𑘝𑘿𑘪𑘨𑘰 𑘭𑘿𑘪𑘨𑘰𑘕𑘿𑘧 𑘁𑘗𑘿𑘗𑘰𑘢𑘝𑘿𑘨",
            "marathi": "स्वस्ति श्री राज्याभिषेक शक १०, ज्येष्ठ शुद्ध त्रयोदशी. आज्ञापत्र क्षत्रियकुलावतंस श्री राजा शिवछत्रपती. सुभेदार व कारकुनांस हुकूम केला जातो की स्वराज्यातील मुलखात रयतेची पिळवणूक होता कामा नये. कर वसुलीचे नियम काटेकोरपणे पाळले जावेत.",
            "english": "Hail! Royal Coronation Year 10, Jyeshtha Shuddha Trayodashi. Royal Decree from Kshatriyakulavatansa Shri Raja Shiva Chhatrapati. The Subhedar and administrative clerks are hereby ordered that no harassment or exploitation of the citizens (ryots) shall take place in the Swarajya territories. Revenue rules must be strictly implemented.",
            "analysis": "This official administrative decree (Adnyapatra) belongs to the Maratha Empire administration under Chhatrapati Shivaji Maharaj.",
            "metadata": {
                "date": "1683 AD",
                "scribe": "Balaji Avji",
                "ruler": "Chhatrapati Shivaji Maharaj",
                "type": "Royal Edict"
            },
            "entities": {
                "names": ["Chhatrapati Shivaji Maharaj"],
                "locations": ["Swarajya"],
                "concepts": ["Adnyapatra"]
            }
        })

    def test_get_documents(self):
        """Test retrieving all documents."""
        response = self.app.get('/api/documents')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIsInstance(data, list)
        self.assertGreater(len(data), 0)
        self.assertEqual(data[0]['id'], DOCUMENTS_DB[0]['id'])

    def test_search_documents(self):
        """Test document search endpoint."""
        # Search for Shivaji which exists in the first template
        response = self.app.get('/api/search?q=Shivaji')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIsInstance(data, list)
        self.assertGreater(len(data), 0)
        self.assertTrue(any("Shivaji" in d['title'] for d in data))

    def test_search_no_results(self):
        """Test document search with query that has no match."""
        response = self.app.get('/api/search?q=NonexistentQueryKeyXYZ')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(len(data), 0)

    def test_export_txt(self):
        """Test exporting a document to txt format."""
        doc = DOCUMENTS_DB[0]
        payload = {
            "format": "txt",
            "title": doc["title"],
            "ocr": doc["raw_ocr"],
            "marathi": doc["marathi"],
            "english": doc["english"],
            "analysis": doc["analysis"]
        }
        response = self.app.post('/api/export', 
                                 data=json.dumps(payload),
                                 content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"MODILIPI AI RESEARCH DOSSIER", response.data)

    def test_export_json(self):
        """Test exporting a document to json format."""
        doc = DOCUMENTS_DB[0]
        payload = {
            "format": "json",
            "title": doc["title"],
            "ocr": doc["raw_ocr"],
            "marathi": doc["marathi"],
            "english": doc["english"],
            "analysis": doc["analysis"]
        }
        response = self.app.post('/api/export', 
                                 data=json.dumps(payload),
                                 content_type='application/json')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data["title"], doc["title"])
        self.assertEqual(data["raw_ocr"], doc["raw_ocr"])

    def test_chat_assistant(self):
        """Test chatbot assistant endpoint."""
        doc = DOCUMENTS_DB[0]
        payload = {
            "message": "Who is the ruler?",
            "document_id": doc["id"],
            "chat_history": []
        }
        response = self.app.post('/api/chat',
                                 data=json.dumps(payload),
                                 content_type='application/json')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIn("response", data)
        self.assertIsInstance(data["response"], str)
        self.assertGreater(len(data["response"]), 0)

    def test_serve_upload(self):
        """Test serving uploaded files."""
        from app import UPLOAD_FOLDER
        dummy_filename = "test_dummy_image.png"
        dummy_path = os.path.join(UPLOAD_FOLDER, dummy_filename)
        with open(dummy_path, "wb") as f:
            f.write(b"fake image data")
            
        try:
            response = self.app.get(f'/api/uploads/{dummy_filename}')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data, b"fake image data")
        finally:
            if os.path.exists(dummy_path):
                os.remove(dummy_path)

    def test_upload_document(self):
        """Test uploading a new document and validating the dynamic mock output."""
        from io import BytesIO
        from app import UPLOAD_FOLDER
        data = {
            'file': (BytesIO(b"fake image bytes"), 'test_uploaded_file.png')
        }
        try:
            response = self.app.post('/api/upload',
                                     data=data,
                                     content_type='multipart/form-data')
            self.assertEqual(response.status_code, 200)
            res_data = json.loads(response.data)
            self.assertEqual(res_data["title"], "Manuscript Analysis: test_uploaded_file.png")
            self.assertEqual(res_data["filename"], "api/uploads/test_uploaded_file.png")
        finally:
            saved_path = os.path.join(UPLOAD_FOLDER, 'test_uploaded_file.png')
            if os.path.exists(saved_path):
                os.remove(saved_path)

if __name__ == '__main__':
    unittest.main()
