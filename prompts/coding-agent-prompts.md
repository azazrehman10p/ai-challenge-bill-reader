# Coding-agent prompts

Every prompt sent to Claude Code (Claude Opus 5.5) while building the solution, in order. Times are PKT.

### 2026-12-05 00:06 PKT

Analyze the full requirements from this file "~/Desktop/10p_repos/ai-challenge-bill-reader/challenge_detail/AI App Challenge — Participant Guide.md"
Requirements are pretty clear, Below is th eoverall main application goal. Now analyze the requirement and also the guideline in above docuemntation and create a solid foundation plan that fullfill all of these requirmeents. 
**Pakistan Electricity Bill Analysis Application – Requirements**

We need to develop a simple application that allows users to upload their Pakistani electricity bills.

**1. Bill Upload and Display**

- Users should be able to upload their Pakistani electricity bills.
- The application should display the uploaded bill on the UI exactly as it appears in the original image.
- All information extracted from the bill should be stored in the system exactly as it appears in the original document.

**2. User Queries and LLM Integration**

- When a user asks a question, the application should first determine whether the question is related to the uploaded electricity bill.
- If the question is bill-related, it should be forwarded to an LLM using any configured LLM provider.
- The LLM should generate a response based on the extracted bill information.

**3. Calculations and Data Accuracy**

- If the response requires any calculations, the application must retrieve the exact numerical values from the extracted bill data.
- It should perform the required calculations using those exact values and incorporate the calculated results into the final response.
- The system must not rely on the LLM to independently estimate or generate numerical values.

**4. Handling Unrelated Questions**

- If a user's question is unrelated to the uploaded electricity bill, the application should reject it without sending it to the LLM.
- This approach is intended to minimize unnecessary AI token consumption and reduce operational costs.

**5. Supported Upload Formats**

\- The application should accept only two image formats:

- PNG
- JPG/JPEG

**6. Electricity Bill Validation Using OCR**

- Before accepting an uploaded image, the application should validate it using a locally implemented OCR process without sending the image to any AI or LLM service.
- The OCR engine should extract the text and numerical information from the uploaded image.
- The system should validate the extracted information against predefined Pakistani electricity bill patterns and structural rules.
- If the image contains the expected structure, numerical fields, and other characteristics of a Pakistani electricity bill, it should be accepted.
- Otherwise, the application should reject the upload with an appropriate message, such as:

*"The uploaded image does not appear to be a valid Pakistani electricity bill."*

**Overall Objective:** Develop a lightweight, cost-efficient electricity bill analysis application that uses local OCR and rule-based validation for document processing, while using an LLM only for relevant user queries. All numerical calculations must be based on the original extracted bill data to ensure accuracy.

Few recommendation(But open to challange)
https://www.paddleocr.ai/main/en/version3.x/algorithm/PP-OCRv6/PP-OCRv6.html - for OCR extraction
Open CV for image processing

If anything is unclear or you are not be able to decide best one among two ask me question here in start. Make sure application built quickly as its a challange application but ensure as well we might use same for production grade as well.

### 2026-12-05 00:12 PKT

Answers to Claude's questions:

- How should the Level 1 fields be extracted? Your spec says local OCR plus rules, and the LLM only for questions. But the challenge scores extraction accuracy heavily, and the bills include tilted phon → **Implement Local first, LLM text fall back as well and Pure Local OCR + rule. I can configure it from somewhere and will test with both setting**
- Which LLM provider should be the default (behind a provider-agnostic interface)? → **All suppport of claude-code, claude via API and other Google Gemini API**
- Which UI stack should the app use? → **Go with Fast API + Nextjs But make sure no extra code - don't any unnecessary comments at the code**

### 2026-12-05 00:28 PKT

(Rejected the proposed step) In the LLM thing, make LLM configurabel from UI

### 2026-12-05 00:28 PKT

Answers to Claude's questions:

- For choosing the LLM in the UI (provider, model, effort), where should API keys live? → **Keys in .env, choose in UI (Recommended)**

### 2026-12-05 00:29 PKT

(Approved the plan)

### 2026-12-05 00:35 PKT

two diff company clear bill picture also added in this folder
~/Desktop/10p_repos/ai-challenge-bill-reader/challenge_detail/clear_bill_picture

### 2026-12-05 00:35 PKT

Moving forward use following plan, i moved it from .claude folder
~/Desktop/10p_repos/ai-challenge-bill-reader/analyze-the-full-requirements-functional-flask.md

### 2026-12-05 00:45 PKT

ADDED another one province clear image

### 2026-12-05 01:00 PKT

As you are implementing - Don't chaneg code right away but tell me aboout these things


Rust + Axum + Tokio + PaddleOCR-rs-onnx + ONNX Runtime + PostgreSQL.

I would also benchmark RustO! using PP-OCRv6 before finalizing the OCR engine.

Before going into production, test both engines on 100–200 real Pakistani electricity bills, including:
- Clear scanned bills.
- Blurry mobile photographs.
- Low-light images.
- Rotated images.
- Compressed WhatsApp images.
- Bills from different DISCO providers.

### 2026-12-05 01:04 PKT

/autocompact

### 2026-12-05 01:04 PKT

Go ahead with the current stack

### 2026-12-05 01:14 PKT

Also just tell me this will work on this spec machine or i need higher?
"


CPX02
New
1
AMD
1 GB
20 GB
NVMe


"

### 2026-12-05 01:29 PKT

Answers to Claude's questions:

- Which LLM should generate the final submitted level2.csv (120 answers for the 10 test bills)? No API keys are in source/.env yet; the Claude Code provider works right now through your local Claude Cod → **Claude Code, opus**
- Which extraction mode should produce the submitted level1.csv? On the 10 test bills, local extraction already passes every consistency check except one photo, where the true value (8516) isn't in the  → **Local (Recommended)**

### 2026-12-05 01:36 PKT

[image attached]
upon asking question getting this
it load image data correctly

### 2026-12-05 01:41 PKT

/code-review

### 2026-12-05 01:41 PKT

[Request interrupted by user]

### 2026-12-05 01:45 PKT

create one deploy guide as well on any vm via deploy file along with docker and without docker commands, to the point commadn no extra info.
Also one additional feature - save the all bill history

### 2026-12-05 01:46 PKT

Also update the readme with useful guide to up the codebase on local - windows or mac should work on both

### 2026-12-05 01:52 PKT

can you log the LLM usage in the setting as well combined in totala for each call

### 2026-12-05 11:28 PKT

resume

### 2026-12-05 11:39 PKT

WHAT about this?
8.4 LLM Trajectory with Prompts
You will be required to provide the LLM interaction history (trajectory), AI API prompts, and coding agent prompts used during the development of your solution

### 2026-12-05 11:42 PKT

(Approved the plan)

### 2026-12-05 11:51 PKT

main readme don't have steps on how to run locally?

### 2026-12-05 11:52 PKT

make sure easily run on swindow machine as well
