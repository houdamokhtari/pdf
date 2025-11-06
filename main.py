from fastapi import FastAPI, UploadFile, File
from fastapi.responses import StreamingResponse
import io
import pikepdf
import hashlib
import zipfile
from typing import List
import json

app = FastAPI(title="PDF Embed/Extract API", version="1.1")


def generate_checksum(file_bytes: bytes) -> str:
    return hashlib.sha256(file_bytes).hexdigest()

import json

@app.post("/create_embedded_pdf")
async def create_embedded_pdf(files: List[UploadFile] = File(...)):
    main_pdf = pikepdf.Pdf.new()
    checksums = {}

    for file in files:
        file_bytes = await file.read()
        filename = file.filename

        checksum = generate_checksum(file_bytes)
        print(f"Checksum for {filename}: {checksum}")

        checksums[filename] = checksum

        main_pdf.attachments[filename] = file_bytes

    checksum_json = json.dumps(checksums).encode("utf-8")
    main_pdf.attachments["checksums.json"] = checksum_json

    output_stream = io.BytesIO()
    main_pdf.save(output_stream)
    output_stream.seek(0)

    return StreamingResponse(
        output_stream,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=embedded.pdf"}
    )

@app.post("/extract_embedded_pdf")
async def extract_embedded_pdf(file: UploadFile = File(...)):
    input_bytes = await file.read()

    try:
        pdf = pikepdf.Pdf.open(io.BytesIO(input_bytes))
    except Exception as e:
        return {"error": f"Failed to open PDF: {str(e)}"}

    try:
        checksum_content = pdf.attachments["checksums.json"].get_file().read_bytes()
        stored_checksums = json.loads(checksum_content.decode("utf-8"))
    except Exception as e:
        stored_checksums = {}
        print(" No checksums.json found or invalid, skipping integrity check.")

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zipf:
        for name, embedded_file in pdf.attachments.items():
            if name == "checksums.json":
                continue

            try:
                content = embedded_file.get_file().read_bytes()

                checksum = generate_checksum(content)
                print(f"Checksum for {name}: {checksum}")

                expected = stored_checksums.get(name)
                if expected:
                    if checksum == expected:
                        print(f" {name} passed integrity check.")
                    else:
                        print(f" {name} failed integrity check (mismatch).")

                zipf.writestr(name, content)
            except Exception as e:
                return {"error": f"Failed to extract '{name}': {str(e)}"}

    zip_buffer.seek(0)

    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=extracted_pdfs.zip"}
    )


@app.get("/")
def read_root():
    return {"message": "Go to /docs for Swagger UI"}