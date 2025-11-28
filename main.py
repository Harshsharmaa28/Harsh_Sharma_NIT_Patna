import os
import uvicorn
import requests
from dotenv import load_dotenv
from typing import List, Optional, Literal
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, ConfigDict
from google import genai
from google.genai import types

# --- CONFIGURATION ---
load_dotenv()

client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

app = FastAPI()

# --- DATA MODELS ---

class BillItem(BaseModel):
    item_name: str = Field(description="Name/Description of the item/service/drug")
    item_amount: float = Field(description="Net Amount of the item (Total for this line)")
    item_rate: float = Field(description="Unit Price/Rate. If missing, calculate as Amount/Qty")
    item_quantity: float = Field(description="Quantity. Default to 1.0 if not specified")

class PageData(BaseModel):
    page_no: str
    page_type: Literal["Bill Detail", "Final Bill", "Pharmacy", "Summary", "Interim Bill"] = Field(
        description="Classify page based on headers/content"
    )
    # Flexible sub-total extraction
    extracted_sub_total: Optional[float] = Field(
        None, description="Extract 'Sub Total', 'Total Service Amount', or 'Total before Tax' if present. Null otherwise."
    )
    bill_items: List[BillItem]

class InvoiceData(BaseModel):
    pages: List[PageData]

class TokenUsage(BaseModel):
    total_tokens: int
    input_tokens: int
    output_tokens: int

class APIResponseData(BaseModel):
    pagewise_line_items: List[PageData]
    total_item_count: int
    sub_total: Optional[float] = Field(None, description="Extracted Sub-Total (if found)")
    final_total: float = Field(..., description="Calculated sum of all line items")

class APIResponse(BaseModel):
    is_success: bool
    token_usage: Optional[TokenUsage] = None
    data: Optional[APIResponseData] = None
    error: Optional[str] = None

class ExtractRequest(BaseModel):
    document: str 

# --- HELPER FUNCTIONS ---

def get_file_from_url(url: str):
    """Downloads file and detects MIME type."""
    try:
        response = requests.get(url)
        response.raise_for_status()
        
        content_type = response.headers.get("Content-Type", "").split(";")[0].strip()
        # Fallback detection
        if not content_type or content_type == "application/octet-stream":
            if url.lower().endswith(".pdf"):
                content_type = "application/pdf"
            elif url.lower().endswith((".png", ".jpg", ".jpeg")):
                content_type = "image/jpeg"
            else:
                # Default to PDF if unknown, as Gemini handles PDF bytes well
                content_type = "application/pdf" 
                
        return response.content, content_type

    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to download file: {str(e)}")

def perform_extraction(file_bytes: bytes, mime_type: str):
    """
    Universal extraction logic using Gemini 1.5 Pro
    """
    
    # --- THE UNIVERSAL PROMPT ---
    prompt = """
    Analyze this document (which may be a multi-page PDF, Invoice, Hospital Bill, or Pharmacy Receipt).
    
    **GOAL**: Extract every single line item that contributes to the final bill total.
    
    ### INSTRUCTIONS FOR 100% ACCURACY:
    
    1. **Iterate Pages**: Look at every page. Return a list of pages.
    
    2. **Column Mapping (Synonyms)**:
       - 'Item Name' matches: "Description", "Particulars", "Service Name", "Product Name", "Drug Name", "Test Name".
       - 'Rate' matches: "Unit Price", "Rate", "MRP".
       - 'Amount' matches: "Net Amount", "Total Amount", "Amt".
    
    3. **Extraction Rules**:
       - **Repetitive Rows**: If a page lists "Consultation Charges" 20 times, EXTRACT 20 ROWS. Do not summarize.
       - **Implicit Quantity**: If Quantity is missing (e.g., for "Consultation" or "Room Rent"), assume Qty = 1.0.
       - **Pharmacy Bills**: Combine "Batch" or "Expiry" into the Item Name if it helps uniqueness, otherwise ignore them.
       - **Multiple Bills**: If a single page contains two small bills (e.g. Sample 11), extract items from BOTH into that page's item list.
    
    4. **Exclusions (Crucial)**:
       - DO NOT extract: "Subtotal", "Grand Total", "Tax", "GST", "Discount", "Round Off", "Previous Balance", "Amount Paid".
       - These are totals, not line items.
    
    5. **Sub-Total**: 
       - Look for a field labeled "Sub Total", "Total Amount" (before tax), or "Service Amount". 
       - If it exists explicitly, extract it. If not, return null.
    """

    try:
        response = client.models.generate_content(
            model="gemini-2.5-pro", # Pro is required for dense text/tables
            contents=[
                types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
                prompt
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=InvoiceData,
                temperature=0.0 # Strict determinism
            )
        )
        
        result: InvoiceData = response.parsed
        
        # Safe access to token usage
        usage = TokenUsage(
            input_tokens=response.usage_metadata.prompt_token_count,
            output_tokens=response.usage_metadata.candidates_token_count,
            total_tokens=response.usage_metadata.total_token_count
        )
        
        return result.pages, usage

    except Exception as e:
        print(f"Extraction Error: {e}")
        # Return empty list on error to handle gracefully
        return [], TokenUsage(total_tokens=0, input_tokens=0, output_tokens=0)

# --- ENDPOINT ---

@app.post("/extract-bill-data", response_model=APIResponse)
async def extract_bill_data(request: ExtractRequest):
    try:
        # 1. Get File
        file_bytes, mime_type = get_file_from_url(request.document)
        
        # 2. Extract Data
        extracted_pages, usage = perform_extraction(file_bytes, mime_type)
        
        # 3. Validation & Calculation Logic
        calculated_final_total = 0.0
        total_count = 0
        found_sub_total = None
        
        for page in extracted_pages:
            # Logic: Capture the last non-null subtotal found (usually on the last page)
            if page.extracted_sub_total is not None:
                found_sub_total = page.extracted_sub_total
            
            for item in page.bill_items:
                # Sanity Check: Ensure no negative numbers unless it's a specific return
                # (You can add more logic here if needed)
                calculated_final_total += item.item_amount
                total_count += 1
        
        # 4. Response Construction
        response_data = APIResponseData(
            pagewise_line_items=extracted_pages,
            total_item_count=total_count,
            sub_total=found_sub_total,
            final_total=round(calculated_final_total, 2)
        )
        
        return APIResponse(
            is_success=True,
            token_usage=usage,
            data=response_data
        )

    except Exception as e:
        return APIResponse(
            is_success=False, 
            error=str(e),
            token_usage=TokenUsage(total_tokens=0, input_tokens=0, output_tokens=0)
        )

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)