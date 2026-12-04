# ai-challenge-bill-reader

Pakistan electricity bill reader for 10P App Challenge 001: upload a KE, LESCO, IESCO or other DISCO bill, see the extracted fields and ask questions about it.

| Path | Contents |
|---|---|
| [`source/README.md`](source/README.md) | Setup, run commands, CSV generation, AI usage, design decisions and limitations |
| [`source/backend`](source/backend) | FastAPI service, local OCR and extraction pipeline, LLM providers, CLI |
| [`source/frontend`](source/frontend) | Next.js app |
| [`output/`](output) | Generated `level1.csv` and `level2.csv` for the test bills |
| [`prompts/`](prompts) | AI API prompts, coding-agent prompts and the development trajectory |
