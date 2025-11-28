# 🧾 AI Invoice Extractor API

An intelligent, high-accuracy API for extracting line-item details from invoices, hospital bills, and pharmacy receipts. Built with **FastAPI** and **Google Gemini 2.5 Pro**, this solution utilizes a "Hybrid Validated Pipeline" to ensure 100% mathematical consistency in totals.

## 🚀 The Approach

To achieve high accuracy across diverse document types (PDFs, Images, Multi-page Bills), we moved beyond simple OCR.

### 1. Visual LLM (Gemini 2.5 Pro)
We use **Gemini 2.5 Pro** as the core extraction engine. Unlike standard OCR, it understands context (e.g., distinguishing between a "Balance Brought Forward" and a new "Consultation Charge").
* **Schema Enforcement:** We use Pydantic models to force the AI to return strict JSON, preventing hallucinated fields.
* **Dynamic MIME Handling:** The system automatically detects if the input is a PDF or an Image (JPEG/PNG) and adjusts the AI processor accordingly.

### 2. The "Logic Sandwich" (Accuracy Guardrails)
To meet the "100% Accuracy" requirement for totals, we do **not** blindly trust the AI's extracted totals.
1.  **Extraction:** The AI extracts individual line items (`Rate`, `Qty`, `Amount`) and specific page attributes.
2.  **Validation:** Python logic iterates through every extracted item.
3.  **Calculation:** The `final_total` is calculated mathematically (`Sum(Item Amounts)`) in code. This prevents "double counting" (e.g., adding a Subtotal line to the items list) and ensures the Total always matches the sum of the parts.
4.  **Conditional Sub-totals:** The system only returns a `sub_total` if it is explicitly printed on the document; otherwise, it returns `null`, preventing false data generation.

---

## 🛠️ Prerequisites

* Python 3.9+
* A **Google Gemini API Key** (Get it from [Google AI Studio](https://aistudio.google.com/))

## 📦 Installation

1.  **Clone the repository:**
    ```bash
    git clone [https://github.com/YOUR_USERNAME/invoice-extractor.git](https://github.com/YOUR_USERNAME/invoice-extractor.git)
    cd invoice-extractor
    ```

2.  **Create a Virtual Environment:**
    ```bash
    # Windows
    python -m venv venv
    .\venv\Scripts\activate

    # Mac/Linux
    python3 -m venv venv
    source venv/bin/activate
    ```

3.  **Install Dependencies:**
    ```bash
    pip install -r requirements.txt
    ```
    *(Note: `requirements.txt` should include: `fastapi`, `uvicorn`, `google-genai`, `pydantic`, `python-dotenv`, `requests`)*

4.  **Setup Environment Variables:**
    Create a `.env` file in the root directory:
    ```ini
    GEMINI_API_KEY=AIzaSy_YOUR_ACTUAL_API_KEY_HERE
    ```

---

## 🏃‍♂️ Running the Server

Start the API server using Uvicorn:

```bash
uvicorn main:app --reload
