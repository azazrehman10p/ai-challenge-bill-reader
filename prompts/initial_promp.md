Analyze the full requirements from this file "/Users/azazrehman/Desktop/10p_repos/ai-challenge-bill-reader/challenge_detail/AI App Challenge — Participant Guide.md"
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